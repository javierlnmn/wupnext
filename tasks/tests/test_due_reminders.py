from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.tests.factories import UserFactory
from notifications.channels.email import EmailChannel
from notifications.jobs import send_bulk_notification
from notifications.models import NotificationLog
from notifications.registry import get_notification_path
from notifications.service import NotificationService
from notifications.tests.factories import (
    NotificationUserPreferenceFactory,
    enable_notification,
    patch_timezone_now,
)
from tasks.notifications.notifications.due_reminders import DueReminderNotification
from tasks.tests.factories import GroupFactory, TaskFactory


class SendDueRemindersTests(TestCase):
    def setUp(self):
        self.enterContext(patch_timezone_now())
        self.today = timezone.localdate()
        self.yesterday = self.today - timedelta(days=1)
        self.tomorrow = self.today + timedelta(days=1)
        self.user = UserFactory(email='user@example.com')
        enable_notification()

    def test_reminds_about_due_and_overdue_only(self):
        due = TaskFactory(user=self.user, name='Due today', due_date=self.today)
        overdue = TaskFactory(user=self.user, name='Overdue', due_date=self.yesterday)
        TaskFactory(user=self.user, name='Future', due_date=self.tomorrow)
        TaskFactory(user=self.user, name='No deadline', due_date=None)
        TaskFactory(
            user=self.user, name='Done', due_date=self.yesterday, completed=True
        )
        TaskFactory(
            user=self.user, name='Archived', due_date=self.yesterday, archived=True
        )
        TaskFactory(user=self.user, name='Subtask', due_date=self.yesterday, parent=due)

        NotificationService(DueReminderNotification()).send_bulk()

        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body
        self.assertIn(due.name, body)
        self.assertIn(overdue.name, body)
        for excluded in ('Future', 'No deadline', 'Done', 'Archived', 'Subtask'):
            self.assertNotIn(excluded, body)

    def test_creates_dedup_log_for_today(self):
        TaskFactory(user=self.user, due_date=self.today)

        NotificationService(DueReminderNotification()).send_bulk()

        log = NotificationLog.objects.get()
        self.assertEqual(log.user, self.user)
        self.assertEqual(log.dedup_key, str(self.today))

    def test_is_idempotent_within_the_day(self):
        TaskFactory(user=self.user, due_date=self.today)

        NotificationService(DueReminderNotification()).send_bulk()
        NotificationService(DueReminderNotification()).send_bulk()

        self.assertEqual(len(mail.outbox), 1)

    def test_skips_user_who_opted_out(self):
        NotificationUserPreferenceFactory(user=self.user, enabled=False)
        TaskFactory(user=self.user, due_date=self.today)

        NotificationService(DueReminderNotification()).send_bulk()

        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(NotificationLog.objects.count(), 0)

    def test_no_email_when_nothing_due(self):
        TaskFactory(user=self.user, due_date=self.tomorrow)

        NotificationService(DueReminderNotification()).send_bulk()

        self.assertEqual(len(mail.outbox), 0)

    def test_a_user_without_an_email_does_not_block_the_batch(self):
        no_email = UserFactory(email='')
        TaskFactory(user=no_email, due_date=self.today)
        TaskFactory(user=self.user, due_date=self.today)

        with self.assertLogs('notifications.service', level='INFO'):
            NotificationService(DueReminderNotification()).send_bulk()

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['user@example.com'])


class SendDueRemindersQueryTests(TestCase):
    def setUp(self):
        self.enterContext(patch_timezone_now())
        enable_notification()

    def seed(self, user, tasks, subtasks_each):
        today = timezone.localdate()
        group = GroupFactory(user=user)
        for index in range(tasks):
            parent = TaskFactory(
                user=user, group=group, due_date=today - timedelta(days=index)
            )
            for position in range(subtasks_each):
                TaskFactory(user=user, parent=parent, completed=position == 0)

    def queries_for(self, tasks, subtasks_each):
        get_user_model().objects.all().delete()
        self.seed(UserFactory(email='recipient@example.com'), tasks, subtasks_each)

        with CaptureQueriesContext(connection) as captured:
            NotificationService(DueReminderNotification()).send_bulk()
        return len(captured)

    def test_query_count_does_not_grow_with_the_number_of_due_tasks(self):
        self.assertEqual(self.queries_for(2, 2), self.queries_for(8, 2))

    def test_query_count_does_not_grow_with_the_number_of_subtasks(self):
        self.assertEqual(self.queries_for(2, 2), self.queries_for(2, 10))


class SendDueRemindersJobTests(TestCase):
    def setUp(self):
        self.enterContext(patch_timezone_now())
        self.today = timezone.localdate()
        _, self.event_switch = enable_notification()

    def run_job(self):
        send_bulk_notification(get_notification_path(DueReminderNotification))

    def test_sends_one_email_per_user_with_due_work(self):
        overdue = UserFactory(email='overdue@example.com')
        TaskFactory(user=overdue, due_date=self.today - timedelta(days=1))
        due = UserFactory(email='due@example.com')
        TaskFactory(user=due, due_date=self.today)
        quiet = UserFactory(email='quiet@example.com')
        TaskFactory(user=quiet, due_date=self.today + timedelta(days=1))

        self.run_job()

        self.assertCountEqual(
            [message.to[0] for message in mail.outbox],
            [overdue.email, due.email],
        )

    def test_hands_the_whole_batch_to_the_channel_at_once(self):
        for index in range(3):
            user = UserFactory(email=f'user{index}@example.com')
            TaskFactory(user=user, due_date=self.today)

        with mock.patch.object(EmailChannel, 'deliver_bulk') as deliver_bulk:
            self.run_job()

        deliver_bulk.assert_called_once()
        self.assertEqual(len(deliver_bulk.call_args.kwargs['deliveries']), 3)

    def test_sends_nothing_when_disabled_on_site(self):
        self.event_switch.enabled = False
        self.event_switch.save()
        user = UserFactory(email='user@example.com')
        TaskFactory(user=user, due_date=self.today)

        self.run_job()

        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(NotificationLog.objects.count(), 0)


class SweepTests(TestCase):
    """One hourly cron serves every zone. These are the zones it picks."""

    def setUp(self):
        enable_notification()
        # Neither zone here observes daylight saving.
        self.user = UserFactory(email='tokyo@example.com', timezone='Asia/Tokyo')
        self.due = timezone.localdate() - timedelta(days=1)
        TaskFactory(user=self.user, due_date=self.due)

    def sweep_at(self, utc_hour):
        with patch_timezone_now(utc_hour):
            NotificationService(DueReminderNotification()).send_bulk()

    def test_waits_for_the_local_send_time(self):
        self.sweep_at(17)  # 02:00 in Tokyo

        self.assertEqual(len(mail.outbox), 0)

    def test_sends_when_the_local_send_time_arrives(self):
        self.sweep_at(22)  # 07:00 in Tokyo

        self.assertEqual([message.to[0] for message in mail.outbox], [self.user.email])

    def test_a_late_sweep_still_delivers_the_same_local_day(self):
        self.sweep_at(6)  # 15:00 in Tokyo

        self.assertEqual(len(mail.outbox), 1)

    def test_sends_once_although_the_zone_stays_selected_all_day(self):
        self.sweep_at(22)
        self.sweep_at(23)

        self.assertEqual(len(mail.outbox), 1)

    def test_each_zone_is_reached_on_its_own_clock(self):
        honolulu = UserFactory(
            email='honolulu@example.com', timezone='Pacific/Honolulu'
        )
        TaskFactory(user=honolulu, due_date=self.due)

        self.sweep_at(17)  # 07:00 in Honolulu, 02:00 in Tokyo
        self.assertEqual([message.to[0] for message in mail.outbox], [honolulu.email])

        self.sweep_at(22)  # 07:00 in Tokyo
        self.assertEqual(
            [message.to[0] for message in mail.outbox],
            [honolulu.email, self.user.email],
        )

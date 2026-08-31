from datetime import timedelta

from django.core import mail
from django.test import TestCase
from django.utils import timezone

from accounts.tests.factories import UserFactory
from notifications.jobs import send_bulk_notification, send_notification_to_user
from notifications.models import NotificationLog
from notifications.registry import get_notification_path
from notifications.tests.factories import enable_notification, patch_timezone_now
from tasks.notifications.notifications.due_reminders import DueReminderNotification
from tasks.tests.factories import TaskFactory

NOTIFICATION = get_notification_path(DueReminderNotification)


class SendNotificationToUserTests(TestCase):
    def setUp(self):
        enable_notification()
        self.user = UserFactory(email='user@example.com')
        TaskFactory(
            user=self.user,
            name='Renew the domain',
            due_date=timezone.localdate() - timedelta(days=1),
        )

    def test_delivers_to_the_resolved_user(self):
        send_notification_to_user(NOTIFICATION, self.user.pk)

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['user@example.com'])
        self.assertIn('Renew the domain', mail.outbox[0].body)

    def test_does_nothing_when_the_user_no_longer_exists(self):
        user_id = self.user.pk
        self.user.delete()

        send_notification_to_user(NOTIFICATION, user_id)

        self.assertEqual(len(mail.outbox), 0)

    def test_does_nothing_when_the_user_has_nothing_due(self):
        quiet = UserFactory(email='quiet@example.com')

        send_notification_to_user(NOTIFICATION, quiet.pk)

        self.assertEqual(len(mail.outbox), 0)


class SendBulkNotificationTests(TestCase):
    def setUp(self):
        self.enterContext(patch_timezone_now())
        enable_notification()
        self.user = UserFactory(email='user@example.com')
        TaskFactory(
            user=self.user,
            name='Renew the domain',
            due_date=timezone.localdate() - timedelta(days=1),
        )

    def test_delivers_to_every_resolved_recipient(self):
        other = UserFactory(email='other@example.com')
        TaskFactory(user=other, name='Pay the invoice', due_date=timezone.localdate())

        send_bulk_notification(NOTIFICATION)

        self.assertEqual(len(mail.outbox), 2)
        self.assertCountEqual(
            [message.to[0] for message in mail.outbox],
            ['user@example.com', 'other@example.com'],
        )
        bodies = '\n'.join(message.body for message in mail.outbox)
        self.assertIn('Renew the domain', bodies)
        self.assertIn('Pay the invoice', bodies)

    def test_does_nothing_when_nobody_has_work_due(self):
        self.user.tasks.all().delete()

        send_bulk_notification(NOTIFICATION)

        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(NotificationLog.objects.count(), 0)

    def test_leaves_out_a_user_with_nothing_due(self):
        UserFactory(email='quiet@example.com')

        send_bulk_notification(NOTIFICATION)

        self.assertEqual([message.to for message in mail.outbox], [[self.user.email]])

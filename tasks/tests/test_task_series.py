from datetime import date, timedelta

from django.test import TestCase
from django.utils import timezone

from tasks.jobs import create_due_task_occurrences
from tasks.models import Frequency, Task, TaskSeries

from .factories import GroupFactory, TaskSeriesFactory, TaskSeriesSubtaskFactory


class SeriesDueDateTests(TestCase):
    def test_daily_series_is_due_on_every_interval(self):
        series = TaskSeriesFactory(
            frequency=Frequency.DAILY, interval=3, starts_on=date(2026, 3, 1)
        )
        self.assertTrue(series.is_due_on(date(2026, 3, 1)))
        self.assertFalse(series.is_due_on(date(2026, 3, 2)))
        self.assertTrue(series.is_due_on(date(2026, 3, 4)))

    def test_weekly_series_is_due_on_its_chosen_weekdays(self):
        series = TaskSeriesFactory(
            frequency=Frequency.WEEKLY,
            weekdays=[0, 3],
            starts_on=date(2026, 3, 2),
        )
        self.assertTrue(series.is_due_on(date(2026, 3, 2)))
        self.assertTrue(series.is_due_on(date(2026, 3, 5)))
        self.assertFalse(series.is_due_on(date(2026, 3, 3)))

    def test_weekly_series_with_no_weekday_uses_the_start_weekday(self):
        series = TaskSeriesFactory(
            frequency=Frequency.WEEKLY, weekdays=[], starts_on=date(2026, 3, 4)
        )
        self.assertTrue(series.is_due_on(date(2026, 3, 11)))
        self.assertFalse(series.is_due_on(date(2026, 3, 12)))

    def test_weekly_series_skips_the_weeks_between_intervals(self):
        series = TaskSeriesFactory(
            frequency=Frequency.WEEKLY,
            interval=2,
            weekdays=[0],
            starts_on=date(2026, 3, 2),
        )
        self.assertTrue(series.is_due_on(date(2026, 3, 16)))
        self.assertFalse(series.is_due_on(date(2026, 3, 9)))

    def test_monthly_series_is_due_on_its_day_of_month(self):
        series = TaskSeriesFactory(
            frequency=Frequency.MONTHLY, day_of_month=15, starts_on=date(2026, 1, 15)
        )
        self.assertTrue(series.is_due_on(date(2026, 4, 15)))
        self.assertFalse(series.is_due_on(date(2026, 4, 14)))

    def test_monthly_series_on_day_31_uses_the_last_day_of_a_short_month(self):
        series = TaskSeriesFactory(
            frequency=Frequency.MONTHLY, day_of_month=31, starts_on=date(2026, 1, 31)
        )
        self.assertTrue(series.is_due_on(date(2026, 2, 28)))

    def test_series_is_not_due_before_it_starts(self):
        series = TaskSeriesFactory(starts_on=date(2026, 3, 10))
        self.assertFalse(series.is_due_on(date(2026, 3, 9)))

    def test_series_is_not_due_after_it_ends(self):
        series = TaskSeriesFactory(
            starts_on=date(2026, 3, 1), ends_on=date(2026, 3, 5)
        )
        self.assertFalse(series.is_due_on(date(2026, 3, 6)))


class CreateDueOccurrenceTests(TestCase):
    def test_creates_one_task_on_a_due_day(self):
        series = TaskSeriesFactory(starts_on=date(2026, 3, 1))

        occurrence = series.create_due_occurrence_if_none_open(date(2026, 3, 1))

        self.assertEqual(occurrence.name, series.name)
        self.assertEqual(occurrence.due_date, date(2026, 3, 1))
        self.assertEqual(occurrence.series, series)
        self.assertEqual(series.occurrences.count(), 1)

    def test_creates_nothing_before_the_series_starts(self):
        series = TaskSeriesFactory(starts_on=date(2026, 3, 10))

        self.assertIsNone(series.create_due_occurrence_if_none_open(date(2026, 3, 9)))
        self.assertEqual(series.occurrences.count(), 0)

    def test_creates_the_task_in_the_group_of_the_series(self):
        group = GroupFactory()
        series = TaskSeriesFactory(
            user=group.user, group=group, starts_on=date(2026, 3, 1)
        )

        occurrence = series.create_due_occurrence_if_none_open(date(2026, 3, 1))

        self.assertEqual(occurrence.group, group)

    def test_copies_the_subtask_templates_into_every_task(self):
        series = TaskSeriesFactory(starts_on=date(2026, 3, 1))
        TaskSeriesSubtaskFactory(series=series, name='Open the report', position=0)
        TaskSeriesSubtaskFactory(series=series, name='Send it', position=1)

        occurrence = series.create_due_occurrence_if_none_open(date(2026, 3, 1))

        self.assertEqual(
            list(occurrence.subtasks.values_list('name', flat=True)),
            ['Open the report', 'Send it'],
        )

    def test_a_second_run_on_the_same_day_creates_nothing(self):
        series = TaskSeriesFactory(starts_on=date(2026, 3, 1))
        series.create_due_occurrence_if_none_open(date(2026, 3, 1))

        self.assertIsNone(series.create_due_occurrence_if_none_open(date(2026, 3, 1)))
        self.assertEqual(series.occurrences.count(), 1)

    def test_a_completed_task_is_not_made_again_on_the_same_day(self):
        series = TaskSeriesFactory(starts_on=date(2026, 3, 1))
        first = series.create_due_occurrence_if_none_open(date(2026, 3, 1))
        first.set_complete_with_subtasks(True)

        self.assertIsNone(series.create_due_occurrence_if_none_open(date(2026, 3, 1)))
        self.assertEqual(series.occurrences.count(), 1)

    def test_only_the_newest_missed_day_becomes_a_task(self):
        series = TaskSeriesFactory(starts_on=date(2026, 3, 1))

        occurrence = series.create_due_occurrence_if_none_open(date(2026, 3, 5))

        self.assertEqual(occurrence.due_date, date(2026, 3, 5))
        self.assertEqual(series.occurrences.count(), 1)

    def test_an_open_task_stops_the_next_one(self):
        series = TaskSeriesFactory(starts_on=date(2026, 3, 1))
        series.create_due_occurrence_if_none_open(date(2026, 3, 1))

        self.assertIsNone(series.create_due_occurrence_if_none_open(date(2026, 3, 2)))
        self.assertEqual(series.occurrences.count(), 1)

    def test_a_completed_task_frees_the_next_one(self):
        series = TaskSeriesFactory(starts_on=date(2026, 3, 1))
        first = series.create_due_occurrence_if_none_open(date(2026, 3, 1))
        first.set_complete_with_subtasks(True)

        second = series.create_due_occurrence_if_none_open(date(2026, 3, 2))

        self.assertEqual(second.due_date, date(2026, 3, 2))

    def test_the_days_it_skipped_never_come_back(self):
        series = TaskSeriesFactory(starts_on=date(2026, 3, 1))
        first = series.create_due_occurrence_if_none_open(date(2026, 3, 1))
        series.create_due_occurrence_if_none_open(date(2026, 3, 2))
        first.set_complete_with_subtasks(True)

        second = series.create_due_occurrence_if_none_open(date(2026, 3, 3))

        self.assertEqual(second.due_date, date(2026, 3, 3))
        self.assertEqual(series.occurrences.count(), 2)

    def test_days_visible_before_due_creates_the_task_early(self):
        series = TaskSeriesFactory(
            frequency=Frequency.MONTHLY,
            day_of_month=10,
            starts_on=date(2026, 3, 1),
            days_visible_before_due=3,
        )

        occurrence = series.create_due_occurrence_if_none_open(date(2026, 3, 7))

        self.assertEqual(occurrence.due_date, date(2026, 3, 10))


class SeriesLifecycleTests(TestCase):
    def test_a_long_gap_only_makes_the_newest_task(self):
        series = TaskSeriesFactory(starts_on=date(2026, 3, 1))
        first = series.create_due_occurrence_if_none_open(date(2026, 3, 1))
        first.set_complete_with_subtasks(True)

        second = series.create_due_occurrence_if_none_open(date(2026, 3, 20))

        self.assertEqual(second.due_date, date(2026, 3, 20))
        self.assertEqual(series.occurrences.count(), 2)

    def test_a_series_with_no_task_left_starts_from_today(self):
        today = timezone.localdate()
        series = TaskSeriesFactory(starts_on=today - timedelta(days=10))

        occurrence = series.create_due_occurrence_if_none_open()

        self.assertEqual(occurrence.due_date, today)

    def test_deleting_a_series_keeps_the_tasks_it_made(self):
        series = TaskSeriesFactory(starts_on=date(2026, 3, 1))
        occurrence = series.create_due_occurrence_if_none_open(date(2026, 3, 1))

        TaskSeries.objects.filter(pk=series.pk).delete()

        occurrence = Task.objects.get(pk=occurrence.pk)
        self.assertIsNone(occurrence.series_id)


class CreateDueTaskOccurrencesJobTests(TestCase):
    def test_the_job_skips_a_paused_series(self):
        TaskSeriesFactory(paused=True, starts_on=timezone.localdate())

        self.assertEqual(create_due_task_occurrences(), 0)
        self.assertEqual(Task.objects.count(), 0)

    def test_the_job_creates_a_task_for_an_active_series(self):
        TaskSeriesFactory(starts_on=timezone.localdate())

        self.assertEqual(create_due_task_occurrences(), 1)
        self.assertEqual(Task.objects.count(), 1)

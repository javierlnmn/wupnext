from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from accounts.tests.factories import UserFactory
from tasks.forms import GroupForm, TaskForm, TaskSeriesForm
from tasks.models import (
    DEFAULT_GROUP_COLOR,
    GROUP_COLORS,
    MAX_TASK_WEIGHT,
    Frequency,
)

from .factories import GroupFactory, TaskFactory, TaskSeriesFactory


class TaskFormTests(TestCase):
    def setUp(self):
        self.user = UserFactory()

    def form(self, **data):
        data.setdefault('name', 'Write tests')
        return TaskForm(data=data, user=self.user)

    def test_name_is_stripped(self):
        form = self.form(name='  Buy milk  ')
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['name'], 'Buy milk')

    def test_blank_name_is_invalid(self):
        form = self.form(name='   ')
        self.assertFalse(form.is_valid())
        self.assertIn('name', form.errors)

    def test_missing_weight_defaults_to_zero(self):
        form = self.form()
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['weight'], 0)

    def test_weight_below_range_is_clamped_to_zero(self):
        form = self.form(weight=-3)
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['weight'], 0)

    def test_weight_above_range_is_clamped_to_max(self):
        form = self.form(weight=MAX_TASK_WEIGHT + 4)
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['weight'], MAX_TASK_WEIGHT)

    def test_weight_within_range_is_kept(self):
        form = self.form(weight=3)
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['weight'], 3)

    def test_group_resolves_when_owned_by_user(self):
        group = GroupFactory(user=self.user)
        form = self.form(group_id=group.id)
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['group'], group)

    def test_group_of_another_user_is_ignored(self):
        group = GroupFactory(user=UserFactory())
        form = self.form(group_id=group.id)
        self.assertTrue(form.is_valid())
        self.assertIsNone(form.cleaned_data['group'])

    def test_parent_resolves_when_owned_and_top_level(self):
        parent = TaskFactory(user=self.user)
        form = self.form(parent_id=parent.id)
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['parent'], parent)

    def test_parent_of_another_user_is_ignored(self):
        parent = TaskFactory(user=UserFactory())
        form = self.form(parent_id=parent.id)
        self.assertTrue(form.is_valid())
        self.assertIsNone(form.cleaned_data['parent'])

    def test_subtask_cannot_be_a_parent(self):
        top = TaskFactory(user=self.user)
        subtask = TaskFactory(user=self.user, parent=top)
        form = self.form(parent_id=subtask.id)
        self.assertTrue(form.is_valid())
        self.assertIsNone(form.cleaned_data['parent'])

    def test_parent_forces_no_group(self):
        parent = TaskFactory(user=self.user)
        group = GroupFactory(user=self.user)
        form = self.form(parent_id=parent.id, group_id=group.id)
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['parent'], parent)
        self.assertIsNone(form.cleaned_data['group'])

    def test_parent_forces_no_due_date(self):
        parent = TaskFactory(user=self.user)
        form = self.form(parent_id=parent.id, due_date='2026-07-21')
        self.assertTrue(form.is_valid())
        self.assertIsNone(form.cleaned_data['due_date'])


class GroupFormTests(TestCase):
    def test_name_is_stripped(self):
        form = GroupForm(data={'name': '  Work  '})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['name'], 'Work')

    def test_blank_name_is_invalid(self):
        form = GroupForm(data={'name': '   '})
        self.assertFalse(form.is_valid())
        self.assertIn('name', form.errors)

    def test_palette_color_is_kept(self):
        color = GROUP_COLORS[3]['hex']
        form = GroupForm(data={'name': 'Work', 'color': color})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['color'], color)

    def test_color_outside_palette_falls_back_to_default(self):
        form = GroupForm(data={'name': 'Work', 'color': '#123456'})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['color'], DEFAULT_GROUP_COLOR)

    def test_missing_color_falls_back_to_default(self):
        form = GroupForm(data={'name': 'Work'})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['color'], DEFAULT_GROUP_COLOR)


class TaskSeriesFormTests(TestCase):
    def setUp(self):
        self.user = UserFactory()
        self.today = timezone.localdate()

    def form(self, **data):
        data.setdefault('name', 'Water the plants')
        data.setdefault('frequency', Frequency.WEEKLY)
        return TaskSeriesForm(data=data, user=self.user)

    def test_weekdays_are_read_from_a_comma_list(self):
        form = self.form(weekdays='3,0,0,9')
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['weekdays'], [0, 3])

    def test_missing_start_date_falls_back_to_today(self):
        form = self.form()
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['starts_on'], self.today)

    def test_end_date_before_the_start_date_is_invalid(self):
        form = self.form(
            starts_on=self.today, ends_on=self.today - timedelta(days=1)
        )
        self.assertFalse(form.is_valid())

    def test_interval_below_range_is_clamped_to_one(self):
        form = self.form(interval=0)
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['interval'], 1)

    def test_subtasks_are_read_one_per_line(self):
        form = self.form(subtasks='  Fill the can \n\n Water them \n')
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['subtasks'], ['Fill the can', 'Water them'])

    def test_saving_creates_the_series_with_its_subtask_templates(self):
        form = self.form(weekdays=str(self.today.weekday()), subtasks='Fill the can')
        self.assertTrue(form.is_valid())

        series = form.save()

        self.assertEqual(series.user, self.user)
        self.assertEqual(
            list(series.subtask_templates.values_list('name', flat=True)),
            ['Fill the can'],
        )

    def test_saving_creates_the_first_task_when_one_is_due_today(self):
        form = self.form(weekdays=str(self.today.weekday()))
        self.assertTrue(form.is_valid())

        series = form.save()

        self.assertEqual(series.occurrences.count(), 1)

    def test_saving_an_edit_keeps_one_series(self):
        series = TaskSeriesFactory(user=self.user, name='Old name')
        form = self.form(series_id=series.id, name='New name')
        self.assertTrue(form.is_valid())

        form.save()
        series.refresh_from_db()

        self.assertEqual(series.name, 'New name')
        self.assertEqual(self.user.task_series.count(), 1)

from django import forms
from django.utils import timezone

from .models import (
    DEFAULT_GROUP_COLOR,
    GROUP_COLOR_VALUES,
    MAX_SERIES_DAYS_VISIBLE_BEFORE_DUE,
    MAX_SERIES_INTERVAL,
    MAX_TASK_WEIGHT,
    Frequency,
    Group,
    Task,
    TaskSeries,
    TaskSeriesSubtask,
)


class TaskForm(forms.Form):
    task_id = forms.IntegerField(required=False)
    name = forms.CharField(max_length=255)
    weight = forms.IntegerField(required=False)
    group_id = forms.IntegerField(required=False)
    parent_id = forms.IntegerField(required=False)
    due_date = forms.DateField(required=False)

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if not name:
            raise forms.ValidationError('Name is required.')
        return name

    def clean_weight(self):
        weight = self.cleaned_data.get('weight') or 0
        return min(max(weight, 0), MAX_TASK_WEIGHT)

    def clean(self):
        cleaned = super().clean()

        if cleaned.get('parent_id'):
            parent = Task.objects.filter(
                id=cleaned['parent_id'], user=self.user, parent__isnull=True
            ).first()

            if parent:
                cleaned['parent'] = parent
                cleaned['group'] = None
                cleaned['due_date'] = None

                return cleaned

        cleaned['parent'] = None

        group = None
        if cleaned.get('group_id'):
            group = Group.objects.filter(id=cleaned['group_id'], user=self.user).first()

        cleaned['group'] = group

        return cleaned


class GroupForm(forms.Form):
    group_id = forms.IntegerField(required=False)
    name = forms.CharField(max_length=100)
    color = forms.CharField(max_length=9, required=False)

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if not name:
            raise forms.ValidationError('Name is required.')
        return name

    def clean_color(self):
        color = self.cleaned_data.get('color') or ''
        return color if color in GROUP_COLOR_VALUES else DEFAULT_GROUP_COLOR


class TaskSeriesForm(forms.Form):
    series_id = forms.IntegerField(required=False)
    name = forms.CharField(max_length=255)
    weight = forms.IntegerField(required=False)
    group_id = forms.IntegerField(required=False)
    frequency = forms.ChoiceField(choices=Frequency)
    interval = forms.IntegerField(required=False)
    weekdays = forms.CharField(required=False)
    day_of_month = forms.IntegerField(required=False)
    starts_on = forms.DateField(required=False)
    ends_on = forms.DateField(required=False)
    days_visible_before_due = forms.IntegerField(required=False)
    subtasks = forms.CharField(required=False)

    MODEL_FIELDS = (
        'name',
        'weight',
        'group',
        'frequency',
        'interval',
        'weekdays',
        'day_of_month',
        'starts_on',
        'ends_on',
        'days_visible_before_due',
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if not name:
            raise forms.ValidationError('Name is required.')
        return name

    def clean_weight(self):
        weight = self.cleaned_data.get('weight') or 0
        return min(max(weight, 0), MAX_TASK_WEIGHT)

    def clean_interval(self):
        interval = self.cleaned_data.get('interval') or 1
        return min(max(interval, 1), MAX_SERIES_INTERVAL)

    def clean_day_of_month(self):
        day = self.cleaned_data.get('day_of_month') or 1
        return min(max(day, 1), 31)

    def clean_lead_time_days(self):
        days = self.cleaned_data.get('days_visible_before_due') or 0
        return min(max(days, 0), MAX_SERIES_DAYS_VISIBLE_BEFORE_DUE)

    def clean_weekdays(self):
        raw = self.cleaned_data.get('weekdays') or ''
        days = {int(part) for part in raw.split(',') if part.strip().isdigit()}
        return sorted(day for day in days if 0 <= day <= 6)

    def clean_starts_on(self):
        return self.cleaned_data.get('starts_on') or timezone.localdate()

    def clean_subtasks(self):
        raw = self.cleaned_data.get('subtasks') or ''
        return [line.strip() for line in raw.splitlines() if line.strip()]

    def clean(self):
        cleaned = super().clean()

        series = None
        if cleaned.get('series_id'):
            series = TaskSeries.objects.filter(
                id=cleaned['series_id'], user=self.user
            ).first()
        cleaned['series'] = series

        group = None
        if cleaned.get('group_id'):
            group = Group.objects.filter(id=cleaned['group_id'], user=self.user).first()
        cleaned['group'] = group

        starts_on = cleaned.get('starts_on')
        ends_on = cleaned.get('ends_on')
        if starts_on and ends_on and ends_on < starts_on:
            raise forms.ValidationError('The end date is before the start date.')

        return cleaned

    def save(self):
        data = self.cleaned_data
        values = {field: data[field] for field in self.MODEL_FIELDS}
        series = data['series']

        if series:
            for field, value in values.items():
                setattr(series, field, value)
            series.save(update_fields=list(values))
        else:
            series = TaskSeries.objects.create(user=self.user, **values)

        self._replace_subtask_templates(series, data['subtasks'])
        series.create_due_occurrence_if_none_open()

        return series

    def _replace_subtask_templates(self, series, names):
        # A template row carries no state worth keeping, so a rewrite is
        # cheaper to read than a diff.
        series.subtask_templates.all().delete()
        TaskSeriesSubtask.objects.bulk_create(
            [
                TaskSeriesSubtask(series=series, name=name, position=position)
                for position, name in enumerate(names)
            ]
        )

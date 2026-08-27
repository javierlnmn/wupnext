from calendar import monthrange
from datetime import timedelta

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

GROUP_COLORS = [
    {'name': 'Clay', 'hex': '#d1793f'},
    {'name': 'Amber', 'hex': '#f59e0b'},
    {'name': 'Olive', 'hex': '#8a9b6e'},
    {'name': 'Emerald', 'hex': '#10b981'},
    {'name': 'Sky', 'hex': '#38bdf8'},
    {'name': 'Violet', 'hex': '#8b5cf6'},
    {'name': 'Rose', 'hex': '#f43f5e'},
    {'name': 'Slate', 'hex': '#64748b'},
]
DEFAULT_GROUP_COLOR = GROUP_COLORS[0]['hex']
GROUP_COLOR_VALUES = {color['hex'] for color in GROUP_COLORS}

MAX_TASK_WEIGHT = 5
MAX_SERIES_INTERVAL = 30
MAX_SERIES_DAYS_VISIBLE_BEFORE_DUE = 30

WEEKDAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']


class DueFilter(models.TextChoices):
    TODAY = 'today', 'Today'
    OVERDUE = 'overdue', 'Overdue'


class Frequency(models.TextChoices):
    DAILY = 'daily', 'Daily'
    WEEKLY = 'weekly', 'Weekly'
    MONTHLY = 'monthly', 'Monthly'


FREQUENCY_UNITS = {
    Frequency.DAILY: 'day',
    Frequency.WEEKLY: 'week',
    Frequency.MONTHLY: 'month',
}


class Group(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='task_groups',
    )
    name = models.CharField(max_length=100)
    color = models.CharField(max_length=9, default=DEFAULT_GROUP_COLOR)
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['position', 'created_at']

    def __str__(self):
        return self.name

    @classmethod
    def next_position(cls, user):
        last = cls.objects.filter(user=user).aggregate(
            max_position=models.Max('position')
        )['max_position']
        return last + 1 if last is not None else 0


class TaskQuerySet(models.QuerySet):
    def filter_unarchived(self):
        return self.filter(archived_at__isnull=True)

    def filter_archived(self):
        return self.filter(archived_at__isnull=False)


class Task(models.Model):
    objects = TaskQuerySet.as_manager()

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='tasks',
    )
    name = models.CharField(max_length=255)
    weight = models.PositiveSmallIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(MAX_TASK_WEIGHT)],
    )
    group = models.ForeignKey(
        Group,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='tasks',
    )
    parent = models.ForeignKey(
        'self',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='subtasks',
    )
    due_date = models.DateField(null=True, blank=True)
    series = models.ForeignKey(
        'TaskSeries',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='occurrences',
    )
    position = models.PositiveIntegerField(default=0)
    group_position = models.PositiveIntegerField(default=0)
    completed_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['position', 'created_at']
        constraints = [
            # A series owes one task per due date. The generator honours it,
            # the constraint makes it impossible to break.
            models.UniqueConstraint(
                fields=['series', 'due_date'],
                condition=models.Q(series__isnull=False),
                name='unique_occurrence_per_series_due_date',
            )
        ]

    def __str__(self):
        return self.name

    @classmethod
    def next_position(cls, user, parent):
        last = cls.objects.filter(user=user, parent=parent).aggregate(
            max_position=models.Max('position')
        )['max_position']
        return last + 1 if last is not None else 0

    @classmethod
    def next_group_position(cls, user, group):
        last = cls.objects.filter(
            user=user, group=group, parent__isnull=True
        ).aggregate(max_position=models.Max('group_position'))['max_position']
        return last + 1 if last is not None else 0

    def set_complete_with_subtasks(self, complete):
        self.completed_at = timezone.now() if complete else None
        self.save(update_fields=['completed_at'])
        self.subtasks.update(completed_at=self.completed_at)

    def set_archived_with_subtasks(self, archived):
        self.archived_at = timezone.now() if archived else None
        self.save(update_fields=['archived_at'])
        self.subtasks.update(archived_at=self.archived_at)

    @property
    def subtask_count(self):
        return len(self.subtasks.all())

    @property
    def completed_subtask_count(self):
        return sum(1 for subtask in self.subtasks.all() if subtask.completed_at)

    @property
    def is_due_today(self):
        return bool(self.due_date and self.due_date == timezone.localdate())

    @property
    def is_overdue(self):
        return bool(
            self.due_date
            and not self.completed_at
            and self.due_date < timezone.localdate()
        )


class TaskSeriesQuerySet(models.QuerySet):
    def filter_active(self):
        return self.filter(is_active=True)


class TaskSeries(models.Model):
    """The rule behind a repeating task.

    A series never appears on the board. It only makes occurrences, and an
    occurrence is a plain Task, so the board, the archive, the reorder and the
    reminders need to know nothing about recurrence.
    """

    objects = TaskSeriesQuerySet.as_manager()

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='task_series',
    )
    name = models.CharField(max_length=255)
    weight = models.PositiveSmallIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(MAX_TASK_WEIGHT)],
    )
    group = models.ForeignKey(
        Group,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='task_series',
    )
    frequency = models.CharField(
        max_length=10, choices=Frequency, default=Frequency.WEEKLY
    )
    interval = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(MAX_SERIES_INTERVAL)],
    )
    weekdays = models.JSONField(default=list, blank=True)
    day_of_month = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1), MaxValueValidator(31)]
    )
    starts_on = models.DateField(default=timezone.localdate)
    ends_on = models.DateField(null=True, blank=True)
    days_visible_before_due = models.PositiveSmallIntegerField(
        default=0,
        validators=[
            MinValueValidator(0),
            MaxValueValidator(MAX_SERIES_DAYS_VISIBLE_BEFORE_DUE),
        ],
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        verbose_name_plural = 'task series'

    def __str__(self):
        return self.name

    @property
    def weekdays_with_start_fallback(self):
        return self.weekdays or [self.starts_on.weekday()]

    @property
    def subtask_names_text(self):
        return '\n'.join(template.name for template in self.subtask_templates.all())

    @property
    def summary(self):
        unit = FREQUENCY_UNITS[self.frequency]
        if self.interval == 1:
            every = f'Every {unit}'
        else:
            every = f'Every {self.interval} {unit}s'

        if self.frequency == Frequency.WEEKLY:
            days = ', '.join(
                WEEKDAY_LABELS[day] for day in self.weekdays_with_start_fallback
            )
            return f'{every} on {days}'

        if self.frequency == Frequency.MONTHLY:
            return f'{every} on day {self.day_of_month}'

        return every

    def is_due_on(self, date):
        if date < self.starts_on or (self.ends_on and date > self.ends_on):
            return False

        if self.frequency == Frequency.DAILY:
            return self._is_due_daily(date)

        if self.frequency == Frequency.WEEKLY:
            return self._is_due_weekly(date)

        return self._is_due_monthly(date)

    def has_open_occurrence(self):
        return (
            self.occurrences.filter_unarchived()
            .filter(completed_at__isnull=True)
            .exists()
        )

    def newest_due_date_without_a_task(self, horizon):
        made_through = self.occurrences.aggregate(last=models.Max('due_date'))['last']
        earliest = (
            max(self.starts_on, made_through + timedelta(days=1))
            if made_through
            else self.starts_on
        )

        date = horizon
        while date >= earliest:
            if self.is_due_on(date):
                return date
            date -= timedelta(days=1)

        return None

    def create_occurrence(self, due_date):
        occurrence = Task.objects.create(
            user=self.user,
            name=self.name,
            weight=self.weight,
            group=self.group,
            series=self,
            due_date=due_date,
            position=Task.next_position(self.user, None),
            group_position=(
                Task.next_group_position(self.user, self.group) if self.group else 0
            ),
        )
        Task.objects.bulk_create(
            [
                Task(
                    user=self.user,
                    name=template.name,
                    parent=occurrence,
                    position=template.position,
                )
                for template in self.subtask_templates.all()
            ]
        )

        return occurrence

    def create_due_occurrence_if_none_open(self, today=None):
        if self.has_open_occurrence():
            return None

        today = today or timezone.localdate()
        due_date = self.newest_due_date_without_a_task(
            today + timedelta(days=self.days_visible_before_due)
        )

        return self.create_occurrence(due_date) if due_date else None

    def _is_due_daily(self, date):
        return (date - self.starts_on).days % self.interval == 0

    def _is_due_weekly(self, date):
        if date.weekday() not in self.weekdays_with_start_fallback:
            return False

        weeks_since_start = (
            self._monday_of(date) - self._monday_of(self.starts_on)
        ).days // 7

        return weeks_since_start % self.interval == 0

    def _is_due_monthly(self, date):
        months_since_start = (date.year - self.starts_on.year) * 12 + (
            date.month - self.starts_on.month
        )
        if months_since_start % self.interval:
            return False

        last_day_of_month = monthrange(date.year, date.month)[1]

        return date.day == min(self.day_of_month, last_day_of_month)

    @staticmethod
    def _monday_of(date):
        return date - timedelta(days=date.weekday())


class TaskSeriesSubtask(models.Model):
    series = models.ForeignKey(
        TaskSeries,
        on_delete=models.CASCADE,
        related_name='subtask_templates',
    )
    name = models.CharField(max_length=255)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['position', 'id']

    def __str__(self):
        return self.name

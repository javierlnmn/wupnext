from django.db.models import Count
from django.utils import timezone

from .models import (
    DEFAULT_GROUP_COLOR,
    GROUP_COLORS,
    MAX_SERIES_DAYS_VISIBLE_BEFORE_DUE,
    MAX_SERIES_INTERVAL,
    WEEKDAY_LABELS,
    DueFilter,
    Frequency,
    Group,
    Task,
    TaskSeries,
)


def sidebar(request):
    if not request.user.is_authenticated:
        return {}

    user = request.user
    pending = Task.objects.filter_unarchived().filter(
        user=user, parent__isnull=True, completed_at__isnull=True
    )
    groups = list(Group.objects.filter(user=user))
    counts = {
        row['group']: row['c']
        for row in pending.values('group').annotate(c=Count('id'))
    }
    for group in groups:
        group.pending_count = counts.get(group.id, 0)

    today = timezone.localdate()

    return {
        'task_groups': groups,
        'all_tasks_count': sum(counts.values()),
        'today_count': pending.filter(due_date=today).count(),
        'overdue_count': pending.filter(due_date__lt=today).count(),
        'task_series': TaskSeries.objects.filter(user=user)
        .select_related('group')
        .prefetch_related('subtask_templates'),
        'weekday_labels': list(enumerate(WEEKDAY_LABELS)),
        'max_series_interval': MAX_SERIES_INTERVAL,
        'max_series_days_visible_before_due': MAX_SERIES_DAYS_VISIBLE_BEFORE_DUE,
        'Frequency': Frequency,
        'task_group_palette': GROUP_COLORS,
        'default_task_group_color': DEFAULT_GROUP_COLOR,
        'DueFilter': DueFilter,
    }

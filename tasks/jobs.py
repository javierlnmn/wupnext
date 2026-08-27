import logging

from .models import TaskSeries

logger = logging.getLogger(__name__)

CREATE_DUE_OCCURRENCES_CRON = '5 0 * * *'


def create_due_task_occurrences():
    created = 0

    for series in (
        TaskSeries.objects.filter_active()
        .select_related('group')
        .prefetch_related('subtask_templates')
    ):
        try:
            if series.create_due_occurrence_if_none_open():
                created += 1
        except Exception:
            logger.exception('Failed to generate occurrences for series %s', series.pk)

    logger.info('Generated %s task occurrences.', created)

    return created

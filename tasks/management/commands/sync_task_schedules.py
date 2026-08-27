from django.core.management.base import BaseCommand
from django_q.models import Schedule

from tasks.jobs import CREATE_DUE_OCCURRENCES_CRON

CREATE_OCCURRENCES_JOB = 'tasks.jobs.create_due_task_occurrences'
SCHEDULE_NAME = 'tasks-generate-occurrences'


class Command(BaseCommand):
    help = (
        'Load the daily cron schedule that turns task series into tasks into '
        'Django Q. Idempotent, so run it on every deploy.'
    )

    def handle(self, *args, **options):
        Schedule.objects.update_or_create(
            name=SCHEDULE_NAME,
            defaults={
                'func': CREATE_OCCURRENCES_JOB,
                'schedule_type': Schedule.CRON,
                'cron': CREATE_DUE_OCCURRENCES_CRON,
                'next_run': self._get_next_run(),
                'repeats': -1,
            },
        )
        self.stdout.write(
            self.style.MIGRATE_HEADING('Scheduled')
            + f'\n  {SCHEDULE_NAME} ({CREATE_DUE_OCCURRENCES_CRON})'
        )

    def _get_next_run(self):
        return Schedule(
            schedule_type=Schedule.CRON, cron=CREATE_DUE_OCCURRENCES_CRON
        ).calculate_next_run()

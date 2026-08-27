from typing import Literal

from django.utils import timezone
from mcp_server import MCPToolset

from tasks.forms import TaskForm, TaskSeriesForm
from tasks.models import DueFilter, Group, Task, TaskSeries
from tasks.serializers import (
    GroupSerializer,
    ParentTaskSerializer,
    TaskSeriesSerializer,
    TaskSerializer,
)


class UserTasksToolset(MCPToolset):
    def get_user_unarchived_tasks(self):
        """Lists all unarchived user tasks"""
        parent_tasks = (
            Task.objects.filter_unarchived()
            .filter(user=self.request.user, parent__isnull=True)
            .prefetch_related('subtasks')
        )
        serializer = ParentTaskSerializer(parent_tasks, many=True)
        return serializer.data

    def get_user_archived_tasks(self):
        """Lists all archived user tasks"""
        parent_tasks = (
            Task.objects.filter_archived()
            .filter(user=self.request.user, parent__isnull=True)
            .prefetch_related('subtasks')
        )
        serializer = ParentTaskSerializer(parent_tasks, many=True)
        return serializer.data

    def get_tasks_due(self, due: Literal['today', 'overdue']):
        """Lists unarchived top level user tasks that are due today or overdue"""
        today = timezone.localdate()
        parent_tasks = (
            Task.objects.filter_unarchived()
            .filter(user=self.request.user, parent__isnull=True)
            .prefetch_related('subtasks')
        )

        if due == DueFilter.OVERDUE:
            parent_tasks = parent_tasks.filter(
                due_date__lt=today, completed_at__isnull=True
            )
        else:
            parent_tasks = parent_tasks.filter(due_date=today)

        serializer = ParentTaskSerializer(parent_tasks, many=True)
        return serializer.data

    def search_tasks(self, query: str, include_archived: bool = False):
        """Finds user tasks whose name contains the query. Matches subtasks too"""
        tasks = Task.objects.filter(user=self.request.user, name__icontains=query)

        if not include_archived:
            tasks = tasks.filter_unarchived()

        serializer = TaskSerializer(tasks.select_related('group'), many=True)
        return serializer.data

    def get_task_groups(self):
        """Lists the user task groups. Read a group id from here in order to place
        a task"""
        groups = Group.objects.filter(user=self.request.user)
        serializer = GroupSerializer(groups, many=True)
        return serializer.data

    def create_task(
        self,
        name: str,
        group_id: int | None = None,
        parent_id: int | None = None,
        due_date: str | None = None,
        weight: int = 0,
    ):
        """Creates a user task. due_date is YYYY-MM-DD. parent_id makes it a subtask,
        which takes no group and no due date. weight goes from 0 to 5"""
        form = TaskForm(
            {
                'name': name,
                'weight': weight,
                'group_id': group_id,
                'parent_id': parent_id,
                'due_date': due_date,
            },
            user=self.request.user,
        )
        if not form.is_valid():
            raise ValueError(form.errors.as_json())

        data = form.cleaned_data
        group = data['group']
        task = Task.objects.create(
            user=self.request.user,
            name=data['name'],
            weight=data['weight'],
            group=group,
            parent=data['parent'],
            due_date=data['due_date'],
            position=Task.next_position(self.request.user, data['parent']),
            group_position=(
                Task.next_group_position(self.request.user, group) if group else 0
            ),
        )

        serializer = TaskSerializer(task)
        return serializer.data

    def update_task(
        self,
        task_id: int,
        name: str,
        group_id: int | None = None,
        due_date: str | None = None,
        weight: int = 0,
    ):
        """Replaces the details of a user task. Send every field you want to keep:
        a field you leave out goes back to its default. due_date is YYYY-MM-DD.
        A subtask keeps no group and no due date. Use create_task for a new task"""
        task = Task.objects.filter(id=task_id, user=self.request.user).first()
        if task is None:
            raise ValueError(f'No task {task_id} found.')

        form = TaskForm(
            {
                'name': name,
                'weight': weight,
                'group_id': group_id,
                'parent_id': task.parent_id,
                'due_date': due_date,
            },
            user=self.request.user,
        )
        if not form.is_valid():
            raise ValueError(form.errors.as_json())

        data = form.cleaned_data
        group = data['group']

        if task.group_id != (group.id if group else None):
            task.group_position = (
                Task.next_group_position(self.request.user, group) if group else 0
            )

        task.name = data['name']
        task.weight = data['weight']
        task.group = group
        task.due_date = data['due_date']
        task.save(
            update_fields=['name', 'weight', 'group', 'due_date', 'group_position']
        )

        serializer = TaskSerializer(task)
        return serializer.data

    def set_task_complete(self, task_id: int, complete: bool = True):
        """Marks a user task complete or incomplete. Its subtasks follow it"""
        task = Task.objects.filter(id=task_id, user=self.request.user).first()
        if task is None:
            raise ValueError(f'No task {task_id} found.')

        task.set_complete_with_subtasks(complete)

        serializer = TaskSerializer(task)
        return serializer.data

    def archive_task(self, task_id: int):
        """Archives a completed user task and its subtasks. Prefer this over deleting"""
        task = Task.objects.filter(id=task_id, user=self.request.user).first()
        if task is None:
            raise ValueError(f'No task {task_id} found.')
        if not task.completed_at:
            raise ValueError(
                f'Task {task_id} is not complete, so it cannot be archived.'
            )

        task.set_archived_with_subtasks(True)

        serializer = TaskSerializer(task)
        return serializer.data

    def get_task_series(self):
        """Lists the user recurring task rules. A series never shows on the board
        itself: it creates a plain task on its own schedule, and only one of its
        tasks is open at a time"""
        series = (
            TaskSeries.objects.filter(user=self.request.user)
            .select_related('group')
            .prefetch_related('subtask_templates')
        )
        serializer = TaskSeriesSerializer(series, many=True)
        return serializer.data

    def create_task_series(
        self,
        name: str,
        frequency: Literal['daily', 'weekly', 'monthly'],
        interval: int = 1,
        weekdays: list[int] | None = None,
        day_of_month: int = 1,
        starts_on: str | None = None,
        ends_on: str | None = None,
        days_visible_before_due: int = 0,
        group_id: int | None = None,
        weight: int = 0,
        subtasks: list[str] | None = None,
    ):
        """Creates a recurring task rule and its first task if one is due today.
        interval is the gap between repeats, so weekly with interval 2 is every
        other week. weekdays is 0 for Monday to 6 for Sunday and only counts for
        weekly. day_of_month only counts for monthly. starts_on and ends_on are
        YYYY-MM-DD. days_visible_before_due puts the task on the board that many
        days early. subtasks is copied into every task the series makes"""
        form = TaskSeriesForm(
            {
                'series_id': None,
                'name': name,
                'weight': weight,
                'group_id': group_id,
                'frequency': frequency,
                'interval': interval,
                'weekdays': ','.join(str(day) for day in weekdays or []),
                'day_of_month': day_of_month,
                'starts_on': starts_on,
                'ends_on': ends_on,
                'days_visible_before_due': days_visible_before_due,
                'subtasks': '\n'.join(subtasks or []),
            },
            user=self.request.user,
        )
        if not form.is_valid():
            raise ValueError(form.errors.as_json())

        serializer = TaskSeriesSerializer(form.save())
        return serializer.data

    def update_task_series(
        self,
        series_id: int,
        name: str,
        frequency: Literal['daily', 'weekly', 'monthly'],
        interval: int = 1,
        weekdays: list[int] | None = None,
        day_of_month: int = 1,
        starts_on: str | None = None,
        ends_on: str | None = None,
        days_visible_before_due: int = 0,
        group_id: int | None = None,
        weight: int = 0,
        subtasks: list[str] | None = None,
    ):
        """Replaces the details of a recurring task rule. Send every field you want
        to keep: a field you leave out goes back to its default. The task already on
        the board keeps the old details, the change lands on the next one"""
        series = TaskSeries.objects.filter(
            id=series_id, user=self.request.user
        ).first()
        if series is None:
            raise ValueError(f'No task series {series_id} found.')

        form = TaskSeriesForm(
            {
                'series_id': series.id,
                'name': name,
                'weight': weight,
                'group_id': group_id,
                'frequency': frequency,
                'interval': interval,
                'weekdays': ','.join(str(day) for day in weekdays or []),
                'day_of_month': day_of_month,
                'starts_on': starts_on,
                'ends_on': ends_on,
                'days_visible_before_due': days_visible_before_due,
                'subtasks': '\n'.join(subtasks or []),
            },
            user=self.request.user,
        )
        if not form.is_valid():
            raise ValueError(form.errors.as_json())

        serializer = TaskSeriesSerializer(form.save())
        return serializer.data

    def set_task_series_active(self, series_id: int, active: bool = True):
        """Pauses or resumes a recurring task rule. A paused series makes no task.
        A resumed one starts from its next due date, it never catches up"""
        series = TaskSeries.objects.filter(
            id=series_id, user=self.request.user
        ).first()
        if series is None:
            raise ValueError(f'No task series {series_id} found.')

        series.is_active = active
        series.save(update_fields=['is_active'])

        if active:
            series.create_due_occurrence_if_none_open()

        serializer = TaskSeriesSerializer(series)
        return serializer.data

    def delete_task_series(self, series_id: int):
        """Deletes a recurring task rule. The tasks it already made stay on the
        board and in the archive as plain tasks"""
        deleted, _ = TaskSeries.objects.filter(
            id=series_id, user=self.request.user
        ).delete()
        if not deleted:
            raise ValueError(f'No task series {series_id} found.')

        return {'id': series_id, 'deleted': True}

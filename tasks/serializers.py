from rest_framework import serializers

from tasks.models import Group, Task, TaskSeries, TaskSeriesSubtask


class GroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = Group
        fields = ('id', 'name', 'color', 'position', 'created_at')


class TaskSerializer(serializers.ModelSerializer):
    group_name = serializers.CharField(
        source='group.name', default=None, read_only=True
    )

    class Meta:
        model = Task
        fields = (
            'id',
            'name',
            'weight',
            'group',
            'group_name',
            'parent',
            'series',
            'due_date',
            'position',
            'group_position',
            'completed_at',
            'archived_at',
            'created_at',
        )


class ParentTaskSerializer(serializers.ModelSerializer):
    subtasks = TaskSerializer(many=True, read_only=True)
    group_name = serializers.CharField(
        source='group.name', default=None, read_only=True
    )

    class Meta:
        model = Task
        fields = (
            'id',
            'name',
            'weight',
            'group',
            'group_name',
            'subtasks',
            'series',
            'due_date',
            'position',
            'group_position',
            'completed_at',
            'archived_at',
            'created_at',
        )


class TaskSeriesSubtaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaskSeriesSubtask
        fields = ('id', 'name', 'position')


class TaskSeriesSerializer(serializers.ModelSerializer):
    group_name = serializers.CharField(
        source='group.name', default=None, read_only=True
    )
    subtask_templates = TaskSeriesSubtaskSerializer(many=True, read_only=True)
    summary = serializers.CharField(read_only=True)

    class Meta:
        model = TaskSeries
        fields = (
            'id',
            'name',
            'summary',
            'weight',
            'group',
            'group_name',
            'frequency',
            'interval',
            'weekdays',
            'day_of_month',
            'starts_on',
            'ends_on',
            'days_visible_before_due',
            'is_active',
            'subtask_templates',
            'created_at',
        )

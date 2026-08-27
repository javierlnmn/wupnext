import factory
from django.utils import timezone

from accounts.tests.factories import UserFactory
from tasks.models import Frequency, Group, Task, TaskSeries, TaskSeriesSubtask


class GroupFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Group

    user = factory.SubFactory(UserFactory)
    name = factory.Sequence(lambda n: f'Group {n}')


class TaskFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Task

    user = factory.SubFactory(UserFactory)
    name = factory.Sequence(lambda n: f'Task {n}')

    class Params:
        completed = factory.Trait(completed_at=factory.LazyFunction(timezone.now))
        archived = factory.Trait(archived_at=factory.LazyFunction(timezone.now))


class TaskSeriesFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TaskSeries

    user = factory.SubFactory(UserFactory)
    name = factory.Sequence(lambda n: f'Series {n}')
    frequency = Frequency.DAILY

    class Params:
        paused = factory.Trait(is_active=False)


class TaskSeriesSubtaskFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TaskSeriesSubtask

    series = factory.SubFactory(TaskSeriesFactory)
    name = factory.Sequence(lambda n: f'Step {n}')

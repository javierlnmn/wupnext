from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.utils import timezone


def get_zones_past_local_time(local_time, local_day=None):
    """Names the zones in use that already reached local_time today."""
    now = timezone.now()
    names = get_user_model().objects.values_list('timezone', flat=True).distinct()
    reached = []

    for name in names:
        local = now.astimezone(ZoneInfo(name))

        if local.time() >= local_time and local_day in (None, local.day):
            reached.append(name)

    return reached

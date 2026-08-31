from zoneinfo import available_timezones

from django.contrib.auth.models import AbstractUser
from django.db import models


def get_timezone_choices():
    return [(name, name.replace('_', ' ')) for name in sorted(available_timezones())]


class CustomUser(AbstractUser):
    email = models.EmailField('email address', unique=True)
    timezone = models.CharField(
        max_length=64, default='UTC', choices=get_timezone_choices
    )

    def __str__(self):
        return f'{self.username} ({self.first_name} {self.last_name})'

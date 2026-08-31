from datetime import datetime, time
from unittest import mock
from zoneinfo import ZoneInfo

from django.test import TestCase

from accounts.tests.factories import UserFactory
from notifications.timezones import get_zones_past_local_time

SEND_AT = time(7, 0)
# Neither zone observes daylight saving, so the offsets hold all year.
TOKYO = 'Asia/Tokyo'
HONOLULU = 'Pacific/Honolulu'


def sweep_at(utc_hour, utc_day=15, local_day=None):
    with mock.patch(
        'notifications.timezones.timezone.now',
        return_value=datetime(2026, 6, utc_day, utc_hour, tzinfo=ZoneInfo('UTC')),
    ):
        return get_zones_past_local_time(SEND_AT, local_day)


class ZonesPastLocalTimeTests(TestCase):
    def setUp(self):
        UserFactory(timezone=TOKYO)
        UserFactory(timezone=HONOLULU)

    def test_selects_the_zone_that_reached_the_time(self):
        # 07:00 in Honolulu, 02:00 in Tokyo.
        self.assertEqual(sweep_at(17), [HONOLULU])

    def test_selects_nothing_while_every_zone_is_short_of_the_time(self):
        # 01:00 in Tokyo, 06:00 in Honolulu.
        self.assertEqual(sweep_at(16), [])

    def test_a_zone_stays_selected_until_its_local_midnight(self):
        self.assertIn(HONOLULU, sweep_at(9, utc_day=16))  # 23:00 in Honolulu
        self.assertNotIn(HONOLULU, sweep_at(10, utc_day=16))  # 00:00 in Honolulu

    def test_local_day_narrows_to_that_day_of_the_month(self):
        self.assertEqual(sweep_at(17, local_day=1), [])
        self.assertEqual(sweep_at(17, utc_day=1, local_day=1), [HONOLULU])

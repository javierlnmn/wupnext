from datetime import date, datetime
from unittest import mock
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.utils import timezone

from accounts.middleware import UserTimezoneMiddleware

from .factories import UserFactory


class UserTimezoneMiddlewareTests(TestCase):
    def call_with(self, user):
        seen = {}

        def view(request):
            seen['zone'] = timezone.get_current_timezone_name()
            seen['today'] = timezone.localdate()
            return HttpResponse()

        request = RequestFactory().get('/')
        request.user = user
        UserTimezoneMiddleware(view)(request)

        return seen

    def test_activates_the_zone_of_the_signed_in_user(self):
        user = UserFactory(timezone='Asia/Tokyo')

        self.assertEqual(self.call_with(user)['zone'], 'Asia/Tokyo')

    def test_today_follows_the_user_and_not_the_server(self):
        # Kiritimati is UTC+14
        user = UserFactory(timezone='Pacific/Kiritimati')

        with mock.patch(
            'django.utils.timezone.now',
            return_value=datetime(2026, 6, 15, 18, tzinfo=ZoneInfo('UTC')),
        ):
            seen = self.call_with(user)

        self.assertEqual(seen['today'], date(2026, 6, 16))

    def test_leaves_the_default_zone_for_a_visitor(self):
        self.assertEqual(self.call_with(AnonymousUser())['zone'], settings.TIME_ZONE)

    def test_deactivates_the_zone_after_the_response(self):
        self.call_with(UserFactory(timezone='Asia/Tokyo'))

        self.assertEqual(timezone.get_current_timezone_name(), settings.TIME_ZONE)

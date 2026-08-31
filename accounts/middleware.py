from django.utils import timezone


class UserTimezoneMiddleware:
    """Activates the user's zone, so localdate() answers for their day. Clears
    it on the way out: the thread serves the next request too."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)

        if user is not None and user.is_authenticated:
            timezone.activate(user.timezone)

        try:
            return self.get_response(request)
        finally:
            timezone.deactivate()

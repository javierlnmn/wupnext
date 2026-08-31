import logging

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm

from notifications.service import NotificationService

from .notifications.notifications.password_reset import PasswordResetNotification

logger = logging.getLogger(__name__)


class UserPreferencesForm(forms.ModelForm):
    class Meta:
        model = get_user_model()
        fields = ['timezone']


class PasswordResetForm(PasswordResetForm):
    def send_mail(
        self,
        subject_template_name,
        email_template_name,
        context,
        from_email,
        to_email,
        html_email_template_name=None,
    ):
        user = context['user']

        try:
            NotificationService(PasswordResetNotification()).enqueue_send(user)
        except Exception:
            logger.exception('Failed to queue password reset email for %s', user.pk)

import json
from unittest import mock

from anymail.exceptions import AnymailRequestsAPIError
from django.core.mail import EmailMultiAlternatives, get_connection
from django.test import TestCase, override_settings

from notifications.backends import BATCH_SIZE

BACKEND = 'notifications.backends.ResendBatchEmailBackend'
WITH_KEY = override_settings(ANYMAIL={'RESEND_API_KEY': 're_test'})


def message(recipient, subject='Hello', html=None):
    email = EmailMultiAlternatives(
        subject=subject, body='Plain text', to=[recipient], from_email='wup@test.dev'
    )

    if html:
        email.attach_alternative(html, 'text/html')

    return email


@WITH_KEY
class ResendBatchBackendTests(TestCase):
    def setUp(self):
        self.session = mock.Mock()
        self.session.post.return_value = mock.Mock(status_code=200)
        self.backend = get_connection(BACKEND)
        self.backend.create_session = mock.Mock(return_value=self.session)

    def posted(self, index=0):
        return json.loads(self.session.post.call_args_list[index].kwargs['data'])

    def test_sends_every_message_in_one_call(self):
        sent = self.backend.send_messages(
            [message('one@example.com'), message('two@example.com')]
        )

        self.assertEqual(sent, 2)
        self.session.post.assert_called_once()
        self.assertEqual(
            [entry['to'] for entry in self.posted()],
            [['one@example.com'], ['two@example.com']],
        )

    def test_posts_to_the_batch_endpoint(self):
        self.backend.send_messages([message('one@example.com')])

        url = self.session.post.call_args.args[0]
        self.assertEqual(url, 'https://api.resend.com/emails/batch')

    def test_authorises_the_call_with_the_api_key(self):
        self.backend.send_messages([message('one@example.com')])

        headers = self.session.post.call_args.kwargs['headers']
        self.assertEqual(headers['Authorization'], 'Bearer re_test')

    def test_keeps_the_content_of_each_message(self):
        self.backend.send_messages(
            [message('one@example.com', subject='First', html='<p>First</p>')]
        )

        entry = self.posted()[0]
        self.assertEqual(entry['subject'], 'First')
        self.assertEqual(entry['text'], 'Plain text')
        self.assertEqual(entry['html'], '<p>First</p>')
        self.assertEqual(entry['from'], 'wup@test.dev')

    def test_splits_a_batch_larger_than_the_resend_limit(self):
        messages = [message(f'user{index}@example.com') for index in range(101)]

        sent = self.backend.send_messages(messages)

        self.assertEqual(sent, 101)
        self.assertEqual(self.session.post.call_count, 2)
        self.assertEqual(len(self.posted(0)), BATCH_SIZE)
        self.assertEqual(len(self.posted(1)), 1)

    def test_sends_nothing_without_messages(self):
        self.assertEqual(self.backend.send_messages([]), 0)
        self.session.post.assert_not_called()

    def test_skips_a_message_without_recipients(self):
        orphan = EmailMultiAlternatives(subject='Nobody', body='Nobody', to=[])

        self.assertEqual(self.backend.send_messages([orphan]), 0)
        self.session.post.assert_not_called()

    def test_raises_on_an_api_error(self):
        self.session.post.return_value = mock.Mock(status_code=422, text='invalid')

        with self.assertRaises(AnymailRequestsAPIError):
            self.backend.send_messages([message('one@example.com')])

    def test_swallows_an_api_error_when_asked_to_fail_silently(self):
        self.session.post.return_value = mock.Mock(status_code=422, text='invalid')
        self.backend.fail_silently = True

        self.assertEqual(self.backend.send_messages([message('one@example.com')]), 0)

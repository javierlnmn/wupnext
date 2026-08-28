from urllib.parse import urljoin

from anymail.backends.resend import EmailBackend
from anymail.exceptions import AnymailError

BATCH_ENDPOINT = 'emails/batch'
BATCH_SIZE = 100


class ResendBatchEmailBackend(EmailBackend):
    def _send_batch(self, messages):
        payloads = [
            self.build_message_payload(message, self.send_defaults)
            for message in messages
        ]
        response = self.session.post(
            urljoin(self.api_url, BATCH_ENDPOINT),
            data=payloads[0].serialize_json([payload.data for payload in payloads]),
            headers=payloads[0].headers,
            timeout=self.timeout,
        )
        self.raise_for_status(response, payloads[0], messages[0])

    def send_messages(self, email_messages):
        messages = [message for message in email_messages if message.recipients()]

        if not messages:
            return 0

        created_session = self.open()

        if self.session is None:
            return 0

        sent = 0

        try:
            for start in range(0, len(messages), BATCH_SIZE):
                batch = messages[start : start + BATCH_SIZE]

                try:
                    self._send_batch(batch)
                except AnymailError:
                    if not self.fail_silently:
                        raise
                else:
                    sent += len(batch)
        finally:
            if created_session:
                self.close()

        return sent

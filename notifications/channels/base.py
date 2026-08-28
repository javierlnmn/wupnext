from abc import ABC, abstractmethod


class BaseNotificationChannel(ABC):
    key = None

    def is_available(self):
        return True

    def can_deliver_to(self, user):
        return True

    @abstractmethod
    def deliver(self, *, user, event, context): ...

    def deliver_bulk(self, *, event, deliveries):
        for user, context in deliveries:
            self.deliver(user=user, event=event, context=context)

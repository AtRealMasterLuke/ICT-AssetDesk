from django.contrib.auth.backends import ModelBackend


class CurrentAccessBackend(ModelBackend):
    """Refuse accounts past their end date, both at sign-in and on every later request."""

    def user_can_authenticate(self, user) -> bool:
        return super().user_can_authenticate(user) and user.has_current_access

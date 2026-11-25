"""Who may do what. This is the only place the app decides permissions.

docs/permissions.csv states the same rules independently, and the tests compare the two.
"""

from enum import StrEnum
from functools import wraps

from django.core.exceptions import PermissionDenied

from accounts.models import Role


class Action(StrEnum):
    VIEW_ASSETS = "view_assets"
    ADD_ASSET = "add_asset"
    EDIT_ASSET = "edit_asset"
    MOVE_ASSET = "move_asset"
    RETIRE_ASSET = "retire_asset"
    PRINT_ASSET_LABEL = "print_asset_label"
    VIEW_TICKETS = "view_tickets"
    SEE_REPORTER = "see_reporter"
    LOG_TICKET = "log_ticket"
    EDIT_TICKET = "edit_ticket"
    RESOLVE_TICKET = "resolve_ticket"
    LOG_RESET = "log_reset"
    ESCALATE_TICKET = "escalate_ticket"
    EXPORT_TICKETS = "export_tickets"
    MANAGE_CATEGORIES = "manage_categories"
    MANAGE_PLACES = "manage_places"
    MANAGE_USERS = "manage_users"
    MANAGE_RETENTION = "manage_retention"
    VIEW_AUDIT = "view_audit"


_VIEWER = {Action.VIEW_ASSETS, Action.VIEW_TICKETS}
_INTERN = _VIEWER | {
    Action.PRINT_ASSET_LABEL,
    Action.SEE_REPORTER,
    Action.LOG_TICKET,
    Action.EDIT_TICKET,
    Action.RESOLVE_TICKET,
    Action.LOG_RESET,
    Action.ESCALATE_TICKET,
    Action.EXPORT_TICKETS,
}

ALLOWED = {
    Role.OFFICER: set(Action),
    Role.INTERN: _INTERN,
    Role.VIEWER: _VIEWER,
}


def can(user, action: Action) -> bool:
    return user.is_authenticated and action in ALLOWED.get(user.role, ())


def requires(action: Action):
    """View decorator: answer 403 unless the signed-in user may do this."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not can(request.user, action):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def permissions_context(request) -> dict:
    """Template variable `can`, so pages can hide what the user may not do."""
    user = getattr(request, "user", None)
    if user is None:
        return {"can": {}}
    return {"can": {action.value: can(user, action) for action in Action}}

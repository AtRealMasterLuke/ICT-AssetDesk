from django.shortcuts import render
from django.views.decorators.http import require_GET

from accounts.policy import Action, requires
from audit.forms import AuditFilterForm


@require_GET
@requires(Action.VIEW_AUDIT)
def audit_log(request):
    filters = AuditFilterForm(request.GET)
    entries = filters.entries() if filters.is_valid() else []
    return render(request, "audit/audit_log.html", {"filters": filters, "entries": entries})

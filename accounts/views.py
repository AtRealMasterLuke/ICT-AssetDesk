from django.contrib import messages
from django.contrib.auth.forms import SetPasswordForm
from django.shortcuts import get_object_or_404, redirect, render

from accounts.forms import NewUserForm, UserForm
from accounts.models import User
from accounts.policy import Action, requires
from audit.models import AuditEvent


@requires(Action.MANAGE_USERS)
def user_list(request):
    return render(request, "accounts/user_list.html", {"users": User.objects.order_by("username")})


@requires(Action.MANAGE_USERS)
def user_create(request):
    form = NewUserForm(request.POST or None, editor=request.user)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        messages.success(request, f"Account created for {user}.")
        return redirect("user_list")
    return render(request, "form_page.html", {"form": form, "title": "Add an account"})


@requires(Action.MANAGE_USERS)
def user_edit(request, pk):
    user = get_object_or_404(User, pk=pk)
    form = UserForm(request.POST or None, instance=user, editor=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Saved {user}.")
        return redirect("user_list")
    return render(request, "form_page.html", {"form": form, "title": f"Edit {user}"})


@requires(Action.MANAGE_USERS)
def user_password(request, pk):
    user = get_object_or_404(User, pk=pk)
    form = SetPasswordForm(user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        AuditEvent.record(request.user, "Set a new password", user)
        messages.success(request, f"New password set for {user}.")
        return redirect("user_list")
    return render(request, "form_page.html", {"form": form, "title": f"New password for {user}"})

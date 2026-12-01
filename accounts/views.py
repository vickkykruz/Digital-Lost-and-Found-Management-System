from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import redirect, render

from items.audit import log_action

from .forms import RegisterForm


def register(request):
    if request.user.is_authenticated:
        return redirect("items:dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        log_action(request, "user.registered", user, actor=user)
        login(request, user)
        messages.success(request, "Welcome! Your account has been created.")
        return redirect("items:dashboard")
    return render(request, "accounts/register.html", {"form": form})

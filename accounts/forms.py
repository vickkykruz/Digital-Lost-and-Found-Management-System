from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm

from .models import User


class RegisterForm(UserCreationForm):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField(help_text="Use your institutional email address.")

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone")

    def clean_email(self):
        email = self.cleaned_data["email"].lower().strip()
        domains = getattr(settings, "ALLOWED_EMAIL_DOMAINS", [])
        if domains and email.split("@")[-1] not in domains:
            raise forms.ValidationError(
                "Please register with your institutional email address."
            )
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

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
        fields = ("first_name", "last_name", "email", "username", "phone")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].help_text = "You will use this to log in. Letters, numbers and . _ - only."
        self.fields["phone"].label = "Phone number (optional)"
        self.fields["phone"].help_text = "Only staff see this, in case they need to reach you about a claim."
        self.fields["password1"].help_text = "At least 10 characters. Avoid common passwords."
        self.fields["password2"].help_text = ""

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

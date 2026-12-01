from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Campus user. Role decides what each person can see and do."""

    class Role(models.TextChoices):
        MEMBER = "member", "Student / Staff"
        SECURITY = "security", "Security Officer"
        ADMIN = "admin", "Administrator"

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MEMBER)
    phone = models.CharField(max_length=20, blank=True)

    @property
    def is_security(self):
        return self.role in (self.Role.SECURITY, self.Role.ADMIN) or self.is_superuser

    @property
    def is_lf_admin(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    def __str__(self):
        return self.get_full_name() or self.username

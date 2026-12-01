from django.conf import settings
from django.core.mail import send_mail


def notify(user, subject, body):
    if not user.email:
        return
    send_mail(
        f"[Lost & Found] {subject}",
        f"Hello {user.first_name or user.username},\n\n{body}\n\n{settings.SITE_NAME}",
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        fail_silently=True,
    )

from django.conf import settings


def site(request):
    ctx = {"SITE_NAME": settings.SITE_NAME}
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and user.is_security:
        from .models import Claim

        ctx["staff_pending"] = Claim.objects.filter(status=Claim.Status.PENDING).count()
        ctx["staff_ready"] = Claim.objects.filter(status=Claim.Status.APPROVED).count()
    return ctx

"""Flag found items that have passed their holding period.

Run once a day, for example from cron:
    0 6 * * * cd /path/to/project && python manage.py process_holding
"""

from django.core.management.base import BaseCommand
from django.utils import timezone

from items.models import AuditLog, Claim, Item


class Command(BaseCommand):
    help = "Mark unclaimed found items past their holding period as expired."

    def handle(self, *args, **options):
        today = timezone.localdate()
        due = Item.objects.filter(
            kind=Item.Kind.FOUND, status=Item.Status.OPEN, holding_until__lt=today
        ).exclude(claims__status__in=[Claim.Status.PENDING, Claim.Status.APPROVED])
        count = 0
        for item in due:
            item.status = Item.Status.EXPIRED
            item.save(update_fields=["status", "updated_at"])
            AuditLog.objects.create(
                action="item.expired", target_type="Item", target_id=item.pk,
                detail=f"holding period ended {item.holding_until}",
            )
            count += 1
        self.stdout.write(self.style.SUCCESS(f"{count} item(s) marked as past holding period."))

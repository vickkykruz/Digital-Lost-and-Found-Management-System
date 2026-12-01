import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.utils import timezone


def validate_image_size(f):
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    if f.size > limit:
        raise ValidationError(f"Photos must be smaller than {settings.MAX_UPLOAD_MB} MB.")


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    icon = models.CharField(max_length=40, default="package", help_text="Icon name, e.g. smartphone, key-round")

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Location(models.Model):
    name = models.CharField(max_length=120, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Item(models.Model):
    class Kind(models.TextChoices):
        LOST = "lost", "Lost"
        FOUND = "found", "Found"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLAIM_PENDING = "claim_pending", "Claim pending"
        AWAITING_COLLECTION = "awaiting_collection", "Awaiting collection"
        RETURNED = "returned", "Returned to owner"
        EXPIRED = "expired", "Past holding period"
        DONATED = "donated", "Donated"
        DISPOSED = "disposed", "Disposed"
        CLOSED = "closed", "Closed by reporter"

    kind = models.CharField(max_length=5, choices=Kind.choices)
    title = models.CharField(max_length=120, help_text="Short name, e.g. 'Black Tecno phone'")
    category = models.ForeignKey(Category, on_delete=models.PROTECT)
    location = models.ForeignKey(Location, on_delete=models.PROTECT)
    description = models.TextField(help_text="Colour, brand, marks, contents, anything that helps.")
    event_date = models.DateField("date lost or found")
    photo = models.ImageField(
        upload_to="items/%Y/%m/", blank=True, validators=[validate_image_size]
    )
    hidden_detail = models.TextField(
        blank=True,
        help_text="Found items only. A detail kept private and used to verify the owner, "
        "e.g. the phone wallpaper or a sticker inside the bag.",
    )
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="items"
    )
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.OPEN)
    holding_until = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["kind", "status"])]

    def __str__(self):
        return f"{self.get_kind_display()}: {self.title}"

    def save(self, *args, **kwargs):
        if self.kind == self.Kind.FOUND and not self.holding_until:
            base = self.event_date or timezone.localdate()
            self.holding_until = base + timedelta(days=settings.HOLDING_PERIOD_DAYS)
        super().save(*args, **kwargs)

    @property
    def is_open(self):
        return self.status == self.Status.OPEN

    @property
    def is_found(self):
        return self.kind == self.Kind.FOUND


class Claim(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved, awaiting collection"
        REJECTED = "rejected", "Rejected"
        COLLECTED = "collected", "Collected"
        CANCELLED = "cancelled", "Cancelled"

    found_item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="claims")
    lost_report = models.ForeignKey(
        Item, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    claimant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="claims"
    )
    identifying_details = models.TextField(
        help_text="Describe something only the owner would know about this item."
    )
    where_when_lost = models.TextField("where and when you lost it")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reviewed_claims",
    )
    review_note = models.TextField(blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    code_hash = models.CharField(max_length=64, blank=True)
    code_expires_at = models.DateTimeField(null=True, blank=True)
    failed_code_attempts = models.PositiveSmallIntegerField(default=0)
    collected_at = models.DateTimeField(null=True, blank=True)
    released_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="released_claims",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Claim #{self.pk} on {self.found_item.title}"

    # Collection codes are never stored in plain text, only an HMAC of them.
    @staticmethod
    def _hash(code):
        key = settings.SECRET_KEY.encode()
        return hmac.new(key, code.strip().upper().encode(), hashlib.sha256).hexdigest()

    def issue_code(self):
        """Create a fresh one-time code, store its hash and return the plain code once."""
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I confusion
        code = "".join(secrets.choice(alphabet) for _ in range(6))
        self.code_hash = self._hash(code)
        self.code_expires_at = timezone.now() + timedelta(days=settings.COLLECTION_CODE_DAYS)
        self.failed_code_attempts = 0
        self.save(update_fields=["code_hash", "code_expires_at", "failed_code_attempts"])
        return code

    @property
    def code_locked(self):
        return self.failed_code_attempts >= settings.MAX_CODE_ATTEMPTS

    def check_code(self, code):
        if not self.code_hash or self.code_locked:
            return False
        if self.code_expires_at and timezone.now() > self.code_expires_at:
            return False
        ok = hmac.compare_digest(self.code_hash, self._hash(code))
        if not ok:
            self.failed_code_attempts += 1
            self.save(update_fields=["failed_code_attempts"])
        return ok


class AuditLog(models.Model):
    """Append-only record of who did what. Entries cannot be edited or deleted."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True
    )
    action = models.CharField(max_length=60)
    target_type = models.CharField(max_length=40, blank=True)
    target_id = models.PositiveIntegerField(null=True, blank=True)
    detail = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.actor} {self.action}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise PermissionDenied("Audit log entries cannot be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("Audit log entries cannot be deleted.")

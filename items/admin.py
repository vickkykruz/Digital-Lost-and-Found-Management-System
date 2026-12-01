from django.contrib import admin

from .models import AuditLog, Category, Claim, Item, Location

admin.site.register(Category)
admin.site.register(Location)


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "category", "location", "event_date", "status", "reported_by")
    list_filter = ("kind", "status", "category", "location")
    search_fields = ("title", "description")


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = ("id", "found_item", "claimant", "status", "created_at")
    list_filter = ("status",)
    exclude = ("code_hash",)
    readonly_fields = ("code_expires_at", "failed_code_attempts", "collected_at", "released_by")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "target_type", "target_id", "ip_address")
    list_filter = ("action",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

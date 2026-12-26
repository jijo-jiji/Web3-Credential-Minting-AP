from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import Company, DataLogger, Product, Record, RecordImport, Seal, UserProfile
from .verification import record_code


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ["name", "created_at"]
    search_fields = ["name"]


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ["user", "company", "role"]
    list_filter = ["role", "company"]
    search_fields = ["user__username", "user__first_name", "user__last_name"]


class UserProfileInline(admin.StackedInline):
    """Set a user's company and role on the user's own admin page."""

    model = UserProfile
    can_delete = False
    verbose_name_plural = "company and role"


# Django registers its User admin already: swap it for one that shows the company and role.
User = get_user_model()
admin.site.unregister(User)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    inlines = [UserProfileInline]


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "company"]
    list_filter = ["company"]
    search_fields = ["code", "name"]


@admin.register(DataLogger)
class DataLoggerAdmin(admin.ModelAdmin):
    list_display = ["code", "device_model", "location", "company"]
    list_filter = ["company"]
    search_fields = ["code", "location"]


# REQ_F206: records are never edited or deleted, so the admin can only view them.
@admin.register(Record)
class RecordAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "record_id",
        "company",
        "record_type",
        "product",
        "logger",
        "recorded_at",
        "temperature_c",
        "status",
        "created_at",
    ]
    list_filter = ["company", "record_type", "status"]
    list_select_related = ["company", "product", "logger"]
    ordering = ["-created_at", "-id"]

    # The ID to type on the public verification page (UC010).
    @admin.display(description="Record ID")
    def record_id(self, record):
        return record_code(record)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Seal)
class SealAdmin(admin.ModelAdmin):
    list_display = ["seal_date", "status", "record_count", "attempts", "tx_hash", "error"]
    list_filter = ["status"]


# An import's progress and counts, to look at while developing. The import page (UC004) starts
# and shows imports; here they can only be viewed.
@admin.register(RecordImport)
class RecordImportAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "file_name",
        "company",
        "status",
        "rows_done",
        "saved_count",
        "duplicate_count",
        "rejected_count",
        "created_at",
    ]
    list_filter = ["company", "status"]
    list_select_related = ["company"]
    exclude = ["preview"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

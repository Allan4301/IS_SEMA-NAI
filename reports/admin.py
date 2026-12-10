from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

from .models import (
    Attachment,
    Category,
    Department,
    IncomingSMS,
    Notification,
    Report,
    Reporter,
    StaffProfile,
    StatusUpdate,
    Ward,
)

User = get_user_model()


class CategoryInline(admin.TabularInline):
    model = Category
    fields = ("name", "name_sw", "slug", "is_active")
    extra = 0


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "contact_email")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [CategoryInline]


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "name_sw", "department", "is_active")
    list_filter = ("department", "is_active")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Ward)
class WardAdmin(admin.ModelAdmin):
    list_display = ("name", "sub_county")
    list_filter = ("sub_county",)
    search_fields = ("name", "sub_county")
    prepopulated_fields = {"slug": ("name",)}


class AttachmentInline(admin.TabularInline):
    model = Attachment
    extra = 0


class StatusUpdateInline(admin.TabularInline):
    model = StatusUpdate
    extra = 0
    readonly_fields = ("created_at",)


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("reference", "category", "ward", "status", "channel", "needs_triage", "created_at")
    list_filter = ("status", "channel", "needs_triage", "category", "department")
    search_fields = ("reference", "description", "location_text")
    readonly_fields = ("reference", "created_at", "updated_at", "classification_method", "classification_confidence")
    raw_id_fields = ("duplicate_of", "reporter")
    inlines = [AttachmentInline, StatusUpdateInline]


@admin.register(Reporter)
class ReporterAdmin(admin.ModelAdmin):
    list_display = ("__str__", "preferred_language", "created_at")
    search_fields = ("phone", "name")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "state", "report", "created_at")
    list_filter = ("state",)
    readonly_fields = [f.name for f in Notification._meta.fields]


@admin.register(IncomingSMS)
class IncomingSMSAdmin(admin.ModelAdmin):
    list_display = ("sender", "short_text", "report", "received_at")
    readonly_fields = [f.name for f in IncomingSMS._meta.fields]

    @admin.display(description="text")
    def short_text(self, obj):
        return obj.text[:60]


class StaffProfileInline(admin.StackedInline):
    model = StaffProfile
    can_delete = False
    verbose_name_plural = "County staff profile"


admin.site.unregister(User)


@admin.register(User)
class SemaUserAdmin(UserAdmin):
    inlines = [StaffProfileInline]
    list_display = ("username", "get_full_name", "department", "is_staff", "is_superuser")

    @admin.display(description="department")
    def department(self, obj):
        profile = getattr(obj, "staff_profile", None)
        return profile.department if profile and profile.department else "All"

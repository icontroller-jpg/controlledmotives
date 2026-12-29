from django.contrib import admin
from django.utils import timezone

from .models import AuditEntry, Invitation, Member


@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    """Verification is a human decision: check identity and professional standing first."""
    list_display = ('full_name', 'firm', 'role', 'status', 'verified_at')
    list_filter = ('status', 'role')
    search_fields = ('full_name', 'firm', 'email')
    exclude = ('password',)
    readonly_fields = ('email', 'verified_at', 'created_at', 'failed_logins', 'locked_until')
    actions = ['verify', 'suspend']

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        if obj.status == 'verified' and not obj.verified_at:
            obj.verified_at = timezone.now()
        super().save_model(request, obj, form, change)
        if obj.status == 'suspended':
            obj.sessions.all().delete()

    @admin.action(description='Verify selected members')
    def verify(self, request, queryset):
        queryset.update(status='verified', verified_at=timezone.now())

    @admin.action(description='Suspend and sign out')
    def suspend(self, request, queryset):
        for m in queryset:
            m.sessions.all().delete()
        queryset.update(status='suspended')


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    list_display = ('email', 'role', 'expires_at', 'redeemed_at')
    exclude = ('code_hash',)

    def has_add_permission(self, request):
        return False  # use: manage.py desk_invite


@admin.register(AuditEntry)
class AuditAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'member', 'action', 'object_ref')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
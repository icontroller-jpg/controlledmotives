"""
Django admin for operators. Register the real bank / specialist API clients here (paste the PUBLIC key they send you).
Everything else is read-only: the audit trail and bank-reported records must not be editable by hand.
"""
from django.contrib import admin

from . import models as m


@admin.register(m.ApiClient)
class ApiClientAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "key_id", "is_active", "scopes")
    list_filter = ("kind", "is_active")
    search_fields = ("name", "key_id")
    readonly_fields = ("key_id",)
    fieldsets = ((None, {"fields": ("name", "kind", "is_active", "key_id", "public_key", "scopes"),
                         "description": "Paste the client's Ed25519 PUBLIC key (base64). Never ask for or store a private key. "
                                        "Scopes is a JSON list, for example [\"identity:session\", \"webhooks:send\"]."}),)

    def save_model(self, request, obj, form, change):
        if not obj.key_id:
            import secrets
            obj.key_id = "k_" + secrets.token_hex(8)
        super().save_model(request, obj, form, change)


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


for _model, _cols in [
    (m.FinanceApplication, ("reference", "status", "requested_amount", "currency", "client", "submitted_at")),
    (m.EscrowTransaction, ("reference", "status", "price", "platform_fee", "currency", "simulated", "client")),
    (m.Delivery, ("txn", "carrier", "status", "cost", "insurance_cost", "tracking_ref")),
    (m.Payment, ("reference", "status", "amount", "currency", "simulated", "client")),
    (m.ReconciliationEntry, ("platform_ref", "state", "expected_amount", "actual_amount", "currency", "client")),
    (m.OutboxMessage, ("kind", "ref", "status", "attempts", "next_attempt_at")),
    (m.WebhookEvent, ("event_id", "type", "result", "client")),
    (m.AuditEvent, ("seq", "actor", "action", "ref", "at")),
]:
    admin.site.register(_model, type(f"{_model.__name__}Admin", (ReadOnly,), {"list_display": _cols}))

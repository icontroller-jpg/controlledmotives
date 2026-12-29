from django.contrib import admin

from . import models


class ReadOnlyAdmin(admin.ModelAdmin):
    """For append-only tables: staff can look, nobody can add, edit or delete here."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(models.LedgerEvent)
class LedgerEventAdmin(ReadOnlyAdmin):
    list_display = ("artwork", "seq", "event_type", "actor_label", "created_at", "event_hash")
    list_filter = ("event_type", "actor_label")
    search_fields = ("event_hash", "artwork__title")


@admin.register(models.ChainCheckpoint)
class ChainCheckpointAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "events_covered", "artworks_covered", "key_id", "root_hash")


@admin.register(models.ArtworkIdentity)
class ArtworkIdentityAdmin(admin.ModelAdmin):
    list_display = ("public_id", "artwork", "verification_status", "registered_at")
    list_filter = ("verification_status",)
    search_fields = ("public_id", "file_sha256", "artwork__title")
    readonly_fields = ("public_id", "file_sha256", "perceptual_hash", "registered_at")


@admin.register(models.MarketAlert)
class MarketAlertAdmin(admin.ModelAdmin):
    list_display = ("public_id", "artwork", "risk_score", "classification", "status", "detected_at")
    list_filter = ("classification", "status")


admin.site.register(models.EvidenceFile)
admin.site.register(models.Attestation)
admin.site.register(models.OwnershipRecord)
admin.site.register(models.MarketSale)
admin.site.register(models.RiskConfig)
admin.site.register(models.AlertNote)
admin.site.register(models.ValuationRecord)
admin.site.register(models.Dispute)
admin.site.register(models.Certificate)
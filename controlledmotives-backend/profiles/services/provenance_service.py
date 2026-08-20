"""
profiles/services/provenance_service.py

Provenance abstraction (spec item 8). This is the ONE place that knows
how to record a provenance event and compute the collector-facing
trust summary -- the rest of the codebase should never construct
AssetProvenance/ProvenanceEvent rows directly, so a real C2PA backend
can be dropped in here later without touching pipeline.py,
views_provenance.py, or the frontend contract.

IMPORTANT: `C2PABackend` below is a stub. It does NOT produce real,
cryptographically verifiable Content Credentials. `provenance_status`
is only ever set to VERIFIED by a backend that can actually prove
that -- NullC2PABackend never does. Do not wire VERIFIED to anything
else without a real C2PA-compliant signer in place (see
INTEGRATION.md limitations section).
"""
import hashlib
import json
import logging

from ..provenance_models import AssetProvenance, ProvenanceEvent

logger = logging.getLogger(__name__)


class C2PABackend:
    """Interface for a future, real C2PA/Content Credentials implementation."""
    available = False

    def sign_manifest(self, artwork, provenance) -> dict:
        raise NotImplementedError


class NullC2PABackend(C2PABackend):
    """
    Current, always-on backend. Never fabricates a credential -- returns
    a manifest dict describing what we know without claiming any of it
    is cryptographically signed or independently verifiable.
    """
    available = False

    def sign_manifest(self, artwork, provenance) -> dict:
        return {
            'c2pa_signed': False,
            'reason': 'No C2PA signing backend is configured on this deployment.',
        }


def get_c2pa_backend() -> C2PABackend:
    # Swap this for a real backend (e.g. one wrapping the official
    # c2pa-python bindings) once one is verified compatible with this
    # environment. Nothing else in this codebase needs to change.
    return NullC2PABackend()


class ProvenanceService:
    def __init__(self, artwork):
        self.artwork = artwork

    def get_or_create_record(self) -> AssetProvenance:
        record, _ = AssetProvenance.objects.get_or_create(artwork=self.artwork)
        return record

    def log_event(self, event_type, actor=None, actor_label='system',
                   source_asset_hash=None, result_asset_hash=None, metadata=None):
        """
        Appends one event to the artwork's provenance history. Each
        event hashes its own payload together with the previous event's
        hash, forming a simple integrity chain -- not a substitute for a
        real C2PA signature, but a row can't be silently edited without
        the chain visibly breaking.
        """
        metadata = metadata or {}
        prev = ProvenanceEvent.objects.filter(artwork=self.artwork).order_by('-created_at').first()
        prev_hash = prev.integrity_hash if prev else ''

        payload = json.dumps({
            'event_type': event_type,
            'actor_label': actor_label,
            'source_asset_hash': source_asset_hash,
            'result_asset_hash': result_asset_hash,
            'metadata': metadata,
            'prev_hash': prev_hash,
        }, sort_keys=True, default=str)
        integrity_hash = hashlib.sha256(payload.encode()).hexdigest()

        return ProvenanceEvent.objects.create(
            artwork=self.artwork,
            event_type=event_type,
            actor=actor if getattr(actor, 'is_authenticated', False) else None,
            actor_label=actor_label,
            source_asset_hash=source_asset_hash,
            result_asset_hash=result_asset_hash,
            metadata=metadata,
            integrity_hash=integrity_hash,
        )

    def apply_artist_declaration(self, creation_method, ai_involvement='',
                                  ai_tools_declared='', declaration_payload=None, actor=None):
        record = self.get_or_create_record()
        record.creation_method = creation_method
        record.ai_involvement = ai_involvement or ''
        record.ai_tools_declared = ai_tools_declared or ''
        record.artist_ai_declaration = declaration_payload or {}
        record.provenance_status = AssetProvenance.PROVENANCE_ARTIST_DECLARED
        record.save(update_fields=[
            'creation_method', 'ai_involvement', 'ai_tools_declared',
            'artist_ai_declaration', 'provenance_status',
        ])
        self.log_event(
            ProvenanceEvent.EVENT_DECLARATION_SUBMITTED,
            actor=actor, actor_label='artist',
            metadata={'creation_method': creation_method},
        )
        return record

    def finalize_verification(self):
        """
        Runs whatever C2PA backend is configured. With NullC2PABackend
        this never upgrades provenance_status to VERIFIED -- it only
        records that verification was attempted and why it couldn't
        happen, so the trust layer can honestly say "Provenance:
        Declared by artist" instead of implying more than we can prove.
        """
        record = self.get_or_create_record()
        backend = get_c2pa_backend()
        manifest = backend.sign_manifest(self.artwork, record)
        record.provenance_metadata = {**record.provenance_metadata, 'c2pa': manifest}
        if backend.available and manifest.get('c2pa_signed'):
            record.provenance_status = AssetProvenance.PROVENANCE_VERIFIED
        record.save(update_fields=['provenance_metadata', 'provenance_status'])
        return record

    def trust_summary(self):
        """
        Shape consumed by the collector-facing trust panel. Deliberately
        keeps AI-generated / AI-assisted / AI-enhanced-display / normal
        processing as four independent facts -- never collapses them
        into one boolean (spec item 16).
        """
        record = self.get_or_create_record()
        creation_labels = {
            AssetProvenance.CREATION_ARTIST_CREATED: 'Artist-created',
            AssetProvenance.CREATION_AI_ASSISTED: 'Artist-created with AI assistance',
            AssetProvenance.CREATION_AI_GENERATED: 'AI-generated',
            AssetProvenance.CREATION_UNKNOWN: 'Not specified by artist',
        }
        ai_involvement_label = 'None declared'
        if record.creation_method == AssetProvenance.CREATION_AI_ASSISTED:
            ai_involvement_label = 'Disclosed by artist'
        elif record.creation_method == AssetProvenance.CREATION_AI_GENERATED:
            ai_involvement_label = 'Declared by artist'

        return {
            'creator': self.artwork.artist.username,
            'creation_method': record.creation_method,
            'creation_label': creation_labels.get(record.creation_method, 'Not specified by artist'),
            'ai_involvement_label': ai_involvement_label,
            'ai_tools_declared': record.ai_tools_declared or None,
            'original_preserved': bool(record.original_file_hash),
            'display_image_enhanced': record.enhancement_method not in ('', AssetProvenance.ENHANCEMENT_NONE),
            'enhancement_method': record.enhancement_method,
            'provenance_status': record.provenance_status,
            'provenance_status_label': dict(AssetProvenance.PROVENANCE_STATUS_CHOICES).get(record.provenance_status),
            'processing_status': record.processing_status,
        }

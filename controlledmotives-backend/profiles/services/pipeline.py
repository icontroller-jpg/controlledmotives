"""
profiles/services/pipeline.py

Orchestrates: preserve original -> hash + metadata -> quality analysis
-> optional enhancement derivative -> provenance verification pass ->
mark complete (spec item 5's pipeline diagram).

Runs on a background thread so the upload HTTP request returns
immediately (spec item 7). No Celery/Redis-backed task queue exists in
this codebase today -- task.py's catalogue ingestion uses a bare
threading.Thread with a module-level _JOB dict, so this mirrors that
existing pattern rather than introducing new infrastructure. See
INTEGRATION.md for why this is a documented limitation and how to
swap in Celery later without touching call sites.
"""
import hashlib
import logging
import threading

from django.core.files.base import ContentFile
from django.utils import timezone

from ..provenance_models import AssetProvenance, ProvenanceEvent
from .hashing import sha256_of_file, extract_image_metadata
from .quality import analyze_quality
from .enhancement import run_enhancement
from .provenance_service import ProvenanceService

logger = logging.getLogger(__name__)


def _run_pipeline_sync(artwork_id):
    from ..models import Artwork  # local import avoids a circular import at module load time

    try:
        artwork = Artwork.objects.select_related('artist').get(id=artwork_id)
    except Artwork.DoesNotExist:
        logger.error("Provenance pipeline: artwork %s no longer exists", artwork_id)
        return

    service = ProvenanceService(artwork)
    record = service.get_or_create_record()
    record.processing_status = AssetProvenance.PROCESSING_PROCESSING
    record.save(update_fields=['processing_status'])

    try:
        if not artwork.image:
            raise ValueError("Artwork has no source image to process.")

        # -- Preserve original + hash + metadata -------------------------
        with artwork.image.open('rb') as f:
            file_hash = sha256_of_file(f)
            width, height, file_size, content_type = extract_image_metadata(f)

            if not record.original_image:
                f.seek(0)
                record.original_image.save(
                    f"orig_{artwork.id}_{file_hash[:12]}.{content_type or 'jpg'}",
                    ContentFile(f.read()),
                    save=False,
                )

        record.original_file_hash = file_hash
        record.original_width = width
        record.original_height = height
        record.original_file_size = file_size
        record.original_file_type = content_type
        record.original_uploaded_at = record.original_uploaded_at or timezone.now()
        record.save()

        service.log_event(
            ProvenanceEvent.EVENT_ORIGINAL_PRESERVED,
            actor_label='system',
            result_asset_hash=file_hash,
            metadata={'width': width, 'height': height, 'file_size': file_size},
        )

        # -- Quality analysis ---------------------------------------------
        with artwork.image.open('rb') as f:
            quality = analyze_quality(f)
        record.quality_metadata = quality
        record.save(update_fields=['quality_metadata'])
        service.log_event(ProvenanceEvent.EVENT_QUALITY_ANALYZED, metadata=quality)

        # -- Enhancement (only if it would actually help) ------------------
        if quality.get('needs_enhancement'):
            with artwork.image.open('rb') as f:
                image_bytes = f.read()
            result = run_enhancement(image_bytes)
            if result.success:
                derivative_hash = hashlib.sha256(result.image_bytes).hexdigest()
                record.enhanced_image.save(
                    f"enh_{artwork.id}_{derivative_hash[:12]}.jpg",
                    ContentFile(result.image_bytes),
                    save=False,
                )
                record.enhancement_method = result.method
                record.enhancement_model = result.model_name
                record.enhancement_model_version = result.model_version
                record.enhancement_scale = result.scale
                record.enhancement_processed_at = timezone.now()
                record.enhancement_source_asset_id = file_hash
                record.enhancement_result_asset_id = derivative_hash
                record.save()
                service.log_event(
                    ProvenanceEvent.EVENT_IMAGE_ENHANCED,
                    source_asset_hash=file_hash,
                    result_asset_hash=derivative_hash,
                    metadata={
                        'method': result.method,
                        'model': result.model_name,
                        'version': result.model_version,
                        'scale': result.scale,
                    },
                )
            else:
                # Graceful fallback: original stays the display image.
                # Not a pipeline failure -- just no derivative generated.
                logger.warning("Enhancement backend failed for artwork %s: %s", artwork_id, result.error)
                service.log_event(
                    ProvenanceEvent.EVENT_METADATA_UPDATED,
                    metadata={'enhancement_attempted': True, 'enhancement_error': result.error},
                )

        # -- Provenance verification pass (currently a no-op stub) --------
        service.finalize_verification()

        record.processing_status = AssetProvenance.PROCESSING_COMPLETED
        record.processing_completed_at = timezone.now()
        record.processing_error = None
        record.save(update_fields=['processing_status', 'processing_completed_at', 'processing_error'])

    except Exception as e:
        logger.exception("Provenance pipeline failed for artwork %s", artwork_id)
        record.processing_status = AssetProvenance.PROCESSING_FAILED
        record.processing_error = str(e)
        record.save(update_fields=['processing_status', 'processing_error'])


def run_provenance_pipeline_async(artwork_id):
    """Fire-and-forget -- the upload request does not wait on this."""
    thread = threading.Thread(target=_run_pipeline_sync, args=(artwork_id,), daemon=True)
    thread.start()

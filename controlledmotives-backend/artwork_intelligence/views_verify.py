"""
artwork_intelligence/views_verify.py

Public, no-login checks a collector can run on a physical artwork.

  GET  /api/verify/tap/?e=<32 hex>&c=<16 hex>        a tap of the artwork's NFC chip
  POST /api/verify/surface/   (image, ref)           a macro photo of the marked area

Answers only show what the ledger already treats as public: the identity card, authenticity status, certificate and a
count of provenance records. Never owner names, prices or private evidence. A failed or unknown check says only that it
failed, so the endpoint cannot be used to find out which chips exist.
"""
import hashlib

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from . import physical
from .models import ArtworkIdentity, Certificate, LedgerEvent
from .models_physical import PhysicalTag, SurfaceFingerprint, VerificationScan

MAX_PHOTO = 8 * 1024 * 1024
PROOF_SALT = 'artwork-tap-proof'
PROOF_MAX_AGE = 15 * 60  # a fresh tap is good for a surface check for 15 minutes


def make_proof(identity, uid, counter):
    return signing.dumps({'i': str(identity.public_id), 'u': uid, 'n': counter}, salt=PROOF_SALT)


def proof_is_valid(token, identity):
    try:
        data = signing.loads(token, salt=PROOF_SALT, max_age=PROOF_MAX_AGE)
    except Exception:  # noqa: BLE001 - bad, expired or tampered all mean no chip proof
        return False
    return data.get('i') == str(identity.public_id)


class TapThrottle(AnonRateThrottle):
    scope = "artwork_verify_tap"
    rate = "60/min"


class SurfaceThrottle(AnonRateThrottle):
    scope = "artwork_verify_surface"
    rate = "10/min"


def _client_hash(request):
    ip = request.META.get("REMOTE_ADDR", "")
    return hashlib.sha256(f"{settings.SECRET_KEY}|scan|{ip}".encode()).hexdigest()[:16]


def _log(request, kind, result, identity=None, tag=None, score=None):
    VerificationScan.objects.create(kind=kind, identity=identity, tag=tag, result=result, score=score,
                                    client_hash=_client_hash(request))


def public_summary(identity):
    art = identity.artwork
    artist = getattr(art, "artist", None)
    cert = Certificate.objects.filter(artwork_id=identity.artwork_id, status="valid").order_by("-version").first()
    head = LedgerEvent.objects.filter(artwork_id=identity.artwork_id).order_by("-seq").first()
    region = identity.surface_fingerprints.filter(is_active=True).values_list("region_note", flat=True).first()
    return {
        "identity_id": str(identity.public_id),
        "title": art.title,
        "artist": ((artist.get_full_name() or artist.username) if artist else "").strip(),
        "authenticity": identity.verification_status,
        "authenticity_label": identity.get_verification_status_display(),
        "independent_attestations": identity.attestations.filter(is_independent=True, revoked_at__isnull=True).count(),
        "possible_duplicate": identity.duplicate_of_id is not None,
        "registered_on": identity.registered_at.date().isoformat(),
        "certificate": ({"verification_id": str(cert.verification_id), "version": cert.version,
                         "issued_on": cert.issued_at.date().isoformat()} if cert else None),
        "provenance_records": LedgerEvent.objects.filter(artwork_id=identity.artwork_id).count(),
        "ledger_head": head.event_hash[:16] if head else None,
        "surface_scan_available": region is not None,
        "surface_scan_region": region,
    }


class PublicView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        add_never_cache_headers(response)
        return response


class VerifyTap(PublicView):
    throttle_classes = [TapThrottle]

    def get(self, request):
        try:
            hit = physical.verify_tap(request.query_params.get("e", ""), request.query_params.get("c", ""))
        except physical.NotConfigured:
            return Response({"result": "unavailable"}, status=503)
        if not hit:
            _log(request, "tap", "invalid")
            return Response({"result": "invalid"})
        uid, counter = hit
        with transaction.atomic():
            tag = PhysicalTag.objects.select_for_update().select_related("identity__artwork__artist").filter(uid=uid).first()
            if tag is None:
                _log(request, "tap", "unknown_tag")
                return Response({"result": "invalid"})
            identity = tag.identity
            if tag.status != PhysicalTag.Status.ACTIVE:
                _log(request, "tap", f"tag_{tag.status}", identity, tag)
                return Response({"result": f"tag_{tag.status}", "tag_status": tag.get_status_display(),
                                 "artwork": public_summary(identity)})
            last = tag.last_counter
            if last is not None and counter < last:
                result = "replay"
            elif last is not None and counter == last:
                result = "already_seen"
            else:
                result = "genuine"
                tag.last_counter, tag.last_seen_at = counter, timezone.now()
                tag.save(update_fields=["last_counter", "last_seen_at"])
            _log(request, "tap", result, identity, tag)
        body = {"result": result, "artwork": public_summary(identity)}
        if result == "genuine":
            body["proof"] = make_proof(identity, uid, counter)
        if result == "already_seen":
            body["note"] = "This exact tap was already checked. Hold your phone to the artwork again for a fresh check."
        if result == "replay":
            body["artwork"] = None
            body["note"] = "This link is older than a tap already seen on this chip, so it may have been copied. Tap the artwork itself."
        return Response(body)


class VerifySurface(PublicView):
    throttle_classes = [SurfaceThrottle]

    def post(self, request):
        ref = request.data.get("ref", "")
        photo = request.FILES.get("image")
        if not photo or photo.size > MAX_PHOTO:
            return Response({"result": "bad_request", "detail": "Send one photo under 8 MB."}, status=400)
        try:
            identity = ArtworkIdentity.objects.select_related("artwork__artist").get(public_id=ref)
        except Exception:  # noqa: BLE001 - a malformed id looks the same as an unknown one
            _log(request, "surface", "unknown_identity")
            return Response({"result": "no_reference"})
        prints = list(SurfaceFingerprint.objects.filter(identity=identity, is_active=True))
        if not prints:
            _log(request, "surface", "no_reference", identity)
            return Response({"result": "no_reference"})
        data = photo.read()
        try:
            score = max(physical.match_score(data, bytes(p.descriptor)) for p in prints)
        except Exception as exc:  # noqa: BLE001 - unreadable images and textureless photos both land here
            _log(request, "surface", "unreadable", identity)
            return Response({"result": "unreadable", "detail": str(exc) if isinstance(exc, ValueError) else
                             "That photo could not be read. Try again with a clear, well-lit close-up."}, status=422)
        outcome = physical.verdict(score)
        chip_ok = proof_is_valid(request.data.get("proof", ""), identity)
        _log(request, "surface", f"{outcome}+chip" if chip_ok else outcome, identity, score=round(score, 3))
        return Response({"result": outcome, "score": round(score, 2), "chip_verified": chip_ok,
                         "combined": physical.combine(chip_ok, outcome), "artwork": public_summary(identity),
                         "caveat": "A surface match is supporting evidence only. It cannot tell the original from a "
                                   "high-quality print of the same area. The NFC chip is the stronger check."})
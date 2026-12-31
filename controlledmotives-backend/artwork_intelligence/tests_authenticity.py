"""
Phase 2 tests: the rules that live in the database schema itself.
Run with:  python manage.py test artwork_intelligence
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone

from profiles.models import Artwork, Post

from .models import (
    ALLOWED_TRANSITIONS, ArtworkIdentity, ChainCheckpoint, ImmutableRecordError, LedgerEvent,
    MarketSale, OwnershipRecord, RiskConfig, VerificationStatus,
)

User = get_user_model()


def make_user(name):
    return User.objects.create_user(
        username=name,
        email=f"{name}@test.controlledmotives.local",
        password="x" * 12,
    )


def make_artwork(artist, title="Tanzanian sunset"):
    return Artwork.objects.create(title=title, artist=artist, price=Decimal("500.00"), image="artworks/x.jpg")


def make_identity(artwork):
    return ArtworkIdentity.objects.create(artwork=artwork, file_sha256="a" * 64)


def make_event(artwork, seq, prev="", event_hash=None, **extra):
    return LedgerEvent.objects.create(
        artwork=artwork, seq=seq, event_type="artwork_registered",
        prev_hash=prev, event_hash=event_hash or f"{seq:064x}", **extra,
    )


class AuthenticityStatusTests(TestCase):
    def setUp(self):
        self.identity = make_identity(make_artwork(make_user("artist")))

    def test_new_identity_starts_unverified_with_a_public_id(self):
        self.assertEqual(self.identity.verification_status, VerificationStatus.UNVERIFIED)
        self.assertIsNotNone(self.identity.public_id)

    def test_cannot_jump_straight_to_independently_verified(self):
        self.assertFalse(self.identity.can_transition_to(VerificationStatus.INDEPENDENTLY_VERIFIED))

    def test_verified_requires_passing_through_review(self):
        self.identity.verification_status = VerificationStatus.UNDER_REVIEW
        self.assertTrue(self.identity.can_transition_to(VerificationStatus.INDEPENDENTLY_VERIFIED))

    def test_revoked_can_only_go_back_to_review(self):
        self.assertEqual(ALLOWED_TRANSITIONS[VerificationStatus.REVOKED], {VerificationStatus.UNDER_REVIEW})

    def test_every_status_has_a_transition_rule(self):
        self.assertEqual(set(ALLOWED_TRANSITIONS), set(VerificationStatus.values))

    def test_artwork_with_identity_cannot_be_deleted(self):
        with self.assertRaises(ProtectedError):
            self.identity.artwork.delete()


class LedgerImmutabilityTests(TestCase):
    def setUp(self):
        self.artwork = make_artwork(make_user("artist"))
        self.event = make_event(self.artwork, 1)

    def test_event_cannot_be_edited(self):
        self.event.payload = {"tampered": True}
        with self.assertRaises(ImmutableRecordError):
            self.event.save()

    def test_event_cannot_be_deleted(self):
        with self.assertRaises(ImmutableRecordError):
            self.event.delete()

    def test_bulk_update_and_delete_are_blocked(self):
        with self.assertRaises(ImmutableRecordError):
            LedgerEvent.objects.all().update(payload={})
        with self.assertRaises(ImmutableRecordError):
            LedgerEvent.objects.all().delete()

    def test_sequence_numbers_cannot_repeat_within_one_artwork(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_event(self.artwork, 1, event_hash="f" * 64)

    def test_same_sequence_number_is_fine_on_a_different_artwork(self):
        other = make_artwork(make_user("artist2"), "Another work")
        make_event(other, 1, event_hash="e" * 64)
        self.assertEqual(LedgerEvent.objects.filter(seq=1).count(), 2)

    def test_checkpoints_are_append_only_too(self):
        cp = ChainCheckpoint.objects.create(
            root_hash="b" * 64, artworks_covered=1, events_covered=1, signature="sig", key_id="k1",
        )
        with self.assertRaises(ImmutableRecordError):
            cp.delete()

    def test_a_correction_points_at_the_event_it_corrects(self):
        fix = make_event(self.artwork, 2, prev=self.event.event_hash, corrects=self.event)
        self.assertEqual(fix.corrects, self.event)
        self.assertEqual(self.event.corrections.count(), 1)

    def test_an_event_that_has_been_corrected_cannot_be_removed(self):
        make_event(self.artwork, 2, prev=self.event.event_hash, corrects=self.event)
        with self.assertRaises(ImmutableRecordError):
            self.event.delete()


class OwnershipRuleTests(TestCase):
    def setUp(self):
        self.artwork = make_artwork(make_user("artist"))
        self.alice, self.bob = make_user("alice"), make_user("bob")

    def _own(self, user, status, closed=False):
        return OwnershipRecord.objects.create(
            artwork=self.artwork, owner=user, owner_ref=f"ref-{user.username}-{status}",
            status=status, acquired_via="primary_sale",
            relinquished_at=timezone.now() if closed else None,
        )

    def test_two_verified_current_owners_of_one_edition_are_rejected(self):
        self._own(self.alice, "verified")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self._own(self.bob, "verified")

    def test_a_pending_claim_can_exist_next_to_the_verified_owner(self):
        self._own(self.alice, "verified")
        self._own(self.bob, "pending")
        self.assertEqual(OwnershipRecord.objects.filter(artwork=self.artwork).count(), 2)

    def test_after_a_transfer_the_old_record_is_closed_and_new_one_allowed(self):
        old = self._own(self.alice, "verified")
        old.relinquished_at = timezone.now()
        old.save()
        self._own(self.bob, "verified")
        self.assertEqual(OwnershipRecord.objects.filter(status="verified", relinquished_at__isnull=True).count(), 1)


class MarketSaleTests(TestCase):
    def setUp(self):
        self.artist, self.buyer = make_user("artist"), make_user("buyer")
        self.artwork = make_artwork(self.artist)

    def _sale(self, ref, source="razorpay"):
        return MarketSale.objects.create(
            source=source, source_ref=ref, artwork=self.artwork, buyer=self.buyer, seller=self.artist,
            amount=Decimal("500"), currency="USD", completed_at=timezone.now(),
        )

    def test_the_same_payment_cannot_be_recorded_twice(self):
        self._sale("pay_123")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self._sale("pay_123")

    def test_same_reference_from_a_different_source_is_a_different_sale(self):
        self._sale("42", source="razorpay")
        self._sale("42", source="wallet_art_sale")
        self.assertEqual(MarketSale.objects.count(), 2)

    def test_sale_can_be_marked_excluded_without_deleting_it(self):
        sale = self._sale("pay_9")
        sale.excluded_from_valuation = True
        sale.exclusion_reason = "Buyer and seller linked"
        sale.save()
        self.assertTrue(MarketSale.objects.get(pk=sale.pk).excluded_from_valuation)

    def test_sale_can_exist_for_a_post_with_no_artwork_link(self):
        post = Post.objects.create(title="Legacy post", content="", user=self.artist)
        sale = MarketSale.objects.create(
            source="wallet_art_sale", source_ref="7", artwork=None, post=post, buyer=self.buyer,
            seller=self.artist, amount=Decimal("1"), currency="ETH", completed_at=timezone.now(),
        )
        self.assertIsNone(sale.artwork)


class RiskConfigTests(TestCase):
    def test_default_weights_add_up_to_100(self):
        self.assertEqual(sum(RiskConfig(name="x").weights.values()), 100)

    def test_only_one_config_can_be_active(self):
        RiskConfig.objects.create(name="v1", is_active=True)
        with self.assertRaises(IntegrityError), transaction.atomic():
            RiskConfig.objects.create(name="v2", is_active=True)

    def test_many_inactive_configs_are_fine(self):
        RiskConfig.objects.create(name="a")
        RiskConfig.objects.create(name="b")
        self.assertEqual(RiskConfig.objects.count(), 2)
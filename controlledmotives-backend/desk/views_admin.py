"""Operator tools: invite people and verify them. Operators are made only from the command line (desk_operator)."""
from datetime import timedelta

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from urllib.parse import urlencode
import logging
logger = logging.getLogger(__name__)
from django.conf import settings
from rest_framework.exceptions import APIException

from profiles.emails import EmailSendError, send_desk_invitation_email

from .models import Invitation, Member, MemberSession
from .security import DeskView, IsVerifiedMember, audit, new_secret, sha256


class IsOperator(BasePermission):
    message = 'Only the operator can do this.'

    def has_permission(self, request, view):
        return bool(getattr(request.user, 'is_operator', False))


class OperatorView(DeskView):
    permission_classes = [IsVerifiedMember, IsOperator]


def _state(i, now):
    if i.redeemed_at:
        return 'used'
    return 'expired' if i.expires_at <= now else 'open'


class Overview(OperatorView):
    def get(self, request):
        now = timezone.now()
        members = Member.objects.order_by('created_at')
        rank = {'pending': 0, 'suspended': 1, 'verified': 2}
        rows = sorted(({'id': str(m.id), 'email': m.email, 'full_name': m.full_name, 'firm': m.firm,
                        'role': m.get_role_display(), 'status': m.status, 'is_operator': m.is_operator,
                        'joined': m.created_at, 'verified_at': m.verified_at} for m in members),
                      key=lambda r: (rank[r['status']], r['joined']), reverse=False)
        invites = [{'id': i.id, 'email': i.email, 'role': i.get_role_display(), 'state': _state(i, now),
                    'created': i.created_at, 'expires_at': i.expires_at}
                   for i in Invitation.objects.order_by('-created_at')[:50]]
        return Response({'members': rows, 'invitations': invites,
                         'roles': [{'value': k, 'label': v} for k, v in Member.ROLE_CHOICES]})

class Invite(OperatorView):

    def post(self, request):
        d = request.data

        email = str(d.get('email', '')).strip().lower()

        try:
            validate_email(email)
        except DjangoValidationError:
            raise ValidationError('Enter a valid email address.')

        role = d.get('role')

        if role not in dict(Member.ROLE_CHOICES):
            raise ValidationError('Choose a role.')

        try:
            days = int(d.get('days', 7))
        except (TypeError, ValueError):
            raise ValidationError('Days must be a number.')

        if not 1 <= days <= 30:
            raise ValidationError(
                'An invitation can last from 1 to 30 days.'
            )

        if Member.objects.filter(email__iexact=email).exists():
            raise ValidationError(
                'That address already has an account.'
            )

        now = timezone.now()

        # Create the invitation and expire any previous unused invitation.
        with transaction.atomic():

            Invitation.objects.filter(
                email__iexact=email,
                redeemed_at__isnull=True,
                expires_at__gt=now
            ).update(expires_at=now)

            code = new_secret()[:24]

            inv = Invitation.objects.create(
                code_hash=sha256(code),
                email=email,
                role=role,
                expires_at=now + timedelta(days=days)
            )

            audit(
                request.user,
                'admin.invite',
                f'{inv.id}:{email}'
            )

        # Build the private registration URL.
        query = urlencode({'code': code})

        invitation_url = (
            f"{settings.FRONTEND_URL.rstrip('/')}/desk?{query}"
        )

        # Send only after the database transaction has committed.
        try:
            send_desk_invitation_email(
                email=email,
                invitation_url=invitation_url,
                days=days
            )

        except EmailSendError:
            # Prevent an invitation that was never delivered from remaining
            # active and inaccessible to the recipient.
            Invitation.objects.filter(
                pk=inv.pk,
                redeemed_at__isnull=True
            ).update(expires_at=timezone.now())

            logger.exception(
                "Advisor Desk invitation email failed for %s",
                email
            )

            raise APIException(
                detail=(
                    'The invitation could not be emailed. '
                    'The invitation has been invalidated. '
                    'Please try again.'
                ),
                code='invitation_email_failed'
            )

        return Response({
            'email': email,
            'role': inv.get_role_display(),
            'expires_at': inv.expires_at,
            'email_sent': True,
            'message': 'Invitation email sent successfully.'
        }, status=201)

class RevokeInvite(OperatorView):
    def post(self, request, pk):
        inv = get_object_or_404(Invitation, pk=pk, redeemed_at__isnull=True)
        inv.expires_at = timezone.now()
        inv.save(update_fields=['expires_at'])
        audit(request.user, 'admin.invite.revoke', inv.id)
        return Response({'ok': True})


class MemberStatus(OperatorView):
    def post(self, request, pk):
        m = get_object_or_404(Member, pk=pk)
        status = request.data.get('status')
        if status not in ('verified', 'suspended'):
            raise ValidationError('Choose verified or suspended.')
        if m.pk == request.user.pk:
            raise ValidationError('You cannot change your own status.')
        m.status = status
        if status == 'verified' and not m.verified_at:
            m.verified_at = timezone.now()
        m.save(update_fields=['status', 'verified_at'])
        if status == 'suspended':
            MemberSession.objects.filter(member=m).delete()      # signed out everywhere, immediately
        audit(request.user, f'admin.member.{status}', m.id)
        return Response({'id': str(m.id), 'status': m.status})
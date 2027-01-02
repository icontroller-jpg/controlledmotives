import base64
import hashlib
import hmac
import re
import secrets
import unicodedata
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import APIException, AuthenticationFailed
from rest_framework.permissions import BasePermission
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from . import config
from .models import AuditEntry, MemberSession

MEMBER_SESSION_HOURS = 12
VIEWER_SESSION_HOURS = 2

WORDS = ('amber anchor apricot archive aspen atlas autumn basalt beacon birch bistre bronze cadence '
         'cameo canvas cedar chalk cinder cipher citron cobalt column copper coral cornice crimson '
         'crystal damask dapple delta dune ebony echo ember enamel fable falcon fennel fjord flint '
         'fresco garnet gesso gilt glacier granite grove harbor hazel heron indigo iris ivory jade '
         'jasper juniper kernel lacquer lagoon lantern larch laurel ledger lichen lilac linen lotus '
         'lumen madder magnolia maple marble meadow mica mosaic myrtle nectar nickel oak ochre olive '
         'onyx opal orchid osprey pallet parchment pearl pewter pigment plinth plum poplar porcelain '
         'quartz quill raven reed relief ripple rosin russet saffron sage sepia sienna silver slate '
         'sonnet spruce stucco sumac tallow teal tempera thistle timber topaz umber velvet verdigris '
         'violet walnut willow zinc').split()


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


def new_secret():
    return secrets.token_urlsafe(32)


def new_passphrase():
    return '-'.join(secrets.choice(WORDS) for _ in range(4)) + f'-{secrets.randbelow(100):02d}'


def link_token(recipient_id, nonce):
    """Derived, so the advisor can re-copy a link while the DB holds only its hash."""
    # SECRET_KEY is only a local-development fallback; see config.problems().
    key = (getattr(settings, 'DESK_LINK_KEY', '') or settings.SECRET_KEY).encode()
    mac = hmac.new(key, f'desk-link:{recipient_id}:{nonce}'.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).decode().rstrip('=')


def artist_key(name):
    plain = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode() or name
    return ' '.join(re.sub(r'[^\w\s]', ' ', plain.casefold()).split())


_CONTACT = re.compile(
    r'([\w.+-]+\s*(@|\[at\]|\(at\)|\bat\b)\s*[\w-]+)|(https?://|www\.)|(\b[\w-]+(\.|\bdot\b)\s*[a-z]{2,}\b)'
    r'|(@\w{3,})|(\+\s*\d[\d\s().-]{6,})|(\d(?:[\s().-]?\d){8,})', re.I)


def has_contact_details(text):
    """Speed bump against accidental de-anonymisation. It is NOT a guarantee: free text can always
    identify someone, so the UI says so."""
    return bool(_CONTACT.search(unicodedata.normalize('NFKC', text or '')))


def audit(member, action, ref=''):
    AuditEntry.objects.create(member=member, action=action, object_ref=str(ref)[:80])


def issue_member_session(member):
    token = new_secret()
    MemberSession.objects.filter(member=member, expires_at__lt=timezone.now()).delete()
    MemberSession.objects.create(member=member, token_hash=sha256(token),
                                 expires_at=timezone.now() + timedelta(hours=MEMBER_SESSION_HOURS))
    return token


class DeskAuthentication(BaseAuthentication):
    """`Authorization: Desk <opaque token>` — unrelated to the social app's JWT."""

    def authenticate(self, request):
        header = request.headers.get('Authorization', '')
        if not header.startswith('Desk '):
            return None
        session = (MemberSession.objects.select_related('member')
                   .filter(token_hash=sha256(header[5:]), expires_at__gt=timezone.now()).first())
        if not session or session.member.status == 'suspended':
            raise AuthenticationFailed('Your session has ended. Please sign in again.')
        return session.member, session

    def authenticate_header(self, request):
        return 'Desk'


class IsMember(BasePermission):
    def has_permission(self, request, view):
        return isinstance(request.auth, MemberSession)


class IsVerifiedMember(IsMember):
    message = 'Your membership is awaiting verification.'

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.status == 'verified'


class _IPThrottle(SimpleRateThrottle):
    def get_cache_key(self, request, view):
        return f'desk:{self.scope}:{self.get_ident(request)}'


class AuthThrottle(_IPThrottle):
    scope, rate = 'auth', '10/min'

    def get_rate(self):
        return self.rate


class UnlockThrottle(_IPThrottle):
    scope, rate = 'unlock', '15/min'

    def get_rate(self):
        return self.rate


class DeskUnavailable(APIException):
    status_code, default_code = 503, 'desk_unconfigured'
    default_detail = 'The private desk is not yet configured on this server.'


class HeavyThrottle(SimpleRateThrottle):
    """Per member or per room session, so it cannot be dodged by changing IP headers."""
    scope, rate = 'heavy', '120/min'

    def get_rate(self):
        return self.rate

    def get_cache_key(self, request, view):
        who = getattr(request.auth, 'pk', None) or self.get_ident(request)
        return f'desk:heavy:{type(request.auth).__name__}:{who}'


class NoStoreMixin:
    def initial(self, request, *args, **kwargs):
        if config.problems():
            raise DeskUnavailable()
        super().initial(request, *args, **kwargs)

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'no-store'
        response['Referrer-Policy'] = 'no-referrer'
        response['X-Robots-Tag'] = 'noindex, nofollow'
        return response


class DeskView(NoStoreMixin, APIView):
    authentication_classes = [DeskAuthentication]
    permission_classes = [IsVerifiedMember]
    throttle_classes = [HeavyThrottle]


class OpenView(NoStoreMixin, APIView):
    authentication_classes = []
    permission_classes = []
    throttle_classes = []

from rest_framework.permissions import BasePermission
from .models import MemberSession


class IsDeskOperatorOrSocialAdmin(BasePermission):
    """
    Allows either:
    - A verified Advisor Desk operator.
    - An authenticated social-platform admin.
    """

    message = 'You do not have permission to manage membership verification.'

    def has_permission(self, request, view):
        # Advisor Desk authentication
        if isinstance(request.auth, MemberSession):
            return (
                request.user.status == 'verified'
                and request.user.is_operator
            )

        # Social platform JWT authentication
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, 'is_staff', False)
        )
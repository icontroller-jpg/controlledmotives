import io
import json
import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient, APITestCase

from .images import private_storage
from .models import (Engagement, Member, Recipient, ViewerSession, ViewingRoom, WhisperPost, WorkImage)
from .security import has_contact_details
from .serializers import unaccounted_years

ROOT = tempfile.mkdtemp()
PASSWORD = 'correct-horse-battery-91'
NDA = 'You agree to keep every work, price and detail in this room strictly confidential.'
API = '/api/desk/'


def photo_with_gps():
    img = Image.new('RGB', (640, 480), (90, 70, 50))
    exif = Image.Exif()
    exif[0x8825] = {1: 'N', 2: (51.0, 30.0, 0.0)}
    exif[0x010F] = 'SecretCameraOwner'
    out = io.BytesIO()
    img.save(out, 'JPEG', exif=exif)
    return SimpleUploadedFile('home.jpg', out.getvalue(), content_type='image/jpeg')


@override_settings(DESK_PRIVATE_ROOT=ROOT, DESK_LINK_KEY='test-only-' * 5, SECURE_SSL_REDIRECT=False)
class DeskCase(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(ROOT, ignore_errors=True)

    def setUp(self):
        cache.clear()

    def member(self, email, status='verified'):
        Member.objects.create(email=email, password=make_password(PASSWORD), full_name=email.split('@')[0],
                              firm=f'Firm of {email}', role='art_advisor', status=status)
        res = APIClient().post(API + 'auth/login/', {'email': email, 'password': PASSWORD}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Desk {res.data["token"]}')
        return client

    def work(self, c, **extra):
        body = {'artist_name': 'Agnès Example', 'title': 'Untitled (Study)', 'year': 1962,
                'medium': 'Oil on canvas', 'price_amount': '1234567', 'internal_notes': 'RESERVE-SECRET',
                'provenance': [{'from_year': 1962, 'to_year': 1970, 'holder': 'The artist'}], **extra}
        res = c.post(API + 'works/', body, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        return res.data

    def room(self, c, work_id, mode='on_request', **extra):
        res = c.post(API + 'rooms/', {'title': 'For review', 'nda_text': NDA, 'days': 7,
                                      'items': [{'work': work_id, 'price_mode': mode}],
                                      'recipients': ['Client A'], **extra}, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        return res.data

    def unlock(self, invite, device='device-1', passphrase=None):
        return APIClient().post(API + 'room/unlock/', {
            'token': invite['link_token'], 'passphrase': passphrase or invite['passphrase'],
            'device': device}, format='json')

    def viewer(self, invite, accept=True, device='device-1'):
        res = self.unlock(invite, device)
        self.assertEqual(res.status_code, 200, res.data)
        v = APIClient()
        v.credentials(HTTP_X_ROOM_SESSION=res.data['session'])
        if accept:
            self.assertEqual(v.post(API + 'room/accept/', {'full_name': 'Jane Client', 'agree': True},
                                    format='json').status_code, 204)
        return v


class AccessTests(DeskCase):
    def test_invitation_is_single_use_email_bound_and_leaves_member_pending(self):
        out = io.StringIO()
        call_command('desk_invite', 'new@firm.test', stdout=out)
        code = out.getvalue().strip().split()[-1]
        body = {'code': code, 'email': 'other@firm.test', 'password': PASSWORD,
                'full_name': 'New Advisor', 'firm': 'Firm'}
        self.assertEqual(APIClient().post(API + 'auth/redeem/', body, format='json').status_code, 400)
        body['email'] = 'new@firm.test'
        res = APIClient().post(API + 'auth/redeem/', body, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data['member']['status'], 'pending')
        self.assertEqual(APIClient().post(API + 'auth/redeem/', body, format='json').status_code, 400)
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f'Desk {res.data["token"]}')
        for path in ('works/', 'rooms/', 'whispers/', 'today/'):
            self.assertEqual(c.get(API + path).status_code, 403, path)

    def test_members_are_not_social_accounts(self):
        self.member('a@firm.test')
        self.assertEqual(get_user_model().objects.count(), 0)

    def test_anonymous_and_social_tokens_are_refused(self):
        self.assertEqual(APIClient().get(API + 'works/').status_code, 401)
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION='Bearer abc.def.ghi')
        self.assertEqual(c.get(API + 'works/').status_code, 401)

    def test_login_locks_after_five_failures(self):
        self.member('a@firm.test')
        for _ in range(5):
            APIClient().post(API + 'auth/login/', {'email': 'a@firm.test', 'password': 'x'}, format='json')
        res = APIClient().post(API + 'auth/login/', {'email': 'a@firm.test', 'password': PASSWORD},
                               format='json')
        self.assertEqual(res.status_code, 400)

    def test_one_advisor_cannot_reach_anothers_objects(self):
        a, b = self.member('a@firm.test'), self.member('b@firm.test')
        w = self.work(a)
        a.post(API + f'works/{w["id"]}/images/', {'image': photo_with_gps()}, format='multipart')
        image = WorkImage.objects.get()
        r = self.room(a, w['id'])
        rid = r['invites'][0]['id']
        for method, path in [('get', f'works/{w["id"]}/'), ('patch', f'works/{w["id"]}/'),
                             ('delete', f'works/{w["id"]}/'), ('post', f'works/{w["id"]}/dossier/'),
                             ('get', f'images/{image.id}/'), ('delete', f'images/{image.id}/'),
                             ('get', f'rooms/{r["id"]}/'), ('post', f'rooms/{r["id"]}/revoke/'),
                             ('post', f'recipients/{rid}/reset/')]:
            self.assertEqual(getattr(b, method)(API + path).status_code, 404, path)
        res = b.post(API + 'rooms/', {'title': 'x', 'nda_text': NDA, 'items': [{'work': w['id']}],
                                      'recipients': ['x']}, format='json')
        self.assertEqual(res.status_code, 400)


class RoomTests(DeskCase):
    def setUp(self):
        super().setUp()
        self.a = self.member('a@firm.test')
        self.w = self.work(self.a)
        res = self.a.post(API + f'works/{self.w["id"]}/images/', {'image': photo_with_gps()},
                          format='multipart')
        self.assertEqual(res.status_code, 201, res.data)

    def test_upload_strips_exif(self):
        with private_storage().open(WorkImage.objects.get().path, 'rb') as fh:
            raw = fh.read()
        self.assertNotIn(b'SecretCameraOwner', raw)
        self.assertEqual(len(Image.open(io.BytesIO(raw)).getexif()), 0)

    def test_nothing_is_shown_before_terms_are_accepted(self):
        invite = self.room(self.a, self.w['id'])['invites'][0]
        v = self.viewer(invite, accept=False)
        self.assertEqual(v.get(API + 'room/content/').status_code, 403)
        self.assertEqual(v.get(API + f'room/images/{WorkImage.objects.get().id}/').status_code, 403)
        self.assertNotIn('Agn', json.dumps(self.unlock(invite).data))

    def test_client_payload_never_contains_inventory_price_or_internal_notes(self):
        for mode, expected in [('on_request', 'Price on request'), ('hidden', None)]:
            v = self.viewer(self.room(self.a, self.w['id'], mode)['invites'][0])
            res = v.get(API + 'room/content/')
            blob = json.dumps(res.data, default=str)
            self.assertNotIn('RESERVE-SECRET', blob)
            self.assertNotIn('1234567', blob.replace(',', ''))
            self.assertEqual(res.data['works'][0]['price'], expected)
            self.assertEqual(res['Cache-Control'], 'no-store')

    def test_room_specific_price_and_pdf(self):
        res = self.a.post(API + 'rooms/', {
            'title': 't', 'nda_text': NDA, 'recipients': ['A'],
            'items': [{'work': self.w['id'], 'price_mode': 'shown', 'price_amount': '900000',
                       'price_currency': 'eur'}]}, format='json')
        v = self.viewer(res.data['invites'][0])
        content = v.get(API + 'room/content/').data
        self.assertEqual(content['works'][0]['price'], 'EUR 900,000')
        pdf = v.post(API + 'room/dossier/', {'item': content['works'][0]['item']}, format='json')
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b'%PDF'))
        own = self.a.post(API + f'works/{self.w["id"]}/dossier/', {'prepared_for': '<b>&'}, format='json')
        self.assertTrue(own.content.startswith(b'%PDF'))

    def test_dossier_can_be_disabled(self):
        v = self.viewer(self.room(self.a, self.w['id'], allow_dossier=False)['invites'][0])
        item = v.get(API + 'room/content/').data['works'][0]['item']
        self.assertEqual(v.post(API + 'room/dossier/', {'item': item}, format='json').status_code, 403)

    def test_session_cannot_fetch_images_outside_its_room(self):
        other = self.work(self.a, title='Not shared')
        self.a.post(API + f'works/{other["id"]}/images/', {'image': photo_with_gps()}, format='multipart')
        hidden = WorkImage.objects.get(work_id=other['id'])
        v = self.viewer(self.room(self.a, self.w['id'])['invites'][0])
        self.assertEqual(v.get(API + f'room/images/{hidden.id}/').status_code, 404)
        shared = WorkImage.objects.get(work_id=self.w['id'])
        self.assertEqual(v.get(API + f'room/images/{shared.id}/').status_code, 200)

    def test_revoke_expiry_suspension_and_reset_end_access_immediately(self):
        def revoke_room(r):
            self.a.post(API + f'rooms/{r["id"]}/revoke/')

        def expire(r):
            ViewingRoom.objects.filter(pk=r['id']).update(expires_at=timezone.now())

        def revoke_person(r):
            self.a.post(API + f'recipients/{r["invites"][0]["id"]}/revoke/')

        def reset(r):
            self.a.post(API + f'recipients/{r["invites"][0]["id"]}/reset/')

        def suspend(r):
            Member.objects.update(status='suspended')

        for end in (revoke_room, expire, revoke_person, reset, suspend):
            r = self.room(self.a, self.w['id'])
            v = self.viewer(r['invites'][0])
            self.assertEqual(v.get(API + 'room/content/').status_code, 200)
            end(r)
            self.assertEqual(v.get(API + 'room/content/').status_code, 401, end.__name__)
            self.assertNotEqual(self.unlock(r['invites'][0]).status_code, 200, end.__name__)

    def test_wrong_passphrases_lock_the_link(self):
        invite = self.room(self.a, self.w['id'])['invites'][0]
        for _ in range(5):
            self.assertEqual(self.unlock(invite, passphrase='nope').status_code, 403)
        self.assertEqual(self.unlock(invite).status_code, 403)

    def test_raw_link_and_passphrase_are_not_stored(self):
        invite = self.room(self.a, self.w['id'])['invites'][0]
        row = Recipient.objects.values().get()
        self.assertNotIn(invite['link_token'], str(row))
        self.assertNotIn(invite['passphrase'], str(row))

    def test_viewing_time_is_measured_by_the_server_and_second_browser_is_flagged(self):
        r = self.room(self.a, self.w['id'])
        v = self.viewer(r['invites'][0])
        item = v.get(API + 'room/content/').data['works'][0]['item']
        v.post(API + 'room/beat/', {'item': item, 'seconds': 99999}, format='json')
        ViewerSession.objects.update(last_beat_at=timezone.now() - timedelta(seconds=12))
        v.post(API + 'room/beat/', {'item': item}, format='json')
        ViewerSession.objects.update(last_beat_at=timezone.now() - timedelta(hours=1))  # idle: ignored
        v.post(API + 'room/beat/', {'item': item}, format='json')
        self.viewer(r['invites'][0], device='device-2')
        v.post(API + 'room/enquire/', {'item': item, 'message': 'Is a viewing possible?'}, format='json')
        stats = self.a.get(API + f'rooms/{r["id"]}/').data['recipients'][0]
        self.assertTrue(11 <= stats['total_seconds'] <= 13, stats['total_seconds'])
        self.assertEqual((stats['opens'], stats['browsers']), (2, 2))
        today = self.a.get(API + 'today/').data['attention']
        self.assertEqual(today[0]['kind'], 'enquiry')
        self.assertIn('forward', [t['kind'] for t in today])
        self.a.post(API + f'enquiries/{stats["enquiries"][0]["id"]}/handled/')
        self.assertNotIn('enquiry', [t['kind'] for t in self.a.get(API + 'today/').data['attention']])
        self.assertTrue(Engagement.objects.filter(kind='nda').exists())


class WhisperTests(DeskCase):
    def post_whisper(self, c, kind='wtb', **extra):
        return c.post(API + 'whispers/', {'kind': kind, 'artist_name': 'Agnès Example',
                                          'category': 'painting', 'band': 'b3', **extra}, format='json')

    def test_identity_hidden_until_accepted(self):
        a, b = self.member('alice@firm.test'), self.member('bruno@firm.test')
        post = self.post_whisper(a).data
        self.post_whisper(b, 'ats', artist_name='agnes  example')
        board = b.get(API + 'whispers/').data
        self.assertEqual(len(board['mine'][0]['matches']), 1)
        self.assertNotIn('alice', json.dumps(board, default=str).lower())
        self.assertEqual(b.post(API + f'whispers/{post["id"]}/intro/', {'message': 'A client of mine.'},
                                format='json').status_code, 201)
        mine = a.get(API + 'whispers/').data['mine'][0]
        self.assertIsNone(mine['intros'][0]['counterparty'])
        self.assertNotIn('bruno', json.dumps(mine, default=str).lower())
        a.post(API + f'intros/{mine["intros"][0]["id"]}/accept/')
        self.assertEqual(a.get(API + 'whispers/').data['mine'][0]['intros'][0]['counterparty']['email'],
                         'bruno@firm.test')
        self.assertEqual(b.get(API + 'whispers/').data['connections'][0]['counterparty']['email'],
                         'alice@firm.test')

    def test_only_the_author_decides_and_contact_details_are_rejected(self):
        a, b, c = (self.member(f'{n}@firm.test') for n in 'abc')
        post = self.post_whisper(a).data
        b.post(API + f'whispers/{post["id"]}/intro/', {'message': 'Relevant.'}, format='json')
        intro = a.get(API + 'whispers/').data['mine'][0]['intros'][0]['id']
        for other in (b, c):
            self.assertEqual(other.post(API + f'intros/{intro}/accept/').status_code, 404)
        self.assertEqual(self.post_whisper(a, note='call +44 20 7946 0958').status_code, 400)
        self.assertEqual(self.post_whisper(a, note='me@house.com').status_code, 400)
        self.assertFalse(has_contact_details('Works from 1958 to 1962, 120 x 90 cm'))
        self.assertEqual(WhisperPost.objects.count(), 1)


class ConfigTests(DeskCase):
    @override_settings(DESK_LINK_KEY='', DEBUG=False)
    def test_unconfigured_desk_refuses_to_serve(self):
        self.assertEqual(APIClient().post(API + 'auth/login/', {}, format='json').status_code, 503)


class ProvenanceGapTests(DeskCase):
    def test_gaps(self):
        gaps = unaccounted_years(1920, [{'from_year': 1920, 'to_year': 1932},
                                        {'from_year': 1951, 'to_year': None}])
        self.assertEqual(gaps, [{'from_year': 1932, 'to_year': 1951}])


class HardeningTests(DeskCase):
    def test_identity_is_not_self_editable_and_contact_filter_is_stronger(self):
        c = self.member('a@firm.test')
        res = c.patch(API + 'me/', {'full_name': 'Famous Dealer', 'firm': 'Famous Gallery',
                                    'brand_name': 'Mine'}, format='json')
        self.assertEqual(Member.objects.get().full_name, 'a')
        self.assertEqual(res.data['brand_name'], 'Mine')
        for text in ('ask at lehmann.de', 'jdoe at gmail dot com', 'galerie-x.ch', 'name＠site.com'):
            self.assertTrue(has_contact_details(text), text)

    def test_accept_is_idempotent_and_junk_bodies_do_not_500(self):
        a = self.member('a@firm.test')
        w = self.work(a)
        invite = self.room(a, w['id'])['invites'][0]
        v = self.viewer(invite)
        v.post(API + 'room/accept/', {'full_name': 'Jane Client', 'agree': True}, format='json')
        self.assertEqual(Engagement.objects.filter(kind='nda').count(), 1)
        for path in ('auth/login/', 'room/unlock/'):
            self.assertLess(APIClient().post(API + path, [1, 2], format='json').status_code, 500)
        self.assertEqual(v.post(API + 'room/enquire/', {'item': 10 ** 30}, format='json').status_code, 400)
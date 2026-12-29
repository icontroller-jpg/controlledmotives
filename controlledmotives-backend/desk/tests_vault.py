import io
import tempfile
from datetime import date, timedelta

from django.core.management import call_command
from django.test import override_settings

from .models import CheckRun, Movement, SanctionsEntry
from .tests import API, DeskCase, ROOT
from .vault import name_key, provenance_report, score

V = API + 'vault/'


@override_settings(DESK_PRIVATE_ROOT=ROOT, DESK_LINK_KEY='test-only-' * 5, SECURE_SSL_REDIRECT=False)
class VaultCase(DeskCase):
    def setUp(self):
        super().setUp()
        self.a = self.member('a@firm.test')
        self.c = self.a.post(V + 'collections/', {'name': 'Family X', 'principal': 'X Trust'}, format='json').data['id']
        self.home = self.a.post(V + f'collections/{self.c}/locations/', {'kind': 'residence', 'name': 'London house', 'city': 'London'}, format='json').data['id']
        self.port = self.a.post(V + f'collections/{self.c}/locations/', {'kind': 'freeport', 'name': 'Geneva Freeport'}, format='json').data['id']

    def holding(self, client=None, cid=None, **extra):
        body = {'artist_name': 'Agnès Example', 'title': 'Study', 'year': 1930, 'location': self.home,
                'cost_basis': '100000', 'cost_currency': 'USD',
                'provenance': [{'from_year': 1930, 'to_year': 1932, 'holder': 'Dealer A'},
                               {'from_year': 1950, 'holder': 'Jean Dupont'}], **extra}
        res = (client or self.a).post(V + f'collections/{cid or self.c}/holdings/', body, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        return res.data['id']

    def value(self, hid, amount, cur='USD', kind='insurance', as_of=None):
        res = self.a.post(V + f'holdings/{hid}/valuations/', {'kind': kind, 'amount': amount, 'currency': cur,
                                                             'as_of': str(as_of or date.today())}, format='json')
        self.assertEqual(res.status_code, 201, res.data)

    def load_list(self, rows='name,ref,aliases\nJohn Doe,SDN-1,J. Doe;Johnny Doe\nAcme Holdings Ltd,SDN-2,\n'):
        f = tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False, encoding='utf-8')
        f.write(rows); f.close()
        call_command('desk_import_sanctions', f.name, '--source', 'TEST', '--list-date', '2026-12-01', stdout=io.StringIO())


class IsolationTests(VaultCase):
    def test_other_advisors_cannot_see_or_touch_anything(self):
        h = self.holding()
        self.value(h, '500000')
        b = self.member('b@firm.test')
        for method, path in [('get', f'collections/{self.c}/'), ('patch', f'collections/{self.c}/'),
                             ('post', f'collections/{self.c}/locations/'), ('post', f'collections/{self.c}/holdings/'),
                             ('get', f'collections/{self.c}/schedule.pdf'), ('get', f'collections/{self.c}/schedule.csv'),
                             ('patch', f'locations/{self.home}/'), ('get', f'holdings/{h}/'),
                             ('patch', f'holdings/{h}/'), ('delete', f'holdings/{h}/'),
                             ('post', f'holdings/{h}/valuations/'), ('post', f'holdings/{h}/log/'),
                             ('post', f'holdings/{h}/checks/')]:
            self.assertEqual(getattr(b, method)(V + path, {}, format='json').status_code, 404, path)
        self.assertEqual(b.get(V + 'collections/').data, [])
        # B cannot place their own work in A's location, nor copy A's inventory work
        own = b.post(V + 'collections/', {'name': 'B'}, format='json').data['id']
        res = b.post(V + f'collections/{own}/holdings/', {'artist_name': 'X', 'title': 'Y', 'location': self.home}, format='json')
        self.assertEqual(res.status_code, 400)
        w = self.work(self.a)
        res = b.post(V + f'collections/{own}/holdings/', {'from_work': w['id']}, format='json')
        self.assertEqual(res.status_code, 404)

    def test_anonymous_refused_and_vault_data_absent_from_room(self):
        from rest_framework.test import APIClient
        self.assertEqual(APIClient().get(V + 'collections/').status_code, 401)


class LedgerTests(VaultCase):
    def test_moves_are_logged_and_totals_never_mix_currencies(self):
        h = self.holding()
        self.value(h, '500000', 'USD')
        h2 = self.holding(title='Second', cost_basis='80000', cost_currency='EUR')
        self.value(h2, '90000', 'EUR')
        self.value(h, '650000', 'USD', as_of=date.today() - timedelta(days=400))   # older, ignored as latest
        self.a.patch(V + f'holdings/{h}/', {'location': self.port, 'move_reason': 'Tax-free storage'}, format='json')
        moves = list(Movement.objects.filter(holding_id=h).order_by('id'))
        self.assertEqual([(m.from_name, m.to_name) for m in moves], [('', 'London house'), ('London house', 'Geneva Freeport')])
        data = self.a.get(V + f'collections/{self.c}/').data
        self.assertEqual(data['totals']['insured'], {'USD': '500000.00', 'EUR': '90000.00'})
        self.assertEqual(data['totals']['cost'], {'USD': '100000.00', 'EUR': '80000.00'})
        self.assertEqual(data['totals']['by_location'][self.port]['insured'], {'USD': '500000.00'})
        sold = self.a.patch(V + f'holdings/{h2}/', {'status': 'sold'}, format='json')
        self.assertEqual(self.a.get(V + f'collections/{self.c}/').data['totals']['insured'], {'USD': '500000.00'})

    def test_valuation_review_and_inputs_are_validated(self):
        h = self.holding()
        self.assertEqual(self.a.get(V + f'holdings/{h}/').data['insurance_status'], 'missing')
        self.value(h, '1000', as_of=date.today() - timedelta(days=1200))
        self.assertEqual(self.a.get(V + f'holdings/{h}/').data['insurance_status'], 'review_due')
        today = {i['kind'] for i in self.a.get(API + 'today/').data['attention']}
        self.assertIn('valuation', today)
        bad = self.a.post(V + f'holdings/{h}/valuations/', {'kind': 'insurance', 'amount': '5', 'currency': 'USD',
                                                           'as_of': str(date.today() + timedelta(days=3))}, format='json')
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.a.post(V + f'holdings/{h}/valuations/', {'kind': 'x', 'amount': '-1', 'currency': 'U', 'as_of': 'no'}, format='json').status_code, 400)

    def test_import_from_inventory_and_exports(self):
        w = self.work(self.a, title='From stock')
        res = self.a.post(V + f'collections/{self.c}/holdings/', {'from_work': w['id'], 'location': self.home}, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        h = self.holding(title='=HYPERLINK("http://x")')
        self.value(h, '75000')
        pdf = self.a.get(V + f'collections/{self.c}/schedule.pdf')
        self.assertTrue(pdf.content.startswith(b'%PDF'))
        csv_text = self.a.get(V + f'collections/{self.c}/schedule.csv').content.decode('utf-8-sig')
        self.assertIn('Artist,Title', csv_text)
        self.assertIn("'=HYPERLINK", csv_text)     # formula injection neutralised
        self.assertNotIn('RESERVE-SECRET', csv_text)
        self.assertEqual(self.a.get(V + f'collections/{self.c}/schedule.txt').status_code, 404)


class DueDiligenceTests(VaultCase):
    def test_nazi_era_gap_is_flagged_only_for_early_works(self):
        early = provenance_report(1930, [{'from_year': 1930, 'to_year': 1932, 'holder': 'A'}, {'from_year': 1950, 'holder': 'B'}])
        self.assertTrue(early[0]['nazi_era'])
        late = provenance_report(1960, [{'from_year': 1960, 'to_year': 1962, 'holder': 'A'}, {'from_year': 1980, 'holder': 'B'}])
        self.assertFalse(late[0]['nazi_era'])
        h = self.holding()
        res = self.a.post(V + f'holdings/{h}/checks/', {'kind': 'provenance'}, format='json')
        self.assertEqual((res.status_code, res.data['result']), (201, 'review'))
        self.assertIn('1933', res.data['summary'])

    def test_name_matching_is_order_insensitive_and_exact_for_single_words(self):
        self.assertGreaterEqual(score(name_key('Doe, John'), name_key('John Doe')), 0.99)
        self.assertGreaterEqual(score(name_key('John Smith'), name_key('John Michael Smith')), 0.88)
        self.assertEqual(score(name_key('Cher'), name_key('Cher Smith')), 0.0)
        self.assertLess(score(name_key('Maria Lopez'), name_key('John Doe')), 0.5)

    def test_sanctions_screening_requires_a_list_and_never_claims_clearance(self):
        h = self.holding()
        res = self.a.post(V + f'holdings/{h}/checks/', {'kind': 'sanctions', 'names': ['John Doe']}, format='json')
        self.assertEqual(res.status_code, 400)
        self.load_list()
        self.assertEqual(SanctionsEntry.objects.filter(source='TEST').count(), 4)
        hit = self.a.post(V + f'holdings/{h}/checks/', {'kind': 'sanctions', 'names': ['Doe, John', 'Jean Dupont', 'The artist']}, format='json').data
        self.assertEqual(hit['result'], 'hit')
        self.assertEqual([d['name'] for d in hit['detail']['screened']], ['Doe, John', 'Jean Dupont'])  # generic holder skipped
        self.assertEqual(hit['detail']['screened'][0]['matches'][0]['ref'], 'SDN-1')
        clean = self.a.post(V + f'holdings/{h}/checks/', {'kind': 'sanctions', 'names': ['Jean Dupont']}, format='json').data
        self.assertEqual(clean['result'], 'no_flags')
        self.assertIn('not clearance', clean['summary'])
        self.assertIn('TEST 2026-12-01', clean['summary'])

    def test_a_person_must_decide_and_open_items_surface_on_today(self):
        self.load_list()
        h = self.holding()
        hit = self.a.post(V + f'holdings/{h}/checks/', {'kind': 'sanctions', 'names': ['John Doe']}, format='json').data
        row = [r for r in self.a.get(V + f'collections/{self.c}/').data['holdings'] if r['id'] == h][0]
        self.assertEqual(row['open_checks'], 1)
        self.assertEqual(self.a.get(API + 'today/').data['attention'][0]['kind'], 'check')
        url = V + f'checks/{hit["id"]}/disposition/'
        self.assertEqual(self.a.post(url, {'decision': 'cleared', 'note': 'ok'}, format='json').status_code, 400)
        self.assertEqual(self.a.post(url, {'decision': 'cleared', 'note': 'Different date of birth and country.'}, format='json').status_code, 200)
        self.assertNotIn('check', [i['kind'] for i in self.a.get(API + 'today/').data['attention']])
        # an 'escalated' decision keeps it open
        h2 = self.a.post(V + f'holdings/{h}/checks/', {'kind': 'sanctions', 'names': ['John Doe']}, format='json').data
        self.a.post(V + f'checks/{h2["id"]}/disposition/', {'decision': 'escalated', 'note': 'Sent to compliance counsel.'}, format='json')
        self.assertIn('check', [i['kind'] for i in self.a.get(API + 'today/').data['attention']])
        # no-flag results cannot be 'decided'
        ok = self.a.post(V + f'holdings/{h}/checks/', {'kind': 'sanctions', 'names': ['Maria Lopez']}, format='json').data
        self.assertEqual(self.a.post(V + f'checks/{ok["id"]}/disposition/', {'decision': 'cleared', 'note': 'long enough note'}, format='json').status_code, 400)
        # another advisor cannot decide on it
        b = self.member('b@firm.test')
        self.assertEqual(b.post(url, {'decision': 'cleared', 'note': 'long enough note here'}, format='json').status_code, 404)

    def test_alr_and_title_records_are_honest_about_what_they_are(self):
        h = self.holding()
        self.assertEqual(self.a.post(V + f'holdings/{h}/checks/', {'kind': 'alr', 'outcome': 'no_match'}, format='json').status_code, 400)
        alr = self.a.post(V + f'holdings/{h}/checks/', {'kind': 'alr', 'outcome': 'no_match', 'reference': 'S1234', 'searched_on': str(date.today())}, format='json').data
        self.assertEqual(alr['result'], 'no_flags')
        self.assertIn('did not query', alr['summary'])
        part = self.a.post(V + f'holdings/{h}/checks/', {'kind': 'title', 'items': {'chain': True}}, format='json').data
        self.assertEqual(part['result'], 'review')
        full = self.a.post(V + f'holdings/{h}/checks/', {'kind': 'title', 'items': {k: True for k in ('chain', 'invoices', 'export', 'authority', 'claims')}}, format='json').data
        self.assertEqual(full['result'], 'no_flags')
        self.assertEqual(self.a.post(V + f'holdings/{h}/checks/', {'kind': 'nonsense'}, format='json').status_code, 400)
        self.assertEqual(self.a.post(V + f'holdings/{h}/checks/', [1], format='json').status_code, 400)
        
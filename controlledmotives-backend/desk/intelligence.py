"""Artwork Intelligence for the platform collection.

Reads the existing `artwork_intelligence` app (identity and authenticity, certificates, ledger, completed sales,
valuations, disputes, alerts) and summarises it per artwork. It only reads; it never writes there. If that app is not
installed the summary is simply empty, so the collection keeps working.

What is shown is deliberately cautious: facts and their source, never an invented price. Risk alerts are not proof of
anything, so advisors only see that something is "under review"; the score and reasons go to operators.
"""
from django.apps import apps
from django.db.models import Count, Max, Q

OPEN_DISPUTE = ('open', 'investigating')
CLOSED_ALERT = ('resolved_no_issue', 'dismissed')


def _model(name):
    try:
        return apps.get_model('artwork_intelligence', name)
    except LookupError:
        return None


def installed():
    return _model('ArtworkIdentity') is not None


def _empty():
    return {'registered': False, 'authenticity': None, 'authenticity_label': 'Not registered', 'independent_attestations': 0,
            'evidence_files': 0, 'possible_duplicate': False, 'certificate': None, 'provenance_events': 0,
            'completed_sales': 0, 'last_sale': None, 'valuation': None, 'open_disputes': 0, 'under_review': False}


def summaries(artwork_ids, operator=False):
    """{artwork_id: summary}. A fixed number of queries however many artworks are asked about."""
    ids = list(artwork_ids)
    out = {i: _empty() for i in ids}
    Identity = _model('ArtworkIdentity')
    if Identity is None or not ids:
        return out

    for idn in Identity.objects.filter(artwork_id__in=ids).annotate(
            indep=Count('attestations', filter=Q(attestations__is_independent=True, attestations__revoked_at__isnull=True), distinct=True),
            files=Count('evidence_files', distinct=True)):
        s = out[idn.artwork_id]
        s.update(registered=True, authenticity=idn.verification_status,
                 authenticity_label=idn.get_verification_status_display(), independent_attestations=idn.indep,
                 evidence_files=idn.files, possible_duplicate=idn.duplicate_of_id is not None)

    Cert = _model('Certificate')
    if Cert:
        for c in Cert.objects.filter(artwork_id__in=ids, status='valid').order_by('artwork_id', '-version'):
            if out[c.artwork_id]['certificate'] is None:
                out[c.artwork_id]['certificate'] = {'version': c.version, 'verification_id': str(c.verification_id),
                                                    'issued_at': c.issued_at.date().isoformat()}

    Ledger = _model('LedgerEvent')
    if Ledger:
        for r in Ledger.objects.filter(artwork_id__in=ids).values('artwork_id').annotate(n=Count('id')):
            out[r['artwork_id']]['provenance_events'] = r['n']

    Sale = _model('MarketSale')
    if Sale:
        sales = Sale.objects.filter(artwork_id__in=ids, status='completed', excluded_from_valuation=False).order_by('artwork_id', '-completed_at')
        for x in sales:
            s = out[x.artwork_id]
            s['completed_sales'] += 1
            if s['last_sale'] is None:
                s['last_sale'] = {'amount': str(x.amount_usd) if x.amount_usd is not None else None,
                                  'currency': 'USD' if x.amount_usd is not None else x.currency,
                                  'date': x.completed_at.date().isoformat()}

    Val = _model('ValuationRecord')
    if Val:
        for v in Val.objects.filter(artwork_id__in=ids, kind__in=('estimate', 'appraisal'), is_suspicious=False).exclude(
                confidence='insufficient').order_by('artwork_id', '-valued_at'):
            s = out[v.artwork_id]
            if s['valuation'] is None and v.amount_low is not None:
                s['valuation'] = {'kind': v.get_kind_display(), 'low': str(v.amount_low), 'high': str(v.amount_high or v.amount_low),
                                  'currency': v.currency, 'confidence': v.confidence or 'low', 'as_of': v.valued_at.date().isoformat()}

    Dispute = _model('Dispute')
    if Dispute:
        for r in Dispute.objects.filter(artwork_id__in=ids, status__in=OPEN_DISPUTE).values('artwork_id').annotate(n=Count('id')):
            out[r['artwork_id']]['open_disputes'] = r['n']

    Alert = _model('MarketAlert')
    if Alert:
        open_alerts = Alert.objects.filter(artwork_id__in=ids).exclude(status__in=CLOSED_ALERT)
        for a in open_alerts.order_by('artwork_id', '-risk_score'):
            s = out[a.artwork_id]
            s['under_review'] = True
            if operator and 'alert' not in s:
                s['alert'] = {'score': a.risk_score, 'classification': a.classification, 'status': a.status,
                              'reasons': [r.get('explanation', r.get('code', '')) for r in (a.reasons or [])][:4]}
    return out
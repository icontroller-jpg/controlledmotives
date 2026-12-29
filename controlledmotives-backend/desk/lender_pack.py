"""Lender information pack: a consent-gated summary of selected works for a prospective lender.

It copies what the advisor already recorded in the vault. It does not value anything, verify anything, or suggest
a loan amount. Private notes are never included; cost basis only when the advisor asks for it.
"""
import csv
import hashlib
import io
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .dossier import _fonts
from .vault import REVIEW_DAYS, latest, provenance_report

VALUE_KINDS = [('insurance', 'Insurance value'), ('appraisal', 'Appraisal'), ('market', 'Market value'),
               ('auction_estimate', 'Auction estimate')]
CHECK_KINDS = [('provenance', 'Provenance gaps'), ('sanctions', 'Sanctions name screening'),
               ('alr', 'Art Loss Register search'), ('title', 'Title review checklist')]
DISCLAIMER = ('This pack repeats information recorded by the advisor from documents such as insurer schedules, '
              'appraisals and condition reports. The platform has not verified it. It is not a valuation, a '
              'certificate of title, a provenance or authenticity opinion, a sanctions clearance or advice on '
              'lending. The lender should rely on its own appraisal, title and compliance checks.')


def _money(v):
    return f'{v.currency} {v.amount:,.0f}'


def _years(e):
    a, b = e.get('from_year'), e.get('to_year')
    return f'{a}–{b}' if a and b else (f'from {a}' if a else (f'to {b}' if b else 'undated'))


def gather(holdings, include_cost=False, today=None):
    """Plain dicts, one per work. This is the single source for the PDF, the CSV and the content hash."""
    today = today or timezone.now().date()
    out = []
    for h in sorted(holdings, key=lambda x: (x.artist_name.lower(), x.title.lower())):
        vals = list(h.valuations.all())
        values = {}
        for kind, label in VALUE_KINDS:
            v = latest(vals, kind)
            if v:
                values[kind] = {'label': label, 'text': _money(v), 'currency': v.currency, 'amount': v.amount,
                                'as_of': v.as_of, 'by': v.appraiser,
                                'old': (today - v.as_of).days > REVIEW_DAYS}
        checks = []
        for kind, label in CHECK_KINDS:
            runs = [c for c in h.checks.all() if c.kind == kind]
            c = max(runs, key=lambda x: (x.run_at, x.id), default=None)
            if not c:
                checks.append({'label': label, 'state': 'Not run'})
                continue
            if c.result == 'no_flags':
                state = 'No flags raised'
            elif c.disposition:
                state = f'{c.get_result_display()}; advisor decision: {c.get_disposition_display()}'
            else:
                state = f'{c.get_result_display()}; OPEN, not yet reviewed'
            checks.append({'label': label, 'state': state, 'on': c.run_at.date(), 'ref': c.reference,
                           'open': c.is_open})
        gaps = provenance_report(h.year, h.provenance or [])
        log = [e for e in h.log.all()]
        inspections = [e for e in log if e.kind == 'inspection']
        events = [e for e in log if e.kind in ('damage', 'restoration')]
        loc = h.location
        row = {
            'artist': h.artist_name, 'title': h.title, 'year': h.year or '', 'medium': h.medium,
            'dimensions': h.dimensions, 'edition': h.edition, 'status': h.get_status_display(),
            'location': ', '.join(x for x in (loc.name, loc.city, loc.country) if x) if loc else 'Not recorded',
            'custodian': loc.custodian if loc else '',
            'values': values,
            'provenance': [{'years': _years(e), 'holder': e.get('holder', ''), 'note': e.get('note', '')}
                           for e in (h.provenance or [])],
            'gaps': [{'years': f"{g['from_year']}–{g['to_year']}", 'nazi_era': g['nazi_era']} for g in gaps],
            'acquired': ' from '.join(x for x in (str(h.acquired_on or ''), h.acquired_from) if x),
            'checks': checks,
            'last_inspection': max((e.on for e in inspections), default=None),
            'events': [{'on': e.on, 'kind': e.get_kind_display(), 'summary': e.summary[:400]} for e in events[:6]],
        }
        if include_cost and h.cost_basis is not None:
            row['cost'] = f'{h.cost_currency} {h.cost_basis:,.0f}'
        out.append(row)
    return out


def content_hash(rows):
    """Fingerprint of exactly what was shared, so the audit trail can say which version went out."""
    digest = hashlib.sha256(repr(rows).encode('utf-8')).hexdigest()
    return digest


def _safe(v):
    s = str(v)
    return "'" + s if s[:1] in ('=', '+', '-', '@') else s


def pack_csv(rows, include_cost=False):
    out = io.StringIO()
    w = csv.writer(out)
    head = ['Artist', 'Title', 'Year', 'Medium', 'Dimensions', 'Edition', 'Status', 'Location', 'Custodian']
    head += [label for _, label in VALUE_KINDS]
    head += [f'{label} date' for _, label in VALUE_KINDS]
    head += ['Provenance gaps', 'Open checks', 'Last inspection', 'Damage or restoration entries']
    if include_cost:
        head.append('Cost basis')
    w.writerow(head)
    for r in rows:
        cells = [r['artist'], r['title'], r['year'], r['medium'], r['dimensions'], r['edition'], r['status'],
                 r['location'], r['custodian']]
        cells += [r['values'][k]['text'] if k in r['values'] else '' for k, _ in VALUE_KINDS]
        cells += [r['values'][k]['as_of'] if k in r['values'] else '' for k, _ in VALUE_KINDS]
        cells += ['; '.join(g['years'] + (' (1933-45)' if g['nazi_era'] else '') for g in r['gaps']),
                  sum(1 for c in r['checks'] if c.get('open')), r['last_inspection'] or '', len(r['events'])]
        if include_cost:
            cells.append(r.get('cost', ''))
        w.writerow([_safe(x) for x in cells])
    return out.getvalue().encode('utf-8-sig')


def pack_pdf(collection, rows, member, lender, consent_name, consent_on, include_cost, digest):
    regular, bold = _fonts()
    body = ParagraphStyle('b', fontName=regular, fontSize=8.6, leading=11.6)
    small = ParagraphStyle('s', parent=body, fontSize=7.6, leading=10, textColor=colors.HexColor('#6d685f'))
    head = ParagraphStyle('h', parent=body, fontName=bold, textColor=colors.white)
    h1 = ParagraphStyle('h1', fontName=bold, fontSize=17, leading=22)
    h2 = ParagraphStyle('h2', fontName=bold, fontSize=12, leading=16, spaceBefore=2)
    h3 = ParagraphStyle('h3', fontName=bold, fontSize=8.6, leading=12, textColor=colors.HexColor('#6d685f'),
                        spaceBefore=6)
    P = lambda t, s=body: Paragraph(escape(str(t)).replace('\n', '<br/>'), s)  # noqa: E731
    accent = colors.HexColor(member.brand_accent)
    by = member.brand_name or member.firm
    width = A4[0] - 36 * mm

    totals = {}
    for r in rows:
        for kind in ('insurance', 'appraisal'):
            v = r['values'].get(kind)
            if v:
                totals.setdefault(kind, {})
                totals[kind][v['currency']] = totals[kind].get(v['currency'], 0) + v['amount']

    story = [P('Collateral information pack', h1), Spacer(1, 2 * mm),
             P(f'{collection.name}{" · " + collection.principal if collection.principal else ""}', h2),
             Spacer(1, 4 * mm),
             P(f'Prepared for: {lender}\nPrepared by: {by}\nDate: {timezone.now():%d %B %Y}\n'
               f'Works included: {len(rows)}'),
             Spacer(1, 4 * mm),
             P(f'Consent: {consent_name} confirmed to {by} on {consent_on:%d %B %Y} that these works may be '
               f'shared with {lender} for the purpose of a financing enquiry.'),
             Spacer(1, 5 * mm)]

    summary = [[P(x, head) for x in ('Artist and title', 'Location', 'Insurance value', 'Appraisal')]]
    for r in rows:
        i, a = r['values'].get('insurance'), r['values'].get('appraisal')
        summary.append([P(f"{r['artist']}\n{r['title']}{', ' + str(r['year']) if r['year'] else ''}"),
                        P(r['location']),
                        P(f"{i['text']}\n{i['as_of']:%d %b %Y}" if i else 'Not recorded'),
                        P(f"{a['text']}\n{a['as_of']:%d %b %Y}" if a else 'Not recorded')])
    t = Table(summary, colWidths=[width * f for f in (.36, .28, .18, .18)], repeatRows=1)
    t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), accent), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                           ('LINEBELOW', (0, 1), (-1, -1), .25, colors.HexColor('#cfc9bb')),
                           ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 4)]))
    story += [t, Spacer(1, 4 * mm)]
    for kind, label in (('insurance', 'Total of latest insurance values'), ('appraisal', 'Total of latest appraisals')):
        if totals.get(kind):
            story.append(P(f'{label}, by currency (no conversion applied): ' +
                           '; '.join(f'{c} {v:,.0f}' for c, v in sorted(totals[kind].items()))))
    story += [Spacer(1, 4 * mm), P(DISCLAIMER, small), PageBreak()]

    for n, r in enumerate(rows, 1):
        block = [P(f"{n}. {r['artist']}, {r['title']}{', ' + str(r['year']) if r['year'] else ''}", h2)]
        facts = [('Medium', r['medium']), ('Dimensions', r['dimensions']), ('Edition', r['edition']),
                 ('Status', r['status']), ('Location', r['location']), ('Custodian', r['custodian']),
                 ('Acquired', r['acquired'])]
        if r.get('cost'):
            facts.append(('Cost basis', r['cost']))
        block.append(Table([[P(k, small), P(v)] for k, v in facts if v], colWidths=[28 * mm, width - 28 * mm],
                           style=TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'),
                                             ('TOPPADDING', (0, 0), (-1, -1), 1),
                                             ('BOTTOMPADDING', (0, 0), (-1, -1), 1)])))
        block.append(P('Values on record', h3))
        if r['values']:
            for kind, label in VALUE_KINDS:
                v = r['values'].get(kind)
                if v:
                    block.append(P(f"{label}: {v['text']} as of {v['as_of']:%d %b %Y}"
                                   f"{' · ' + v['by'] if v['by'] else ''}"
                                   f"{' · more than 3 years old' if v['old'] else ''}"))
        else:
            block.append(P('No values recorded.'))
        block.append(P('Provenance as recorded', h3))
        block += [P(f"{e['years']}: {e['holder']}{' (' + e['note'] + ')' if e['note'] else ''}")
                  for e in r['provenance']] or [P('No provenance recorded.')]
        for g in r['gaps']:
            block.append(P(f"Unaccounted years {g['years']}" + (' (overlaps 1933–1945)' if g['nazi_era'] else ''),
                           ParagraphStyle('g', parent=body, textColor=colors.HexColor('#8a3b12'))))
        block.append(P('Checks recorded by the advisor', h3))
        block += [P(f"{c['label']}: {c['state']}" + (f" · {c['on']:%d %b %Y}" if c.get('on') else '')
                    + (f" · ref {c['ref']}" if c.get('ref') else '')) for c in r['checks']]
        block.append(P('Condition history', h3))
        block.append(P(f"Last inspection: {r['last_inspection']:%d %b %Y}" if r['last_inspection']
                       else 'No inspection recorded.'))
        block += [P(f"{e['on']:%d %b %Y} · {e['kind']}: {e['summary']}") for e in r['events']]
        block.append(Spacer(1, 6 * mm))
        story.append(KeepTogether(block[:2]))
        story += block[2:]

    story += [Spacer(1, 4 * mm), P(DISCLAIMER, small), Spacer(1, 2 * mm),
              P(f'Content fingerprint (SHA-256): {digest}', small)]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(regular, 7)
        canvas.setFillColor(colors.HexColor('#6d685f'))
        canvas.drawString(18 * mm, 10 * mm, f'{by} · for {lender} · ref {digest[:12]}')
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f'Page {doc.page}')
        canvas.restoreState()

    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                      bottomMargin=18 * mm, title=f'Information pack: {collection.name}').build(
        story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
import csv
import io
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .dossier import _fonts
from .vault import latest


def _rows(holdings):
    for h in holdings:
        vals = list(h.valuations.all())
        ins = latest(vals, 'insurance')
        yield h, ins


def schedule_csv(collection, holdings):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(['Artist', 'Title', 'Year', 'Medium', 'Dimensions', 'Location', 'Status', 'Insured value',
                'Currency', 'Valuation date', 'Cost basis', 'Cost currency'])
    for h, ins in _rows(holdings):
        w.writerow([_safe(x) for x in [
            h.artist_name, h.title, h.year or '', h.medium, h.dimensions,
            h.location.name if h.location else '', h.get_status_display(),
            ins.amount if ins else '', ins.currency if ins else '', ins.as_of if ins else '',
            h.cost_basis if h.cost_basis is not None else '', h.cost_currency if h.cost_basis is not None else '']])
    return out.getvalue().encode('utf-8-sig')


def _safe(v):
    """Stop spreadsheet formula injection from advisor-entered text."""
    s = str(v)
    return "'" + s if s[:1] in ('=', '+', '-', '@') else s


def schedule_pdf(collection, holdings, member):
    regular, bold = _fonts()
    body = ParagraphStyle('b', fontName=regular, fontSize=8, leading=10.5)
    head = ParagraphStyle('h', parent=body, fontName=bold, textColor=colors.white)
    title = ParagraphStyle('t', fontName=bold, fontSize=15, leading=20)
    P = lambda t, s=body: Paragraph(escape(str(t)).replace('\n', '<br/>'), s)  # noqa: E731

    rows = [[P(x, head) for x in ('Artist and title', 'Medium and size', 'Location', 'Insured value', 'Valued')]]
    totals = {}
    for h, ins in _rows(holdings):
        if h.status == 'sold':
            continue
        rows.append([
            P(f'{h.artist_name}\n{h.title}{", " + str(h.year) if h.year else ""}'),
            P('\n'.join(x for x in (h.medium, h.dimensions, h.edition) if x)),
            P(f'{h.location.name}\n{h.location.city}' if h.location else 'Not recorded'),
            P(f'{ins.currency} {ins.amount:,.0f}' if ins else 'Not recorded'),
            P(ins.as_of.strftime('%d %b %Y') if ins else '')])
        if ins:
            totals[ins.currency] = totals.get(ins.currency, 0) + ins.amount
    if len(rows) == 1:
        rows.append([P('No works recorded'), P(''), P(''), P(''), P('')])
    width = landscape(A4)[0] - 30 * mm
    t = Table(rows, colWidths=[width * f for f in (.30, .24, .20, .15, .11)], repeatRows=1)
    t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(member.brand_accent)),
                           ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                           ('LINEBELOW', (0, 1), (-1, -1), .25, colors.HexColor('#cfc9bb')),
                           ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 4)]))
    story = [P(f'Schedule of works: {collection.name}', title), Spacer(1, 2 * mm),
             P(f'{collection.principal + " · " if collection.principal else ""}Prepared {timezone.now():%d %B %Y} '
               f'by {member.brand_name or member.firm}'), Spacer(1, 6 * mm), t, Spacer(1, 5 * mm)]
    if totals:
        story.append(P('Total insured value, by currency (no conversion applied): ' +
                       '; '.join(f'{c} {v:,.0f}' for c, v in sorted(totals.items()))))
    story.append(P('Values are those recorded by the advisor from insurer or appraiser documents and have not been '
                   'verified by the platform. This is a working schedule, not a policy schedule or valuation report.',
                   ParagraphStyle('s', parent=body, textColor=colors.HexColor('#6d685f'))))
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm,
                      bottomMargin=15 * mm, title=f'Schedule: {collection.name}').build(story)
    return out.getvalue()
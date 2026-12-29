"""Tear sheet / dossier PDF. Callers decide what price text (if any) is passed in."""
import io
import os
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image as RLImage
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import images

_DEJAVU = '/usr/share/fonts/truetype/dejavu/'


def _fonts():
    """DejaVu covers accented and Cyrillic names; the built-in Times only covers Latin-1."""
    if os.path.exists(_DEJAVU + 'DejaVuSerif.ttf') and os.path.exists(_DEJAVU + 'DejaVuSerif-Bold.ttf'):
        if 'DeskSerif' not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont('DeskSerif', _DEJAVU + 'DejaVuSerif.ttf'))
            pdfmetrics.registerFont(TTFont('DeskSerif-Bold', _DEJAVU + 'DejaVuSerif-Bold.ttf'))
        return 'DeskSerif', 'DeskSerif-Bold'
    return 'Times-Roman', 'Times-Bold'


def years(entry):
    a, b = entry.get('from_year'), entry.get('to_year')
    if a and b:
        return str(a) if a == b else f'{a}–{b}'
    if a:
        return f'From {a}'
    return f'Until {b}' if b else 'Date not recorded'


def build(work, member, prepared_for, price_text=None):
    regular, bold = _fonts()
    accent = colors.HexColor(member.brand_accent)
    brand = member.brand_name or member.firm
    body = ParagraphStyle('body', fontName=regular, fontSize=9.5, leading=14.5,
                          textColor=colors.HexColor('#2b2925'), spaceAfter=5)
    small = ParagraphStyle('small', parent=body, fontSize=7.5, leading=11,
                           textColor=colors.HexColor('#6d685f'))
    centre = ParagraphStyle('centre', parent=body, alignment=TA_CENTER)
    head = ParagraphStyle('head', parent=body, fontName=bold, fontSize=8, leading=12,
                          textColor=accent, spaceBefore=14, spaceAfter=6)
    name = ParagraphStyle('name', parent=centre, fontSize=19, leading=25, spaceAfter=2)

    def P(text, style=body):
        return Paragraph(escape(str(text)).replace('\n', '<br/>'), style)

    width = A4[0] - 44 * mm

    def picture(image, max_h):
        data = images.render(image, max_edge=2200, watermark=f'Prepared for {prepared_for}')
        scale = min(width / image.width, max_h / image.height)
        return RLImage(io.BytesIO(data), image.width * scale, image.height * scale)

    pics = list(work.images.all())
    story = [P(brand.upper(), ParagraphStyle('brand', parent=centre, fontName=bold, textColor=accent)),
             Spacer(1, 10 * mm)]
    if pics:
        story += [picture(pics[0], 165 * mm), Spacer(1, 9 * mm)]
    story += [P(work.artist_name, name),
              P(f'{work.title}{", " + str(work.year) if work.year else ""}', centre)]
    for line in (work.medium, work.dimensions, work.edition):
        if line:
            story.append(P(line, centre))
    if price_text:
        story += [Spacer(1, 5 * mm), P(price_text, centre)]
    story.append(PageBreak())

    def section(title, flowables):
        if flowables:
            story.append(P(title.upper(), head))
            story.extend(flowables)

    def table(rows):
        t = Table([[P(a), P(b)] for a, b in rows], colWidths=[34 * mm, width - 34 * mm])
        t.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0),
                               ('LINEBELOW', (0, 0), (-1, -1), 0.25, colors.HexColor('#ddd8ce'))]))
        return [t]

    section('About the work', [P(work.description)] if work.description else [])
    section('Signature and inscriptions', [P(work.signature)] if work.signature else [])
    if work.provenance:
        section('Provenance', table([
            (years(e), e.get('holder', '') + (f' — {e["note"]}' if e.get('note') else ''))
            for e in work.provenance]))
    if work.exhibitions:
        section('Exhibition history', table([
            (str(e.get('year') or '—'), ', '.join(x for x in (e.get('title'), e.get('venue')) if x))
            for e in work.exhibitions]))
    section('Literature', [P(work.literature)] if work.literature else [])
    if work.condition_summary:
        meta = ' · '.join(x for x in (
            work.condition_by,
            work.condition_date.strftime('%d %B %Y') if work.condition_date else '') if x)
        section('Condition', [P(work.condition_summary)] + ([P(meta, small)] if meta else []))
    if len(pics) > 1:
        section('Further views', [x for p in pics[1:] for x in (picture(p, 110 * mm), Spacer(1, 5 * mm))])
    story += [Spacer(1, 10 * mm), P(
        'Information is as recorded by the preparing advisor and has not been independently verified by the '
        'platform. It is not a warranty of title, authenticity or condition, and not an offer to sell.', small)]

    def frame(canvas, doc):
        canvas.saveState()
        canvas.setFont(regular, 7)
        canvas.setFillColor(colors.HexColor('#8b857a'))
        canvas.drawString(22 * mm, 12 * mm,
                          f'Confidential · Prepared for {prepared_for} · {timezone.now():%d %B %Y}'[:120])
        canvas.drawRightString(A4[0] - 22 * mm, 12 * mm, str(doc.page))
        if member.brand_contact:
            canvas.drawString(22 * mm, 8 * mm, member.brand_contact[:120])
        canvas.restoreState()

    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm, topMargin=18 * mm,
                      bottomMargin=20 * mm, title=f'{work.artist_name} — {work.title}', author=brand,
                      creator=brand).build(story, onFirstPage=frame, onLaterPages=frame)
    return out.getvalue()
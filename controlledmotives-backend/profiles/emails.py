import base64
import concurrent.futures
import io
import logging
from html import escape

import resend
from django.conf import settings
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas

resend.api_key = settings.RESEND_API_KEY

logger = logging.getLogger(__name__)

# ── Shared bounded-timeout send helper ──────────────────────────────────────
#
# resend.Emails.send() gives no guarantee it will ever return — SDK
# internals, DNS, or a stalled TLS handshake can block the calling
# thread indefinitely (this is exactly what happened with the old
# Gmail SMTP backend, and nothing about switching vendors changes that
# risk on its own). Every email in this module goes through here so
# that risk is fixed in exactly one place.
#
# DEFAULT_TIMEOUT_SECONDS applies to every call. CRITICAL sends (OTP,
# password reset) raise EmailSendError on failure/timeout so the
# caller can tell the user delivery failed. Non-critical sends log and
# swallow — they still can't hang the request past the timeout.

DEFAULT_TIMEOUT_SECONDS = 8

_mail_executor = concurrent.futures.ThreadPoolExecutor(
    max_workers=4,
    thread_name_prefix="resend-mail",
)


class EmailSendError(Exception):
    """Raised when a critical email could not be confirmed sent within the timeout."""


def _send_via_resend(payload: dict, *, timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS) -> None:
    """
    Submit a Resend send to a worker thread and block the caller for at
    most `timeout_seconds`. Raises EmailSendError on timeout or any
    exception from the SDK — callers decide whether to propagate that
    (critical) or catch-and-log it (best-effort).
    """
    future = _mail_executor.submit(resend.Emails.send, payload)
    try:
        future.result(timeout=timeout_seconds)
    except concurrent.futures.TimeoutError as e:
        raise EmailSendError(
            f"Resend send to {payload.get('to')} did not complete within {timeout_seconds}s"
        ) from e
    except Exception as e:
        raise EmailSendError(f"Resend send to {payload.get('to')} failed: {e}") from e


def _send_best_effort(payload: dict, *, context: str, timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS) -> None:
    """
    For non-critical emails (welcome, marketing-ish notifications).
    Bounded by the same timeout, but never raises — logs instead so a
    failed/slow send can never break the caller's flow.
    """
    try:
        _send_via_resend(payload, timeout_seconds=timeout_seconds)
    except EmailSendError as e:
        logger.warning("%s: %s", context, e)


# ── Original account invitation — CRITICAL ────────────────────────────────




# ── Advisor Desk invitation — CRITICAL ────────────────────────────────────

def send_invitation_email(email, invitation_url, days=7):
    """
    Send a private Controlled Motives Advisor Desk invitation.
    Only /desk?code= invitation URLs are accepted.
    Raises EmailSendError if Resend fails or times out.
    """
    if "/desk?code=" not in invitation_url:
        raise ValueError(
            "Only Advisor Desk invitation URLs are supported."
        )

    safe_url = escape(invitation_url, quote=True)
    expiry = f"{days} day" if days == 1 else f"{days} days"

    payload = {
        "from": settings.DEFAULT_FROM_EMAIL,
        "to": [email],
        "subject": "Your private invitation — Controlled Motives Advisor Desk",
        "html": f"""
<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:50px 20px;background:#0e0d0b;
             color:#fff;font-family:Georgia,'Times New Roman',serif;">
<div style="max-width:560px;margin:auto;">
    <p style="font-size:10px;letter-spacing:.28em;color:#777;">
        CONTROLLED MOTIVES
    </p>
    <div style="height:1px;background:#292621;margin:30px 0;"></div>
    <p style="font-size:10px;letter-spacing:.22em;color:#a0845c;">
        PRIVATE ADVISOR DESK
    </p>
    <h1 style="font-size:34px;font-weight:300;line-height:1.3;">
        Your invitation has arrived.
    </h1>
    <p style="font-size:15px;line-height:1.9;color:#aaa;">
        You have been invited to join the Controlled Motives Advisor Desk.
        Use your private invitation to create your account.
    </p>
    <div style="margin:40px 0;">
        <a href="{safe_url}"
           style="display:inline-block;padding:15px 30px;
                  border:1px solid #777;color:#fff;
                  text-decoration:none;font-size:11px;
                  letter-spacing:.18em;text-transform:uppercase;">
            Accept Invitation
        </a>
    </div>
    <p style="font-size:12px;line-height:1.8;color:#777;">
        This invitation expires in {expiry}, is tied to this email address,
        and can only be used once.
    </p>
    <div style="height:1px;background:#292621;margin:40px 0 20px;"></div>
    <p style="font-size:10px;letter-spacing:.15em;color:#555;">
        CONTROLLED MOTIVES
    </p>
</div>
</body>
</html>
""",
        "text": (
            "You have been invited to join the Controlled Motives Advisor Desk.\n\n"
            f"Accept your invitation: {invitation_url}\n\n"
            f"This invitation expires in {expiry} and can only be used once."
        ),
    }

    _send_via_resend(payload)

# ── Advisor Desk invitation — CRITICAL ────────────────────────────────────

def send_desk_invitation_email(email, invitation_url, days=7):
    """
    Send a private Advisor Desk invitation.
    Raises EmailSendError if delivery fails or times out.
    """
    safe_url = escape(invitation_url, quote=True)
    expiry = f"{days} day" if days == 1 else f"{days} days"

    payload = {
        "from": settings.DEFAULT_FROM_EMAIL,
        "to": [email],
        "subject": "Your private invitation — Controlled Motives Advisor Desk",
        "html": f"""
<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:50px 20px;background:#0e0d0b;
             color:#fff;font-family:Georgia,'Times New Roman',serif;">
<div style="max-width:560px;margin:auto;">
    <p style="font-size:10px;letter-spacing:.28em;color:#777;">
        CONTROLLED MOTIVES
    </p>
    <div style="height:1px;background:#292621;margin:30px 0;"></div>
    <p style="font-size:10px;letter-spacing:.22em;color:#a0845c;">
        PRIVATE ADVISOR DESK
    </p>
    <h1 style="font-size:34px;font-weight:300;line-height:1.3;">
        Your invitation has arrived.
    </h1>
    <p style="font-size:15px;line-height:1.9;color:#aaa;">
        You have been invited to join the Controlled Motives Advisor Desk.
        Use your private invitation to create your account.
    </p>
    <div style="margin:40px 0;">
        <a href="{safe_url}"
           style="display:inline-block;padding:15px 30px;
                  border:1px solid #777;color:#fff;
                  text-decoration:none;font-size:11px;
                  letter-spacing:.18em;text-transform:uppercase;">
            Accept Invitation
        </a>
    </div>
    <p style="font-size:12px;line-height:1.8;color:#777;">
        This invitation expires in {expiry}, is tied to this email address,
        and can only be used once.
    </p>
    <div style="height:1px;background:#292621;margin:40px 0 20px;"></div>
    <p style="font-size:10px;letter-spacing:.15em;color:#555;">
        CONTROLLED MOTIVES
    </p>
</div>
</body>
</html>
""",
        "text": (
            "You have been invited to join the Controlled Motives Advisor Desk.\n\n"
            f"Accept your invitation: {invitation_url}\n\n"
            f"This invitation expires in {expiry} and can only be used once."
        ),
    }

    _send_via_resend(payload)

# ── Welcome email ────────────────────────────────────────────────────────── #

def send_welcome_email(user):
    name = user.first_name or user.username

    payload = {
        "from": settings.DEFAULT_FROM_EMAIL,
        "to": [user.email],
        "subject": "You're in — Controlled Motives",
        "html": f"""
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title>Welcome</title>
</head>
<body style="margin:0; padding:0; background:#0e0d0b; font-family: Georgia, 'Times New Roman', serif;">

  <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#0e0d0b; padding: 60px 0;">
    <tr>
      <td align="center">
        <table width="560" cellpadding="0" cellspacing="0" border="0"
               style="max-width:560px; width:100%; background:#0e0d0b;">

          <!-- Wordmark -->
          <tr>
            <td style="padding: 0 48px 48px; border-bottom: 0.5px solid rgba(255,255,255,0.08);">
              <p style="margin:0; font-size:10px; font-weight:500; letter-spacing:0.28em;
                         text-transform:uppercase; color:rgba(255,255,255,0.3);">
                CONTROLLED MOTIVES
              </p>
            </td>
          </tr>

          <!-- Hero -->
          <tr>
            <td style="padding: 56px 48px 0;">
              <p style="margin:0 0 16px; font-size:10px; font-weight:500; letter-spacing:0.22em;
                         text-transform:uppercase; color:rgba(255,255,255,0.28);">
                A NOTE FOR YOU
              </p>
              <h1 style="margin:0 0 28px; font-size:36px; font-weight:300; line-height:1.2;
                          letter-spacing:-0.02em; color:#fff;">
                Welcome,<br/>{name}.
              </h1>
              <p style="margin:0; font-size:15px; font-weight:300; line-height:1.9;
                         color:rgba(255,255,255,0.55); letter-spacing:0.01em;">
                This is where the next Van Gogh lives.<br/>
                Don't miss them again.
              </p>
            </td>
          </tr>

          <!-- Divider -->
          <tr>
            <td style="padding: 40px 48px;">
              <div style="height:0.5px; background:rgba(255,255,255,0.08);"></div>
            </td>
          </tr>

          <!-- Body copy -->
          <tr>
            <td style="padding: 0 48px;">
              <p style="margin:0 0 20px; font-size:13px; font-weight:300; line-height:1.9;
                         color:rgba(255,255,255,0.42); letter-spacing:0.01em;">
                Every piece on Controlled Motives is curated with care. Browse
                works that move you, save what you love, and when something rare
                speaks to you — acquire it.
              </p>
              <p style="margin:0; font-size:13px; font-style:italic; line-height:1.9;
                         color:rgba(255,255,255,0.28); letter-spacing:0.01em;">
                "Collect what you can't stop thinking about."
              </p>
            </td>
          </tr>

          <!-- CTA -->
          <tr>
            <td style="padding: 44px 48px 0;">
              <a href="https://controlledmotives.com/gallery"
                 style="display:inline-block; padding:14px 32px;
                         background:transparent;
                         border: 0.5px solid rgba(255,255,255,0.25);
                         color:rgba(255,255,255,0.75);
                         text-decoration:none;
                         font-family: Georgia, serif;
                         font-size:10px;
                         font-weight:400;
                         letter-spacing:0.22em;
                         text-transform:uppercase;">
                Enter the Gallery &nbsp;→
              </a>
            </td>
          </tr>

          <!-- Divider -->
          <tr>
            <td style="padding: 56px 48px 32px;">
              <div style="height:0.5px; background:rgba(255,255,255,0.06);"></div>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="padding: 0 48px 60px;">
              <p style="margin:0 0 6px; font-size:10px; letter-spacing:0.18em;
                         text-transform:uppercase; color:rgba(255,255,255,0.15);">
                Controlled Motives
              </p>
              <p style="margin:0; font-size:11px; color:rgba(255,255,255,0.18);
                         line-height:1.7; letter-spacing:0.02em;">
                You're receiving this because you just joined.<br/>
                <a href="https://controlledmotives.com/unsubscribe"
                   style="color:rgba(255,255,255,0.18); text-decoration:underline;">
                  Unsubscribe
                </a>
              </p>
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>

</body>
</html>
        """,
    }

    _send_best_effort(payload, context=f"Welcome email to {user.email}")


# ── Payment status email ─────────────────────────────────────────────────── #

def send_payment_status_email(user, post, status):
    name = user.first_name or user.username
    artwork_title = post.title or "Untitled"
    artwork_price = f"${float(post.price):,.2f}" if post.price else ""

    is_failed = status in ("failed", "cancelled")

    subject = (
        f"Your payment didn't go through — {artwork_title}"
        if is_failed else
        f"Payment received — {artwork_title} is being processed"
    )

    status_eyebrow = "PAYMENT FAILED" if is_failed else "PAYMENT PENDING"
    status_color   = "#c0392b" if is_failed else "#a0845c"

    headline = (
        f"Something went wrong,<br/>{name}."
        if is_failed else
        f"Almost there,<br/>{name}."
    )

    body = (
        f"Your payment for <em>{artwork_title}</em> was not completed. "
        f"No charge was made. The work is still available — but not for long."
        if is_failed else
        f"Your payment for <em>{artwork_title}</em> is being processed. "
        f"We'll confirm once everything clears. Sit tight."
    )

    cta_label = "Try Again" if is_failed else "View Artwork"
    cta_url   = "https://controlledmotives.com/gallery"

    payload = {
        "from": settings.DEFAULT_FROM_EMAIL,
        "to": [user.email],
        "subject": subject,
        "html": f"""
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
</head>
<body style="margin:0; padding:0; background:#0e0d0b; font-family: Georgia, 'Times New Roman', serif;">

  <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#0e0d0b; padding:60px 0;">
    <tr>
      <td align="center">
        <table width="560" cellpadding="0" cellspacing="0" border="0"
               style="max-width:560px; width:100%; background:#0e0d0b;">

          <!-- Wordmark -->
          <tr>
            <td style="padding:0 48px 48px; border-bottom:0.5px solid rgba(255,255,255,0.08);">
              <p style="margin:0; font-size:10px; font-weight:500; letter-spacing:0.28em;
                         text-transform:uppercase; color:rgba(255,255,255,0.3);">
                CONTROLLED MOTIVES
              </p>
            </td>
          </tr>

          <!-- Status badge -->
          <tr>
            <td style="padding:56px 48px 0;">
              <p style="margin:0 0 16px; font-size:10px; font-weight:500; letter-spacing:0.22em;
                         text-transform:uppercase; color:{status_color};">
                {status_eyebrow}
              </p>
              <h1 style="margin:0 0 28px; font-size:36px; font-weight:300; line-height:1.2;
                          letter-spacing:-0.02em; color:#fff;">
                {headline}
              </h1>
              <p style="margin:0; font-size:15px; font-weight:300; line-height:1.9;
                         color:rgba(255,255,255,0.55); letter-spacing:0.01em;">
                {body}
              </p>
            </td>
          </tr>

          <!-- Artwork detail -->
          <tr>
            <td style="padding:36px 48px 0;">
              <table cellpadding="0" cellspacing="0" border="0"
                     style="width:100%; border:0.5px solid rgba(255,255,255,0.1); padding:24px;">
                <tr>
                  <td>
                    <p style="margin:0 0 4px; font-size:9px; letter-spacing:0.2em;
                               text-transform:uppercase; color:rgba(255,255,255,0.25);">
                      ARTWORK
                    </p>
                    <p style="margin:0; font-size:18px; font-weight:300; color:#fff;
                               letter-spacing:-0.01em;">
                      {artwork_title}
                    </p>
                  </td>
                  {"<td align='right'><p style='margin:0 0 4px; font-size:9px; letter-spacing:0.2em; text-transform:uppercase; color:rgba(255,255,255,0.25);'>AMOUNT</p><p style='margin:0; font-size:18px; font-weight:300; color:#fff;'>" + artwork_price + "</p></td>" if artwork_price else ""}
                </tr>
              </table>
            </td>
          </tr>

          <!-- CTA -->
          <tr>
            <td style="padding:40px 48px 0;">
              <a href="{cta_url}"
                 style="display:inline-block; padding:14px 32px;
                         background:transparent;
                         border:0.5px solid rgba(255,255,255,0.25);
                         color:rgba(255,255,255,0.75);
                         text-decoration:none;
                         font-size:10px;
                         letter-spacing:0.22em;
                         text-transform:uppercase;">
                {cta_label} &nbsp;→
              </a>
            </td>
          </tr>

          <!-- Divider -->
          <tr>
            <td style="padding:56px 48px 32px;">
              <div style="height:0.5px; background:rgba(255,255,255,0.06);"></div>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="padding:0 48px 60px;">
              <p style="margin:0 0 6px; font-size:10px; letter-spacing:0.18em;
                         text-transform:uppercase; color:rgba(255,255,255,0.15);">
                Controlled Motives
              </p>
              <p style="margin:0; font-size:11px; color:rgba(255,255,255,0.18);
                         line-height:1.7; letter-spacing:0.02em;">
                You're receiving this because you attempted a purchase.<br/>
                <a href="https://controlledmotives.com/unsubscribe"
                   style="color:rgba(255,255,255,0.18); text-decoration:underline;">
                  Unsubscribe
                </a>
              </p>
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>

</body>
</html>
        """,
    }

    _send_best_effort(payload, context=f"Payment status ({status}) email to {user.email}")


# ── Certificate PDF generator ────────────────────────────────────────────── #
# (unchanged — pure local rendering, no network call, nothing to bound)

def generate_certificate_pdf(user, post):
    """
    Returns a BytesIO buffer containing the certificate PDF.
    """
    buffer = io.BytesIO()
    W, H   = A4  # 210 x 297 mm — portrait
    c      = rl_canvas.Canvas(buffer, pagesize=A4)

    # ── Palette ──────────────────────────────────────────────────
    BG        = HexColor("#0e0d0b")
    GOLD      = HexColor("#a0845c")
    WHITE     = HexColor("#ffffff")
    WHITE_DIM = HexColor("#888880")
    WHITE_MID = HexColor("#cccccc")
    BORDER    = HexColor("#2a2620")

    # ── Background ───────────────────────────────────────────────
    c.setFillColor(BG)
    c.rect(0, 0, W, H, fill=1, stroke=0)

    # ── Outer border ─────────────────────────────────────────────
    margin = 18 * mm
    c.setStrokeColor(BORDER)
    c.setLineWidth(0.5)
    c.rect(margin, margin, W - 2 * margin, H - 2 * margin, fill=0, stroke=1)

    # ── Inner border ─────────────────────────────────────────────
    inner = 22 * mm
    c.setStrokeColor(HexColor("#1e1c18"))
    c.setLineWidth(0.3)
    c.rect(inner, inner, W - 2 * inner, H - 2 * inner, fill=0, stroke=1)

    # ── Corner ornaments ─────────────────────────────────────────
    def corner(x, y, dx, dy):
        c.setStrokeColor(GOLD)
        c.setLineWidth(0.8)
        c.line(x, y, x + dx * 8 * mm, y)
        c.line(x, y, x, y + dy * 8 * mm)

    corner(margin, margin, 1, 1)
    corner(W - margin, margin, -1, 1)
    corner(margin, H - margin, 1, -1)
    corner(W - margin, H - margin, -1, -1)

    # ── Wordmark ─────────────────────────────────────────────────
    c.setFillColor(HexColor("#444038"))
    c.setFont("Helvetica", 7)
    c.drawCentredString(W / 2, H - 34 * mm, "C O N T R O L L E D   M O T I V E S")

    # ── Gold top rule ─────────────────────────────────────────────
    c.setStrokeColor(GOLD)
    c.setLineWidth(0.5)
    c.line(margin + 10 * mm, H - 38 * mm, W - margin - 10 * mm, H - 38 * mm)

    # ── Certificate heading ───────────────────────────────────────
    c.setFillColor(WHITE)
    c.setFont("Times-Roman", 28)
    c.drawCentredString(W / 2, H - 58 * mm, "Certificate of Acquisition")

    # ── Subtitle rule ─────────────────────────────────────────────
    c.setStrokeColor(HexColor("#2a2620"))
    c.setLineWidth(0.4)
    c.line(margin + 20 * mm, H - 64 * mm, W - margin - 20 * mm, H - 64 * mm)

    # ── Preamble ─────────────────────────────────────────────────
    collector_name = f"{user.first_name} {user.last_name}".strip() or user.username
    artist_name    = f"{post.user.first_name} {post.user.last_name}".strip() or post.user.username
    artwork_title  = post.title or "Untitled"
    artwork_price  = f"${float(post.price):,.2f}" if post.price else "Undisclosed"
    tx_id          = post.transaction_id or "—"
    mint_date      = post.mint_date.strftime("%B %d, %Y") if post.mint_date else "—"

    c.setFillColor(WHITE_DIM)
    c.setFont("Times-Italic", 11)
    c.drawCentredString(W / 2, H - 76 * mm, "This certifies that")

    # ── Collector name ────────────────────────────────────────────
    c.setFillColor(WHITE)
    c.setFont("Times-Roman", 22)
    c.drawCentredString(W / 2, H - 90 * mm, collector_name)

    c.setStrokeColor(GOLD)
    c.setLineWidth(0.4)
    name_w = c.stringWidth(collector_name, "Times-Roman", 22)
    c.line(W / 2 - name_w / 2, H - 92 * mm, W / 2 + name_w / 2, H - 92 * mm)

    # ── Body text ─────────────────────────────────────────────────
    c.setFillColor(WHITE_DIM)
    c.setFont("Times-Italic", 11)
    c.drawCentredString(W / 2, H - 104 * mm,
        "has acquired the original work of art")

    # ── Artwork title ─────────────────────────────────────────────
    c.setFillColor(GOLD)
    c.setFont("Times-Roman", 20)
    c.drawCentredString(W / 2, H - 116 * mm, f'"{artwork_title}"')

    c.setFillColor(WHITE_DIM)
    c.setFont("Times-Italic", 11)
    c.drawCentredString(W / 2, H - 126 * mm, f"by {artist_name}")

    # ── Center divider ────────────────────────────────────────────
    c.setStrokeColor(HexColor("#2a2620"))
    c.setLineWidth(0.4)
    c.line(margin + 20 * mm, H - 136 * mm, W - margin - 20 * mm, H - 136 * mm)

    # ── Meta details grid ─────────────────────────────────────────
    def meta_block(label, value, x, y):
        c.setFillColor(HexColor("#555048"))
        c.setFont("Helvetica", 7)
        c.drawString(x, y + 5 * mm, label.upper())
        c.setFillColor(WHITE_MID)
        c.setFont("Times-Roman", 11)
        c.drawString(x, y, value)

    col1 = margin + 14 * mm
    col2 = W / 2 + 6 * mm
    row1 = H - 154 * mm
    row2 = H - 168 * mm

    meta_block("Date of Acquisition", mint_date,      col1, row1)
    meta_block("Acquisition Price",   artwork_price,  col2, row1)
    meta_block("Artist",              artist_name,    col1, row2)
    meta_block("Edition",             "1 of 1",       col2, row2)

    # ── Transaction ID ────────────────────────────────────────────
    c.setFillColor(HexColor("#555048"))
    c.setFont("Helvetica", 7)
    c.drawCentredString(W / 2, H - 182 * mm, "TRANSACTION REFERENCE")
    c.setFillColor(HexColor("#666058"))
    c.setFont("Helvetica", 8)
    c.drawCentredString(W / 2, H - 187 * mm, tx_id)

    # ── Gold bottom rule ──────────────────────────────────────────
    c.setStrokeColor(GOLD)
    c.setLineWidth(0.5)
    c.line(margin + 10 * mm, H - 196 * mm, W - margin - 10 * mm, H - 196 * mm)

    # ── Motivational closing ──────────────────────────────────────
    c.setFillColor(HexColor("#3a3830"))
    c.setFont("Times-Italic", 10)
    c.drawCentredString(W / 2, H - 208 * mm,
        "Art is the only serious thing in the world.")
    c.setFont("Times-Italic", 9)
    c.drawCentredString(W / 2, H - 214 * mm,
        "— Oscar Wilde")

    # ── Footer ────────────────────────────────────────────────────
    c.setFillColor(HexColor("#333028"))
    c.setFont("Helvetica", 7)
    c.drawCentredString(W / 2, margin + 8 * mm,
        "Controlled Motives  ·  controlledmotives.com  ·  Authenticated Record of Acquisition")

    c.save()
    buffer.seek(0)
    return buffer


# ── Purchase confirmation email with certificate ─────────────────────────── #

def send_purchase_confirmation_email(user, post):
    name          = user.first_name or user.username
    artwork_title = post.title or "Untitled"
    artist_name   = post.user.first_name or post.user.username
    artwork_price = f"${float(post.price):,.2f}" if post.price else ""
    tx_id         = post.transaction_id or "—"
    mint_date     = post.mint_date.strftime("%B %d, %Y") if post.mint_date else "—"

    # ── Generate certificate PDF (local, unbounded call not a concern) ──── #
    pdf_buffer = generate_certificate_pdf(user, post)
    pdf_b64    = base64.b64encode(pdf_buffer.read()).decode()
    cert_name  = f"Certificate_{artwork_title.replace(' ', '_')}.pdf"

    payload = {
        "from": settings.DEFAULT_FROM_EMAIL,
        "to": [user.email],
        "subject": f"You now own — {artwork_title}",
        "html": f"""
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
</head>
<body style="margin:0; padding:0; background:#0e0d0b; font-family: Georgia, 'Times New Roman', serif;">

  <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#0e0d0b; padding:60px 0;">
    <tr>
      <td align="center">
        <table width="560" cellpadding="0" cellspacing="0" border="0"
               style="max-width:560px; width:100%; background:#0e0d0b;">

          <!-- Wordmark -->
          <tr>
            <td style="padding:0 48px 48px; border-bottom:0.5px solid rgba(255,255,255,0.08);">
              <p style="margin:0; font-size:10px; font-weight:500; letter-spacing:0.28em;
                         text-transform:uppercase; color:rgba(255,255,255,0.3);">
                CONTROLLED MOTIVES
              </p>
            </td>
          </tr>

          <!-- Hero -->
          <tr>
            <td style="padding:56px 48px 0;">
              <p style="margin:0 0 16px; font-size:10px; font-weight:500; letter-spacing:0.22em;
                         text-transform:uppercase; color:#a0845c;">
                ACQUISITION CONFIRMED
              </p>
              <h1 style="margin:0 0 28px; font-size:36px; font-weight:300; line-height:1.2;
                          letter-spacing:-0.02em; color:#fff;">
                It's yours,<br/>{name}.
              </h1>
              <p style="margin:0; font-size:15px; font-weight:300; line-height:1.9;
                         color:rgba(255,255,255,0.55); letter-spacing:0.01em;">
                You just acquired a piece of something rare.
                Decades from now, your grandchildren will ask about this moment.
                Tell them you had an eye.
              </p>
            </td>
          </tr>

          <!-- Artwork card -->
          <tr>
            <td style="padding:40px 48px 0;">
              <table cellpadding="0" cellspacing="0" border="0"
                     style="width:100%; border:0.5px solid rgba(255,255,255,0.1);">
                <tr>
                  <td style="padding:28px 28px 20px;">
                    <p style="margin:0 0 4px; font-size:9px; letter-spacing:0.22em;
                               text-transform:uppercase; color:rgba(255,255,255,0.25);">
                      ARTWORK
                    </p>
                    <p style="margin:0 0 6px; font-size:22px; font-weight:300;
                               color:#fff; letter-spacing:-0.01em;">
                      {artwork_title}
                    </p>
                    <p style="margin:0 0 20px; font-size:12px; font-style:italic;
                               color:rgba(255,255,255,0.35);">
                      by {artist_name}
                    </p>

                    <div style="height:0.5px; background:rgba(255,255,255,0.06); margin-bottom:20px;"></div>

                    <table cellpadding="0" cellspacing="0" border="0" style="width:100%;">
                      <tr>
                        <td style="width:33%;">
                          <p style="margin:0 0 4px; font-size:9px; letter-spacing:0.18em;
                                     text-transform:uppercase; color:rgba(255,255,255,0.22);">DATE</p>
                          <p style="margin:0; font-size:13px; font-weight:300; color:rgba(255,255,255,0.7);">
                            {mint_date}
                          </p>
                        </td>
                        {"<td style='width:33%; text-align:center;'><p style='margin:0 0 4px; font-size:9px; letter-spacing:0.18em; text-transform:uppercase; color:rgba(255,255,255,0.22);'>PAID</p><p style='margin:0; font-size:13px; font-weight:300; color:rgba(255,255,255,0.7);'>" + artwork_price + "</p></td>" if artwork_price else ""}
                        <td style="width:33%; text-align:right;">
                          <p style="margin:0 0 4px; font-size:9px; letter-spacing:0.18em;
                                     text-transform:uppercase; color:rgba(255,255,255,0.22);">EDITION</p>
                          <p style="margin:0; font-size:13px; font-weight:300; color:rgba(255,255,255,0.7);">
                            1 of 1
                          </p>
                        </td>
                      </tr>
                    </table>
                  </td>
                </tr>
                <tr>
                  <td style="padding:0 28px 24px;">
                    <div style="height:0.5px; background:rgba(255,255,255,0.06); margin-bottom:20px;"></div>
                    <p style="margin:0 0 4px; font-size:9px; letter-spacing:0.18em;
                               text-transform:uppercase; color:rgba(255,255,255,0.22);">TRANSACTION</p>
                    <p style="margin:0; font-size:11px; font-weight:300;
                               color:rgba(255,255,255,0.35); letter-spacing:0.04em; word-break:break-all;">
                      {tx_id}
                    </p>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Certificate note -->
          <tr>
            <td style="padding:28px 48px 0;">
              <table cellpadding="0" cellspacing="0" border="0"
                     style="width:100%; border:0.5px solid rgba(160,132,92,0.2);
                            background:rgba(160,132,92,0.04);">
                <tr>
                  <td style="padding:20px 24px;">
                    <p style="margin:0 0 4px; font-size:9px; letter-spacing:0.2em;
                               text-transform:uppercase; color:#a0845c;">
                      CERTIFICATE ENCLOSED
                    </p>
                    <p style="margin:0; font-size:12px; font-weight:300; line-height:1.8;
                               color:rgba(255,255,255,0.4);">
                      Your official Certificate of Acquisition is attached to this email.
                      Print it, frame it, keep it safe — it is your permanent record of ownership.
                    </p>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- CTA -->
          <tr>
            <td style="padding:40px 48px 0;">
              <a href="https://controlledmotives.com/profile"
                 style="display:inline-block; padding:14px 32px;
                         background:transparent;
                         border:0.5px solid rgba(255,255,255,0.25);
                         color:rgba(255,255,255,0.75);
                         text-decoration:none;
                         font-size:10px;
                         letter-spacing:0.22em;
                         text-transform:uppercase;">
                View Your Collection &nbsp;→
              </a>
            </td>
          </tr>

          <!-- Divider -->
          <tr>
            <td style="padding:56px 48px 32px;">
              <div style="height:0.5px; background:rgba(255,255,255,0.06);"></div>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="padding:0 48px 60px;">
              <p style="margin:0 0 6px; font-size:10px; letter-spacing:0.18em;
                         text-transform:uppercase; color:rgba(255,255,255,0.15);">
                Controlled Motives
              </p>
              <p style="margin:0; font-size:11px; color:rgba(255,255,255,0.18);
                         line-height:1.7; letter-spacing:0.02em;">
                You're receiving this because you just made a purchase.<br/>
                <a href="https://controlledmotives.com/unsubscribe"
                   style="color:rgba(255,255,255,0.18); text-decoration:underline;">
                  Unsubscribe
                </a>
              </p>
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>

</body>
</html>
        """,
        "attachments": [
            {
                "filename": cert_name,
                "content": pdf_b64,
            }
        ],
    }

    _send_best_effort(payload, context=f"Purchase confirmation email to {user.email}")


# ── Collector welcome ─────────────────────────────────────────────────────── #

def send_collector_welcome_email(user, post):
    name          = user.first_name or user.username
    artwork_title = post.title or "Untitled"
    collector_url = f"https://controlledmotives.com/collector/{user.username}"

    payload = {
        "from": settings.DEFAULT_FROM_EMAIL,
        "to": [user.email],
        "subject": f"You're now a collector — {artwork_title}",
        "html": f"""
        <!-- same dark styling as your existing email -->
        <p>Welcome, {name}. You just became a collector.</p>
        <p>Your collection lives here:</p>
        <a href="{collector_url}">{collector_url}</a>
        """,
    }

    _send_best_effort(payload, context=f"Collector welcome email to {user.email}")


# ── Password reset — CRITICAL, raises on failure ─────────────────────────── #

def send_password_reset_email(user, reset_url):
    """
    Unlike the other emails in this module, this one is time-sensitive
    and user-blocking (they're stuck until it arrives or they retry),
    so it raises EmailSendError instead of swallowing — the caller
    should catch this and tell the user delivery failed rather than
    silently claiming success.
    """
    name = user.first_name or user.username

    payload = {
        "from": settings.DEFAULT_FROM_EMAIL,
        "to": [user.email],
        "subject": "Reset your password — Controlled Motives",
        "html": f"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Password Reset</title>
</head>

<body style="margin:0;padding:0;background:#0e0d0b;font-family:Georgia,'Times New Roman',serif;">

<table width="100%" cellpadding="0" cellspacing="0" style="background:#0e0d0b;padding:60px 0;">
<tr>
<td align="center">

<table width="560" cellpadding="0" cellspacing="0" style="max-width:560px;width:100%;">

<tr>
<td style="padding:0 48px 48px;border-bottom:0.5px solid rgba(255,255,255,.08);">
<p style="margin:0;font-size:10px;letter-spacing:.28em;text-transform:uppercase;color:rgba(255,255,255,.30);">
CONTROLLED MOTIVES
</p>
</td>
</tr>

<tr>
<td style="padding:56px 48px 0;">

<p style="margin:0 0 16px;font-size:10px;letter-spacing:.22em;text-transform:uppercase;color:#a0845c;">
PASSWORD RESET
</p>

<h1 style="margin:0 0 28px;font-size:36px;font-weight:300;line-height:1.2;color:#fff;">
Hello,<br>{name}.
</h1>

<p style="margin:0;font-size:15px;line-height:1.9;color:rgba(255,255,255,.55);">
We received a request to reset the password for your
Controlled Motives account.
</p>

</td>
</tr>

<tr>
<td style="padding:40px 48px 0;">

<a href="{reset_url}"
style="display:inline-block;
padding:14px 32px;
border:.5px solid rgba(255,255,255,.25);
color:rgba(255,255,255,.75);
text-decoration:none;
font-size:10px;
letter-spacing:.22em;
text-transform:uppercase;">

Reset Password →

</a>

</td>
</tr>

<tr>
<td style="padding:36px 48px 0;">

<p style="margin:0;font-size:13px;line-height:1.9;color:rgba(255,255,255,.42);">

This secure link expires in 15 minutes.

If you didn't request a password reset, you can safely ignore this email.
Your password will remain unchanged.

</p>

</td>
</tr>

<tr>
<td style="padding:56px 48px 32px;">
<div style="height:.5px;background:rgba(255,255,255,.06);"></div>
</td>
</tr>

<tr>
<td style="padding:0 48px 60px;">

<p style="margin:0 0 6px;font-size:10px;letter-spacing:.18em;text-transform:uppercase;color:rgba(255,255,255,.15);">
Controlled Motives
</p>

<p style="margin:0;font-size:11px;color:rgba(255,255,255,.18);line-height:1.7;">
If you continue experiencing issues, contact our security team.
</p>

</td>
</tr>

</table>

</td>
</tr>
</table>

</body>
</html>
""",
    }

    _send_via_resend(payload)  # raises EmailSendError — do not swallow


# ── Withdrawal OTP — CRITICAL, raises on failure ─────────────────────────── #

def send_otp_email(user, code: str, timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS) -> None:
    """
    Raises EmailSendError on timeout or failure. Caller (wallet views)
    must catch this and tell the user delivery failed rather than
    claiming the code was sent.
    """
    name = user.first_name or user.username

    payload = {
        "from": settings.DEFAULT_FROM_EMAIL,
        "to": [user.email],
        "subject": "Your Withdrawal Verification Code",
        "html": f"""
<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:0;background:#0e0d0b;font-family:Georgia,'Times New Roman',serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#0e0d0b;padding:60px 0;">
<tr><td align="center">
<table width="560" cellpadding="0" cellspacing="0" style="max-width:560px;width:100%;">
<tr>
<td style="padding:0 48px 48px;border-bottom:0.5px solid rgba(255,255,255,.08);">
<p style="margin:0;font-size:10px;letter-spacing:.28em;text-transform:uppercase;color:rgba(255,255,255,.30);">
CONTROLLED MOTIVES
</p>
</td>
</tr>
<tr>
<td style="padding:56px 48px 0;">
<p style="margin:0 0 16px;font-size:10px;letter-spacing:.22em;text-transform:uppercase;color:#a0845c;">
WITHDRAWAL VERIFICATION
</p>
<h1 style="margin:0 0 28px;font-size:36px;font-weight:300;line-height:1.2;color:#fff;">
Hello,<br>{name}.
</h1>
<p style="margin:0 0 28px;font-size:15px;line-height:1.9;color:rgba(255,255,255,.55);">
Use this code to confirm your withdrawal. It expires in 10 minutes.
</p>
<p style="margin:0;font-size:32px;letter-spacing:.12em;color:#fff;font-weight:300;">
{code}
</p>
</td>
</tr>
<tr>
<td style="padding:56px 48px 32px;">
<div style="height:.5px;background:rgba(255,255,255,.06);"></div>
</td>
</tr>
<tr>
<td style="padding:0 48px 60px;">
<p style="margin:0;font-size:11px;color:rgba(255,255,255,.18);line-height:1.7;">
If you didn't request this, secure your account and contact support immediately.
</p>
</td>
</tr>
</table>
</td></tr>
</table>
</body>
</html>
""",
    }

    _send_via_resend(payload, timeout_seconds=timeout_seconds)  # raises EmailSendError
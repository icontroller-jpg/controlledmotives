"""Tax evaluation of a sale: what each party will meet on a given route, by Indian state or Canadian province.

This is an ESTIMATE for planning. It is not tax advice and it never moves money. Every line says how sure we are of its rate:

  sourced     read from an official or professional page in December 2026 (the link is in `sources`)
  recalled    standard rule from memory, not re-checked
  unverified  a placeholder: set the real number in settings (OPENBANK_TAX_RATES) before you rely on it

Routes: IN-IN, IN-CA (export from India), CA-CA, CA-IN (import into India).
Settings (all optional):
  OPENBANK_TAX_RATES           {"in_gst_other": "12", ...}   override any rate in RATES below, as a string percent
  OPENBANK_TAX_PLATFORM_STATE  two-letter region code of the platform's GST registration, e.g. "KA"
"""
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from rest_framework import serializers as s
from rest_framework.response import Response

from . import services
from .auth import needs_customer
from .base import OpenbankView

CENT = Decimal("0.01")
D = Decimal

# --------------------------------------------------------------------------- #
#  Regions
# --------------------------------------------------------------------------- #

# code: (name, GST state code, kind). kind "utgst" = union territory without a legislature: UTGST replaces SGST.
IN_REGIONS = {c: (n, g, k) for c, n, g, k in [
    ("AN", "Andaman and Nicobar Islands", "35", "utgst"), ("AP", "Andhra Pradesh", "37", "sgst"), ("AR", "Arunachal Pradesh", "12", "sgst"),
    ("AS", "Assam", "18", "sgst"), ("BR", "Bihar", "10", "sgst"), ("CH", "Chandigarh", "04", "utgst"), ("CT", "Chhattisgarh", "22", "sgst"),
    ("DN", "Dadra and Nagar Haveli and Daman and Diu", "26", "utgst"), ("DL", "Delhi", "07", "sgst"), ("GA", "Goa", "30", "sgst"),
    ("GJ", "Gujarat", "24", "sgst"), ("HR", "Haryana", "06", "sgst"), ("HP", "Himachal Pradesh", "02", "sgst"),
    ("JK", "Jammu and Kashmir", "01", "sgst"), ("JH", "Jharkhand", "20", "sgst"), ("KA", "Karnataka", "29", "sgst"),
    ("KL", "Kerala", "32", "sgst"), ("LA", "Ladakh", "38", "utgst"), ("LD", "Lakshadweep", "31", "utgst"),
    ("MP", "Madhya Pradesh", "23", "sgst"), ("MH", "Maharashtra", "27", "sgst"), ("MN", "Manipur", "14", "sgst"),
    ("ML", "Meghalaya", "17", "sgst"), ("MZ", "Mizoram", "15", "sgst"), ("NL", "Nagaland", "13", "sgst"), ("OD", "Odisha", "21", "sgst"),
    ("PY", "Puducherry", "34", "sgst"), ("PB", "Punjab", "03", "sgst"), ("RJ", "Rajasthan", "08", "sgst"), ("SK", "Sikkim", "11", "sgst"),
    ("TN", "Tamil Nadu", "33", "sgst"), ("TS", "Telangana", "36", "sgst"), ("TR", "Tripura", "16", "sgst"),
    ("UP", "Uttar Pradesh", "09", "sgst"), ("UK", "Uttarakhand", "05", "sgst"), ("WB", "West Bengal", "19", "sgst"),
]}

# code: (name, provincial tax kind, provincial rate in percent). For HST the rate is the provincial part (HST minus the 5% federal GST).
CA_REGIONS = {
    "AB": ("Alberta", None, D(0)), "BC": ("British Columbia", "PST", D(7)), "MB": ("Manitoba", "RST", D(7)),
    "NB": ("New Brunswick", "HST", D(10)), "NL": ("Newfoundland and Labrador", "HST", D(10)), "NT": ("Northwest Territories", None, D(0)),
    "NS": ("Nova Scotia", "HST", D(9)), "NU": ("Nunavut", None, D(0)), "ON": ("Ontario", "HST", D(8)),
    "PE": ("Prince Edward Island", "HST", D(10)), "QC": ("Quebec", "QST", D("9.975")), "SK": ("Saskatchewan", "PST", D(6)),
    "YT": ("Yukon", None, D(0)),
}

# --------------------------------------------------------------------------- #
#  Rates
# --------------------------------------------------------------------------- #

RATES = {
    # key: (percent, confidence)
    "in_gst_painting": ("5", "sourced"),      # HSN 9701, Notification 13/2025-IT (Rate), from 22 Sep 2025
    "in_gst_sculpture": ("5", "sourced"),     # HSN 9703, same notification
    "in_gst_other": ("18", "unverified"),     # prints, photographs, mixed works: top slab until the HSN is confirmed
    "in_gst_services": ("18", "recalled"),    # platform fee and advisor commission
    "in_tds_ecom": ("0.1", "sourced"),        # e-commerce TDS, now section 393 of the Income-tax Act 2025
    "in_gst_tcs": ("0.5", "sourced"),         # GST section 52 TCS
    "in_import_bcd": ("10", "unverified"),    # India basic customs duty on paintings: last rate found dates from 2018
    "in_import_sws_of_bcd": ("10", "unverified"),
    "ca_gst": ("5", "sourced"),
    "ca_duty_art": ("0", "sourced"),          # HS 9701 originals and 9703 sculptures, duty free on import
    "ca_duty_other": ("7", "unverified"),     # upper end of the 5.5 to 7 percent quoted for other decorative works
}

SOURCES = {
    "in_gst_art": "https://taxguru.in/goods-and-service-tax/govt-notifies-igst-rates-handicrafts-artware-jewellery-wef-22nd-sep-2025.html",
    "in_tds": "https://www.taxaj.com/learn/tds-on-ecommerce-payments-194o/",
    "ca_rates": "https://lookuptax.com/tax-map/canada",
    "ca_import": "https://borderbuddy.com/canada-imports/art",
    "ca_border": "https://www.cbsa-asfc.gc.ca/publications/dm-md/d2/d2-3-6-eng.html",
    "ca_qst": "https://www.revenuquebec.ca/en/businesses/consumption-taxes/gsthst-and-qst/special-cases-gsthst-and-qst/imports/imports-of-tangible-personal-property/",
    "in_export": "https://calcguru.in/gst-refund-on-exports/",
}


def rate(key):
    pct, conf = RATES[key]
    over = getattr(settings, "OPENBANK_TAX_RATES", {}) or {}
    if key in over:
        return D(str(over[key])), "sourced" if conf == "sourced" else "set in settings"
    return D(pct), conf


def money(x):
    return f"{D(x).quantize(CENT, rounding=ROUND_HALF_UP):.2f}"


def _pct(x):
    return f"{D(x).normalize():f}"


def region_name(country, code):
    return (IN_REGIONS if country == "IN" else CA_REGIONS)[code][0]


def regions(country):
    table = IN_REGIONS if country == "IN" else CA_REGIONS
    return [{"code": c, "name": v[0]} for c, v in sorted(table.items(), key=lambda kv: kv[1][0])]


# --------------------------------------------------------------------------- #
#  Evaluation
# --------------------------------------------------------------------------- #

class _Sale:
    """Collects tax lines for one sale."""

    def __init__(self):
        self.lines, self.warnings, self.assumptions, self.savings, self.sources = [], [], [], [], set()

    def add(self, label, base, pct, payer, kind="tax", heads="", note="", conf="sourced", recoverable=False, included=False, parts=None, source=None):
        base, pct = D(base), D(pct)
        amount = (base * pct / 100).quantize(CENT, rounding=ROUND_HALF_UP)
        self.lines.append({"label": label, "kind": kind, "payer": payer, "base": money(base), "rate": _pct(pct), "amount": money(amount), "heads": heads,
                           "note": note, "confidence": conf, "recoverable": recoverable, "included_in_price": included,
                           "parts": parts or []})
        if source:
            self.sources.add(SOURCES[source])
        return amount

    def total(self, payer, kinds=("tax", "duty"), only_excluded=False):
        return sum((D(l["amount"]) for l in self.lines if l["payer"] == payer and l["kind"] in kinds and not (only_excluded and l["included_in_price"])), D(0))


def _gst_heads(base, pct, origin_region, dest_region):
    """India GST on goods: CGST + SGST (or UTGST) when the goods stay in the seller's state, otherwise IGST."""
    half = D(pct) / 2
    if origin_region == dest_region:
        sub = "UTGST" if IN_REGIONS[origin_region][2] == "utgst" else "SGST"
        parts = [{"head": "CGST", "rate": _pct(half), "amount": money(D(base) * half / 100)}, {"head": sub, "rate": _pct(half), "amount": money(D(base) * half / 100)}]
        return f"CGST {_pct(half)}% + {sub} {_pct(half)}%", parts
    return f"IGST {_pct(pct)}%", [{"head": "IGST", "rate": _pct(pct), "amount": money(D(base) * D(pct) / 100)}]


def _service_gst(sale, label, base, payer, recipient_region, registered, note=""):
    """18% GST on a service (platform fee, advisor commission). Place of supply is the recipient's state."""
    pct, conf = rate("in_gst_services")
    plat = (getattr(settings, "OPENBANK_TAX_PLATFORM_STATE", "") or "").upper()
    if recipient_region in IN_REGIONS and plat in IN_REGIONS:
        heads, parts = _gst_heads(base, pct, plat, recipient_region)
    else:
        heads, parts = f"IGST {_pct(pct)}%", []
        if label.startswith("GST on the platform fee"):
            sale.assumptions.append("The platform's own GST state is not set (OPENBANK_TAX_PLATFORM_STATE), so the fee's GST is shown as IGST. The total is the same either way.")
    sale.add(label, base, pct, payer, heads=heads, parts=parts, conf=conf, recoverable=registered,
             note=(note + " " if note else "") + ("Recoverable as input credit because the payer is GST-registered." if registered else "A cost, because the payer cannot claim input credit."))


def _canada_taxes(sale, base, region, buyer_registered, on_import, conf_prov="sourced"):
    """GST/HST/PST/QST on a Canadian supply or import. `base` is the value for duty plus any duty."""
    gst, _ = rate("ca_gst")
    name, kind, prov = CA_REGIONS[region]
    where = "on the import" if on_import else "on the sale"
    if kind == "HST":
        total = gst + prov
        sale.add(f"HST {where} ({name})", base, total, "buyer", heads=f"HST {_pct(total)}% = GST {_pct(gst)}% + provincial {_pct(prov)}%",
                 recoverable=buyer_registered, source="ca_rates", parts=[{"head": "GST", "rate": _pct(gst), "amount": money(D(base) * gst / 100)}, {"head": "Provincial HST", "rate": _pct(prov), "amount": money(D(base) * prov / 100)}],
                 note="Recoverable as an input tax credit by a registrant who uses the work in business." if buyer_registered else "")
        return
    sale.add(f"GST {where}", base, gst, "buyer", heads=f"GST {_pct(gst)}%", recoverable=buyer_registered, source="ca_rates",
             note="Recoverable as an input tax credit by a registrant who uses the work in business." if buyer_registered else "")
    if kind:
        recov = buyer_registered and kind == "QST"
        extra = {"PST": "British Columbia and Saskatchewan PST is not recoverable by the buyer and some provinces exempt certain original art: confirm.",
                 "RST": "Manitoba RST is not recoverable by the buyer and may exempt certain original art: confirm.",
                 "QST": "Quebec consumers pay QST at customs; a registrant who claims the input refund pays none." if on_import else "Recoverable as an input tax refund by a registrant."}[kind]
        sale.add(f"{kind} {where} ({name})", base, prov, "buyer", heads=f"{kind} {_pct(prov)}%", recoverable=recov,
                 conf="sourced" if kind == "QST" else "recalled", source="ca_qst" if kind == "QST" else "ca_border", note=extra)


def evaluate(*, price, delivery_cost=0, insurance_cost=0, fee_percent=0, origin="IN", origin_region="", dest="IN", dest_region="",
             category="painting", price_includes_tax=False, seller_registered=True, buyer_registered=False,
             advisor_percent=0, advisor_paid_by="seller"):
    price, delivery_cost, insurance_cost = D(price), D(delivery_cost), D(insurance_cost)
    fee_percent, advisor_percent = D(fee_percent), D(advisor_percent)
    sale = _Sale()
    route = f"{origin}-{dest}"
    fee = (price * fee_percent / 100).quantize(CENT, rounding=ROUND_HALF_UP)
    advisor = (price * advisor_percent / 100).quantize(CENT, rounding=ROUND_HALF_UP)
    art_key = {"painting": "in_gst_painting", "sculpture": "in_gst_sculpture"}.get(category, "in_gst_other")
    art_rate, art_conf = rate(art_key)
    art_base = price          # artwork value before any tax that the price includes

    # ---- the artwork itself ------------------------------------------------
    if route == "IN-IN":
        same = origin_region == dest_region
        eff_rate = art_rate
        if not seller_registered and same:
            eff_rate = D(0)
            sale.assumptions.append("An unregistered seller below the threshold, selling inside one state, charges no GST. Sellers on an e-commerce platform may need to register anyway: confirm with your CA.")
        if not seller_registered and not same:
            sale.warnings.append("This is a sale to another state by a seller who is not GST-registered. That generally requires registration, so the GST below would apply.")
        if price_includes_tax and eff_rate > 0:
            art_base = (price / (1 + eff_rate / 100)).quantize(CENT, rounding=ROUND_HALF_UP)
        heads, parts = _gst_heads(art_base, eff_rate, origin_region, dest_region) if eff_rate > 0 else ("No GST charged", [])
        sale.add("GST on the artwork", art_base, eff_rate, "buyer", heads=heads, parts=parts, conf=art_conf, included=price_includes_tax and eff_rate > 0, source="in_gst_art",
                 note=("Place of supply is where the artwork is delivered. " + ("The price already includes this tax." if price_includes_tax and eff_rate > 0 else "Added on top of the price.")) +
                      ("" if category != "other" else " Classification is unconfirmed: hand-painted originals and sculptures are 5%, but prints, photographs and mixed works may not be."))
    elif route == "IN-CA":
        sale.add("Indian GST on the artwork (export)", price, 0, "buyer", heads="IGST 0%: zero-rated export under a Letter of Undertaking", conf="sourced", source="in_export",
                 note="Needs a GST-registered seller, a filed LUT, a shipping bill and payment in convertible foreign exchange. The alternative is to pay 5% IGST and claim it back.")
        if not seller_registered:
            sale.warnings.append("An unregistered seller cannot export under a Letter of Undertaking or claim a refund. The seller must register for this route.")
        duty_pct, duty_conf = rate("ca_duty_art" if category in ("painting", "sculpture") else "ca_duty_other")
        duty = sale.add("Canadian customs duty", price, duty_pct, "buyer", kind="duty", heads=f"Duty {_pct(duty_pct)}%", conf=duty_conf, source="ca_import",
                        note="Original paintings and sculptures are normally duty free; check the tariff item with a broker. Value for duty excludes international freight and insurance.")
        _canada_taxes(sale, price + duty, dest_region, buyer_registered, on_import=True)
    elif route == "CA-CA":
        if seller_registered:
            _canada_taxes(sale, price, dest_region, buyer_registered, on_import=False)
        else:
            sale.assumptions.append("A seller who is not registered for GST/HST (small supplier, under about CAD 30,000 of sales in a year) charges no sales tax. Quebec and the PST provinces have their own rules.")
    elif route == "CA-IN":
        sale.add("Canadian GST/HST on the artwork (export)", price, 0, "buyer", heads="GST/HST 0%: zero-rated export", conf="recalled",
                 note="Exports of goods from Canada are generally zero-rated for a registered seller.")
        bcd_pct, bcd_conf = rate("in_import_bcd")
        sws_pct, sws_conf = rate("in_import_sws_of_bcd")
        bcd = sale.add("Indian basic customs duty", price, bcd_pct, "buyer", kind="duty", heads=f"BCD {_pct(bcd_pct)}%", conf=bcd_conf,
                       note="The last rate I could find dates from 2018. Confirm the tariff item and any concession with a customs broker.")
        sws = sale.add("Social welfare surcharge", bcd, sws_pct, "buyer", kind="duty", heads=f"SWS {_pct(sws_pct)}% of the duty", conf=sws_conf)
        sale.add("IGST on import", price + bcd + sws, art_rate, "buyer", heads=f"IGST {_pct(art_rate)}%", conf="recalled" if art_conf == "sourced" else art_conf,
                 recoverable=buyer_registered, note="Same rate as a domestic sale of the item. Recoverable by a GST-registered importer who uses it in business.")

    # ---- platform fee, advisor, withholding (the Indian side of the sale) -----
    if fee > 0:
        if origin == "IN":
            _service_gst(sale, "GST on the platform fee", fee, "seller", origin_region, seller_registered, "The platform's fee is an Indian service to the seller.")
        else:
            _service_gst(sale, "GST on the platform fee", fee, "seller", "", False, "The platform is in India, so GST is assumed even though the seller is abroad. Services to a seller abroad may qualify as exports: confirm.")
    if advisor > 0:
        payer = "buyer" if advisor_paid_by == "buyer" else "seller"
        registered = buyer_registered if payer == "buyer" else seller_registered
        _service_gst(sale, f"GST on the advisor's commission (paid by the {payer})", advisor, payer, origin_region if origin == "IN" else "", registered,
                     "Modelled for an advisor in the seller's state." if origin == "IN" else "Modelled for an Indian advisor.")
    if origin == "IN":
        tds, tds_conf = rate("in_tds_ecom")
        sale.add("E-commerce TDS withheld from the seller", price, tds, "seller", kind="withholding", heads=f"{_pct(tds)}% of the gross sale", conf=tds_conf, source="in_tds",
                 note="Section 393 of the Income-tax Act 2025. Not a cost: it is credited against the seller's income tax. Exempt for an individual or HUF seller with gross sales up to INR 5 lakh in the year and a PAN.")
        if route == "IN-IN":
            tcs, tcs_conf = rate("in_gst_tcs")
            sale.add("GST TCS (section 52)", art_base, tcs, "seller", kind="withholding", heads=f"{_pct(tcs)}% of taxable supplies", conf=tcs_conf, source="in_tds",
                     note="Applies only if the platform itself collects the buyer's money. With a payment aggregator or bank collecting, get a written view. Credited to the seller's GST cash ledger.")

    # ---- totals ----------------------------------------------------------------
    adv_buyer = advisor if advisor_paid_by == "buyer" else D(0)
    adv_seller = advisor if advisor_paid_by != "buyer" else D(0)
    buyer_tax_extra = sale.total("buyer", only_excluded=True)       # taxes added on top of the price
    buyer_tax_all = sale.total("buyer")
    seller_tax = sale.total("seller")
    withheld = sale.total("seller", kinds=("withholding",))
    recoverable_buyer = sum((D(l["amount"]) for l in sale.lines if l["payer"] == "buyer" and l["recoverable"]), D(0))
    recoverable_seller = sum((D(l["amount"]) for l in sale.lines if l["payer"] == "seller" and l["recoverable"]), D(0))
    buyer_all_in = price + buyer_tax_extra + delivery_cost + insurance_cost + adv_buyer
    seller_cash = art_base - fee - adv_seller - seller_tax - withheld
    totals = {
        "buyer_taxes": money(buyer_tax_all), "buyer_taxes_on_top": money(buyer_tax_extra),
        "buyer_effective_rate": f"{(buyer_tax_all / art_base * 100) if art_base else D(0):.2f}",
        "buyer_all_in": money(buyer_all_in), "buyer_recoverable": money(recoverable_buyer),
        "buyer_net_after_credits": money(buyer_all_in - recoverable_buyer),
        "seller_taxes": money(seller_tax), "seller_recoverable": money(recoverable_seller),
        "withheld_from_seller": money(withheld),
        "seller_cash_at_payout": money(seller_cash), "seller_after_credits": money(seller_cash + recoverable_seller + withheld),
    }

    # ---- ways to lower it ----------------------------------------------------------
    sv = sale.savings
    if route == "IN-IN":
        sv.append({"title": "State makes no difference to the rate",
                   "detail": "GST on art is the same in every state and union territory. Only the heads change: CGST plus SGST (or UTGST in a union territory without a legislature) when the work stays in the seller's state, IGST when it crosses a border. The total is identical, so do not change the delivery state to save tax."})
        if advisor > 0 and advisor_paid_by == "buyer" and not buyer_registered and seller_registered:
            gst = D(next(l["amount"] for l in sale.lines if l["label"].startswith("GST on the advisor")))
            sv.append({"title": "Let the gallery pay the advisor", "amount": money(gst),
                       "detail": "The advisor's 18% GST is a plain cost to a private collector, but a registered gallery recovers it as input credit. Agree the commission with the gallery and let it pay the advisor from its side."})
        if fee > 0 and not seller_registered:
            gst = D(next(l["amount"] for l in sale.lines if l["label"] == "GST on the platform fee"))
            sv.append({"title": "Register the seller for GST", "amount": money(gst), "detail": "The 18% on the platform fee becomes recoverable once the seller is registered."})
        if category == "other":
            sv.append({"title": "Confirm the classification", "detail": "Hand-painted originals (9701) and original sculptures (9703) are 5%. If this work qualifies, using the right heading may lower the rate from the placeholder shown."})
    if route == "IN-CA":
        dom = (art_base * art_rate / 100).quantize(CENT, rounding=ROUND_HALF_UP)
        sv.append({"title": "Export is zero-rated in India", "amount": money(dom),
                   "detail": "The same work sold inside India would carry this much GST. Selling to Canada under a Letter of Undertaking removes it, subject to the conditions on the line above."})
        if recoverable_buyer > 0:
            sv.append({"title": "A registered business buyer recovers the Canadian tax", "amount": money(recoverable_buyer),
                       "detail": "A GST/HST registrant who displays or uses the work in business claims the GST/HST (and Quebec's QST) back. PST in BC, Manitoba and Saskatchewan stays a cost."})
        else:
            sv.append({"title": "Tick 'buyer is a GST/HST registrant' if it applies", "detail": "A Canadian business that uses the work commercially can claim the GST/HST back. A private collector cannot."})
        sv.append({"title": "Provincial tax follows the buyer's province", "detail": "Taking delivery in another province or releasing the goods elsewhere does not avoid the provincial tax: it is self-assessed to the province where the buyer lives. Declare the true value, since customs checks it against the invoice and the escrow record."})
        if advisor > 0 and advisor_paid_by == "buyer":
            gst = D(next(l["amount"] for l in sale.lines if l["label"].startswith("GST on the advisor")))
            sv.append({"title": "Let the gallery pay the advisor", "amount": money(gst), "detail": "A foreign collector cannot use Indian GST credit. The registered gallery can."})
    if route == "CA-CA":
        sv.append({"title": "Province sets the total", "detail": "The seller charges the tax of the province where the work is delivered. A registered business buyer recovers GST/HST and QST."})
    if route == "CA-IN":
        sv.append({"title": "Check the tariff item and any concession", "detail": "Indian duty depends on the exact heading. A customs broker should confirm it before the buyer commits."})
        if buyer_registered:
            sv.append({"title": "IGST on import is recoverable for a registered importer", "amount": money(recoverable_buyer)})

    sale.assumptions.append("Delivery and insurance are taken as the final carrier and insurer invoices, with their own taxes already inside the figures you typed.")
    if price_includes_tax and route == "CA-CA":
        sale.assumptions.append("'Price includes tax' applies only to sales inside India.")
    return {"route": route, "origin": {"country": origin, "region": origin_region, "name": region_name(origin, origin_region)},
            "destination": {"country": dest, "region": dest_region, "name": region_name(dest, dest_region)},
            "category": category, "price": money(price), "price_includes_tax": price_includes_tax, "platform_fee": money(fee), "advisor_commission": money(advisor),
            "lines": sale.lines, "totals": totals, "ways_to_lower": sv, "warnings": sale.warnings, "assumptions": sale.assumptions,
            "sources": sorted(sale.sources),
            "disclaimer": "A planning estimate, not tax advice. Rates marked unverified are placeholders. Have your CA confirm before you rely on any figure."}


def compare(**kw):
    """The same sale delivered to every state or province of the destination country, cheapest first."""
    dest = kw["dest"]
    # an Indian seller's state stays fixed; only the destination moves
    rows = []
    for code, v in (IN_REGIONS if dest == "IN" else CA_REGIONS).items():
        r = evaluate(**{**kw, "dest_region": code})
        dest_lines = [l for l in r["lines"] if l["payer"] == "buyer" and l["kind"] in ("tax", "duty") and not l["label"].startswith("GST on the advisor")]
        tax = sum((D(l["amount"]) for l in dest_lines), D(0))     # what the destination itself adds; the advisor's GST is the same everywhere
        heads = "; ".join(l["heads"] for l in dest_lines if D(l["amount"]) > 0) or "No tax"
        base = D(r["price"]) if not r["price_includes_tax"] else D(r["price"])
        rows.append({"region": code, "name": v[0], "buyer_taxes": money(tax), "effective_rate": f"{(tax / base * 100):.2f}", "heads": heads,
                     "buyer_all_in": r["totals"]["buyer_all_in"]})
    rows.sort(key=lambda x: (D(x["buyer_taxes"]), x["name"]))
    return rows


# --------------------------------------------------------------------------- #
#  API
# --------------------------------------------------------------------------- #

class TaxIn(s.Serializer):
    price = s.DecimalField(max_digits=18, decimal_places=2, min_value=D("0.01"))
    delivery_cost = s.DecimalField(max_digits=18, decimal_places=2, min_value=D("0"), required=False, default=D("0.00"))
    insurance_cost = s.DecimalField(max_digits=18, decimal_places=2, min_value=D("0"), required=False, default=D("0.00"))
    origin_country = s.ChoiceField(choices=["IN", "CA"])
    origin_region = s.CharField(max_length=2)
    destination_country = s.ChoiceField(choices=["IN", "CA"])
    destination_region = s.CharField(max_length=2)
    category = s.ChoiceField(choices=["painting", "sculpture", "other"], required=False, default="painting")
    price_includes_tax = s.BooleanField(required=False, default=False)
    seller_registered = s.BooleanField(required=False, default=True)
    buyer_registered = s.BooleanField(required=False, default=False)
    advisor_percent = s.DecimalField(max_digits=5, decimal_places=2, min_value=D("0"), max_value=D("50"), required=False, default=D("0"))
    advisor_paid_by = s.ChoiceField(choices=["seller", "buyer"], required=False, default="seller")
    compare = s.BooleanField(required=False, default=False)

    def validate(self, a):
        for side, country_key, region_key in (("origin", "origin_country", "origin_region"), ("destination", "destination_country", "destination_region")):
            code = a[region_key].upper()
            table = IN_REGIONS if a[country_key] == "IN" else CA_REGIONS
            if code not in table:
                raise s.ValidationError({region_key: f"Unknown {'state' if a[country_key] == 'IN' else 'province'} code for the {side}."})
            a[region_key] = code
        return a


class EscrowTax(OpenbankView):
    """Estimate the taxes a sale will meet, by route and by state or province. Changes nothing."""
    permission_classes = [needs_customer("escrow_party")]

    def get(self, request):
        ser = TaxIn(data=request.query_params)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        kw = dict(price=d["price"], delivery_cost=d["delivery_cost"], insurance_cost=d["insurance_cost"], fee_percent=services.platform_fee_percent(),
                  origin=d["origin_country"], origin_region=d["origin_region"], dest=d["destination_country"], dest_region=d["destination_region"],
                  category=d["category"], price_includes_tax=d["price_includes_tax"], seller_registered=d["seller_registered"],
                  buyer_registered=d["buyer_registered"], advisor_percent=d["advisor_percent"], advisor_paid_by=d["advisor_paid_by"])
        out = evaluate(**kw)
        if d["compare"]:
            out["compare"] = compare(**kw)
        return Response(out)


class EscrowTaxRegions(OpenbankView):
    """The states, union territories and provinces the tax estimate understands."""
    permission_classes = [needs_customer("escrow_party")]

    def get(self, request):
        return Response({"IN": regions("IN"), "CA": regions("CA")})
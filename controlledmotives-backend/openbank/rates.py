"""
Delivery rate lookup for sales shipped within or between India and Canada.

What this is, and is not
  * A lookup. It never books a shipment and never moves money. The parties still agree the final carrier quote; the amount they
    choose is recorded on the sale together with where it came from (`manual`, `estimate`, `carrier_quote`).
  * Parcel services only. Crated or white-glove fine-art freight is not quoted by parcel rate APIs, so a work that is too large or
    too heavy gets no API rate and a clear note: the parties enter the specialist's quote by hand.
  * `estimate` is a built-in, offline calculation from placeholder rates and exchange rates in settings. It is labelled as an
    estimate everywhere and is NOT a carrier price. Use it to try the screens; use a live provider for real quotes.
  * Live carrier slots (DHL Express, Canada Post, Purolator, Shiprocket) are listed but fail closed. They need your own account
    keys and a written adapter; nothing here guesses a carrier's API. Each one names the settings it needs.

Settings (all optional)
  OPENBANK_RATE_PROVIDERS        list of provider names to ask, default ["estimate"]
  OPENBANK_ESTIMATE_LANES        {"IN-IN": {"base": 12, "per_kg": 2.5}, "CA-CA": {...}, "IN-CA": {...}}   in USD
  OPENBANK_ESTIMATE_FX           {"USD": "1", "CAD": "1.37", "INR": "84"}   units of currency per 1 USD (placeholders, set real ones)
  OPENBANK_ESTIMATE_INSURANCE_PERCENT   percent of declared value, default "1.0"
"""
import hashlib
import math
import re
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings

CENT = Decimal("0.01")
COUNTRIES = ("IN", "CA")
POSTAL = {
    "IN": re.compile(r"^[1-9][0-9]{5}$"),
    "CA": re.compile(r"^[ABCEGHJ-NPRSTVXY][0-9][ABCEGHJ-NPRSTV-Z] ?[0-9][ABCEGHJ-NPRSTV-Z][0-9]$", re.I),
}
POSTAL_HINT = {"IN": "6 digits, e.g. 400001", "CA": "e.g. M5V 2T6"}
LIMITS = {"weight_kg": Decimal("70"), "longest_cm": Decimal("150"), "length_plus_girth_cm": Decimal("300")}
DISCLAIMER = ("Parcel-service rates. Crated or white-glove fine-art freight is not quoted here: get a specialist's quote and enter it by hand. "
              "Rates marked estimate are not carrier prices.")


class ProviderError(Exception):
    pass


class Provider:
    name = ""
    label = ""
    needs = ()          # settings a live provider needs

    def missing(self):
        return [k for k in self.needs if not getattr(settings, k, "")]

    def quote(self, req):
        raise NotImplementedError


# --------------------------------------------------------------------------- #
#  Built-in estimate (offline)
# --------------------------------------------------------------------------- #

def _fx():
    base = {"USD": "1", "CAD": "1.37", "INR": "84"}
    base.update({k: str(v) for k, v in getattr(settings, "OPENBANK_ESTIMATE_FX", {}).items()})
    return base


def _lanes():
    lanes = {"IN-IN": {"base": "12", "per_kg": "2.5"}, "CA-CA": {"base": "20", "per_kg": "4"}, "IN-CA": {"base": "60", "per_kg": "14"}, "CA-IN": {"base": "60", "per_kg": "14"}}
    lanes.update(getattr(settings, "OPENBANK_ESTIMATE_LANES", {}))
    return lanes


def chargeable_kg(req):
    volumetric = req["length_cm"] * req["width_cm"] * req["height_cm"] / Decimal(5000)
    w = max(req["weight_kg"], volumetric)
    return Decimal(math.ceil(w * 2)) / Decimal(2)     # up to the next half kilo


def too_big(req):
    dims = sorted([req["length_cm"], req["width_cm"], req["height_cm"]], reverse=True)
    girth = 2 * (dims[1] + dims[2])
    if req["weight_kg"] > LIMITS["weight_kg"]:
        return f"Heavier than {LIMITS['weight_kg']} kg."
    if dims[0] > LIMITS["longest_cm"]:
        return f"Longer than {LIMITS['longest_cm']} cm."
    if dims[0] + girth > LIMITS["length_plus_girth_cm"]:
        return f"Length plus girth over {LIMITS['length_plus_girth_cm']} cm."
    return ""


class EstimateProvider(Provider):
    name, label = "estimate", "Built-in estimate"

    def quote(self, req):
        fx = _fx()
        if req["currency"] not in fx:
            raise ProviderError(f"No exchange rate for {req['currency']} in OPENBANK_ESTIMATE_FX. Known: {', '.join(sorted(fx))}.")
        lane_key = f"{req['origin_country']}-{req['destination_country']}"
        lane = _lanes()[lane_key]
        usd = Decimal(str(lane["base"])) + Decimal(str(lane["per_kg"])) * chargeable_kg(req)
        rate = Decimal(fx[req["currency"]])
        domestic = req["origin_country"] == req["destination_country"]
        ins_pct = Decimal(str(getattr(settings, "OPENBANK_ESTIMATE_INSURANCE_PERCENT", "1.0")))
        ins = (req["declared_value"] * ins_pct / Decimal(100)).quantize(CENT, rounding=ROUND_HALF_UP)
        days = {"standard": ("3 to 6 days" if req["origin_country"] == "IN" else "2 to 5 days") if domestic else "6 to 12 days",
                "express": "1 to 3 days" if domestic else "3 to 5 days"}
        out = []
        for svc, label, mult in (("standard", "Standard", Decimal(1)), ("express", "Express", Decimal("1.8"))):
            price = (usd * mult * rate).quantize(CENT, rounding=ROUND_HALF_UP)
            ref = "est-" + hashlib.sha256(f"{lane_key}|{svc}|{req['weight_kg']}|{req['currency']}|{price}".encode()).hexdigest()[:10]
            out.append(dict(provider=self.name, provider_label=self.label, service=svc, service_label=label, price=price, currency=req["currency"],
                            insurance_cost=ins, est_days=days[svc], kind="estimate", quote_ref=ref, expires_at=None))
        return out


# --------------------------------------------------------------------------- #
#  Live carrier slots (fail closed until an adapter is written and keys are set)
# --------------------------------------------------------------------------- #

class _LiveSlot(Provider):
    coverage = ""

    def quote(self, req):
        miss = self.missing()
        if miss:
            raise ProviderError(f"Not configured. Set {', '.join(miss)} in settings.")
        raise ProviderError("Keys are present, but the live call for this carrier has not been written yet (complete this class in openbank/rates.py from the carrier's API documentation).")


class DhlExpress(_LiveSlot):
    name, label, coverage = "dhl_express", "DHL Express", "India, Canada and India to Canada"
    needs = ("OPENBANK_DHL_EXPRESS_API_KEY", "OPENBANK_DHL_EXPRESS_API_SECRET", "OPENBANK_DHL_EXPRESS_ACCOUNT")


class CanadaPost(_LiveSlot):
    name, label, coverage = "canada_post", "Canada Post", "Canada, domestic and outbound"
    needs = ("OPENBANK_CANADAPOST_API_KEY", "OPENBANK_CANADAPOST_API_SECRET", "OPENBANK_CANADAPOST_CUSTOMER")


class Purolator(_LiveSlot):
    name, label, coverage = "purolator", "Purolator", "Canada, domestic and outbound"
    needs = ("OPENBANK_PUROLATOR_KEY", "OPENBANK_PUROLATOR_PASSWORD", "OPENBANK_PUROLATOR_ACCOUNT")


class Shiprocket(_LiveSlot):
    name, label, coverage = "shiprocket", "Shiprocket", "India, domestic"
    needs = ("OPENBANK_SHIPROCKET_EMAIL", "OPENBANK_SHIPROCKET_PASSWORD")


PROVIDERS = {p.name: p for p in (EstimateProvider(), DhlExpress(), CanadaPost(), Purolator(), Shiprocket())}


def enabled_providers():
    names = getattr(settings, "OPENBANK_RATE_PROVIDERS", ["estimate"])
    return [PROVIDERS[n] for n in names if n in PROVIDERS]


def lookup(req):
    """Ask every enabled provider. One provider failing never hides the others. Returns options (cheapest first) and each provider's status."""
    big = too_big(req)
    options, statuses = [], []
    for p in enabled_providers():
        if big:
            statuses.append({"provider": p.name, "label": p.label, "ok": False, "message": f"{big} Too large for parcel services."})
            continue
        try:
            got = p.quote(req)
        except ProviderError as e:
            statuses.append({"provider": p.name, "label": p.label, "ok": False, "message": str(e)})
            continue
        options.extend(got)
        statuses.append({"provider": p.name, "label": p.label, "ok": True, "message": ""})
    options.sort(key=lambda o: (o["price"], o["service"]))
    f = lambda x: f"{x:.2f}"
    return {
        "options": [{**o, "price": f(o["price"]), "insurance_cost": f(o["insurance_cost"]), "total": f(o["price"] + o["insurance_cost"])} for o in options],
        "providers": statuses,
        "needs_specialist_quote": bool(big),
        "note": ("This is too large or heavy for parcel services. Get a specialist fine-art shipper's quote and enter it by hand: " + big) if big else "",
        "disclaimer": DISCLAIMER,
    }

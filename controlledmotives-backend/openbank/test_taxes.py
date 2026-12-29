"""Tax evaluation of a sale. Pure arithmetic first, then the two endpoints."""
from decimal import Decimal

from django.test import SimpleTestCase, override_settings

from . import taxes
from .tests import Base

D = Decimal


def run(**kw):
    base = dict(price="100000.00", origin="IN", origin_region="MH", dest="IN", dest_region="MH", fee_percent="0")
    base.update(kw)
    return taxes.evaluate(**base)


def line(r, start):
    return next(l for l in r["lines"] if l["label"].startswith(start))


class India(SimpleTestCase):
    def test_same_state_splits_into_cgst_and_sgst(self):
        r = run()
        art = line(r, "GST on the artwork")
        self.assertEqual((art["amount"], art["rate"]), ("5000.00", "5"))
        self.assertEqual([(p["head"], p["amount"]) for p in art["parts"]], [("CGST", "2500.00"), ("SGST", "2500.00")])
        self.assertEqual(r["totals"]["buyer_all_in"], "105000.00")

    def test_other_state_is_igst_with_the_same_total(self):
        r = run(dest_region="KA")
        art = line(r, "GST on the artwork")
        self.assertEqual(art["amount"], "5000.00")
        self.assertEqual([p["head"] for p in art["parts"]], ["IGST"])

    def test_union_territory_without_legislature_uses_utgst(self):
        r = run(origin_region="CH", dest_region="CH")
        self.assertEqual([p["head"] for p in line(r, "GST on the artwork")["parts"]], ["CGST", "UTGST"])
        self.assertEqual([p["head"] for p in run(origin_region="DL", dest_region="DL")["lines"][0]["parts"]], ["CGST", "SGST"])

    def test_price_that_includes_tax_is_backed_out(self):
        r = run(price="105000.00", price_includes_tax=True)
        self.assertEqual(line(r, "GST on the artwork")["amount"], "5000.00")
        self.assertEqual(r["totals"]["buyer_all_in"], "105000.00")
        self.assertEqual(r["totals"]["buyer_taxes_on_top"], "0.00")

    def test_tds_is_a_tenth_of_a_percent_and_not_a_cost(self):
        r = run()
        self.assertEqual(line(r, "E-commerce TDS")["amount"], "100.00")
        self.assertEqual(r["totals"]["withheld_from_seller"], "600.00")   # TDS 100.00 + GST TCS 500.00
        self.assertEqual(D(r["totals"]["seller_after_credits"]) - D(r["totals"]["seller_cash_at_payout"]), D(r["totals"]["withheld_from_seller"]))

    def test_fee_and_advisor_gst_and_the_saving_for_a_private_collector(self):
        r = run(fee_percent="10", advisor_percent="5", advisor_paid_by="buyer", buyer_registered=False, seller_registered=True)
        self.assertEqual(line(r, "GST on the platform fee")["amount"], "1800.00")
        self.assertEqual(line(r, "GST on the advisor")["amount"], "900.00")
        self.assertEqual(r["advisor_commission"], "5000.00")
        # price 100,000 + GST on the artwork 5,000 + the advisor's commission 5,000 + 18% on it 900
        self.assertEqual(D(r["totals"]["buyer_all_in"]), D("110900.00"))
        self.assertIn("900.00", [x.get("amount") for x in r["ways_to_lower"]])

    def test_unregistered_seller_crossing_a_state_gets_a_warning(self):
        self.assertTrue(run(seller_registered=False, dest_region="KA")["warnings"])
        self.assertEqual(line(run(seller_registered=False), "GST on the artwork")["amount"], "0.00")

    def test_unknown_classification_uses_the_placeholder_and_says_so(self):
        art = line(run(category="other"), "GST on the artwork")
        self.assertEqual((art["rate"], art["confidence"]), ("18", "unverified"))

    @override_settings(OPENBANK_TAX_RATES={"in_gst_other": "12"})
    def test_settings_override_a_rate(self):
        art = line(run(category="other"), "GST on the artwork")
        self.assertEqual((art["rate"], art["amount"]), ("12", "12000.00"))

    @override_settings(OPENBANK_TAX_PLATFORM_STATE="MH")
    def test_platform_fee_gst_is_cgst_sgst_when_the_seller_is_in_the_platforms_state(self):
        r = run(fee_percent="10")
        self.assertEqual([p["head"] for p in line(r, "GST on the platform fee")["parts"]], ["CGST", "SGST"])


class Canada(SimpleTestCase):
    def export(self, region, **kw):
        return run(dest="CA", dest_region=region, **kw)

    def test_export_is_zero_rated_in_india_and_duty_free(self):
        r = self.export("ON")
        self.assertEqual(line(r, "Indian GST on the artwork")["amount"], "0.00")
        self.assertEqual(line(r, "Canadian customs duty")["amount"], "0.00")

    def test_provincial_totals(self):
        for region, total in (("AB", "5000.00"), ("ON", "13000.00"), ("NS", "14000.00"), ("NB", "15000.00"), ("BC", "12000.00"), ("MB", "12000.00"),
                              ("SK", "11000.00"), ("QC", "14975.00"), ("YT", "5000.00")):
            self.assertEqual(self.export(region)["totals"]["buyer_taxes"], total, region)

    def test_a_registrant_recovers_gst_hst_and_qst_but_not_pst(self):
        self.assertEqual(self.export("ON", buyer_registered=True)["totals"]["buyer_recoverable"], "13000.00")
        self.assertEqual(self.export("QC", buyer_registered=True)["totals"]["buyer_recoverable"], "14975.00")
        self.assertEqual(self.export("BC", buyer_registered=True)["totals"]["buyer_recoverable"], "5000.00")

    def test_the_export_saving_equals_the_domestic_gst(self):
        titles = {x["title"]: x for x in self.export("ON")["ways_to_lower"]}
        self.assertEqual(titles["Export is zero-rated in India"]["amount"], "5000.00")

    def test_unregistered_exporter_is_warned(self):
        self.assertTrue(self.export("ON", seller_registered=False)["warnings"])

    def test_domestic_canadian_sale_and_small_supplier(self):
        r = run(origin="CA", origin_region="ON", dest="CA", dest_region="ON")
        self.assertEqual(r["totals"]["buyer_taxes"], "13000.00")
        self.assertEqual(run(origin="CA", origin_region="ON", dest="CA", dest_region="ON", seller_registered=False)["totals"]["buyer_taxes"], "0.00")

    def test_import_into_india_is_flagged_unverified(self):
        r = run(origin="CA", origin_region="ON", dest="IN", dest_region="MH")
        self.assertEqual(line(r, "Indian basic customs duty")["confidence"], "unverified")
        self.assertEqual(line(r, "IGST on import")["base"], "111000.00")   # price + 10% duty + 10% of the duty

    def test_compare_lists_every_province_cheapest_first(self):
        rows = taxes.compare(price="100000.00", origin="IN", origin_region="MH", dest="CA", dest_region="ON", fee_percent="0")
        self.assertEqual(len(rows), 13)
        self.assertEqual(rows[0]["buyer_taxes"], "5000.00")
        self.assertEqual(rows[-1]["name"], "Prince Edward Island")   # 15% HST; ties sort by name
        self.assertEqual([r["buyer_taxes"] for r in rows], sorted((r["buyer_taxes"] for r in rows), key=D))

    def test_every_region_table_is_complete(self):
        self.assertEqual((len(taxes.IN_REGIONS), len(taxes.CA_REGIONS)), (36, 13))


class Api(Base):
    def setUp(self):
        super().setUp()
        self.t, self.cid = self.session("gal", "Gallery", roles=("gallery",))

    def get(self, qs):
        return self.cust_call(self.t, "GET", f"/escrow/tax/?{qs}", idem=False)

    def test_estimate_and_compare(self):
        r = self.get("price=100000.00&origin_country=IN&origin_region=MH&destination_country=CA&destination_region=ON&compare=true")
        self.assertEqual(r.status_code, 200, r.content)
        j = r.json()
        self.assertEqual((j["route"], j["totals"]["buyer_taxes"]), ("IN-CA", "13000.00"))
        self.assertEqual(len(j["compare"]), 13)

    def test_bad_region_is_refused(self):
        r = self.get("price=100.00&origin_country=IN&origin_region=ZZ&destination_country=CA&destination_region=ON")
        self.assertIn(r.status_code, (400, 422), r.content)

    def test_regions(self):
        r = self.cust_call(self.t, "GET", "/escrow/tax/regions/", idem=False)
        self.assertEqual((r.status_code, len(r.json()["IN"]), len(r.json()["CA"])), (200, 36, 13))
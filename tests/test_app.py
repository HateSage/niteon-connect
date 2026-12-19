import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import (BuyerRequirement, FarmerListing, aggregate, credit_readiness,
                 distance_score, export_checklist, rank_matches, score_match)


def sesame_farmers():
    return [
        FarmerListing("Amina Bello", "sesame", 1400, "Jigawa", "A", 1450, True),
        FarmerListing("Musa Abdullahi", "sesame", 900, "Kano", "B", 1380, True),
        FarmerListing("Fatima Sani", "sesame", 2100, "Katsina", "A", 1500, True),
        FarmerListing("Ibrahim Yusuf", "sesame", 1200, "Kaduna", "B", 1420, False),
        FarmerListing("Chinedu Okafor", "cashew", 3000, "Enugu", "A", 1150, True),
    ]


PROCESSOR = BuyerRequirement("Kano Agro Processing Ltd", "sesame", 5000, 1550,
                             "Kano", market="export", destination="EU")


class TestMatching(unittest.TestCase):
    def test_distance_proxy(self):
        self.assertEqual(distance_score("Kano", "Kano"), 100)
        self.assertEqual(distance_score("Jigawa", "Kano"), 70)    # both North West
        self.assertEqual(distance_score("Enugu", "Kano"), 35)     # cross-zone
        self.assertEqual(distance_score("Nowhere", "Kano"), 50)

    def test_crop_mismatch_is_gated(self):
        cashew = sesame_farmers()[4]
        result = score_match(cashew, PROCESSOR)
        self.assertFalse(result["crop_match"])
        self.assertEqual(result["total"], 0)
        ranked = rank_matches(sesame_farmers(), PROCESSOR)
        self.assertEqual(len(ranked), 4)  # cashew excluded
        scores = [r["score"]["total"] for r in ranked]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_export_readiness_penalty(self):
        ready = FarmerListing("Ready", "sesame", 5000, "Kano", "B", 1400, True)
        not_ready = FarmerListing("NotReady", "sesame", 5000, "Kano", "B", 1400, False)
        self.assertGreater(score_match(ready, PROCESSOR)["total"],
                           score_match(not_ready, PROCESSOR)["total"])

    def test_overpriced_lot_scores_lower_on_price(self):
        cheap = FarmerListing("Cheap", "sesame", 5000, "Kano", "A", 1200, True)
        dear = FarmerListing("Dear", "sesame", 5000, "Kano", "A", 1860, True)  # 20% over cap
        self.assertEqual(score_match(cheap, PROCESSOR)["price"], 100)
        self.assertLess(score_match(dear, PROCESSOR)["price"], 50)


class TestAggregation(unittest.TestCase):
    def test_greedy_fill_meets_five_tonnes(self):
        plan = aggregate(sesame_farmers(), PROCESSOR, logistics_pct=0.08)
        self.assertTrue(plan["fulfilled"])
        self.assertEqual(plan["total_kg"], 5000)
        self.assertEqual(plan["shortfall_kg"], 0)
        # Net payouts are gross less 8% logistics, and sum to the total.
        for a in plan["allocations"]:
            self.assertAlmostEqual(a["net_payout"], a["gross"] * 0.92, places=2)
        self.assertAlmostEqual(plan["total_net_payout"],
                               sum(a["net_payout"] for a in plan["allocations"]), places=2)

    def test_shortfall_and_overpriced_skip(self):
        farmers = [FarmerListing("Small", "sesame", 1000, "Kano", "A", 1400, True),
                   FarmerListing("Greedy", "sesame", 9000, "Kano", "A", 2000, True)]
        plan = aggregate(farmers, PROCESSOR)
        self.assertFalse(plan["fulfilled"])
        self.assertEqual(plan["total_kg"], 1000)
        self.assertEqual(plan["shortfall_kg"], 4000)
        self.assertEqual(plan["skipped_overpriced"], ["Greedy"])

    def test_bad_logistics_pct_raises(self):
        with self.assertRaises(ValueError):
            aggregate(sesame_farmers(), PROCESSOR, logistics_pct=1.5)


class TestChecklistAndCredit(unittest.TestCase):
    def test_export_checklist_gaps(self):
        result = export_checklist("sesame", "EU",
                                  provided_docs=["NEPC exporter registration",
                                                 "Phytosanitary certificate"])
        self.assertFalse(result["ready_to_ship"])
        self.assertIn("Fumigation certificate", result["missing"])
        self.assertIn("EU pesticide MRL compliance report", result["missing"])
        self.assertAlmostEqual(result["readiness_pct"],
                               2 / len(result["required"]) * 100, places=1)

    def test_export_checklist_complete(self):
        full = export_checklist("cashew", "China")
        done = export_checklist("cashew", "China", provided_docs=full["required"])
        self.assertTrue(done["ready_to_ship"])
        self.assertEqual(done["readiness_pct"], 100)

    def test_credit_readiness(self):
        self.assertEqual(credit_readiness([])["tier"], "no track record")
        strong = credit_readiness(
            [{"amount": 1_000_000, "completed": True, "on_time": True}] * 8)
        self.assertEqual(strong["tier"], "strong")
        self.assertEqual(strong["total_sold"], 8_000_000)
        weak = credit_readiness(
            [{"amount": 500_000, "completed": False, "on_time": False},
             {"amount": 500_000, "completed": True, "on_time": False}])
        self.assertEqual(weak["tier"], "weak")


if __name__ == "__main__":
    unittest.main()

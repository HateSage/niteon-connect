"""Niteon-Connect: matching, aggregation and export-readiness engine that
connects African farmers with processors, finance and export markets.

Stdlib only, fully offline, sample data. No live marketplace or payments.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Nigeria's six geopolitical zones (state -> zone), used as a distance proxy.
STATE_ZONES: dict[str, str] = {
    # North Central
    "Benue": "North Central", "Kogi": "North Central", "Kwara": "North Central",
    "Nasarawa": "North Central", "Niger": "North Central", "Plateau": "North Central",
    "FCT": "North Central",
    # North East
    "Adamawa": "North East", "Bauchi": "North East", "Borno": "North East",
    "Gombe": "North East", "Taraba": "North East", "Yobe": "North East",
    # North West
    "Jigawa": "North West", "Kaduna": "North West", "Kano": "North West",
    "Katsina": "North West", "Kebbi": "North West", "Sokoto": "North West",
    "Zamfara": "North West",
    # South East
    "Abia": "South East", "Anambra": "South East", "Ebonyi": "South East",
    "Enugu": "South East", "Imo": "South East",
    # South South
    "Akwa Ibom": "South South", "Bayelsa": "South South",
    "Cross River": "South South", "Delta": "South South", "Edo": "South South",
    "Rivers": "South South",
    # South West
    "Ekiti": "South West", "Lagos": "South West", "Ogun": "South West",
    "Ondo": "South West", "Osun": "South West", "Oyo": "South West",
}

GRADE_POINTS = {"A": 100.0, "B": 75.0, "C": 50.0}


@dataclass
class FarmerListing:
    farmer: str
    crop: str
    quantity_kg: float
    state: str
    quality_grade: str = "B"          # A / B / C
    asking_price_per_kg: float = 0.0  # naira
    export_ready: bool = False        # dried, graded, bagged to export spec
    sales_history: list[dict] = field(default_factory=list)


@dataclass
class BuyerRequirement:
    buyer: str
    crop: str
    min_quantity_kg: float
    max_price_per_kg: float           # naira
    state: str
    market: str = "local"             # "local" or "export"
    destination: str = ""             # e.g. "EU", "China", "India" when export


def distance_score(from_state: str, to_state: str) -> float:
    """100 same state, 70 same geopolitical zone, 35 cross-zone, 50 unknown."""
    if from_state == to_state:
        return 100.0
    zone_a, zone_b = STATE_ZONES.get(from_state), STATE_ZONES.get(to_state)
    if zone_a is None or zone_b is None:
        return 50.0
    return 70.0 if zone_a == zone_b else 35.0


def score_match(listing: FarmerListing, buyer: BuyerRequirement) -> dict:
    """Score one listing against one buyer requirement (0-100).

    Crop mismatch is a hard gate (score 0). Otherwise the score is weighted:
    quantity fit 25, price fit 30, distance 25, quality/export readiness 20.
    A lot smaller than the buyer's minimum still scores on quantity in
    proportion — aggregation (below) is how small lots combine to fill it.
    """
    if listing.crop.strip().lower() != buyer.crop.strip().lower():
        return {"farmer": listing.farmer, "crop_match": False, "total": 0.0,
                "quantity": 0.0, "price": 0.0, "distance": 0.0, "quality": 0.0}

    quantity = min(listing.quantity_kg / buyer.min_quantity_kg, 1.0) * 100 \
        if buyer.min_quantity_kg > 0 else 100.0

    if listing.asking_price_per_kg <= buyer.max_price_per_kg:
        # Cheaper than the cap is good, with diminishing credit below ~80% of cap.
        ratio = listing.asking_price_per_kg / buyer.max_price_per_kg \
            if buyer.max_price_per_kg else 1.0
        price = 100.0 if ratio <= 0.8 else 100.0 - (ratio - 0.8) / 0.2 * 20.0
    else:
        over = listing.asking_price_per_kg / buyer.max_price_per_kg - 1.0
        price = max(0.0, 80.0 - over * 200.0)  # 10% over cap -> 60, 40% over -> 0

    distance = distance_score(listing.state, buyer.state)

    quality = GRADE_POINTS.get(listing.quality_grade.upper(), 50.0)
    if buyer.market == "export":
        # Export buyers need export-spec lots; not-ready lots are penalised hard.
        quality = quality if listing.export_ready else quality * 0.4

    total = 0.25 * quantity + 0.30 * price + 0.25 * distance + 0.20 * quality
    return {"farmer": listing.farmer, "crop_match": True, "total": round(total, 1),
            "quantity": round(quantity, 1), "price": round(price, 1),
            "distance": round(distance, 1), "quality": round(quality, 1)}


def rank_matches(listings: list[FarmerListing], buyer: BuyerRequirement) -> list[dict]:
    """All crop-matching listings scored and sorted best-first."""
    scored = [(score_match(l, buyer), l) for l in listings]
    ranked = [{"score": s, "listing": l} for s, l in scored if s["crop_match"]]
    return sorted(ranked, key=lambda r: -r["score"]["total"])


# --------------------------------------------------------------------------
# Aggregation: combine small lots to meet a processor's minimum
# --------------------------------------------------------------------------
def aggregate(listings: list[FarmerListing], buyer: BuyerRequirement,
              logistics_pct: float = 0.08) -> dict:
    """Greedy fill of the buyer's minimum from ranked matching lots.

    Lots priced above the buyer's cap are skipped (they would need a price
    renegotiation first). The last farmer may be partially taken. Each
    farmer is paid their asking price for the kg taken, less a flat
    logistics percentage covering collection/transport to the buyer.
    """
    if not 0 <= logistics_pct < 1:
        raise ValueError("logistics_pct must be between 0 and 1")

    allocations, skipped_overpriced = [], []
    remaining = buyer.min_quantity_kg
    for entry in rank_matches(listings, buyer):
        listing = entry["listing"]
        if listing.asking_price_per_kg > buyer.max_price_per_kg:
            skipped_overpriced.append(listing.farmer)
            continue
        if remaining <= 0:
            break
        taken = min(listing.quantity_kg, remaining)
        gross = taken * listing.asking_price_per_kg
        allocations.append({
            "farmer": listing.farmer,
            "state": listing.state,
            "kg_taken": round(taken, 1),
            "kg_offered": listing.quantity_kg,
            "price_per_kg": listing.asking_price_per_kg,
            "gross": round(gross, 2),
            "logistics_deduction": round(gross * logistics_pct, 2),
            "net_payout": round(gross * (1 - logistics_pct), 2),
            "match_score": entry["score"]["total"],
        })
        remaining -= taken

    total_kg = sum(a["kg_taken"] for a in allocations)
    return {
        "buyer": buyer.buyer,
        "crop": buyer.crop,
        "target_kg": buyer.min_quantity_kg,
        "total_kg": round(total_kg, 1),
        "fulfilled": remaining <= 0,
        "shortfall_kg": round(max(remaining, 0.0), 1),
        "allocations": allocations,
        "skipped_overpriced": skipped_overpriced,
        "total_gross": round(sum(a["gross"] for a in allocations), 2),
        "total_logistics": round(sum(a["logistics_deduction"] for a in allocations), 2),
        "total_net_payout": round(sum(a["net_payout"] for a in allocations), 2),
        "logistics_pct": logistics_pct,
    }


# --------------------------------------------------------------------------
# Export documentation checklist
# --------------------------------------------------------------------------
BASE_EXPORT_DOCS = [
    "NEPC exporter registration",
    "Certificate of origin",
    "Commercial invoice and packing list",
    "Phytosanitary certificate",
    "Bill of lading / airway bill",
    "Form NXP (export proceeds) via bank",
]

CROP_DOCS: dict[str, list[str]] = {
    "sesame": ["Fumigation certificate", "Moisture and purity lab report"],
    "cashew": ["Kernel out-turn (KOR) inspection report", "Moisture content report"],
    "cocoa": ["Fermentation and mould inspection report", "Fumigation certificate"],
    "ginger": ["Fumigation certificate", "Essential-oil content lab report"],
    "hibiscus": ["Pesticide residue lab report", "Fumigation certificate"],
}

DESTINATION_DOCS: dict[str, list[str]] = {
    "eu": ["EU pesticide MRL compliance report", "Aflatoxin test certificate"],
    "china": ["GACC facility registration", "Chinese label compliance check"],
    "india": ["Import permit copy from buyer", "Fumigation with methyl bromide certificate"],
    "usa": ["FDA facility registration", "Prior notice filing"],
}


def export_checklist(crop: str, destination: str,
                     provided_docs: list[str] | None = None) -> dict:
    """Required export documents for a crop/destination, with readiness %."""
    required = list(BASE_EXPORT_DOCS)
    required += CROP_DOCS.get(crop.strip().lower(), ["Quality inspection report"])
    required += DESTINATION_DOCS.get(destination.strip().lower(), [])
    provided = {d.strip().lower() for d in provided_docs or []}
    done = [d for d in required if d.lower() in provided]
    missing = [d for d in required if d.lower() not in provided]
    readiness = round(len(done) / len(required) * 100, 1) if required else 100.0
    return {"crop": crop, "destination": destination, "required": required,
            "done": done, "missing": missing, "readiness_pct": readiness,
            "ready_to_ship": not missing}


# --------------------------------------------------------------------------
# Credit readiness from completed sales history
# --------------------------------------------------------------------------
def credit_readiness(sales_history: list[dict]) -> dict:
    """Simple credit-readiness note from past sales.

    Each sale: {"amount": naira, "completed": bool, "on_time": bool}.
    Score blends completion rate, on-time rate, and track-record depth.
    """
    if not sales_history:
        return {"score": 0, "tier": "no track record", "completed_sales": 0,
                "total_sold": 0.0,
                "note": "No completed sales yet — start with small local orders "
                        "to build a record lenders can assess."}
    completed = [s for s in sales_history if s.get("completed")]
    completion_rate = len(completed) / len(sales_history)
    on_time_rate = (sum(1 for s in completed if s.get("on_time")) / len(completed)
                    if completed else 0.0)
    depth = min(len(completed) / 10, 1.0)  # 10 completed sales = full depth
    score = round(100 * (0.45 * completion_rate + 0.35 * on_time_rate + 0.20 * depth))
    if score >= 75:
        tier, note = "strong", "Consistent, on-time delivery — suitable to approach " \
                               "microfinance/input-credit lenders with this record."
    elif score >= 50:
        tier, note = "developing", "Some track record; a few more on-time completed " \
                                   "sales would strengthen a credit application."
    else:
        tier, note = "weak", "Completion/on-time record needs improvement before " \
                             "credit is realistic; focus on fulfilling orders fully."
    return {"score": score, "tier": tier, "completed_sales": len(completed),
            "total_sold": round(sum(s.get("amount", 0) for s in completed), 2),
            "completion_rate": round(completion_rate, 2),
            "on_time_rate": round(on_time_rate, 2), "note": note}


# --------------------------------------------------------------------------
# Demo
# --------------------------------------------------------------------------
def _naira(amount: float) -> str:
    return f"₦{amount:,.2f}"


def demo() -> None:
    farmers = [
        FarmerListing("Amina Bello", "sesame", 1400, "Jigawa", "A", 1450, True,
                      [{"amount": 1_900_000, "completed": True, "on_time": True},
                       {"amount": 2_300_000, "completed": True, "on_time": True},
                       {"amount": 1_650_000, "completed": True, "on_time": False},
                       {"amount": 2_050_000, "completed": True, "on_time": True}]),
        FarmerListing("Musa Abdullahi", "sesame", 900, "Kano", "B", 1380, True),
        FarmerListing("Fatima Sani", "sesame", 2100, "Katsina", "A", 1500, True),
        FarmerListing("Ibrahim Yusuf", "sesame", 1200, "Kaduna", "B", 1420, False),
        FarmerListing("Chinedu Okafor", "cashew", 3000, "Enugu", "A", 1150, True),
        FarmerListing("Funke Adeyemi", "cocoa", 1800, "Ondo", "A", 4200, True),
    ]
    processor = BuyerRequirement("Kano Agro Processing Ltd", "sesame", 5000, 1550,
                                 "Kano", market="export", destination="EU")

    print("=== Niteon-Connect demo: 5-tonne sesame order for export (EU) ===")
    print(f"Buyer: {processor.buyer} needs {processor.min_quantity_kg:,.0f} kg "
          f"{processor.crop} at up to {_naira(processor.max_price_per_kg)}/kg, "
          f"based in {processor.state}\n")
    print("Ranked farmer matches:")
    for entry in rank_matches(farmers, processor):
        l, s = entry["listing"], entry["score"]
        print(f"  {l.farmer:<18} {l.state:<9} {l.quantity_kg:>6,.0f} kg  grade {l.quality_grade}  "
              f"{_naira(l.asking_price_per_kg)}/kg  score {s['total']:.1f} "
              f"(qty {s['quantity']:.0f}, price {s['price']:.0f}, "
              f"distance {s['distance']:.0f}, quality {s['quality']:.0f})")
    print("  (cashew and cocoa listings gated out: crop mismatch)")

    plan = aggregate(farmers, processor, logistics_pct=0.08)
    print(f"\nAggregation plan: {plan['total_kg']:,.0f} kg of {plan['target_kg']:,.0f} kg "
          f"target — fulfilled: {plan['fulfilled']}, shortfall {plan['shortfall_kg']:,.0f} kg")
    for a in plan["allocations"]:
        print(f"  {a['farmer']:<18} {a['kg_taken']:>6,.0f} kg @ {_naira(a['price_per_kg'])}/kg  "
              f"gross {_naira(a['gross'])}  logistics -{_naira(a['logistics_deduction'])}  "
              f"net payout {_naira(a['net_payout'])}")
    print(f"  Totals: gross {_naira(plan['total_gross'])}, logistics (8%) "
          f"{_naira(plan['total_logistics'])}, net to farmers {_naira(plan['total_net_payout'])}")

    checklist = export_checklist(
        "sesame", "EU",
        provided_docs=["NEPC exporter registration", "Certificate of origin",
                       "Commercial invoice and packing list", "Phytosanitary certificate",
                       "Fumigation certificate"])
    print(f"\nExport checklist (sesame -> EU): {checklist['readiness_pct']:.0f}% ready "
          f"({len(checklist['done'])}/{len(checklist['required'])} documents)")
    for doc in checklist["missing"]:
        print(f"  [ ] missing: {doc}")

    credit = credit_readiness(farmers[0].sales_history)
    print(f"\nCredit readiness — {farmers[0].farmer}: score {credit['score']}/100 "
          f"({credit['tier']}), {credit['completed_sales']} completed sales totalling "
          f"{_naira(credit['total_sold'])}. {credit['note']}")


if __name__ == "__main__":
    demo()

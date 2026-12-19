# Niteon-Connect

An agritech platform engine connecting African farmers with processors,
finance, and export markets. Smallholder lots are usually too small for a
processor's minimum order and too undocumented for export; this engine
matches, aggregates, and checks readiness so those lots can reach bigger
buyers.

Independent prototype; not affiliated with any company of a similar name.

## What it does

- **Farmer produce listings** — crop, quantity in kg, state, quality grade
  (A/B/C), asking price per kg in naira, export-readiness flag, and past
  sales history.
- **Buyer/processor requirements** — crop, minimum quantity, maximum price
  per kg, state, and whether the market is local or export (with
  destination).
- **Matching engine** — scores each listing against a requirement out of
  100: crop is a hard gate, then quantity fit (25), price fit against the
  buyer's cap (30), distance proxy from Nigeria's six geopolitical zones —
  same state / same zone / cross-zone (25) — and quality plus
  export-readiness for export buyers (20).
- **Aggregation** — greedily combines ranked smallholder lots to meet a
  processor's minimum quantity (the last lot may be taken partially),
  skipping lots priced above the buyer's cap, and splits payouts per farmer
  net of a flat logistics percentage. Reports fulfilment and any shortfall.
- **Export documentation checklist** — generates the document list per crop
  (sesame, cashew, cocoa, ginger, hibiscus) and destination (EU, China,
  India, USA): NEPC registration, phytosanitary certificate, certificate of
  origin, fumigation, lab reports, and destination-specific items, with a
  readiness percentage and the exact gaps.
- **Credit readiness** — a simple score and tier (strong / developing /
  weak / no track record) from completed, on-time sales history, with a
  plain-language note a farmer or lender can act on.

## Run it

```bash
python3 app.py
python3 -m unittest discover tests -v
```

Python 3 standard library only. No installs, no API keys, fully offline.
The demo ranks six farmers' sesame, cashew, and cocoa lots against a
processor needing 5 tonnes of sesame for EU export, aggregates the lots,
shows per-farmer payouts, and lists the export-document gaps.

## Honest scope and limitations

- This is a **matching, aggregation, and checklist engine on sample data**.
  There is no live marketplace, no user accounts, no payments or escrow, no
  transport booking, and no integration with banks, NEPC, or customs.
- Distance is a geopolitical-zone proxy, not road distance or real logistics
  costing; the logistics deduction is a flat percentage you set.
- Prices, grades, and export-readiness are taken as stated in the listing —
  there is no inspection, weighing, or quality verification.
- Export document lists are indicative planning aids. Requirements change
  by crop, destination, and season — confirm current requirements with NEPC,
  the Nigeria Agricultural Quarantine Service, and your buyer/freight
  forwarder before shipping.
- The credit-readiness score is a simple heuristic from self-reported sales
  history, not a credit decision.

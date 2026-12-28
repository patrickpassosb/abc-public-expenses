# AGENTS.md — Standards for AI Agents Working on `abc-public-expenses`

1. **Zero invented numbers:** Every reported unit price, quantity, discount, duplicate count, and BRL total must be computed directly by `src/benchmark.py` from official PNCP/TCESP responses and verified against `results/bids_verified.csv` and `results/summary.json`.
2. **Strict unit hygiene:** Never compare items across mismatched units, pack counts, container volumes, materials (e.g., paper vs. plastic), salt forms, or court-ordered (`-AJ-`) emergency lots.
3. **Deduplication discipline:** Cross-tender duplicate removal (`deduplicate_cross_tender`) must ONLY match across distinct `seq` IDs within `<=14` days with identical `(city_code, year, numero_item, norm_desc, supplier_ni, qty, unit_price)`. Never collapse distinct lots inside a single tender.
4. **Mandatory verification before finishing:** Always run `uv run pytest -q && uv run python scripts/verify_pipeline.py` and visually inspect `docs/figures/desktop_pt.png`, `docs/figures/mobile_pt.png`, and `docs/figures/desktop_en.png`.
5. **No weakening tests:** Never delete, skip, or loosen assertions in `tests/test_pipeline.py` to make checks pass.

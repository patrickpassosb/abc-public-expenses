# Grande ABC Public Expenses — Open Procurement Price-Dispersion Audit

**Live bilingual viewer:** [Português](https://patrickpassosb.github.io/abc-public-expenses/web/?lang=pt) · [English](https://patrickpassosb.github.io/abc-public-expenses/web/?lang=en)  
**Tokens4Humanity thread:** [Discussion #10 — Optimizing public expenses: municipal procurement price gaps](https://github.com/orgs/Tokens4Humanity/discussions/10)

An independent, reproducible, **zero-LAI / zero-FOIA** audit comparing actual homologated winning bids across all **7 Grande ABC municipalities** (Santo André, São Bernardo do Campo, São Caetano do Sul, Diadema, Mauá, Ribeirão Pires, and Rio Grande da Serra) using official **PNCP** and **TCESP** open APIs (2025–2026).

> **Neutral scope:** This project measures cross-city price dispersion on identical standardized goods to support shared regional purchasing (*Marketplace Grande ABC*). It does **not** allege fraud or corruption. PNCP figures are contracted/registered ceilings (*Valor Homologado*, including *Atas de Registro de Preços*), not guaranteed cash outflow; actual municipal budget execution from TCESP (*Empenhado* / *Pago*) is reported separately.

---

## Key Verified Findings (`v0.1.0`)

From **12,773** valid homologated material winning bids on PNCP (2025–2026) and **886,380** TCESP spending rows (**R$ 40.78 billion** committed across 2025 + Jan–Oct 2026):

1. **40 identical items (`R$ 44.32M` contracted across 198 verified winning bids) show `R$ 3.60M` (8.1%) above the 7-city regional median — and up to `R$ 7.83M` (17.7%) vs. the lowest neighbor's winning bid.**
   - **Sinvastatina 20 mg (5 cities, R$ 3.05M):** Mauá paid **R$ 0.0475/pill** (5.0M pills) vs. São Bernardo **R$ 0.1260/pill** (15.45M pills = R$ 1.95M, **2.65×** Mauá — **R$ 1.12M** above the regional median on one cholesterol drug).
   - **Enalapril 20 mg (3 cities, R$ 1.11M):** São Bernardo paid **R$ 0.0350/pill** (3.75M pills) and Santo André paid **R$ 0.0410/pill** in May 2025 — yet Santo André contracted **4.2M pills at R$ 0.2100/pill** (`R$ 882k`, **6.00×** SBC) in Nov 2025 (**R$ 674.5k** above median on one blood-pressure drug).
   - **Álcool Etílico 70% Líquido 1 L (4 cities, R$ 2.37M):** Mauá **R$ 6.15/L**, Santo André **R$ 8.57/L**, vs. Diadema **R$ 13.39/L** for 120,000 × 1 L bottles (`R$ 1.61M`, **2.18×** Mauá — **R$ 459.9k** above median).
   - **Metildopa 250 mg (4 cities, R$ 1.03M):** Santo André **R$ 0.2940/pill** vs. Mauá **R$ 0.5200** and Ribeirão Pires **R$ 0.6000** (**2.04×**).
   - **Metformina 850 mg (5 cities, R$ 2.49M):** Mauá **R$ 0.0841**, Santo André **R$ 0.0851**, vs. São Bernardo **R$ 0.1130** (`11.55M` pills) and Ribeirão Pires **R$ 0.1380** (**1.64×**).

2. **Every city wins on some items and overpays on others:**
   - **Mauá** is cheapest in 12 of 30 baskets (index `0.94×` median), yet paid `1.77×` Santo André's price on Metildopa 250 mg.
   - **Santo André** is cheapest in 9 of 29 baskets (Metildopa, Paracetamol, Rice, Coffee/kg), yet paid `6.00×` on Enalapril 20 mg.
   - **São Bernardo** is cheapest in 5 of 14 baskets (Enalapril 20 mg/10 mg, Azitromicina, Sugar), yet paid `2.65×` on Sinvastatina 20 mg.
   - **Ribeirão Pires** is cheapest in 9 of 32 baskets (A4 paper, 200 mL plastic cups, Carioca beans), yet paid `1.64×–2.04×` on Metformina and Metildopa.

3. **Zero-cost mechanism (Law 14.133/2021 Art. 23 already allows it):**
   - Winning bids that finished above the regional median had a median auction discount of **37.3%** (vs. **48.0%** for bids at or below median). Auto-capping pre-tender estimates (`valorUnitarioEstimado`) at the 7-city PNCP median and pooling top items through **Consórcio ABC's *Marketplace Grande ABC*** costs **R$ 0**.

4. **Data-hygiene discovery — Santo André double-posts 21.5% of PNCP winning bids (`R$ 237.70M`):**
   - Across 2025–2026, Santo André's ERP published **594 exact duplicate winning-bid items across 52 duplicate tender pairs** (e.g., `2026/45` == `2026/46` for R$ 108.3M; `2025/373` == `2025/374` for 144 items / R$ 36.3M; `2025/230` == `2025/233`). The other 6 cities have 0–1 duplicates each. Our pipeline deduplicates them strictly before computing any totals.

5. **5 naïve-scraper traps explicitly caught and excluded** (see `results/summary.json` and the live viewer): 500 g vs. 1 kg coffee (`SA` is actually *cheapest* per kg), unstated 25 kg vs. 50 kg cement bags, PNCP items missing pack/sheet counts (`RPI 2026/9` gloves, `RGS 2026/9 #113` paper), paper vs. plastic cups & `-AJ-` court-ordered drugs, and Santo André's duplicate PNCP uploads.

---

## Reproduce Locally

```bash
# 1. Install dependencies (Python 3.11+, uv)
uv sync

# 2. Verify committed results & run all automated checks + screenshots (offline)
uv run pytest -q
uv run python scripts/verify_pipeline.py

# 3. Re-ingest live data from PNCP + TCESP (optional, ~4.5 min, zero auth)
uv run python -m src.ingest --stage all --workers 16
uv run python -m src.benchmark
```

## Scaling to All 644 São Paulo Cities
`src/config.py` defines municipalities by `(code, name, tcesp_slug, cnpj, ibge, pop)`. Extending from the 7 Grande ABC cities to all 644 São Paulo municipalities uses the exact same PNCP and TCESP endpoints with zero schema changes.

## License
Apache-2.0 (`LICENSE`, `NOTICE`).

# Grande ABC Public Expenses — Open Procurement Price-Dispersion Audit (`v0.2.0`)

**Live bilingual viewer:** [Português](https://patrickpassosb.github.io/abc-public-expenses/web/?lang=pt) · [English](https://patrickpassosb.github.io/abc-public-expenses/web/?lang=en)  
**Tokens4Humanity thread:** [Discussion #10 — Optimizing public expenses: municipal procurement price gaps](https://github.com/orgs/Tokens4Humanity/discussions/10)

An independent, reproducible, **zero-LAI / zero-FOIA** audit comparing actual homologated winning bids from **competitive auctions (*Pregões*)** across all **7 Grande ABC municipalities** (Santo André, São Bernardo do Campo, São Caetano do Sul, Diadema, Mauá, Ribeirão Pires, and Rio Grande da Serra) using official **PNCP** and **TCESP** open APIs (2025–2026).

> **Neutral scope:** This project measures cross-city price dispersion on identical standardized goods to support shared regional purchasing (*Marketplace Grande ABC*). It does **not** allege fraud or corruption. PNCP figures are contracted/registered ceilings (*Valor Homologado*; **81.9%** of basket value comes from *Atas de Registro de Preços* / SRP verified via official PNCP headers), not guaranteed cash outflow; actual municipal budget execution from TCESP (*Empenhado Líquido*, *Liquidado*, *Pago*) is reported separately.

---

## Key Verified Findings (`v0.2.0`)

From **12,138** deduplicated homologated material winning bids on PNCP (**12,773** raw, 2025–2026; **218** targeted official PNCP tender headers verified with 0 errors) and **886,380** TCESP fiscal rows (**R$ 37.10 billion** in net commitments — **R$ 18.60B** in full-year 2025 + **R$ 18.50B** in Jan–Oct 2026; **R$ 17.76B** liquidated / **R$ 17.33B** paid in 2025):

1. **37 identical competitive-auction items (`R$ 39.50M` contracted across 174 verified winning bids) show `R$ 3.34M` (8.5%) above the 7-city regional median — and up to `R$ 7.31M` (18.5%) vs. the lowest neighbor's winning bid.** Just the top 5 items account for **R$ 2.51M (75.1%)** of all above-median dispersion:
   - **Sinvastatina 20 mg (5 cities, R$ 3.05M):** Mauá paid **R$ 0.0475/pill** (5.0M pills) vs. São Bernardo **R$ 0.1260/pill** (15.45M pills = R$ 1.95M, **2.65×** Mauá — SBC alone sits **R$ 1.02M** above the regional median; basket total above median is **R$ 1.12M** including SA's R$ 99.3k).
   - **Enalapril 20 mg (3 cities, R$ 1.06M):** São Bernardo paid **R$ 0.0350/pill** (3.75M pills) and Mauá paid **R$ 0.0494/pill** (1.0M pills), while Santo André contracted **4.2M pills at R$ 0.2100/pill** (`R$ 882k`, **6.00×** SBC — **R$ 674.5k** above the regional median on one blood-pressure drug).
   - **Álcool Etílico 70% Líquido 1 L (4 cities, R$ 2.03M):** Mauá **R$ 6.15/L**, Santo André **R$ 8.57/L**, Rio Grande da Serra **R$ 10.51/L**, vs. Diadema **R$ 13.39/L** for 120,000 × 1 L bottles (`R$ 1.61M`, **2.18×** Mauá — Diadema alone sits **R$ 462.2k** above median; basket total above median is **R$ 475.3k**).
   - **Álcool em Gel 70% 500 mL (3 cities, R$ 2.45M):** RGS **R$ 10.69**, Santo André **R$ 13.20**, vs. Diadema **R$ 14.72** (**R$ 121.2k** above median).
   - **Luva de Procedimento Látex cx/100 (3 cities, R$ 2.62M):** RGS **R$ 17.01**, São Caetano **R$ 18.15**, Mauá **R$ 18.62** (driven by statutory LC 123/2006 25% ME/EPP reserved-quota lots at R$ 24.00 vs. Mauá's R$ 16.50–17.00 main quota — **R$ 118.8k** lot-level gap above median).

2. **Every city wins on some items and pays above median on others** *(CNPJ coverage note: Diadema and São Caetano procure most bulk SUS medicines via separate entities such as Fundação do ABC — top external TCESP payee in SBC and SCS — so their main municipal CNPJs appear only in supply baskets)*:
   - **Mauá** is cheapest in 11 of 29 baskets (index `0.94×` median), yet paid `1.77×` Santo André's price on Metildopa 250 mg.
   - **Santo André** is cheapest in 6 of 25 baskets (Metildopa 250 mg, Paracetamol 500 mg, Roasted Coffee/kg), yet paid `6.00×` SBC's price on Enalapril 20 mg.
   - **São Bernardo** is cheapest in 5 of 15 baskets (Enalapril 20 mg/10 mg, Azitromicina 500 mg, Refined Sugar), yet paid `2.65×` Mauá on Sinvastatina 20 mg.
   - **Ribeirão Pires** is cheapest in 9 of 29 baskets (A4 copy paper, 200 mL plastic cups, Sertralina 50 mg), yet paid `1.64×–2.04×` on Metformina 850 mg and Metildopa 250 mg.

3. **Zero-cost action under Law 14.133/2021 Art. 23:**
   - Across the 174 verified competitive-auction bids, median auction discount was **43.6%**, yet **23 bids** closed within `<1%` of the estimated price cap. Checking neighbors' recent PNCP winning bids before publishing a tender — and pooling the top 5–10 recurring items through **Consórcio ABC's *Marketplace Grande ABC*** — costs **R$ 0**.

4. **Header-verified data-hygiene discovery — Santo André double-posts 23.0% of PNCP winning bids (`R$ 133.42M`):**
   - Verified strictly by official PNCP tender headers (identical `processo`, `numeroCompra`, and `modalidadeNome`): Santo André's ERP published **52 duplicate tender pairs** (`635` winning-bid rows totaling **R$ 133.42M**, led by `2025/373 == 2025/374` for R$ 36.34M, `2025/328 == 2025/329` for R$ 27.34M, and `2025/409 == 2025/410` for R$ 26.32M). The other 6 municipalities have **0** header-verified duplicates.
   - Using official headers also eliminated false-positive duplicates (two distinct MCMV housing Credenciamentos `SA 2026/45` vs. `2026/46` and two distinct RGS vehicle tenders `2025/123` vs. `2025/125`) and caught slipped items like `SA 2025/277 #3`.

5. **5 naïve-scraper traps explicitly caught and excluded:** 500 g vs. 1 kg coffee (`SA` is cheapest/kg), unstated bag/pack counts (cement, `RPI 2026/9` gloves, `RGS 2026/9 #113` paper), non-comparable modalities/logistics (`SCS 2025/254` bundled point-to-point school meals and PNAE fixed-price family-farm calls), paper cups / `-AJ-` court orders / corrupted `SA 2025/373` unit estimates, and Santo André's header-verified duplicate uploads.

---

## Reproduce Locally

```bash
# 1. Install dependencies (Python 3.11+, uv)
uv sync

# 2. Verify committed results & run all automated checks + screenshots (offline)
uv run pytest -q
uv run python scripts/verify_pipeline.py

# 3. Re-ingest live data from PNCP + TCESP (optional, zero auth)
uv run python -m src.ingest --stage all --workers 16
uv run python -m src.benchmark
```

## License
Apache-2.0 (`LICENSE`, `NOTICE`).

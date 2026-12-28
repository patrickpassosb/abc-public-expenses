# Data Sources & Live Verification Log (`v0.2.1`)

All sources require **zero authentication** and **zero LAI / FOIA requests**. Verified live on **2026-12-28**.

| Source | Endpoint / URL | Coverage & Fields | Known Quirks & Limits |
|---|---|---|---|
| **PNCP Items & Winning Results (MGI)** | `https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/compras/{year}/{seq}/itens` and `.../itens/{n}/resultados` | 2025–2026 itemized descriptions, `materialOuServico`, `unidadeMedida`, `tipoBeneficioNome` (official ME/EPP reserved/exclusive flag), `valorUnitarioEstimado`, `valorTotal`, homologated winning bid (`valorUnitarioHomologado`, `quantidadeHomologada`, `valorTotalHomologado`, `dataResultado`, `niFornecedor`, `dataCancelamento`). Public receipts at `https://pncp.gov.br/app/editais/{cnpj}/{year}/{seq}`. | Direct per-tender endpoints answer in ~0.04s. `SA 2025/373` had unit-entry errors in `valorUnitarioEstimado` (27× above `valorTotal / quantidade`), sanitized automatically. SBC's ERP overwrote `valorUnitarioEstimado = valorUnitarioHomologado` on award day in `SBC 2026/64` & `2026/70` (`11` bids excluded from auction-discount metrics). |
| **PNCP Official Tender Headers (MGI)** | `https://pncp.gov.br/api/consulta/v1/orgaos/{cnpj}/compras/{year}/{seq}` | **218** targeted official headers fetched with 0 errors: `numeroCompra`, `processo`, `modalidadeNome`, `srp`, `objetoCompra`, `unidadeOrgao`. | F5 WAF rate-limits concurrent bursts (`429`); must be fetched strictly sequentially. Proves **52** genuine Santo André dual-connector duplicate pairs (`635` bids / `R$ 133.42M`) and distinguishes real separate Credenciamentos (`SA 2026/45` vs. `2026/46`). SBC's connector sends boolean `"srp": false` even when `objetoCompra` explicitly states `ATA DE REGISTRO DE PREÇOS` (`src/benchmark.py` checks both, yielding the true **99.8%** SRP share). |
| **TCESP (Tribunal de Contas do Estado de São Paulo)** | `https://transparencia.tce.sp.gov.br/api/json/despesas/{slug}/{year}/{month}` | All 7 Grande ABC municipalities: 12 months of 2025 (`488,186` rows, **R$ 18.60B** net committed, **R$ 17.76B** liquidated, **R$ 17.33B** paid) + Jan–Oct 2026 (`398,194` rows, **R$ 18.50B** net committed, **R$ 15.69B** liquidated, **R$ 15.18B** paid). | Uses `evento == "Valor Liquidado"` (not `"Liquidado"`) and includes `"Reforço"` (e.g., R$ 2.09B in Diadema 2026); net commitments = `Empenhado + Reforço - Anulação`. Own municipal CNPJs and `ANONIMO` rows are excluded from `top_external_payee_name` (which tracks the largest separate-CNPJ payee, including municipal RPPS pension autarquias and Fundação do ABC). |
| **IBGE Censo Demográfico 2022** | Official municipal population totals | Used strictly as denominator for TCESP per-capita spending context in `src/config.py`. | Static 2022 census baseline. |

## Verified Municipal Identifiers (7 Grande ABC Cities)

| Code | Municipality | TCESP Slug | Municipal CNPJ (verified on PNCP) | IBGE | Pop. 2022 |
|---|---|---|---|---|---|
| `SA` | Santo André | `santo-andre` | `46522942000130` | `3547809` | 748,919 |
| `SBC` | São Bernardo do Campo | `sao-bernardo-do-campo` | `46523239000147` | `3548708` | 810,729 |
| `SCS` | São Caetano do Sul | `sao-caetano-do-sul` | `59307595000175` | `3548807` | 165,655 |
| `DIA` | Diadema | `diadema` | `46523247000193` | `3513801` | 393,237 |
| `MAU` | Mauá | `maua` | `46522959000198` | `3529401` | 418,261 |
| `RPI` | Ribeirão Pires | `ribeirao-pires` | `46522967000134` | `3543303` | 115,559 |
| `RGS` | Rio Grande da Serra | `rio-grande-da-serra` | `46522975000180` | `3544103` | 44,170 |

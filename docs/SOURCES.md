# Data Sources & Live Verification Log

All sources require **zero authentication** and **zero LAI / FOIA requests**. Verified live on **2026-12-28**.

| Source | Endpoint / URL | Coverage & Fields | Known Quirks & Limits |
|---|---|---|---|
| **PNCP (Portal Nacional de Contratações Públicas — MGI)** | `https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/compras/{year}/{seq}/itens` and `.../itens/{n}/resultados` | 2025–2026 itemized descriptions, `materialOuServico`, `unidadeMedida`, `valorUnitarioEstimado`, homologated winning bid (`valorUnitarioHomologado`, `quantidadeHomologada`, `valorTotalHomologado`, `dataResultado`, `niFornecedor`, `dataCancelamento`). Public receipts at `https://pncp.gov.br/app/editais/{cnpj}/{year}/{seq}`. | Wide multi-month queries on `/api/consulta/v1/contratacoes/publicacao` frequently time out; direct `/api/pncp/v1/orgaos/{cnpj}/compras/{year}/{seq}/itens` answers in ~0.04s. Santo André's ERP double-uploads ~21.5% of winning bids across sequential tender IDs (`594` items / `R$ 237.70M`), which `src/benchmark.py` strictly deduplicates. PNCP totals include *Atas de Registro de Preços* (ceilings, not guaranteed cash outflow). |
| **TCESP (Tribunal de Contas do Estado de São Paulo)** | `https://transparencia.tce.sp.gov.br/api/json/despesas/{slug}/{year}/{month}` | All 7 Grande ABC municipalities: 12 months of 2025 (`488,186` rows, `R$ 20.56B` committed) + Jan–Oct 2026 (`398,194` rows, `R$ 20.22B` committed). Fields: `evento` (`Empenhado`, `Liquidado`, `Valor Pago`, `Anulação`), `vl_despesa`, `id_fornecedor`, `nm_fornecedor`. | Covers all 644 SP municipalities (excluding capital SP which reports to TCMSP). Does not include item-level unit prices (hence paired with PNCP). |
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

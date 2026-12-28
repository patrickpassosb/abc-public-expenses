# Research Charter — Grande ABC Public Expenses

## Core Research Question
Using strictly open, zero-LAI government APIs (PNCP and TCESP), how wide is cross-city winning-bid unit-price dispersion across the 7 neighboring Grande ABC municipalities on identical standardized goods — and what zero-cost procedural changes (reference-price caps and shared regional purchasing) capture that gap?

## Epistemic Taxonomy (Tokens4Humanity Standard)
- **Observed:** Raw official PNCP items, homologated winning bids (`valorUnitarioHomologado`), supplier CNPJs, and TCESP monthly fiscal execution (`Empenhado`, `Liquidado`, `Pago`).
- **Measured:** Exact cross-tender duplicate upload counts (`594` items / `R$ 237.70M` in Santo André), unit-normalized winning prices across 40 verified standardized baskets (`198` bids, `R$ 44.32M`), conservative gap vs. regional median (`R$ 3.60M` / `8.1%`), upper-bound gap vs. regional best (`R$ 7.83M` / `17.7%`), and auction-discount differences (`37.3%` vs. `48.0%`).
- **Hypothesized:** Realizable cash savings if municipalities adopt regional median price caps under Law 14.133/2021 Art. 23 and pool demand through *Marketplace Grande ABC* (depends on actual ARP drawdown rates and delivery/payment terms not stored in PNCP item JSON).
- **Falsified (Naïve Claims Rejected):** That Santo André overpaid 2× on coffee (false — 500 g vs. 1 kg mismatch; SA was cheapest per kg), that Diadema overpaid 9× on plastic cups (false — Diadema bought paper cups), and that raw PNCP sums represent non-duplicated Santo André totals (false — inflated by R$ 237.7M in duplicate uploads).
- **Unknown:** Actual cash drawdown percentage on each *Ata de Registro de Preços* (ARP), unstated pack weights in incomplete PNCP descriptions (e.g., `RPI 2026/9` gloves, `SA/SBC` cement bags), and supplier credit/payment-delay risk premia by municipality.

## Non-Accusatory Neutrality Rule
High unit-price dispersion is **never** equated with fraud or corruption. Legitimate drivers (order size, delivery schedule, payment history, brand/formulation specs, urgency) are explicitly acknowledged, and every single price point links directly to its official `pncp.gov.br` receipt.

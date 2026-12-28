# Contributing

Contributions that strengthen unit-matching precision, add verified São Paulo / Brazilian municipalities, cross-check against Compras.gov.br CATMAT reference prices, or inspect original PDF editais for watchlist items are welcome.

## Rules
1. **Never compare ambiguous units or unstated pack sizes.** If pack count or bag weight is absent from PNCP text, exclude the row from strict baskets until verified against the official PDF edital.
2. **Never allege fraud or corruption.** Keep all copy neutral, receipt-linked, and transparent about *Ata de Registro de Preços* (ARP) ceilings vs. cash outflow.
3. **Pass all verification gates before opening a PR:**
   ```bash
   uv run pytest -q
   uv run python scripts/verify_pipeline.py
   ```
4. **No personal data or API keys** anywhere in the repository.

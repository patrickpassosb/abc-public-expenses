"""Canonical configuration for the 7 Grande ABC municipalities (SP, Brazil).

All municipal CNPJs and TCESP slugs were verified live against:
- https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}
- https://transparencia.tce.sp.gov.br/api/json/despesas/{slug}/{year}/{month}
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Municipality:
    code: str
    name: str
    tcesp_slug: str
    cnpj: str
    ibge: str
    pop_censo_2022: int  # IBGE Censo Demográfico 2022


ABC_MUNICIPALITIES: tuple[Municipality, ...] = (
    Municipality("SA", "Santo André", "santo-andre", "46522942000130", "3547809", 748919),
    Municipality("SBC", "São Bernardo do Campo", "sao-bernardo-do-campo", "46523239000147", "3548708", 810729),
    Municipality("SCS", "São Caetano do Sul", "sao-caetano-do-sul", "59307595000175", "3548807", 165655),
    Municipality("DIA", "Diadema", "diadema", "46523247000193", "3513801", 393237),
    Municipality("MAU", "Mauá", "maua", "46522959000198", "3529401", 418261),
    Municipality("RPI", "Ribeirão Pires", "ribeirao-pires", "46522967000134", "3543303", 115559),
    Municipality("RGS", "Rio Grande da Serra", "rio-grande-da-serra", "46522975000180", "3544103", 44170),
)

MUNICIPALITY_BY_CODE = {m.code: m for m in ABC_MUNICIPALITIES}
MUNICIPALITY_BY_CNPJ = {m.cnpj: m for m in ABC_MUNICIPALITIES}

YEARS: tuple[int, ...] = (2025, 2026)

# Upper probe bounds per city/year verified via binary search + safety buffer.
# The ingester also extends automatically if the last 25 seqs still contain hits.
PNCP_INITIAL_MAX_SEQ: dict[tuple[str, int], int] = {
    ("SA", 2025): 460,
    ("SBC", 2025): 400,
    ("SCS", 2025): 400,
    ("DIA", 2025): 250,
    ("MAU", 2025): 220,
    ("RPI", 2025): 330,
    ("RGS", 2025): 190,
    ("SA", 2026): 480,
    ("SBC", 2026): 670,
    ("SCS", 2026): 310,
    ("DIA", 2026): 210,
    ("MAU", 2026): 190,
    ("RPI", 2026): 310,
    ("RGS", 2026): 160,
}

PNCP_BASE = "https://pncp.gov.br/api/pncp/v1"
PNCP_PORTAL_BASE = "https://pncp.gov.br/app/editais"
TCESP_BASE = "https://transparencia.tce.sp.gov.br/api/json"

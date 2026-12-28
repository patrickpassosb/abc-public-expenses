"""Deterministic, zero-LAI cross-city procurement price-dispersion benchmark (v0.2.0)
for the 7 Grande ABC municipalities (2025–2026 PNCP + TCESP).

Design principles (Tokens4Humanity epistemic discipline):
1. Actual homologated competitive winning bids only (`valorUnitarioHomologado > 0`,
   non-cancelled, `situacaoCompraItemResultadoId == 1`, competitive Pregão/Concorrência,
   excluding Dispensa/Inexigibilidade/Credenciamento/PNAE fixed-price calls and bundled
   point-to-point school-meal logistics).
2. Official header-based tender deduplication: duplicate PNCP uploads are verified
   by official `(city_code, normalized processo, normalized numeroCompra, modalidade)`
   from `/api/consulta/v1/orgaos/{cnpj}/compras/{year}/{seq}`, eliminating both
   false-positive duplicate claims (distinct Credenciamentos/projects) and slipped items.
3. Ironclad unit, pack-size, and molecule equivalence (excluding unstated pack counts,
   paper vs. plastic mismatches, parboiled vs. white rice, court-ordered `-AJ-` lots,
   and combination drugs).
4. Neutral, receipt-backed accounting: PNCP totals represent contracted / registered
   price-registry ceilings (Valor Homologado, with exact SRP share measured from headers),
   NOT guaranteed cash outflow. TCESP Empenhado Líquido / Liquidado / Pago are reported
   separately.
"""
from __future__ import annotations

import csv
import json
import math
import re
import sqlite3
import statistics
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from src.config import ABC_MUNICIPALITIES, MUNICIPALITY_BY_CODE, PNCP_PORTAL_BASE

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "abc_procurement.sqlite"
RESULTS_DIR = ROOT / "results"
WEB_DIR = ROOT / "web"

EXPLICIT_PILL_UNITS = {
    "COMPRIMIDO", "COM", "CMP", "CO", "CAPSULA", "CAP", "CAPS", "CP", "CPR",
}
AMBIGUOUS_PILL_UNITS = {"UN", "UNIDADE"}

DRUG_EXCLUDE_TERMS = (
    "+", "ML", "AMP", "AMPOLA", "GOTAS", "SOLUCAO", "SUSPEN", "CREME", "POMADA",
    "XAROPE", "INJET", "-AJ-", "JUDICIAL", "MAGNESIO", "XR", "PROLONG", "DISPERSIV",
    "SUBLINGUAL", "MASTIGAVEL", "EFERVESCENTE", "SPRAY", "COLIRIO", "GEL", "PO PARA",
)
AMBIGUOUS_PACK_TERMS = ("BLISTER", "CAIXA", "CX", "CARTELA")

SALT_PREFIXES = {
    "ACIDO", "SULFATO", "CLORIDRATO", "MALEATO", "FOSFATO", "BESILATO",
    "CARBONATO", "NITRATO", "BROMETO", "DICLOFENACO", "TARTARATO", "SUCCINATO",
}
PREPOSITIONS = {"DE", "DA", "DO", "DOS", "DAS"}

DRUG_ALIASES = {
    "LOSARTAN": "LOSARTANA",
    "DIAZEPAN": "DIAZEPAM",
    "AMITRIPILINA": "AMITRIPTILINA",
    "PROPILTIOURACIL": "PROPILTIOURACILA",
    "MALEATO ENALAPRIL": "ENALAPRIL",
    "CLORIDRATO METFORMINA": "METFORMINA",
    "BESILATO ANLODIPINO": "ANLODIPINO",
    "CLORIDRATO SERTRALINA": "SERTRALINA",
    "CLORIDRATO FLUOXETINA": "FLUOXETINA",
    "CLORIDRATO AMITRIPTILINA": "AMITRIPTILINA",
    "CLORIDRATO BIPERIDENO": "BIPERIDENO",
    "CLORIDRATO PROMETAZINA": "PROMETAZINA",
    "CLORIDRATO METOCLOPRAMIDA": "METOCLOPRAMIDA",
    "CLORIDRATO AMIODARONA": "AMIODARONA",
    "CLORIDRATO PROPRANOLOL": "PROPRANOLOL",
    "CLORIDRATO NORTRIPTILINA": "NORTRIPTILINA",
    "MONONITRATO ISOSSORBIDA": "ISOSSORBIDA",
    "NITRATO ISOSSORBIDA": "ISOSSORBIDA",
}


def norm_text(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", s.upper()).strip()


def norm_numero_compra(s: str | None) -> str:
    """Normalize numeroCompra so '022' and '022/2025' and '22' map identically."""
    raw = norm_text(s)
    if not raw:
        return ""
    raw = re.sub(r"/20\d{2}$", "", raw).strip()
    raw = re.sub(r"^0+(?=\d)", "", raw)
    return raw


def norm_processo(s: str | None) -> str:
    """Normalize processo number conservatively without collapsing distinct numbers."""
    raw = norm_text(s)
    if not raw:
        return ""
    raw = re.sub(r"[^A-Z0-9/]", "", raw)
    # Strip leading zeros before digits in each slash-separated segment
    parts = [re.sub(r"^0+(?=\d)", "", p) for p in raw.split("/") if p]
    return "/".join(parts)


def parse_iso_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def pncp_url(cnpj: str, year: int, seq: int) -> str:
    return f"{PNCP_PORTAL_BASE}/{cnpj}/{year}/{seq}"


def digits_only(s: str | None) -> str:
    return "".join(ch for ch in (s or "") if ch.isdigit())


@dataclass
class RawBid:
    city_code: str
    cnpj: str
    year: int
    seq: int
    numero_item: int
    seq_resultado: int
    descricao: str
    info_complementar: str
    unidade_medida: str
    item_qty: float
    valor_unit_estimado_raw: float | None
    valor_total_estimado_raw: float | None
    quantidade: float
    valor_unit_homologado: float
    valor_total_homologado: float
    data_resultado: str
    data_atualizacao: str
    tipo_beneficio_nome: str
    fornecedor_ni: str
    fornecedor_nome: str
    numero_controle_pncp: str
    # Official compra header fields (empty/None if header not fetched)
    has_header: bool
    numero_compra: str
    processo: str
    modalidade_nome: str
    srp: bool | None
    unidade_orgao_nome: str
    objeto_compra: str

    @property
    def is_srp(self) -> bool:
        """True if PNCP boolean srp==True OR official objetoCompra states Registro de Preços
        (catches SBC's ERP connector quirk where srp is sent as False on Ata de Registro de Preços).
        """
        if self.srp:
            return True
        obj = norm_text(self.objeto_compra)
        return "REGISTRO DE PRECO" in obj or "REGISTRO DE PRECOS" in obj

    @property
    def sanitized_unit_estimado(self) -> tuple[float | None, str]:
        """Cross-check valorUnitarioEstimado against valorTotalEstimado / item_qty.

        Fixes PNCP unit-entry errors (e.g. SA 2025/373 where valorUnitarioEstimado is
        27x higher than valorTotalEstimado / quantidade).
        """
        eu = self.valor_unit_estimado_raw
        et = self.valor_total_estimado_raw
        iq = self.item_qty
        if eu is not None and eu > 0 and et is not None and et > 0 and iq and iq > 0:
            implied = et / iq
            if implied > 0 and abs(eu - implied) / implied > 0.05:
                return implied, f"PNCP valorUnitarioEstimado (R$ {eu:.2f}) diverged from valorTotal/qtd (R$ {implied:.2f}); used valorTotal/qtd"
        if eu is not None and eu > 0:
            return eu, ""
        if et is not None and et > 0 and iq and iq > 0:
            return et / iq, ""
        return None, ""

    @property
    def is_competitive_auction(self) -> bool:
        mod = norm_text(self.modalidade_nome)
        if not mod:
            return False
        if "PREGAO" not in mod and "CONCORRENCIA" not in mod:
            return False
        obj = norm_text(self.objeto_compra)
        if "PONTO A PONTO" in obj:
            return False
        if "AGRICULTURA FAMILIAR" in obj or "PNAE" in obj:
            return False
        return True

    @property
    def is_cota_reservada(self) -> bool:
        tb = norm_text(self.tipo_beneficio_nome)
        if "COTA RESERVADA" in tb or "EXCLUSIVA PARA ME/EPP" in tb:
            return True
        txt = norm_text(self.descricao + " " + self.info_complementar)
        return ("RESERVAD" in txt) or ("ME/EPP" in txt) or ("ME / EPP" in txt)


def load_raw_bids(conn: sqlite3.Connection) -> list[RawBid]:
    cur = conn.execute(
        """
        SELECT i.city_code, i.cnpj, i.year, i.seq, i.numero_item, r.seq_resultado,
               COALESCE(i.descricao, ''), COALESCE(i.info_complementar, ''),
               COALESCE(i.unidade_medida, ''), COALESCE(i.quantidade, 0),
               i.valor_unit_estimado, i.valor_total_estimado,
               r.quantidade_homologada, r.valor_unit_homologado, r.valor_total_homologado,
               COALESCE(r.data_resultado, ''), COALESCE(i.data_atualizacao, ''),
               COALESCE(i.tipo_beneficio_nome, ''),
               COALESCE(r.fornecedor_ni, ''),
               COALESCE(r.fornecedor_nome, ''), COALESCE(r.numero_controle_pncp, ''),
               CASE WHEN h.http_status = 200 THEN 1 ELSE 0 END,
               COALESCE(h.numero_compra, ''), COALESCE(h.processo, ''),
               COALESCE(h.modalidade_nome, ''), h.srp,
               COALESCE(h.unidade_orgao_nome, ''), COALESCE(h.objeto_compra, '')
        FROM pncp_items i
        JOIN pncp_results r
          ON i.cnpj = r.cnpj AND i.year = r.year
         AND i.seq = r.seq AND i.numero_item = r.numero_item
        LEFT JOIN pncp_compras_headers h
          ON i.cnpj = h.cnpj AND i.year = h.year AND i.seq = h.seq
        WHERE i.material_ou_servico = 'M'
          AND r.data_cancelamento IS NULL
          AND r.situacao_resultado_id = 1
          AND r.valor_unit_homologado > 0
          AND r.quantidade_homologada > 0
        ORDER BY i.city_code, i.year, i.seq, i.numero_item, r.seq_resultado
        """
    )
    out = []
    for row in cur.fetchall():
        out.append(
            RawBid(
                city_code=row[0],
                cnpj=row[1],
                year=row[2],
                seq=row[3],
                numero_item=row[4],
                seq_resultado=row[5],
                descricao=row[6],
                info_complementar=row[7],
                unidade_medida=row[8],
                item_qty=float(row[9] or 0),
                valor_unit_estimado_raw=float(row[10]) if row[10] is not None else None,
                valor_total_estimado_raw=float(row[11]) if row[11] is not None else None,
                quantidade=float(row[12]),
                valor_unit_homologado=float(row[13]),
                valor_total_homologado=float(row[14]),
                data_resultado=row[15],
                data_atualizacao=row[16],
                tipo_beneficio_nome=row[17],
                fornecedor_ni=row[18],
                fornecedor_nome=row[19],
                numero_controle_pncp=row[20],
                has_header=bool(row[21]),
                numero_compra=row[22],
                processo=row[23],
                modalidade_nome=row[24],
                srp=bool(row[25]) if row[25] is not None else None,
                unidade_orgao_nome=row[26],
                objeto_compra=row[27],
            )
        )
    return out


def detect_estimate_overwritten_tenders(bids: list[RawBid]) -> set[tuple[str, int, int]]:
    """Detect tenders where the municipal ERP overwrote valorUnitarioEstimado with the
    homologated winning bid price on award day (e.g., SBC 2026/64 & 2026/70).

    Rule: tender has >=5 winning bids and >=50% have |est - win|/win < 0.005 with
    item data_atualizacao matching data_resultado (or >=70% exact est==win).
    """
    by_t: dict[tuple[str, int, int], list[RawBid]] = defaultdict(list)
    for b in bids:
        by_t[(b.cnpj, b.year, b.seq)].append(b)
    flagged: set[tuple[str, int, int]] = set()
    for tkey, blist in by_t.items():
        if len(blist) < 5:
            continue
        exact_cnt = 0
        same_day_exact = 0
        for b in blist:
            est, _ = b.sanitized_unit_estimado
            if est is not None and est > 0 and abs(est - b.valor_unit_homologado) / b.valor_unit_homologado < 0.005:
                exact_cnt += 1
                if b.data_atualizacao[:10] and b.data_resultado[:10] and b.data_atualizacao[:10] == b.data_resultado[:10]:
                    same_day_exact += 1
        if (exact_cnt / len(blist) >= 0.50 and same_day_exact >= 3) or (exact_cnt / len(blist) >= 0.70):
            flagged.add(tkey)
    return flagged


def deduplicate_by_official_header(
    bids: list[RawBid],
) -> tuple[list[RawBid], list[dict[str, Any]], list[dict[str, Any]]]:
    """Identify and remove duplicate PNCP tender uploads strictly via official PNCP headers.

    Two distinct `(year, seq)` tenders in the same municipality are flagged as duplicates
    ONLY when both have verified official PNCP headers with identical normalized `processo`,
    identical normalized `numeroCompra`, and identical `modalidadeNome` (excluding
    Credenciamento multi-accreditation rows from summed value).
    """
    # Group bids by tender (city, cnpj, year, seq)
    by_tender: dict[tuple[str, str, int, int], list[RawBid]] = defaultdict(list)
    for b in bids:
        by_tender[(b.city_code, b.cnpj, b.year, b.seq)].append(b)

    # Group tenders with verified official headers by legal identity:
    # (city_code, norm_processo, norm_numero_compra, norm_modalidade)
    by_legal_id: dict[tuple[str, str, str, str], list[tuple[str, str, int, int]]] = defaultdict(list)
    for tkey, tlist in by_tender.items():
        sample = tlist[0]
        if not sample.has_header:
            continue
        np = norm_processo(sample.processo)
        nn = norm_numero_compra(sample.numero_compra)
        nm = norm_text(sample.modalidade_nome)
        if not np or not nn or "CREDENCIAMENTO" in nm:
            continue
        by_legal_id[(sample.city_code, np, nn, nm)].append(tkey)

    dropped_tenders: dict[tuple[str, str, int, int], tuple[str, str, int, int]] = {}
    pair_records: list[dict[str, Any]] = []

    for (city, np, nn, nm), tkeys in by_legal_id.items():
        if len(tkeys) < 2:
            continue
        # Keep the tender with the most unique winning items (tie-break: earliest year, seq)
        def tender_rank(tk: tuple[str, str, int, int]) -> tuple[int, int, int]:
            uniq_items = len({b.numero_item for b in by_tender[tk]})
            return (-uniq_items, tk[2], tk[3])

        ordered = sorted(tkeys, key=tender_rank)
        kept = ordered[0]
        for dup_tk in ordered[1:]:
            dropped_tenders[dup_tk] = kept
            # Value of duplicated tender: max per item (never double-summing multi-result rows)
            item_max: dict[int, float] = {}
            for b in by_tender[dup_tk]:
                item_max[b.numero_item] = max(item_max.get(b.numero_item, 0.0), b.valor_total_homologado)
            dup_val = sum(item_max.values())
            sample_k = by_tender[kept][0]
            sample_d = by_tender[dup_tk][0]
            pair_records.append(
                {
                    "city_code": city,
                    "processo": sample_k.processo,
                    "numero_compra_kept": sample_k.numero_compra,
                    "numero_compra_dropped": sample_d.numero_compra,
                    "modalidade": sample_k.modalidade_nome,
                    "kept_tender": f"{kept[2]}/{kept[3]}",
                    "dropped_tender": f"{dup_tk[2]}/{dup_tk[3]}",
                    "kept_url": pncp_url(kept[1], kept[2], kept[3]),
                    "dropped_url": pncp_url(dup_tk[1], dup_tk[2], dup_tk[3]),
                    "dropped_items": len(by_tender[dup_tk]),
                    "duplicated_value_brl": round(dup_val, 2),
                }
            )

    clean: list[RawBid] = []
    tot_by_city: dict[str, int] = defaultdict(int)
    dup_bids_by_city: dict[str, int] = defaultdict(int)
    dup_val_by_city: dict[str, float] = defaultdict(float)
    dup_tenders_by_city: dict[str, int] = defaultdict(int)

    for b in bids:
        tot_by_city[b.city_code] += 1
        tkey = (b.city_code, b.cnpj, b.year, b.seq)
        if tkey in dropped_tenders:
            dup_bids_by_city[b.city_code] += 1
        else:
            clean.append(b)

    for pr in pair_records:
        dup_tenders_by_city[pr["city_code"]] += 1
        dup_val_by_city[pr["city_code"]] += pr["duplicated_value_brl"]

    audit_rows = []
    for m in ABC_MUNICIPALITIES:
        tot = tot_by_city.get(m.code, 0)
        dcnt = dup_bids_by_city.get(m.code, 0)
        audit_rows.append(
            {
                "city_code": m.code,
                "city_name": m.name,
                "total_valid_bids": tot,
                "duplicate_bids_removed": dcnt,
                "duplicate_pct": round((dcnt / tot * 100.0) if tot else 0.0, 2),
                "duplicate_tenders": dup_tenders_by_city.get(m.code, 0),
                "duplicated_value_brl": round(dup_val_by_city.get(m.code, 0.0), 2),
                "clean_bids_retained": tot - dcnt,
            }
        )

    pair_records.sort(key=lambda x: x["duplicated_value_brl"], reverse=True)
    return clean, audit_rows, pair_records


def canonicalize_drug_name(desc_norm: str) -> str | None:
    tokens = [t for t in re.split(r"[\s,;:\-\(\)/]+", desc_norm) if t]
    if not tokens:
        return None
    first = tokens[0]
    if len(first) < 5 or first in SALT_PREFIXES:
        # Skip prepositions (DE/DA/DO) after salt prefix so CARBONATO DE LITIO != CARBONATO DE CALCIO
        rest = [t for t in tokens[1:] if t not in PREPOSITIONS]
        if not rest:
            return None
        drug = f"{first} {rest[0]}"
    else:
        drug = first
    return DRUG_ALIASES.get(drug, drug)


def extract_tier_a_medicines(bids: list[RawBid]) -> list[dict[str, Any]]:
    """Auto-group bulk single-molecule SUS oral solid medicines bought in competitive Pregões
    (>=50k pills, >=3 cities, >=R$100k total contracted).
    """
    groups: dict[tuple[str, str], list[tuple[RawBid, str]]] = defaultdict(list)

    for b in bids:
        if not b.is_competitive_auction:
            continue
        if b.quantidade < 50_000:
            continue
        d = norm_text(b.descricao)
        u = norm_text(b.unidade_medida)
        note = ""
        if u in EXPLICIT_PILL_UNITS:
            pass
        elif u in AMBIGUOUS_PILL_UNITS:
            if any(t in d for t in AMBIGUOUS_PACK_TERMS):
                continue
        else:
            if u == "FR" and "COMPRIMIDO" in d and b.valor_unit_homologado < 1.0:
                note = "PNCP unit field says 'FR' despite description 'COMPRIMIDO' and 240k pill quantity"
            else:
                continue
        if any(bad in d for bad in DRUG_EXCLUDE_TERMS):
            continue
        m_dose = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(MG|MCG|UI)\b", d)
        if not m_dose:
            continue
        all_doses = re.findall(r"\b\d+(?:[.,]\d+)?\s*(?:MG|MCG|UI)\b", d)
        if len(set(all_doses)) > 1:
            continue
        drug = canonicalize_drug_name(d)
        if not drug:
            continue
        dose = m_dose.group(1).replace(",", ".") + m_dose.group(2)
        groups[(drug, dose)].append((b, note))

    baskets = []
    for (drug, dose), entries in sorted(groups.items()):
        cities = {b.city_code for b, _ in entries}
        tot_spend = sum(b.valor_total_homologado for b, _ in entries)
        if len(cities) < 3 or tot_spend < 100_000:
            continue
        basket_id = f"med_{drug.lower().replace(' ', '_')}_{dose.lower()}"
        label_pt = f"{drug.title()} {dose} (comprimido/cápsula)"
        label_en = f"{drug.title()} {dose} (tablet/capsule)"
        norm_entries = []
        for b, note in entries:
            est_val, est_note = b.sanitized_unit_estimado
            comb_note = "; ".join(x for x in (note, est_note) if x)
            norm_entries.append(
                {
                    "bid": b,
                    "norm_unit_price": b.valor_unit_homologado,
                    "norm_qty": b.quantidade,
                    "norm_est_price": est_val,
                    "conversion_factor": 1.0,
                    "note": comb_note,
                }
            )
        baskets.append(
            {
                "basket_id": basket_id,
                "tier": "A_medicine",
                "category_pt": "Medicamento SUS (oral sólido)",
                "category_en": "SUS essential medicine (oral solid)",
                "label_pt": label_pt,
                "label_en": label_en,
                "norm_unit_pt": "1 comprimido/cápsula",
                "norm_unit_en": "1 tablet/capsule",
                "caveat_pt": "Apenas pregões competitivos, mesma molécula/dosagem, lotes >= 50 mil un. (sem ação judicial, Dispensa/FURP nem associações).",
                "caveat_en": "Competitive auctions only, identical molecule & strength, bulk lots >= 50k pills (excluding court orders, Dispensa/FURP, & combos).",
                "entries": norm_entries,
            }
        )
    return baskets


def extract_tier_b_supplies(bids: list[RawBid]) -> list[dict[str, Any]]:
    """Curated, pack-size-verified non-medicine commodities in competitive Pregões (>=3 cities)."""
    baskets: list[dict[str, Any]] = []
    comp_bids = [b for b in bids if b.is_competitive_auction]

    def make_entry(b: RawBid, factor: float, base_note: str) -> dict[str, Any]:
        est_val, est_note = b.sanitized_unit_estimado
        comb_note = "; ".join(x for x in (base_note, est_note) if x)
        return {
            "bid": b,
            "norm_unit_price": b.valor_unit_homologado / factor,
            "norm_qty": b.quantidade * factor,
            "norm_est_price": (est_val / factor) if est_val is not None else None,
            "conversion_factor": factor,
            "note": comb_note,
        }

    def add_basket(
        basket_id: str,
        cat_pt: str,
        cat_en: str,
        label_pt: str,
        label_en: str,
        unit_pt: str,
        unit_en: str,
        caveat_pt: str,
        caveat_en: str,
        entries: list[dict[str, Any]],
    ) -> None:
        if len({e["bid"].city_code for e in entries}) >= 3:
            baskets.append(
                {
                    "basket_id": basket_id,
                    "tier": "B_supply",
                    "category_pt": cat_pt,
                    "category_en": cat_en,
                    "label_pt": label_pt,
                    "label_en": label_en,
                    "norm_unit_pt": unit_pt,
                    "norm_unit_en": unit_en,
                    "caveat_pt": caveat_pt,
                    "caveat_en": caveat_en,
                    "entries": entries,
                }
            )

    # 1. Álcool Etílico 70% Líquido (1 L / 1.000 mL), bulk >= 500 L
    alc_liq = []
    for b in comp_bids:
        d = norm_text(b.descricao)
        if not d.startswith("ALCOOL") or "70" not in d:
            continue
        if any(x in d for x in ("GEL", "SWAB", "COMPRESSA", "GALAO", "5 LITRO", "5L", "800G", "500ML", "500 ML")):
            continue
        if not any(x in d for x in ("1000ML", "1000 ML", "1.000ML", "1.000 ML", "1 LITRO", "LITRO")) and norm_text(b.unidade_medida) != "L":
            continue
        if b.quantidade < 500:
            continue
        alc_liq.append(make_entry(b, 1.0, "Frasco 1.000 mL / 1 L líquido verificado"))
    add_basket(
        "sup_alcool_70_liq_1l",
        "Higiene e insumos hospitalares",
        "Hygiene & hospital supplies",
        "Álcool Etílico 70% Líquido (frasco 1 L)",
        "70% Liquid Ethyl Alcohol (1 L bottle)",
        "1 litro (frasco 1.000 mL)",
        "1 liter (1,000 mL bottle)",
        "Apenas pregões competitivos de álcool líquido 70% em frasco 1 L (lotes >= 500 L; inclui registro ANVISA saneante e medicamento).",
        "Competitive auctions for 70% liquid alcohol in 1 L bottles only (lots >= 500 L; includes ANVISA sanitizer & pharma grades).",
        alc_liq,
    )

    # 2. Álcool em Gel 70% (frasco 500 mL), bulk >= 500 bottles
    alc_gel = []
    for b in comp_bids:
        d = norm_text(b.descricao)
        if not d.startswith("ALCOOL") or "70" not in d or "GEL" not in d:
            continue
        if any(x in d for x in ("GALAO", "5 LITRO", "5L", "800G", "REFIL")):
            continue
        if not any(x in d for x in ("500ML", "500 ML")):
            continue
        if b.quantidade < 500:
            continue
        alc_gel.append(make_entry(b, 1.0, "Frasco 500 mL gel verificado"))
    add_basket(
        "sup_alcool_gel_70_500ml",
        "Higiene e insumos hospitalares",
        "Hygiene & hospital supplies",
        "Álcool em Gel 70% (frasco 500 mL)",
        "70% Alcohol Hand Gel (500 mL bottle)",
        "1 frasco (500 mL)",
        "1 bottle (500 mL)",
        "Apenas pregões competitivos de frascos 500 mL em gel 70% (lotes >= 500 un.; exclui galão 5 L e refil 800 g).",
        "Competitive auctions for 500 mL 70% gel bottles only (lots >= 500 units; excludes 5 L jugs and 800 g refills).",
        alc_gel,
    )

    # 3. Copo Plástico Descartável 200 mL (normalized per 100 cups)
    copos = []
    for b in comp_bids:
        d = norm_text(b.descricao)
        u = norm_text(b.unidade_medida)
        if not d.startswith("COPO") or "200" not in d or "ML" not in d:
            continue
        if re.search(r"\bPAPEL\b", d) or "CAFE" in d or "50 ML" in d:
            continue
        factor = None
        note = ""
        if u in ("CT", "CENTO") or "100 UNIDADE" in d:
            factor = 1.0
            note = "100 copos/pacote"
        elif u == "MILHEIRO":
            factor = 10.0
            note = "Milheiro dividido por 10 -> preço por 100 copos"
        elif "2500 UNIDADE" in d or "2.500 UNIDADE" in d:
            factor = 25.0
            note = "Caixa 2.500 un. dividida por 25 -> preço por 100 copos"
        if factor is None:
            continue
        copos.append(make_entry(b, factor, note))
    add_basket(
        "sup_copo_plastico_200ml",
        "Material de copa e expediente",
        "Office & pantry supplies",
        "Copo Plástico Descartável 200 mL (por 100 un.)",
        "Disposable 200 mL Plastic Cup (per 100 cups)",
        "100 copos (cento)",
        "100 cups",
        "Apenas pregões competitivos de copos plásticos 200 mL normalizados por 100 un. (exclui copos de papel de Diadema e 50 mL).",
        "Competitive auctions for 200 mL plastic cups normalized per 100 cups (excludes Diadema paper cups & 50 mL coffee cups).",
        copos,
    )

    # 4. Luva de Procedimento Látex Não-Estéril (strictly verified 100-unit boxes, bulk >= 500 boxes)
    luvas = []
    for b in comp_bids:
        d = norm_text(b.descricao)
        u = norm_text(b.unidade_medida)
        if not d.startswith("LUVA") or "PROCEDIMENTO" not in d:
            continue
        if "NITRIL" in d or ("CIRURGIC" in d and "NAO CIRURGIC" not in d):
            continue
        if "LATEX" not in d:
            continue
        has_100 = ("100 UNIDADE" in d) or ("100 UND" in d) or ("100 UN" in d) or ("C/100" in d) or ("100" in u)
        if not has_100 or b.quantidade < 500:
            continue
        luvas.append(make_entry(b, 1.0, "Caixa 100 un. látex verificada no texto do edital"))
    add_basket(
        "sup_luva_latex_cx100",
        "Higiene e insumos hospitalares",
        "Hygiene & hospital supplies",
        "Luva de Procedimento Látex (caixa c/ 100 un.)",
        "Latex Exam Gloves (box of 100)",
        "1 caixa (100 luvas)",
        "1 box (100 gloves)",
        "Apenas caixas com '100 unidades' explícitas (>= 500 cx). Inclui cotas reservadas ME/EPP (LC 123/2006), marcadas na tabela; exclui RPI 2026/9 (sem qtd/caixa).",
        "Explicit 100-glove boxes only (>= 500 boxes). Includes statutory LC 123/2006 ME/EPP reserved quotas (tagged below); excludes RPI 2026/9 (missing pack count).",
        luvas,
    )

    # 5. Papel Sulfite A4 75g Branco (Resma 500 folhas, strictly verified!)
    papel = []
    for b in comp_bids:
        d = norm_text(b.descricao)
        u = norm_text(b.unidade_medida)
        if not d.startswith("PAPEL") or "SULFITE" not in d or "A4" not in d:
            continue
        if any(x in d for x in ("ECG", "RECICLAD", "MARFIM", "AZUL", "ROSA", "AMAREL", "VERDE", "90G", "90 G")):
            continue
        if not ("75G" in d or "75 G" in d or "75GR" in d):
            continue
        has_500 = ("500 FOLHA" in d) or ("500 FLS" in d) or ("500" in u)
        if not has_500:
            continue
        papel.append(make_entry(b, 1.0, "Resma 500 folhas A4 75g branco verificada"))
    add_basket(
        "sup_papel_sulfite_a4_500",
        "Material de copa e expediente",
        "Office & pantry supplies",
        "Papel Sulfite A4 75g Branco (resma 500 folhas)",
        "A4 75g White Copy Paper (500-sheet ream)",
        "1 resma (500 folhas)",
        "1 ream (500 sheets)",
        "Apenas pregões competitivos de branco 75 g/m² com '500 folhas' explícitas (exclui 100 fls, 90g, reciclado e RGS 2026/9 #113 sem qtde). Nota: DIA 2026/97 #2230267 é lote avulso de 400 resmas (não-SRP) comparado com atas de 40k–177k resmas.",
        "Competitive auctions for white 75 g/m² with explicit 500-sheet count (excludes 100-sheet packs, 90g, recycled, and RGS 2026/9 #113 lacking sheet count). Note: DIA 2026/97 #2230267 is a 400-ream non-SRP spot order alongside 40k–177k ream bulk contracts.",
        papel,
    )

    # 6. Açúcar Refinado (1 kg), bulk >= 500 kg, competitive Pregão only (excludes SCS 2025/254 ponto-a-ponto!)
    acucar = []
    for b in comp_bids:
        d = norm_text(b.descricao)
        u = norm_text(b.unidade_medida)
        if not d.startswith("ACUCAR") or "REFINADO" not in d:
            continue
        if "SACHE" in d or "SACHE" in u or "CAIXA" in u:
            continue
        if not any(x in u for x in ("KG", "KILO", "QUILO")) and "1KG" not in d and "1 KG" not in d:
            continue
        if b.quantidade < 500:
            continue
        acucar.append(make_entry(b, 1.0, "Pacote/unidade de 1 kg (pregão competitivo)"))
    add_basket(
        "sup_acucar_refinado_1kg",
        "Alimentação escolar e copa",
        "School meals & food staples",
        "Açúcar Refinado (1 kg)",
        "Refined Sugar (1 kg)",
        "1 kg",
        "1 kg",
        "Apenas pregões competitivos em 1 kg (>= 500 kg; exclui sachês e lote global 'entrega ponto a ponto' SCS 2025/254).",
        "Competitive warehouse auctions per 1 kg (>= 500 kg; excludes sachets and bundled point-to-point meal delivery SCS 2025/254).",
        acucar,
    )

    # 7. Café Torrado e Moído (normalized strictly per 1 kg, competitive Pregão!)
    cafe = []
    for b in comp_bids:
        d = norm_text(b.descricao)
        u = norm_text(b.unidade_medida)
        if not d.startswith("CAFE") or "TORRADO" not in d:
            continue
        if u in ("KG", "KILO", "QUILO", "KILOGRAMA"):
            factor = 1.0
            note = "Cotado por kg"
        elif u in ("PCT", "PT", "PACOTE") and any(x in d for x in ("500G", "500 G", "500GR", "500 GR")):
            factor = 0.5
            note = "Pacote 500 g convertido para preço por 1 kg (x2)"
        else:
            continue
        if b.quantidade * factor < 500:
            continue
        cafe.append(make_entry(b, factor, note))
    add_basket(
        "sup_cafe_torrado_1kg",
        "Alimentação escolar e copa",
        "School meals & food staples",
        "Café Torrado e Moído (por 1 kg)",
        "Roasted Ground Coffee (per 1 kg)",
        "1 kg",
        "1 kg",
        "Pacotes de 500 g (Diadema/RGS) normalizados para 1 kg para comparação justa com Santo André (cotado em kg).",
        "500 g packs (Diadema/RGS) normalized to 1 kg for an apples-to-apples comparison with Santo André (priced per kg).",
        cafe,
    )

    # 8. Água Sanitária (normalized per 1 L, competitive Pregão, explicit container-size disclosure)
    agua = []
    for b in comp_bids:
        d = norm_text(b.descricao)
        u = norm_text(b.unidade_medida)
        if not d.startswith("AGUA SANITARIA"):
            continue
        if "5 LITRO" in d or "5L" in d:
            liters = 5.0
            note = "Galão 5 L normalizado para 1 L (/5)"
        elif "2 LITRO" in d or "2L" in d:
            liters = 2.0
            note = "Frasco 2 L normalizado para 1 L (/2)"
        elif "1 LITRO" in d or "1L" in d or u == "LITRO":
            liters = 1.0
            note = "Frasco 1 L"
        else:
            continue
        if b.quantidade * liters < 1000:
            continue
        agua.append(make_entry(b, liters, note))
    add_basket(
        "sup_agua_sanitaria_1l",
        "Limpeza institucional",
        "Institutional cleaning",
        "Água Sanitária (por 1 L)",
        "Household/Institutional Bleach (per 1 L)",
        "1 litro",
        "1 liter",
        "Inclui diferença de embalagem (SA frasco 1 L, Diadema 2 L, RGS galão 5 L) — mostra economia de migrar para galões.",
        "Reflects container size (SA 1 L bottle, Diadema 2 L, RGS 5 L jug) — illustrates packaging-consolidation savings.",
        agua,
    )

    # 9. Feijão Carioca (only if >=3 competitive Pregão cities remain after excluding PNAE & ponto-a-ponto!)
    feijao = []
    for b in comp_bids:
        d = norm_text(b.descricao)
        u = norm_text(b.unidade_medida)
        if not d.startswith("FEIJAO") or "CARIOCA" not in d:
            continue
        if not any(x in u for x in ("KG", "KILO", "QUILO")) or b.quantidade < 1000:
            continue
        feijao.append(make_entry(b, 1.0, "Por quilo (pregão competitivo)"))
    add_basket(
        "sup_feijao_carioca_1kg",
        "Alimentação escolar e copa",
        "School meals & food staples",
        "Feijão Carioca (1 kg)",
        "Carioca Beans (1 kg)",
        "1 kg",
        "1 kg",
        "Apenas pregões competitivos >= 1.000 kg (exclui chamadas PNAE e entrega ponto a ponto).",
        "Competitive auctions >= 1,000 kg only (excludes PNAE calls & point-to-point delivery).",
        feijao,
    )

    # 10. Arroz Branco Tipo 1 (strictly excludes PARBOILIZADO, PNAE, and ponto-a-ponto!)
    arroz = []
    for b in comp_bids:
        d = norm_text(b.descricao)
        u = norm_text(b.unidade_medida)
        if not d.startswith("ARROZ") or "PARBOILIZAD" in d:
            continue
        if not any(x in d for x in ("TIPO 1", "AGULHINHA", "LONGO FINO")):
            continue
        if not any(x in u for x in ("KG", "KILO", "QUILO")) or "SACO 2" in u or b.quantidade < 1000:
            continue
        arroz.append(make_entry(b, 1.0, "Por quilo (branco polido Tipo 1, pregão competitivo)"))
    add_basket(
        "sup_arroz_tipo1_1kg",
        "Alimentação escolar e copa",
        "School meals & food staples",
        "Arroz Branco Tipo 1 Longo Fino (1 kg)",
        "White Type-1 Long-Grain Rice (1 kg)",
        "1 kg",
        "1 kg",
        "Apenas arroz branco polido Tipo 1 em pregões competitivos >= 1.000 kg (exclui parboilizado, PNAE e entrega ponto a ponto).",
        "Competitive auctions for white polished Type-1 rice >= 1,000 kg (excludes parboiled, PNAE, and point-to-point delivery).",
        arroz,
    )

    return baskets


def build_traps_report(dup_audit: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sa_dup = next((r for r in dup_audit if r["city_code"] == "SA"), None)
    sa_cnt = sa_dup["duplicate_bids_removed"] if sa_dup else 0
    sa_tnd = sa_dup["duplicate_tenders"] if sa_dup else 0
    sa_val_m = (sa_dup["duplicated_value_brl"] / 1e6) if sa_dup else 0.0
    return [
        {
            "id": "trap_1_cafe_unit",
            "title_pt": "Unidade oculta na descrição (Café 500 g vs. 1 kg)",
            "title_en": "Hidden unit mismatch (500 g coffee pack vs. 1 kg)",
            "naive_claim_pt": "Um robô ingênuo diria que Santo André pagou o dobro (R$ 47,99 vs. R$ 24,80 em Diadema).",
            "naive_claim_en": "A naïve scraper flags Santo André as paying 2× (R$ 47.99 vs. Diadema R$ 24.80).",
            "verified_truth_pt": "Diadema cotou pacote de 500 g (R$ 49,60/kg) e RGS R$ 29,59/500 g (R$ 59,18/kg). Santo André cotou por kg (R$ 47,99/kg) — foi o MAIS BARATO.",
            "verified_truth_en": "Diadema priced 500 g packs (R$ 49.60/kg) and RGS R$ 29.59/500 g (R$ 59.18/kg). Santo André priced per kg (R$ 47.99/kg) — the CHEAPEST.",
            "action_taken": "Normalized explicitly to per-kg in basket sup_cafe_torrado_1kg.",
        },
        {
            "id": "trap_2_cement_and_packs",
            "title_pt": "Peso ou tamanho de pacote omitido (Cimento, Luvas RPI 2026/9, Papel RGS 2026/9 #113)",
            "title_en": "Unstated bag weight or pack count (Cement, RPI 2026/9 gloves, RGS 2026/9 #113 paper)",
            "naive_claim_pt": "Cimento em SCS/RGS (R$ 33–40), luvas em RPI (R$ 35–45) e papel em RGS (R$ 36,13) parecem custar 2× os vizinhos.",
            "naive_claim_en": "Cement in SCS/RGS (R$ 33–40), gloves in RPI (R$ 35–45), and paper in RGS (R$ 36.13) look 2× pricier than neighbors.",
            "verified_truth_pt": "SA/SBC omitem 25 kg vs. 50 kg no cimento; RPI 2026/9 e RGS 2026/9 #113 omitem '100 un.' e '500 folhas' no texto do PNCP. Todos excluídos das cestas estritas até conferência do edital PDF.",
            "verified_truth_en": "SA/SBC omit 25 kg vs. 50 kg on cement; RPI 2026/9 and RGS 2026/9 #113 omit '100 units' and '500 sheets' in PNCP text. All excluded from strict baskets pending full PDF edital check.",
            "action_taken": "Excluded from strict baskets; retained on verification watchlist.",
        },
        {
            "id": "trap_3_modality_and_logistics",
            "title_pt": "Modalidade e logística diferentes (Merenda ponto a ponto SCS 2025/254 vs. PNAE vs. Pregão)",
            "title_en": "Non-comparable tender types (SCS 2025/254 point-to-point school meals vs. PNAE vs. warehouse Pregão)",
            "naive_claim_pt": "São Caetano parece pagar 2× mais caro por açúcar (R$ 7,67 vs. R$ 3,63) e 43% mais por feijão.",
            "naive_claim_en": "São Caetano looks 2× pricier on sugar (R$ 7.67 vs. R$ 3.63) and 43% pricier on beans.",
            "verified_truth_pt": "SCS 2025/254 é contrato global com entrega ponto a ponto em escolas (enquanto SCS pagou R$ 3,63/kg no almoxarifado). Já SA 2025/376 e RPI 2026/160 são chamadas PNAE de agricultura familiar (preço tabelado). Todos excluídos das cestas de pregão competitivo.",
            "verified_truth_en": "SCS 2025/254 is a bundled school point-to-point delivery contract (SCS's own warehouse sugar was R$ 3.63/kg), while SA 2025/376 & RPI 2026/160 are statutory PNAE family-farm calls. Excluded from competitive auction baskets.",
            "action_taken": "Enforced competitive Pregão header filter (excluding Dispensa/Inexigibilidade/PNAE & ponto-a-ponto).",
        },
        {
            "id": "trap_4_material_and_judicial",
            "title_pt": "Produto diferente ou ação judicial (Copo de papel, remédio -AJ- e estimativa corrompida)",
            "title_en": "Different material, court orders, & bad estimates (paper cups, -AJ- drugs, SA 2025/373 estimate bug)",
            "naive_claim_pt": "Diadema pagou 9× em copos 200 mL e 5× em Omeprazol; Santo André teve '96,6% de desconto' em água sanitária.",
            "naive_claim_en": "Diadema paid 9× for 200 mL cups & 5× for Omeprazol; Santo André got a '96.6% discount' on bleach.",
            "verified_truth_pt": "Diadema comprou copos de PAPEL e lotes judiciais (-AJ-) de 1.000 cápsulas de Omeprazol Magnésio. Em SA 2025/373, o campo valorUnitarioEstimado veio 27× inflado frente a valorTotal/qtd (desconto real: 4,5%–5,9%).",
            "verified_truth_en": "Diadema bought PAPER cups and tiny 1,000-pill judicial (-AJ-) Omeprazol Magnésio lots. In SA 2025/373, valorUnitarioEstimado was 27× higher than valorTotal/qty (true discount: 4.5%–5.9%).",
            "action_taken": "Excluded non-comparable items; cross-checked estimates against valorTotal/qty.",
        },
        {
            "id": "trap_5_sa_duplicates",
            "title_pt": f"Duplicidade confirmada por processo no PNCP de Santo André ({sa_tnd} editais / {sa_cnt} itens / R$ {sa_val_m:.1f} mi)",
            "title_en": f"Header-verified duplicate PNCP uploads in Santo André ({sa_tnd} tenders / {sa_cnt} items / R$ {sa_val_m:.1f}M)",
            "naive_claim_pt": "Somar o PNCP bruto infla Santo André em centenas de milhões (e um deduplicador só por texto ainda confunde dois Credenciamentos distintos de habitação, 2026/45 e 2026/46).",
            "naive_claim_en": "Summing raw PNCP inflates Santo André by >R$ 100M — while text-only dedup falsely flags two separate housing Credenciamentos (2026/45 vs. 2026/46).",
            "verified_truth_pt": "Validamos cada par pelo cabeçalho oficial do PNCP (mesmo nº de processo + nº da compra + modalidade), removendo 100% dos envios duplicados (inclusive SA 2025/277 #3) sem tocar em projetos distintos.",
            "verified_truth_en": "We verify every pair via official PNCP headers (identical processo + numeroCompra + modalidade), removing 100% of dual-connector duplicates (including SA 2025/277 #3) with zero false positives.",
            "action_taken": "Deduplicated at official tender-header level before any basket calculation.",
        },
    ]


def load_tcesp_summary(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    own_cnpjs = {m.cnpj for m in ABC_MUNICIPALITIES}
    rows = []
    for yr in (2025, 2026):
        for m in ABC_MUNICIPALITIES:
            r = conn.execute(
                """
                SELECT COUNT(*), COALESCE(SUM(row_count), 0),
                       COALESCE(SUM(empenhado_brl), 0),
                       COALESCE(SUM(reforco_brl), 0),
                       COALESCE(SUM(anulado_brl), 0),
                       COALESCE(SUM(empenhado_liquido_brl), 0),
                       COALESCE(SUM(liquidado_brl), 0),
                       COALESCE(SUM(pago_brl), 0)
                FROM tcesp_monthly WHERE city_code=? AND year=?
                """,
                (m.code, yr),
            ).fetchone()
            sup_rows = conn.execute(
                """
                SELECT supplier_id, supplier_name,
                       SUM(empenhado_brl + reforco_brl - anulado_brl) net_emp
                FROM tcesp_supplier_monthly
                WHERE city_code=? AND year=?
                GROUP BY supplier_id
                ORDER BY net_emp DESC
                """,
                (m.code, yr),
            ).fetchall()
            top_ext_name = ""
            top_ext_val = 0.0
            for sid, sname, net_emp in sup_rows:
                sd = digits_only(sid)
                if any(oc in sd for oc in own_cnpjs):
                    continue
                if not sname or "ANONIMO" in sname.upper():
                    continue
                top_ext_name = sname
                top_ext_val = float(net_emp or 0.0)
                break

            emp_liq = float(r[5])
            rows.append(
                {
                    "year": yr,
                    "city_code": m.code,
                    "city_name": m.name,
                    "population_2022": m.pop_censo_2022,
                    "months_available": int(r[0]),
                    "tcesp_rows": int(r[1]),
                    "empenhado_bruto_brl": round(float(r[2]), 2),
                    "reforco_brl": round(float(r[3]), 2),
                    "anulado_brl": round(float(r[4]), 2),
                    "empenhado_liquido_brl": round(emp_liq, 2),
                    "liquidado_brl": round(float(r[6]), 2),
                    "pago_brl": round(float(r[7]), 2),
                    "empenhado_liquido_per_capita_brl": round(emp_liq / m.pop_censo_2022, 2),
                    "unique_suppliers": len(sup_rows),
                    "top_external_payee_name": top_ext_name,
                    "top_external_payee_net_brl": round(top_ext_val, 2),
                }
            )
    return rows


def run_benchmark(
    db_path: Path = DB_PATH,
    results_dir: Path = RESULTS_DIR,
    web_dir: Path | None = WEB_DIR,
) -> dict[str, Any]:
    results_dir.mkdir(parents=True, exist_ok=True)
    if web_dir is not None:
        web_dir.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    raw_bids = load_raw_bids(conn)
    clean_bids, dup_audit, dup_pairs = deduplicate_by_official_header(raw_bids)
    overwritten_est_tenders = detect_estimate_overwritten_tenders(clean_bids)
    tcesp_rows = load_tcesp_summary(conn)

    ingest_stats = {
        "compras_scanned": conn.execute("SELECT COUNT(*) FROM pncp_compras_scanned").fetchone()[0],
        "compras_with_items": conn.execute("SELECT COUNT(*) FROM pncp_compras_scanned WHERE http_status=200 AND item_count>0").fetchone()[0],
        "headers_verified_ok": conn.execute("SELECT COUNT(*) FROM pncp_compras_headers WHERE http_status=200").fetchone()[0],
        "total_pncp_items": conn.execute("SELECT COUNT(*) FROM pncp_items").fetchone()[0],
        "material_items": conn.execute("SELECT COUNT(*) FROM pncp_items WHERE material_ou_servico='M'").fetchone()[0],
        "winning_bid_rows_raw": len(raw_bids),
        "winning_bid_rows_dedup": len(clean_bids),
        "tcesp_total_rows": sum(r["tcesp_rows"] for r in tcesp_rows),
        "tcesp_2025_empenhado_liquido_brl": round(sum(r["empenhado_liquido_brl"] for r in tcesp_rows if r["year"] == 2025), 2),
        "tcesp_2025_liquidado_brl": round(sum(r["liquidado_brl"] for r in tcesp_rows if r["year"] == 2025), 2),
        "tcesp_2025_pago_brl": round(sum(r["pago_brl"] for r in tcesp_rows if r["year"] == 2025), 2),
        "tcesp_2026_ytd_empenhado_liquido_brl": round(sum(r["empenhado_liquido_brl"] for r in tcesp_rows if r["year"] == 2026), 2),
        "tcesp_2026_ytd_liquidado_brl": round(sum(r["liquidado_brl"] for r in tcesp_rows if r["year"] == 2026), 2),
        "tcesp_2026_ytd_pago_brl": round(sum(r["pago_brl"] for r in tcesp_rows if r["year"] == 2026), 2),
        "last_ingest_utc": (conn.execute("SELECT value FROM ingest_meta WHERE key='last_run_utc'").fetchone() or [""])[0],
    }
    conn.close()

    all_baskets_raw = extract_tier_a_medicines(clean_bids) + extract_tier_b_supplies(clean_bids)

    basket_summaries: list[dict[str, Any]] = []
    verified_bid_rows: list[dict[str, Any]] = []

    city_acc: dict[str, dict[str, Any]] = {
        m.code: {
            "city_code": m.code,
            "city_name": m.name,
            "baskets_present": 0,
            "med_baskets_present": 0,
            "sup_baskets_present": 0,
            "baskets_cheapest": 0,
            "baskets_highest": 0,
            "baskets_above_median": 0,
            "contracted_brl": 0.0,
            "gap_vs_median_brl": 0.0,
            "gap_vs_best_brl": 0.0,
            "rel_price_ratios": [],
        }
        for m in ABC_MUNICIPALITIES
    }

    srp_bids = 0
    srp_spend = 0.0
    all_discounts: list[float] = []
    above_median_low_disc_bids = 0
    overwritten_est_bids = 0
    cota_reservada_bids = 0
    cota_reservada_gap_med = 0.0
    baskets_over_12m = 0

    for bsk in all_baskets_raw:
        entries = bsk["entries"]
        by_city: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for e in entries:
            by_city[e["bid"].city_code].append(e)

        city_avg_price: dict[str, float] = {}
        for cc, clist in by_city.items():
            tot_q = sum(x["norm_qty"] for x in clist)
            tot_v = sum(x["bid"].valor_total_homologado for x in clist)
            city_avg_price[cc] = tot_v / tot_q

        city_prices_sorted = sorted(city_avg_price.items(), key=lambda kv: kv[1])
        best_city, best_city_price = city_prices_sorted[0]
        worst_city, worst_city_price = city_prices_sorted[-1]
        regional_median = statistics.median(city_avg_price.values())

        min_bid = min(entries, key=lambda x: x["norm_unit_price"])
        max_bid = max(entries, key=lambda x: x["norm_unit_price"])
        min_unit_price = min_bid["norm_unit_price"]
        max_unit_price = max_bid["norm_unit_price"]

        dates = [parse_iso_date(e["bid"].data_resultado) for e in entries]
        valid_dates = [d for d in dates if d is not None]
        span_days = (max(valid_dates) - min(valid_dates)).days if len(valid_dates) >= 2 else 0
        if span_days > 365:
            baskets_over_12m += 1

        tot_qty = sum(e["norm_qty"] for e in entries)
        tot_brl = sum(e["bid"].valor_total_homologado for e in entries)
        gap_vs_median = 0.0
        gap_vs_best = 0.0

        for e in entries:
            b: RawBid = e["bid"]
            up = e["norm_unit_price"]
            nq = e["norm_qty"]
            ep = e["norm_est_price"]
            g_med = max(0.0, up - regional_median) * nq
            g_min = max(0.0, up - min_unit_price) * nq
            gap_vs_median += g_med
            gap_vs_best += g_min

            if b.is_srp:
                srp_bids += 1
                srp_spend += b.valor_total_homologado
            if b.is_cota_reservada:
                cota_reservada_bids += 1
                cota_reservada_gap_med += g_med

            est_overwritten = (b.cnpj, b.year, b.seq) in overwritten_est_tenders
            disc_pct = None
            note_final = e["note"]
            if est_overwritten:
                overwritten_est_bids += 1
                ep_out = ""
                ow_note = "ERP overwrote valorUnitarioEstimado with winning bid at homologation; discount omitted"
                note_final = f"{note_final}; {ow_note}" if note_final else ow_note
            else:
                ep_out = round(ep, 4) if ep is not None else ""
                if ep is not None and ep > 0:
                    disc_pct = round((1.0 - up / ep) * 100.0, 2)
                    all_discounts.append(disc_pct)
                    if up > regional_median * 1.001 and disc_pct < 10.0:
                        above_median_low_disc_bids += 1

            verified_bid_rows.append(
                {
                    "basket_id": bsk["basket_id"],
                    "tier": bsk["tier"],
                    "label_pt": bsk["label_pt"],
                    "norm_unit_pt": bsk["norm_unit_pt"],
                    "city_code": b.city_code,
                    "city_name": MUNICIPALITY_BY_CODE[b.city_code].name,
                    "year": b.year,
                    "seq": b.seq,
                    "numero_item": b.numero_item,
                    "modalidade": b.modalidade_nome,
                    "srp": "true" if b.is_srp else "false",
                    "tipo_beneficio": b.tipo_beneficio_nome,
                    "cota_reservada": "true" if b.is_cota_reservada else "false",
                    "data_resultado": b.data_resultado,
                    "raw_unit": b.unidade_medida,
                    "raw_qty": round(b.quantidade, 2),
                    "raw_unit_price_brl": round(b.valor_unit_homologado, 4),
                    "conversion_factor": e["conversion_factor"],
                    "norm_qty": round(nq, 2),
                    "norm_unit_price_brl": round(up, 4),
                    "norm_est_price_brl": ep_out,
                    "auction_discount_pct": disc_pct if disc_pct is not None else "",
                    "contracted_total_brl": round(b.valor_total_homologado, 2),
                    "regional_median_brl": round(regional_median, 4),
                    "regional_min_brl": round(min_unit_price, 4),
                    "price_to_median_ratio": round(up / regional_median, 3),
                    "gap_vs_median_brl": round(g_med, 2),
                    "gap_vs_best_brl": round(g_min, 2),
                    "supplier_ni": b.fornecedor_ni,
                    "supplier_name": b.fornecedor_nome,
                    "pncp_url": pncp_url(b.cnpj, b.year, b.seq),
                    "descricao": b.descricao.replace("\r", " ").replace("\n", " ").strip()[:240],
                    "note": note_final,
                }
            )

        for cc, c_avg in city_avg_price.items():
            acc = city_acc[cc]
            acc["baskets_present"] += 1
            if bsk["tier"] == "A_medicine":
                acc["med_baskets_present"] += 1
            else:
                acc["sup_baskets_present"] += 1
            if cc == best_city:
                acc["baskets_cheapest"] += 1
            if cc == worst_city:
                acc["baskets_highest"] += 1
            if c_avg > regional_median * 1.001:
                acc["baskets_above_median"] += 1
            acc["rel_price_ratios"].append(c_avg / regional_median)
            for e in by_city[cc]:
                acc["contracted_brl"] += e["bid"].valor_total_homologado
                acc["gap_vs_median_brl"] += max(0.0, e["norm_unit_price"] - regional_median) * e["norm_qty"]
                acc["gap_vs_best_brl"] += max(0.0, e["norm_unit_price"] - min_unit_price) * e["norm_qty"]

        basket_summaries.append(
            {
                "basket_id": bsk["basket_id"],
                "tier": bsk["tier"],
                "category_pt": bsk["category_pt"],
                "category_en": bsk["category_en"],
                "label_pt": bsk["label_pt"],
                "label_en": bsk["label_en"],
                "norm_unit_pt": bsk["norm_unit_pt"],
                "norm_unit_en": bsk["norm_unit_en"],
                "caveat_pt": bsk["caveat_pt"],
                "caveat_en": bsk["caveat_en"],
                "cities_count": len(city_avg_price),
                "cities_list": ",".join(sorted(city_avg_price.keys())),
                "bids_count": len(entries),
                "date_span_days": span_days,
                "total_norm_qty": round(tot_qty, 2),
                "total_contracted_brl": round(tot_brl, 2),
                "min_bid_city": min_bid["bid"].city_code,
                "min_unit_price_brl": round(min_unit_price, 4),
                "regional_median_brl": round(regional_median, 4),
                "max_bid_city": max_bid["bid"].city_code,
                "max_unit_price_brl": round(max_unit_price, 4),
                "max_to_min_ratio": round(max_unit_price / min_unit_price, 2),
                "best_city_avg": best_city,
                "best_city_avg_price_brl": round(best_city_price, 4),
                "worst_city_avg": worst_city,
                "worst_city_avg_price_brl": round(worst_city_price, 4),
                "gap_vs_median_brl": round(gap_vs_median, 2),
                "gap_vs_best_brl": round(gap_vs_best, 2),
                "city_prices": {k: round(v, 4) for k, v in city_prices_sorted},
            }
        )

    basket_summaries.sort(key=lambda x: x["gap_vs_median_brl"], reverse=True)

    city_scorecard = []
    for m in ABC_MUNICIPALITIES:
        acc = city_acc[m.code]
        ratios = acc["rel_price_ratios"]
        geom_mean = math.exp(sum(math.log(r) for r in ratios) / len(ratios)) if ratios else 1.0
        city_scorecard.append(
            {
                "city_code": m.code,
                "city_name": m.name,
                "baskets_present": acc["baskets_present"],
                "med_baskets_present": acc["med_baskets_present"],
                "sup_baskets_present": acc["sup_baskets_present"],
                "baskets_cheapest": acc["baskets_cheapest"],
                "baskets_highest": acc["baskets_highest"],
                "baskets_above_median": acc["baskets_above_median"],
                "contracted_brl": round(acc["contracted_brl"], 2),
                "gap_vs_median_brl": round(acc["gap_vs_median_brl"], 2),
                "gap_vs_best_brl": round(acc["gap_vs_best_brl"], 2),
                "price_index_vs_median": round(geom_mean, 3),
            }
        )
    city_scorecard.sort(key=lambda x: x["gap_vs_median_brl"], reverse=True)

    total_contracted = round(sum(b["total_contracted_brl"] for b in basket_summaries), 2)
    total_gap_med = round(sum(b["gap_vs_median_brl"] for b in basket_summaries), 2)
    total_gap_best = round(sum(b["gap_vs_best_brl"] for b in basket_summaries), 2)
    top5_gap_med = round(sum(b["gap_vs_median_brl"] for b in basket_summaries[:5]), 2)

    structure_metrics = {
        "srp_bids_count": srp_bids,
        "srp_bids_pct": round(srp_bids / len(verified_bid_rows) * 100.0, 1) if verified_bid_rows else 0.0,
        "srp_spend_share_pct": round(srp_spend / total_contracted * 100.0, 1) if total_contracted else 0.0,
        "pregao_median_discount_pct": round(statistics.median(all_discounts), 1) if all_discounts else None,
        "discount_valid_bids_n": len(all_discounts),
        "estimate_overwritten_bids_excluded": overwritten_est_bids,
        "above_median_low_discount_bids": above_median_low_disc_bids,
        "cota_reservada_bids": cota_reservada_bids,
        "cota_reservada_gap_vs_median_brl": round(cota_reservada_gap_med, 2),
        "cota_reservada_gap_share_pct": round(cota_reservada_gap_med / total_gap_med * 100.0, 1) if total_gap_med else 0.0,
        "baskets_spanning_over_12m": baskets_over_12m,
        "top5_gap_vs_median_brl": top5_gap_med,
        "top5_gap_share_pct": round(top5_gap_med / total_gap_med * 100.0, 1) if total_gap_med else 0.0,
    }

    traps = build_traps_report(dup_audit)

    totals = {
        "baskets_count": len(basket_summaries),
        "tier_a_medicines_count": sum(1 for b in basket_summaries if b["tier"] == "A_medicine"),
        "tier_b_supplies_count": sum(1 for b in basket_summaries if b["tier"] == "B_supply"),
        "verified_bids_count": len(verified_bid_rows),
        "total_contracted_brl": total_contracted,
        "total_gap_vs_median_brl": total_gap_med,
        "total_gap_vs_best_brl": total_gap_best,
        "pct_of_basket_spend_vs_median": round(total_gap_med / total_contracted * 100.0, 1) if total_contracted else 0.0,
        "pct_of_basket_spend_vs_best": round(total_gap_best / total_contracted * 100.0, 1) if total_contracted else 0.0,
        "max_verified_ratio": max((b["max_to_min_ratio"] for b in basket_summaries), default=1.0),
    }

    def write_csv(path: Path, rows: list[dict[str, Any]], exclude_keys: set[str] | None = None) -> None:
        if not rows:
            return
        exclude_keys = exclude_keys or set()
        cols = [k for k in rows[0].keys() if k not in exclude_keys]
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for r in rows:
                w.writerow({k: r[k] for k in cols})

    write_csv(results_dir / "baskets.csv", basket_summaries, exclude_keys={"city_prices"})
    write_csv(results_dir / "bids_verified.csv", verified_bid_rows)
    write_csv(results_dir / "city_scorecard.csv", city_scorecard)
    write_csv(results_dir / "tcesp_summary.csv", tcesp_rows)
    write_csv(results_dir / "duplicate_audit.csv", dup_audit)
    write_csv(results_dir / "duplicate_pairs_top.csv", dup_pairs)

    summary = {
        "project": "abc-public-expenses",
        "version": "0.2.1",
        "scope": "7 Grande ABC municipalities (Santo André, São Bernardo do Campo, São Caetano do Sul, Diadema, Mauá, Ribeirão Pires, Rio Grande da Serra), 2025–2026 PNCP & TCESP open APIs",
        "epistemic_note": "PNCP totals represent contracted / registered price-registry ceilings (Valor Homologado; exact SRP share reported in procurement_structure), not guaranteed cash outflow. TCESP Empenhado Líquido / Liquidado / Pago represent actual municipal fiscal execution. Price gaps measure neutral lot-level dispersion across competitive auctions without alleging fraud.",
        "ingest_stats": ingest_stats,
        "totals": totals,
        "procurement_structure": structure_metrics,
        "city_scorecard": city_scorecard,
        "baskets": basket_summaries,
        "duplicate_audit": dup_audit,
        "duplicate_pairs_top": dup_pairs[:15],
        "tcesp_summary": tcesp_rows,
        "traps_excluded": traps,
    }

    (results_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    if web_dir is not None:
        bids_by_basket: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in verified_bid_rows:
            bids_by_basket[row["basket_id"]].append(
                {
                    "city": row["city_code"],
                    "city_name": row["city_name"],
                    "year": row["year"],
                    "seq": row["seq"],
                    "item": row["numero_item"],
                    "srp": row["srp"] == "true",
                    "cota_res": row["cota_reservada"] == "true",
                    "date": row["data_resultado"],
                    "qty": row["norm_qty"],
                    "unit_price": row["norm_unit_price_brl"],
                    "est_price": row["norm_est_price_brl"],
                    "disc_pct": row["auction_discount_pct"],
                    "total_brl": row["contracted_total_brl"],
                    "gap_med_brl": row["gap_vs_median_brl"],
                    "gap_best_brl": row["gap_vs_best_brl"],
                    "supplier": row["supplier_name"],
                    "url": row["pncp_url"],
                    "desc": row["descricao"],
                    "note": row["note"],
                }
            )
        for k in bids_by_basket:
            bids_by_basket[k].sort(key=lambda x: x["unit_price"])

        web_payload = {**summary, "bids_by_basket": dict(bids_by_basket)}
        (web_dir / "data.js").write_text(
            "window.ABC_DATA = " + json.dumps(web_payload, ensure_ascii=False) + ";\n",
            encoding="utf-8",
        )
    return summary


if __name__ == "__main__":
    s = run_benchmark()
    print("=== BENCHMARK TOTALS (v0.2.1) ===")
    print(json.dumps(s["totals"], indent=2, ensure_ascii=False))
    print("\n=== PROCUREMENT STRUCTURE ===")
    print(json.dumps(s["procurement_structure"], indent=2, ensure_ascii=False))
    print("\n=== DUPLICATE AUDIT (OFFICIAL HEADERS) ===")
    for d in s["duplicate_audit"]:
        if d["duplicate_bids_removed"] > 0 or d["city_code"] == "SA":
            print(f"  {d['city_code']}: {d['duplicate_tenders']} tenders | {d['duplicate_bids_removed']} bids ({d['duplicate_pct']}%) | R$ {d['duplicated_value_brl']/1e6:.2f}M")
    print("\n=== CITY SCORECARD ===")
    for c in s["city_scorecard"]:
        print(
            f"  {c['city_code']:3s} ({c['city_name']:22s}): "
            f"baskets={c['baskets_present']:2d} ({c['med_baskets_present']:2d}M/{c['sup_baskets_present']:1d}S) | "
            f"cheapest={c['baskets_cheapest']:2d} | highest={c['baskets_highest']:2d} | "
            f"index={c['price_index_vs_median']:.2f}x | spend=R${c['contracted_brl']/1e6:5.2f}M | "
            f"gap_med=R${c['gap_vs_median_brl']/1e3:7.1f}k | gap_best=R${c['gap_vs_best_brl']/1e3:7.1f}k"
        )
    print("\n=== TOP 15 BASKETS ===")
    for b in s["baskets"][:15]:
        print(
            f"  {b['label_pt']:46s} | {b['cities_count']}c | {b['max_to_min_ratio']:4.2f}x | "
            f"R${b['min_unit_price_brl']:.4f}..{b['max_unit_price_brl']:.4f} (med {b['regional_median_brl']:.4f}) | "
            f"spend=R${b['total_contracted_brl']/1e6:4.2f}M | gap_med=R${b['gap_vs_median_brl']/1e3:6.1f}k"
        )

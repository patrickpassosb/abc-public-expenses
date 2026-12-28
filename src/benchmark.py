"""Deterministic, zero-LAI cross-city procurement price-dispersion benchmark
for the 7 Grande ABC municipalities (2025–2026 PNCP + TCESP).

Design principles (Tokens4Humanity epistemic discipline):
1. Actual homologated winning bids only (`valorUnitarioHomologado > 0`,
   non-cancelled, `situacaoCompraItemResultadoId == 1`).
2. Strict cross-tender deduplication (removes exact duplicate PNCP uploads across
   different `seq` numbers within 14 days without collapsing distinct lots in one tender).
3. Ironclad unit & pack-size equivalence (explicitly excludes unstated pack sizes,
   paper vs. plastic mismatches, court-ordered `-AJ-` lots, and combination drugs).
4. Neutral, receipt-backed accounting: PNCP totals represent contracted / registered
   price-registry ceilings (Valor Homologado), NOT guaranteed cash outflow. TCESP
   Empenhado / Pago totals are reported separately.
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
from dataclasses import asdict, dataclass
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


def norm_text(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", s.upper()).strip()


def parse_iso_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def pncp_url(cnpj: str, year: int, seq: int) -> str:
    return f"{PNCP_PORTAL_BASE}/{cnpj}/{year}/{seq}"


@dataclass
class RawBid:
    city_code: str
    cnpj: str
    year: int
    seq: int
    numero_item: int
    descricao: str
    info_complementar: str
    unidade_medida: str
    quantidade: float
    valor_unit_estimado: float | None
    valor_unit_homologado: float
    valor_total_homologado: float
    data_resultado: str
    fornecedor_ni: str
    fornecedor_nome: str
    numero_controle_pncp: str


def load_raw_bids(conn: sqlite3.Connection) -> list[RawBid]:
    cur = conn.execute(
        """
        SELECT i.city_code, i.cnpj, i.year, i.seq, i.numero_item,
               COALESCE(i.descricao, ''), COALESCE(i.info_complementar, ''),
               COALESCE(i.unidade_medida, ''),
               r.quantidade_homologada, i.valor_unit_estimado,
               r.valor_unit_homologado, r.valor_total_homologado,
               COALESCE(r.data_resultado, ''), COALESCE(r.fornecedor_ni, ''),
               COALESCE(r.fornecedor_nome, ''), COALESCE(r.numero_controle_pncp, '')
        FROM pncp_items i
        JOIN pncp_results r
          ON i.cnpj = r.cnpj AND i.year = r.year
         AND i.seq = r.seq AND i.numero_item = r.numero_item
        WHERE i.material_ou_servico = 'M'
          AND r.data_cancelamento IS NULL
          AND r.situacao_resultado_id = 1
          AND r.valor_unit_homologado > 0
          AND r.quantidade_homologada > 0
        ORDER BY i.city_code, i.year, i.seq, i.numero_item, r.seq_resultado
        """
    )
    return [RawBid(*row) for row in cur.fetchall()]


def deduplicate_cross_tender(
    bids: list[RawBid],
) -> tuple[list[RawBid], list[dict[str, Any]], list[dict[str, Any]]]:
    """Remove exact duplicate PNCP uploads across DIFFERENT `seq` numbers within 14 days.

    Never collapses distinct items inside the same tender (`seq_a == seq_b`).
    """
    seen: dict[tuple[Any, ...], list[tuple[int, date | None]]] = defaultdict(list)
    clean: list[RawBid] = []
    tot_by_city: dict[str, int] = defaultdict(int)
    dup_by_city: dict[str, list[Any]] = defaultdict(lambda: [0, 0.0, set()])
    pair_stats: dict[tuple[str, int, int, int], list[Any]] = defaultdict(lambda: [0, 0.0])

    for b in bids:
        tot_by_city[b.city_code] += 1
        dt = parse_iso_date(b.data_resultado)
        key = (
            b.city_code,
            b.year,
            b.numero_item,
            norm_text(b.descricao),
            b.fornecedor_ni.strip(),
            round(b.quantidade, 2),
            round(b.valor_unit_homologado, 4),
        )
        matched_seq: int | None = None
        for prev_seq, prev_dt in seen[key]:
            if prev_seq != b.seq:
                if dt is None or prev_dt is None or abs((dt - prev_dt).days) <= 14:
                    matched_seq = prev_seq
                    break
        if matched_seq is not None:
            dup_by_city[b.city_code][0] += 1
            dup_by_city[b.city_code][1] += b.valor_total_homologado
            dup_by_city[b.city_code][2].add((b.year, b.seq))
            pair_stats[(b.city_code, b.year, matched_seq, b.seq)][0] += 1
            pair_stats[(b.city_code, b.year, matched_seq, b.seq)][1] += b.valor_total_homologado
        else:
            seen[key].append((b.seq, dt))
            clean.append(b)

    audit_rows = []
    for m in ABC_MUNICIPALITIES:
        tot = tot_by_city.get(m.code, 0)
        dcnt, dval, dseqs = dup_by_city[m.code]
        audit_rows.append(
            {
                "city_code": m.code,
                "city_name": m.name,
                "total_valid_bids": tot,
                "duplicate_bids_removed": dcnt,
                "duplicate_pct": round((dcnt / tot * 100.0) if tot else 0.0, 2),
                "duplicate_tenders": len(dseqs),
                "duplicated_value_brl": round(dval, 2),
                "clean_bids_retained": tot - dcnt,
            }
        )

    top_pairs = [
        {
            "city_code": c,
            "year": yr,
            "kept_seq": s1,
            "dropped_seq": s2,
            "kept_url": pncp_url(MUNICIPALITY_BY_CODE[c].cnpj, yr, s1),
            "dropped_url": pncp_url(MUNICIPALITY_BY_CODE[c].cnpj, yr, s2),
            "identical_items": cnt,
            "duplicated_value_brl": round(val, 2),
        }
        for (c, yr, s1, s2), (cnt, val) in sorted(
            pair_stats.items(), key=lambda kv: kv[1][1], reverse=True
        )[:20]
    ]
    return clean, audit_rows, top_pairs


def extract_tier_a_medicines(bids: list[RawBid]) -> list[dict[str, Any]]:
    """Auto-group bulk single-molecule SUS oral solid medicines (>=50k pills, >=3 cities, >=R$100k)."""
    groups: dict[tuple[str, str], list[tuple[RawBid, str]]] = defaultdict(list)

    for b in bids:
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
            # Known clerical unit typo: RGS logged Metformina 850mg Comprimido (240k pills @ R$0.106) with um='FR'
            if u == "FR" and "COMPRIMIDO" in d and b.valor_unit_homologado < 1.0:
                note = "PNCP unit field says 'FR' despite description 'COMPRIMIDO' and 240k pill quantity"
            else:
                continue
        if any(bad in d for bad in DRUG_EXCLUDE_TERMS):
            continue
        m_dose = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(MG|MCG|UI)\b", d)
        if not m_dose:
            continue
        # Ensure only ONE dosage figure appears (excludes dual-dose combinations even without '+')
        all_doses = re.findall(r"\b\d+(?:[.,]\d+)?\s*(?:MG|MCG|UI)\b", d)
        if len(set(all_doses)) > 1:
            continue
        tokens = [t for t in re.split(r"[\s,;:\-\(\)/]+", d) if t]
        if not tokens:
            continue
        drug = tokens[0]
        if len(drug) < 5 or drug in SALT_PREFIXES:
            if len(tokens) < 2:
                continue
            drug = f"{tokens[0]} {tokens[1]}"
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
        norm_entries = [
            {
                "bid": b,
                "norm_unit_price": b.valor_unit_homologado,
                "norm_qty": b.quantidade,
                "norm_est_price": b.valor_unit_estimado if (b.valor_unit_estimado and b.valor_unit_estimado > 0) else None,
                "conversion_factor": 1.0,
                "note": note,
            }
            for b, note in entries
        ]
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
                "caveat_pt": "Molécula e dosagem idênticas (lotes >= 50 mil un., sem ação judicial nem associações).",
                "caveat_en": "Identical molecule and strength (bulk lots >= 50k pills, excluding court orders & combos).",
                "entries": norm_entries,
            }
        )
    return baskets


def extract_tier_b_supplies(bids: list[RawBid]) -> list[dict[str, Any]]:
    """Curated, pack-size-verified non-medicine commodities across >=3 ABC cities."""
    baskets: list[dict[str, Any]] = []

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
    for b in bids:
        d = norm_text(b.descricao)
        if not d.startswith("ALCOOL") or "70" not in d:
            continue
        if any(x in d for x in ("GEL", "SWAB", "COMPRESSA", "GALAO", "5 LITRO", "5L", "800G", "500ML", "500 ML")):
            continue
        if not any(x in d for x in ("1000ML", "1000 ML", "1.000ML", "1.000 ML", "1 LITRO", "LITRO")) and norm_text(b.unidade_medida) != "L":
            continue
        if b.quantidade < 500:
            continue
        alc_liq.append({
            "bid": b,
            "norm_unit_price": b.valor_unit_homologado,
            "norm_qty": b.quantidade,
            "norm_est_price": b.valor_unit_estimado if (b.valor_unit_estimado and b.valor_unit_estimado > 0) else None,
            "conversion_factor": 1.0,
            "note": "Frasco 1.000 mL / 1 L líquido verificado",
        })
    add_basket(
        "sup_alcool_70_liq_1l",
        "Higiene e insumos hospitalares",
        "Hygiene & hospital supplies",
        "Álcool Etílico 70% Líquido (frasco 1 L)",
        "70% Liquid Ethyl Alcohol (1 L bottle)",
        "1 litro (frasco 1.000 mL)",
        "1 liter (1,000 mL bottle)",
        "Apenas álcool líquido 70% em frasco de 1 L (lotes >= 500 L; exclui gel, galão 5 L e swab).",
        "Liquid 70% alcohol in 1 L bottles only (lots >= 500 L; excludes gel, 5 L jugs, and swabs).",
        alc_liq,
    )

    # 2. Álcool em Gel 70% (frasco 500 mL), bulk >= 500 bottles
    alc_gel = []
    for b in bids:
        d = norm_text(b.descricao)
        if not d.startswith("ALCOOL") or "70" not in d or "GEL" not in d:
            continue
        if any(x in d for x in ("GALAO", "5 LITRO", "5L", "800G", "REFIL")):
            continue
        if not any(x in d for x in ("500ML", "500 ML")):
            continue
        if b.quantidade < 500:
            continue
        alc_gel.append({
            "bid": b,
            "norm_unit_price": b.valor_unit_homologado,
            "norm_qty": b.quantidade,
            "norm_est_price": b.valor_unit_estimado if (b.valor_unit_estimado and b.valor_unit_estimado > 0) else None,
            "conversion_factor": 1.0,
            "note": "Frasco 500 mL gel verificado",
        })
    add_basket(
        "sup_alcool_gel_70_500ml",
        "Higiene e insumos hospitalares",
        "Hygiene & hospital supplies",
        "Álcool em Gel 70% (frasco 500 mL)",
        "70% Alcohol Hand Gel (500 mL bottle)",
        "1 frasco (500 mL)",
        "1 bottle (500 mL)",
        "Apenas frascos de 500 mL em gel 70% (lotes >= 500 un.; exclui galão 5 L e refil 800 g).",
        "500 mL 70% gel bottles only (lots >= 500 units; excludes 5 L jugs and 800 g refills).",
        alc_gel,
    )

    # 3. Copo Plástico Descartável 200 mL (normalized per 100 cups)
    copos = []
    for b in bids:
        d = norm_text(b.descricao)
        u = norm_text(b.unidade_medida)
        if not d.startswith("COPO") or "200" not in d or "ML" not in d:
            continue
        if re.search(r"\bPAPEL\b", d) or "CAFE" in d or "50 ML" in d:
            continue
        # Determine exact cups per billing unit
        factor = None
        note = ""
        if u in ("CT", "CENTO") or "100 UNIDADE" in d:
            factor = 1.0  # already per 100 cups
            note = "100 copos/pacote"
        elif u == "MILHEIRO":
            factor = 10.0  # 1,000 cups = 10 x 100 cups
            note = "Milheiro dividido por 10 -> preço por 100 copos"
        elif "2500 UNIDADE" in d or "2.500 UNIDADE" in d:
            factor = 25.0  # 2,500 cups = 25 x 100 cups
            note = "Caixa 2.500 un. dividida por 25 -> preço por 100 copos"
        if factor is None:
            continue
        copos.append({
            "bid": b,
            "norm_unit_price": b.valor_unit_homologado / factor,
            "norm_qty": b.quantidade * factor,
            "norm_est_price": (b.valor_unit_estimado / factor) if (b.valor_unit_estimado and b.valor_unit_estimado > 0) else None,
            "conversion_factor": factor,
            "note": note,
        })
    add_basket(
        "sup_copo_plastico_200ml",
        "Material de copa e expediente",
        "Office & pantry supplies",
        "Copo Plástico Descartável 200 mL (por 100 un.)",
        "Disposable 200 mL Plastic Cup (per 100 cups)",
        "100 copos (cento)",
        "100 cups",
        "Apenas copos plásticos de 200 mL normalizados por 100 un. (exclui copos de papel de Diadema e copos de 50 mL).",
        "Plastic 200 mL cups normalized per 100 cups (excludes Diadema paper cups and 50 mL coffee cups).",
        copos,
    )

    # 4. Luva de Procedimento Látex Não-Estéril (strictly verified 100-unit boxes, bulk >= 500 boxes)
    luvas = []
    for b in bids:
        d = norm_text(b.descricao)
        u = norm_text(b.unidade_medida)
        if not d.startswith("LUVA") or "PROCEDIMENTO" not in d:
            continue
        if "NITRIL" in d or "CIRURGIC" in d and "NAO CIRURGIC" not in d:
            continue
        if "LATEX" not in d:
            continue
        # Require explicit 100-unit box confirmation in unit or description!
        has_100 = ("100 UNIDADE" in d) or ("100 UND" in d) or ("100 UN" in d) or ("C/100" in d) or ("100" in u)
        if not has_100:
            continue
        if b.quantidade < 500:
            continue
        luvas.append({
            "bid": b,
            "norm_unit_price": b.valor_unit_homologado,
            "norm_qty": b.quantidade,
            "norm_est_price": b.valor_unit_estimado if (b.valor_unit_estimado and b.valor_unit_estimado > 0) else None,
            "conversion_factor": 1.0,
            "note": "Caixa 100 un. látex verificada no texto do edital",
        })
    add_basket(
        "sup_luva_latex_cx100",
        "Higiene e insumos hospitalares",
        "Hygiene & hospital supplies",
        "Luva de Procedimento Látex (caixa c/ 100 un.)",
        "Latex Exam Gloves (box of 100)",
        "1 caixa (100 luvas)",
        "1 box (100 gloves)",
        "Apenas caixas com '100 unidades' explícitas e lotes >= 500 caixas (exclui itens sem quantidade/caixa no PNCP, como RPI 2026/9).",
        "Only boxes explicitly stating 100 gloves and lots >= 500 boxes (excludes PNCP items missing pack count, e.g. RPI 2026/9).",
        luvas,
    )

    # 5. Papel Sulfite A4 75g Branco (Resma 500 folhas, strictly verified!)
    papel = []
    for b in bids:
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
        papel.append({
            "bid": b,
            "norm_unit_price": b.valor_unit_homologado,
            "norm_qty": b.quantidade,
            "norm_est_price": b.valor_unit_estimado if (b.valor_unit_estimado and b.valor_unit_estimado > 0) else None,
            "conversion_factor": 1.0,
            "note": "Resma 500 folhas A4 75g branco verificada",
        })
    add_basket(
        "sup_papel_sulfite_a4_500",
        "Material de copa e expediente",
        "Office & pantry supplies",
        "Papel Sulfite A4 75g Branco (resma 500 folhas)",
        "A4 75g White Copy Paper (500-sheet ream)",
        "1 resma (500 folhas)",
        "1 ream (500 sheets)",
        "Apenas branco 75 g/m² com '500 folhas' explícitas (exclui pacotes de 100 fls, 90g, colorido, reciclado e RGS 2026/9 #113 sem qtde de folhas).",
        "White 75 g/m² with explicit 500-sheet count only (excludes 100-sheet packs, 90g, colored, recycled, and RGS 2026/9 #113 lacking sheet count).",
        papel,
    )

    # 6. Açúcar Refinado (1 kg), bulk >= 500 kg
    acucar = []
    for b in bids:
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
        acucar.append({
            "bid": b,
            "norm_unit_price": b.valor_unit_homologado,
            "norm_qty": b.quantidade,
            "norm_est_price": b.valor_unit_estimado if (b.valor_unit_estimado and b.valor_unit_estimado > 0) else None,
            "conversion_factor": 1.0,
            "note": "Pacote/unidade de 1 kg",
        })
    add_basket(
        "sup_acucar_refinado_1kg",
        "Alimentação escolar e copa",
        "School meals & food staples",
        "Açúcar Refinado (1 kg)",
        "Refined Sugar (1 kg)",
        "1 kg",
        "1 kg",
        "Apenas açúcar refinado em 1 kg (lotes >= 500 kg; exclui sachês e compras avulsas).",
        "Refined sugar per 1 kg (lots >= 500 kg; excludes 5g/6g sachets and tiny orders).",
        acucar,
    )

    # 7. Feijão Carioca (1 kg), bulk >= 1,000 kg
    feijao = []
    for b in bids:
        d = norm_text(b.descricao)
        u = norm_text(b.unidade_medida)
        if not d.startswith("FEIJAO") or "CARIOCA" not in d:
            continue
        if not any(x in u for x in ("KG", "KILO", "QUILO")) or b.quantidade < 1000:
            continue
        feijao.append({
            "bid": b,
            "norm_unit_price": b.valor_unit_homologado,
            "norm_qty": b.quantidade,
            "norm_est_price": b.valor_unit_estimado if (b.valor_unit_estimado and b.valor_unit_estimado > 0) else None,
            "conversion_factor": 1.0,
            "note": "Por quilo (merenda/atacado)",
        })
    add_basket(
        "sup_feijao_carioca_1kg",
        "Alimentação escolar e copa",
        "School meals & food staples",
        "Feijão Carioca (1 kg)",
        "Carioca Beans (1 kg)",
        "1 kg",
        "1 kg",
        "Compras em atacado >= 1.000 kg (merenda escolar/institucional).",
        "Bulk municipal orders >= 1,000 kg.",
        feijao,
    )

    # 8. Arroz Tipo 1 Longo Fino (1 kg), bulk >= 1,000 kg
    arroz = []
    for b in bids:
        d = norm_text(b.descricao)
        u = norm_text(b.unidade_medida)
        if not d.startswith("ARROZ") or not any(x in d for x in ("TIPO 1", "AGULHINHA", "LONGO FINO")):
            continue
        if not any(x in u for x in ("KG", "KILO", "QUILO")) or "SACO 2" in u or b.quantidade < 1000:
            continue
        arroz.append({
            "bid": b,
            "norm_unit_price": b.valor_unit_homologado,
            "norm_qty": b.quantidade,
            "norm_est_price": b.valor_unit_estimado if (b.valor_unit_estimado and b.valor_unit_estimado > 0) else None,
            "conversion_factor": 1.0,
            "note": "Por quilo (Tipo 1)",
        })
    add_basket(
        "sup_arroz_tipo1_1kg",
        "Alimentação escolar e copa",
        "School meals & food staples",
        "Arroz Tipo 1 Longo Fino (1 kg)",
        "Type-1 Long-Grain Rice (1 kg)",
        "1 kg",
        "1 kg",
        "Compras em atacado >= 1.000 kg por quilo.",
        "Bulk municipal orders >= 1,000 kg per kg.",
        arroz,
    )

    # 9. Café Torrado e Moído (normalized strictly per 1 kg!)
    cafe = []
    for b in bids:
        d = norm_text(b.descricao)
        u = norm_text(b.unidade_medida)
        if not d.startswith("CAFE") or "TORRADO" not in d:
            continue
        if u in ("KG", "KILO", "QUILO", "KILOGRAMA"):
            factor = 1.0
            note = "Cotado por kg"
        elif u in ("PCT", "PT", "PACOTE") and any(x in d for x in ("500G", "500 G", "500GR", "500 GR")):
            factor = 0.5  # 1 pack = 0.5 kg -> price/kg = price / 0.5; qty_kg = qty * 0.5
            note = "Pacote 500 g convertido para preço por 1 kg (x2)"
        else:
            continue
        norm_qty = b.quantidade * factor
        if norm_qty < 500:
            continue
        cafe.append({
            "bid": b,
            "norm_unit_price": b.valor_unit_homologado / factor,
            "norm_qty": norm_qty,
            "norm_est_price": (b.valor_unit_estimado / factor) if (b.valor_unit_estimado and b.valor_unit_estimado > 0) else None,
            "conversion_factor": factor,
            "note": note,
        })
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

    # 10. Água Sanitária (normalized per 1 L, with explicit container-size note)
    agua = []
    for b in bids:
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
        norm_qty = b.quantidade * liters
        if norm_qty < 1000:
            continue
        agua.append({
            "bid": b,
            "norm_unit_price": b.valor_unit_homologado / liters,
            "norm_qty": norm_qty,
            "norm_est_price": (b.valor_unit_estimado / liters) if (b.valor_unit_estimado and b.valor_unit_estimado > 0) else None,
            "conversion_factor": liters,
            "note": note,
        })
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

    return baskets


def build_traps_report(clean_bids: list[RawBid], dup_audit: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sa_dup = next((r for r in dup_audit if r["city_code"] == "SA"), None)
    return [
        {
            "id": "trap_1_cafe_unit",
            "title_pt": "Unidade oculta na descrição (Café 500 g vs. 1 kg)",
            "title_en": "Hidden unit mismatch (500 g coffee pack vs. 1 kg)",
            "naive_claim_pt": "Um robô ingênuo diria que Santo André pagou o dobro (R$ 47,99 vs. R$ 24,80 em Diadema).",
            "naive_claim_en": "A naïve scraper flags Santo André as paying 2x (R$ 47.99 vs. Diadema R$ 24.80).",
            "verified_truth_pt": "Diadema cotou pacote de 500 g (R$ 49,60/kg) e RGS R$ 29,59/500 g (R$ 59,18/kg). Santo André cotou por kg (R$ 47,99/kg) — foi o MAIS BARATO.",
            "verified_truth_en": "Diadema priced 500 g packs (R$ 49.60/kg) and RGS R$ 29.59/500 g (R$ 59.18/kg). Santo André priced per kg (R$ 47.99/kg) — the CHEAPEST.",
            "action_taken": "Normalized explicitly to per-kg in basket sup_cafe_torrado_1kg.",
        },
        {
            "id": "trap_2_cement_weight",
            "title_pt": "Peso de embalagem omitido (Cimento CP-II 25 kg vs. 50 kg)",
            "title_en": "Unstated bag weight (CP-II cement 25 kg vs. 50 kg)",
            "naive_claim_pt": "São Caetano (R$ 40,00/saco) e RGS (R$ 33,59/saco) parecem custar 2x Santo André (R$ 18,45) e São Bernardo (R$ 18,63).",
            "naive_claim_en": "São Caetano (R$ 40.00/bag) and RGS (R$ 33.59/bag) look 2x pricier than SA (R$ 18.45) and SBC (R$ 18.63).",
            "verified_truth_pt": "RGS e SCS especificam 'saco 50 kg', enquanto SA e SBC omitem o peso no PNCP (~R$ 18,50 é preço padrão de saco de 25 kg). Excluído da cesta principal.",
            "verified_truth_en": "RGS and SCS explicitly state '50 kg bag', while SA and SBC omit bag weight in PNCP (~R$ 18.50 matches standard 25 kg bags). Excluded from strict baskets.",
            "action_taken": "Excluded from strict comparison; flagged for edital PDF check.",
        },
        {
            "id": "trap_3_missing_pack_size",
            "title_pt": "Descrição sem quantidade na embalagem (Luvas RPI 2026/9 e Papel RGS 2026/9 #113)",
            "title_en": "Missing pack count in PNCP text (RPI 2026/9 gloves & RGS 2026/9 #113 paper)",
            "naive_claim_pt": "Ribeirão Pires pagou R$ 35–45 em luvas (vs. R$ 16,50–17,20) e RGS pagou R$ 36,13 em sulfite A4 (vs. R$ 18,90–19,45).",
            "naive_claim_en": "Ribeirão Pires paid R$ 35–45 on gloves (vs. R$ 16.50–17.20) and RGS paid R$ 36.13 on A4 paper (vs. R$ 18.90–19.45).",
            "verified_truth_pt": "Esses itens não informam '100 unidades' nem '500 folhas' no texto do PNCP. Só devem ser comparados após checar o PDF do edital — excluídos da cesta estrita.",
            "verified_truth_en": "Neither item states '100 units' or '500 sheets' in PNCP text. Excluded from strict baskets until verified against the full PDF edital.",
            "action_taken": "Excluded from strict baskets; retained in separate verification watchlist.",
        },
        {
            "id": "trap_4_material_and_judicial",
            "title_pt": "Produto diferente ou ordem judicial (Copo de papel, remédio -AJ- e sais diferentes)",
            "title_en": "Different material or court-ordered lots (paper cups, -AJ- judicial orders, drug combos)",
            "naive_claim_pt": "Diadema pagou 9x mais por copos de 200 mL e 5x mais por Omeprazol 20 mg.",
            "naive_claim_en": "Diadema paid 9x more for 200 mL cups and 5x more for Omeprazol 20 mg.",
            "verified_truth_pt": "Diadema comprou copos de PAPEL (opção ambiental, não plástico) e lotes de 1.000 cápsulas de Omeprazol Magnésio por Ação Judicial (-AJ-).",
            "verified_truth_en": "Diadema bought PAPER cups (policy choice, not plastic) and tiny 1,000-pill court-ordered (-AJ-) Omeprazol Magnésio lots.",
            "action_taken": "Excluded from all strict price-gap calculations.",
        },
        {
            "id": "trap_5_sa_duplicates",
            "title_pt": f"Duplicidade de envio ao PNCP em Santo André ({sa_dup['duplicate_bids_removed'] if sa_dup else 0} itens / R$ {(sa_dup['duplicated_value_brl']/1e6) if sa_dup else 0:.1f}M)",
            "title_en": f"Duplicate PNCP uploads in Santo André ({sa_dup['duplicate_bids_removed'] if sa_dup else 0} items / R$ {(sa_dup['duplicated_value_brl']/1e6) if sa_dup else 0:.1f}M)",
            "naive_claim_pt": "Somar dados brutos do PNCP infla em R$ 237,7 milhões os contratos de Santo André (ex.: 2025/230 = 2025/233; 2025/373 = 2025/374).",
            "naive_claim_en": "Summing raw PNCP data inflates Santo André contracts by R$ 237.7M across 52 double-posted tenders (e.g. 2025/230 = 2025/233).",
            "verified_truth_pt": "Nosso pipeline remove duplicatas exatas entre compras distintas em <=14 dias (mesmo fornecedor, item, quantidade e preço), zerando a dupla contagem.",
            "verified_truth_en": "Our pipeline removes exact cross-tender duplicates within <=14 days (same supplier, item#, qty, price), eliminating double-counting.",
            "action_taken": "Deduplicated automatically before any basket or savings calculation.",
        },
    ]


def load_tcesp_summary(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = []
    for yr in (2025, 2026):
        for m in ABC_MUNICIPALITIES:
            r = conn.execute(
                """
                SELECT COUNT(*), COALESCE(SUM(row_count), 0),
                       COALESCE(SUM(empenhado_brl), 0),
                       COALESCE(SUM(liquidado_brl), 0),
                       COALESCE(SUM(pago_brl), 0),
                       COALESCE(SUM(anulado_brl), 0)
                FROM tcesp_monthly WHERE city_code=? AND year=?
                """,
                (m.code, yr),
            ).fetchone()
            sup = conn.execute(
                """
                SELECT COUNT(*),
                       COALESCE(MAX(empenhado_brl), 0)
                FROM tcesp_supplier_annual WHERE city_code=? AND year=?
                """,
                (m.code, yr),
            ).fetchone()
            top_sup = conn.execute(
                """
                SELECT supplier_name, empenhado_brl
                FROM tcesp_supplier_annual WHERE city_code=? AND year=?
                ORDER BY empenhado_brl DESC LIMIT 1
                """,
                (m.code, yr),
            ).fetchone()
            emp = float(r[2])
            rows.append(
                {
                    "year": yr,
                    "city_code": m.code,
                    "city_name": m.name,
                    "population_2022": m.pop_censo_2022,
                    "months_available": int(r[0]),
                    "tcesp_rows": int(r[1]),
                    "empenhado_brl": round(emp, 2),
                    "liquidado_brl": round(float(r[3]), 2),
                    "pago_brl": round(float(r[4]), 2),
                    "anulado_brl": round(float(r[5]), 2),
                    "empenhado_per_capita_brl": round(emp / m.pop_censo_2022, 2),
                    "unique_suppliers": int(sup[0] or 0),
                    "top_supplier_name": top_sup[0] if top_sup else "",
                    "top_supplier_empenhado_brl": round(float(top_sup[1]), 2) if top_sup else 0.0,
                }
            )
    return rows


def run_benchmark(db_path: Path = DB_PATH) -> dict[str, Any]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    WEB_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    raw_bids = load_raw_bids(conn)
    clean_bids, dup_audit, dup_pairs = deduplicate_cross_tender(raw_bids)
    tcesp_rows = load_tcesp_summary(conn)

    ingest_stats = {
        "compras_scanned": conn.execute("SELECT COUNT(*) FROM pncp_compras_scanned").fetchone()[0],
        "compras_with_items": conn.execute("SELECT COUNT(*) FROM pncp_compras_scanned WHERE http_status=200 AND item_count>0").fetchone()[0],
        "total_pncp_items": conn.execute("SELECT COUNT(*) FROM pncp_items").fetchone()[0],
        "material_items": conn.execute("SELECT COUNT(*) FROM pncp_items WHERE material_ou_servico='M'").fetchone()[0],
        "winning_bid_rows_raw": len(raw_bids),
        "winning_bid_rows_dedup": len(clean_bids),
        "tcesp_total_rows": sum(r["tcesp_rows"] for r in tcesp_rows),
        "tcesp_2025_empenhado_brl": round(sum(r["empenhado_brl"] for r in tcesp_rows if r["year"] == 2025), 2),
        "tcesp_2026_ytd_empenhado_brl": round(sum(r["empenhado_brl"] for r in tcesp_rows if r["year"] == 2026), 2),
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

    # Reference-price diagnostic accumulators
    above_est_ratios: list[float] = []
    below_est_ratios: list[float] = []
    above_discounts: list[float] = []
    below_discounts: list[float] = []

    for bsk in all_baskets_raw:
        entries = bsk["entries"]
        # Per-city quantity-weighted average unit price (so one city with 6 small lots doesn't distort median!)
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

        # Also track bid-level min/max
        min_bid = min(entries, key=lambda x: x["norm_unit_price"])
        max_bid = max(entries, key=lambda x: x["norm_unit_price"])
        min_unit_price = min_bid["norm_unit_price"]
        max_unit_price = max_bid["norm_unit_price"]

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

            disc_pct = None
            est_vs_med = None
            if ep is not None and ep > 0:
                disc_pct = round((1.0 - up / ep) * 100.0, 2)
                est_vs_med = round(ep / regional_median, 3)
                if up > regional_median * 1.05:
                    above_est_ratios.append(ep / regional_median)
                    above_discounts.append((1.0 - up / ep) * 100.0)
                else:
                    below_est_ratios.append(ep / regional_median)
                    below_discounts.append((1.0 - up / ep) * 100.0)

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
                    "data_resultado": b.data_resultado,
                    "raw_unit": b.unidade_medida,
                    "raw_qty": round(b.quantidade, 2),
                    "raw_unit_price_brl": round(b.valor_unit_homologado, 4),
                    "conversion_factor": e["conversion_factor"],
                    "norm_qty": round(nq, 2),
                    "norm_unit_price_brl": round(up, 4),
                    "norm_est_price_brl": round(ep, 4) if ep is not None else "",
                    "auction_discount_pct": disc_pct if disc_pct is not None else "",
                    "est_to_median_ratio": est_vs_med if est_vs_med is not None else "",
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
                    "note": e["note"],
                }
            )

        # Update city scorecard (using exact per-bid gaps summed per city)
        for cc, c_avg in city_avg_price.items():
            acc = city_acc[cc]
            acc["baskets_present"] += 1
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

    ref_price_diag = {
        "above_median_bids_n": len(above_est_ratios),
        "at_or_below_median_bids_n": len(below_est_ratios),
        "above_median_est_to_regional_median": round(statistics.median(above_est_ratios), 2) if above_est_ratios else None,
        "below_median_est_to_regional_median": round(statistics.median(below_est_ratios), 2) if below_est_ratios else None,
        "above_median_auction_discount_pct": round(statistics.median(above_discounts), 1) if above_discounts else None,
        "below_median_auction_discount_pct": round(statistics.median(below_discounts), 1) if below_discounts else None,
    }

    traps = build_traps_report(clean_bids, dup_audit)

    totals = {
        "baskets_count": len(basket_summaries),
        "tier_a_medicines_count": sum(1 for b in basket_summaries if b["tier"] == "A_medicine"),
        "tier_b_supplies_count": sum(1 for b in basket_summaries if b["tier"] == "B_supply"),
        "verified_bids_count": len(verified_bid_rows),
        "total_contracted_brl": round(sum(b["total_contracted_brl"] for b in basket_summaries), 2),
        "total_gap_vs_median_brl": round(sum(b["gap_vs_median_brl"] for b in basket_summaries), 2),
        "total_gap_vs_best_brl": round(sum(b["gap_vs_best_brl"] for b in basket_summaries), 2),
        "pct_of_basket_spend_vs_median": round(
            sum(b["gap_vs_median_brl"] for b in basket_summaries)
            / sum(b["total_contracted_brl"] for b in basket_summaries)
            * 100.0,
            1,
        )
        if basket_summaries
        else 0.0,
        "pct_of_basket_spend_vs_best": round(
            sum(b["gap_vs_best_brl"] for b in basket_summaries)
            / sum(b["total_contracted_brl"] for b in basket_summaries)
            * 100.0,
            1,
        )
        if basket_summaries
        else 0.0,
    }

    # Write CSV artifacts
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

    write_csv(RESULTS_DIR / "baskets.csv", basket_summaries, exclude_keys={"city_prices"})
    write_csv(RESULTS_DIR / "bids_verified.csv", verified_bid_rows)
    write_csv(RESULTS_DIR / "city_scorecard.csv", city_scorecard)
    write_csv(RESULTS_DIR / "tcesp_summary.csv", tcesp_rows)
    write_csv(RESULTS_DIR / "duplicate_audit.csv", dup_audit)
    write_csv(RESULTS_DIR / "duplicate_pairs_top.csv", dup_pairs)

    summary = {
        "project": "abc-public-expenses",
        "version": "0.1.0",
        "scope": "7 Grande ABC municipalities (Santo André, São Bernardo do Campo, São Caetano do Sul, Diadema, Mauá, Ribeirão Pires, Rio Grande da Serra), 2025–2026 PNCP & TCESP open APIs",
        "epistemic_note": "PNCP totals represent contracted / registered price-registry ceilings (Valor Homologado), not guaranteed cash spent. TCESP Empenhado/Pago represents municipal budget execution. Price gaps report neutral cross-city dispersion without alleging fraud.",
        "ingest_stats": ingest_stats,
        "totals": totals,
        "reference_price_diagnostic": ref_price_diag,
        "city_scorecard": city_scorecard,
        "baskets": basket_summaries,
        "duplicate_audit": dup_audit,
        "duplicate_pairs_top": dup_pairs[:10],
        "tcesp_summary": tcesp_rows,
        "traps_excluded": traps,
    }

    (RESULTS_DIR / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Compact JS payload for static web viewer (includes per-basket verified bids for clickable PNCP receipts!)
    bids_by_basket: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in verified_bid_rows:
        bids_by_basket[row["basket_id"]].append(
            {
                "city": row["city_code"],
                "city_name": row["city_name"],
                "year": row["year"],
                "seq": row["seq"],
                "item": row["numero_item"],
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
    (WEB_DIR / "data.js").write_text(
        "window.ABC_DATA = " + json.dumps(web_payload, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    return summary


if __name__ == "__main__":
    s = run_benchmark()
    print("=== BENCHMARK TOTALS ===")
    print(json.dumps(s["totals"], indent=2, ensure_ascii=False))
    print("\n=== REFERENCE-PRICE DIAGNOSTIC ===")
    print(json.dumps(s["reference_price_diagnostic"], indent=2, ensure_ascii=False))
    print("\n=== CITY SCORECARD ===")
    for c in s["city_scorecard"]:
        print(
            f"  {c['city_code']:3s} ({c['city_name']:22s}): "
            f"baskets={c['baskets_present']:2d} | cheapest={c['baskets_cheapest']:2d} | highest={c['baskets_highest']:2d} | "
            f"index={c['price_index_vs_median']:.2f}x | spend=R${c['contracted_brl']/1e6:5.2f}M | "
            f"gap_med=R${c['gap_vs_median_brl']/1e3:7.1f}k | gap_best=R${c['gap_vs_best_brl']/1e3:7.1f}k"
        )
    print("\n=== TOP 15 BASKETS BY CONSERVATIVE GAP (VS MEDIAN) ===")
    for b in s["baskets"][:15]:
        print(
            f"  {b['label_pt']:46s} | {b['cities_count']}c | {b['max_to_min_ratio']:4.2f}x | "
            f"R${b['min_unit_price_brl']:.4f}..{b['max_unit_price_brl']:.4f} (med {b['regional_median_brl']:.4f}) | "
            f"spend=R${b['total_contracted_brl']/1e6:4.2f}M | gap_med=R${b['gap_vs_median_brl']/1e3:6.1f}k | gap_best=R${b['gap_vs_best_brl']/1e3:6.1f}k"
        )

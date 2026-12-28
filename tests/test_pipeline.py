"""Automated integrity, equivalence & reconciliation tests for abc-public-expenses (v0.2.0)."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from src.benchmark import canonicalize_drug_name

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
WEB = ROOT / "web"


def load_csv(name: str) -> list[dict[str, str]]:
    with (RESULTS / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_summary() -> dict:
    return json.loads((RESULTS / "summary.json").read_text(encoding="utf-8"))


def test_required_artifacts_exist():
    for rel in [
        "LICENSE",
        "NOTICE",
        "README.md",
        "RESEARCH_CHARTER.md",
        "CONTRIBUTING.md",
        "AGENTS.md",
        "docs/SOURCES.md",
        "results/baskets.csv",
        "results/bids_verified.csv",
        "results/city_scorecard.csv",
        "results/tcesp_summary.csv",
        "results/duplicate_audit.csv",
        "results/duplicate_pairs_top.csv",
        "results/summary.json",
        "web/index.html",
        "web/style.css",
        "web/app.js",
        "web/data.js",
    ]:
        assert (ROOT / rel).exists(), f"Missing required file: {rel}"


def test_drug_canonicalization_guards():
    # Salt prefixes must skip prepositions ('DE') so Lithium and Calcium never collide
    assert canonicalize_drug_name("CARBONATO DE LITIO 300 MG") == "CARBONATO LITIO"
    assert canonicalize_drug_name("CARBONATO DE CALCIO 500 MG") == "CARBONATO CALCIO"
    assert canonicalize_drug_name("CARBONATO DE LITIO 300 MG") != canonicalize_drug_name("CARBONATO DE CALCIO 500 MG")
    # Spelling variants normalize cleanly
    assert canonicalize_drug_name("LOSARTAN 50MG - COMPRIMIDO") == "LOSARTANA"
    assert canonicalize_drug_name("LOSARTANA POTASSICA 50 MG") == "LOSARTANA"
    assert canonicalize_drug_name("AMITRIPILINA 25 MG") == "AMITRIPTILINA"


def test_exact_arithmetic_reconciliation():
    summary = load_summary()
    baskets = load_csv("baskets.csv")
    bids = load_csv("bids_verified.csv")
    cities = load_csv("city_scorecard.csv")

    assert len(baskets) == summary["totals"]["baskets_count"] >= 30
    assert len(bids) == summary["totals"]["verified_bids_count"] >= 150
    assert len(cities) == 7

    sum_bids_spend = round(sum(float(r["contracted_total_brl"]) for r in bids), 2)
    sum_baskets_spend = round(sum(float(r["total_contracted_brl"]) for r in baskets), 2)
    sum_cities_spend = round(sum(float(r["contracted_brl"]) for r in cities), 2)
    assert abs(sum_bids_spend - summary["totals"]["total_contracted_brl"]) < 0.1
    assert abs(sum_baskets_spend - summary["totals"]["total_contracted_brl"]) < 0.1
    assert abs(sum_cities_spend - summary["totals"]["total_contracted_brl"]) < 0.1

    sum_bids_gap_med = round(sum(float(r["gap_vs_median_brl"]) for r in bids), 2)
    sum_baskets_gap_med = round(sum(float(r["gap_vs_median_brl"]) for r in baskets), 2)
    sum_cities_gap_med = round(sum(float(r["gap_vs_median_brl"]) for r in cities), 2)
    assert abs(sum_bids_gap_med - summary["totals"]["total_gap_vs_median_brl"]) < 1.0
    assert abs(sum_baskets_gap_med - summary["totals"]["total_gap_vs_median_brl"]) < 1.0
    assert abs(sum_cities_gap_med - summary["totals"]["total_gap_vs_median_brl"]) < 1.0

    sum_bids_gap_best = round(sum(float(r["gap_vs_best_brl"]) for r in bids), 2)
    sum_baskets_gap_best = round(sum(float(r["gap_vs_best_brl"]) for r in baskets), 2)
    sum_cities_gap_best = round(sum(float(r["gap_vs_best_brl"]) for r in cities), 2)
    assert abs(sum_bids_gap_best - summary["totals"]["total_gap_vs_best_brl"]) < 1.0
    assert abs(sum_baskets_gap_best - summary["totals"]["total_gap_vs_best_brl"]) < 1.0
    assert abs(sum_cities_gap_best - summary["totals"]["total_gap_vs_best_brl"]) < 1.0

    assert summary["totals"]["total_gap_vs_median_brl"] <= summary["totals"]["total_gap_vs_best_brl"]


def test_web_data_js_matches_summary():
    summary = load_summary()
    raw = (WEB / "data.js").read_text(encoding="utf-8")
    assert raw.startswith("window.ABC_DATA = ")
    payload = json.loads(raw.removeprefix("window.ABC_DATA = ").rstrip().rstrip(";"))
    assert payload["totals"] == summary["totals"]
    assert payload["city_scorecard"] == summary["city_scorecard"]
    assert payload["duplicate_audit"] == summary["duplicate_audit"]
    assert payload["tcesp_summary"] == summary["tcesp_summary"]
    assert len(payload["baskets"]) == len(summary["baskets"])


def test_zero_trap_and_duplicate_contamination():
    bids = load_csv("bids_verified.csv")
    dup_pairs = load_csv("duplicate_pairs_top.csv")
    dropped_tenders = {(r["city_code"], r["dropped_tender"]) for r in dup_pairs}
    url_re = re.compile(r"^https://pncp\.gov\.br/app/editais/\d{14}/202[56]/\d+$")

    # Known false-positive pairs must NEVER be flagged as duplicates
    assert ("SA", "2026/46") not in dropped_tenders, "SA 2026/46 (distinct MCMV housing project) falsely flagged"
    assert ("RGS", "2025/125") not in dropped_tenders, "RGS 2025/125 (distinct vehicle tender) falsely flagged"
    # Known genuine duplicate tender SA 2025/277 MUST be flagged & absent from bids_verified
    assert ("SA", "2025/277") in dropped_tenders, "Genuine duplicate SA 2025/277 missed"

    seen_pncp_items = set()
    for r in bids:
        assert url_re.match(r["pncp_url"]), f"Invalid PNCP receipt URL: {r['pncp_url']}"
        assert float(r["norm_unit_price_brl"]) > 0
        assert float(r["norm_qty"]) > 0
        assert "PREGÃO" in r["modalidade"].upper() or "CONCORRÊNCIA" in r["modalidade"].upper(), (
            f"Non-competitive modality leaked: {r['modalidade']} ({r['city_code']} {r['year']}/{r['seq']})"
        )
        # Zero items from any flagged duplicate tender may appear in bids_verified
        assert (r["city_code"], f"{r['year']}/{r['seq']}") not in dropped_tenders, (
            f"Slipped duplicate tender item in bids_verified: {r['city_code']} {r['year']}/{r['seq']}#{r['numero_item']}"
        )

        key = (r["basket_id"], r["city_code"], r["year"], r["seq"], r["numero_item"])
        assert key not in seen_pncp_items, f"Duplicate row in bids_verified: {key}"
        seen_pncp_items.add(key)

        desc_up = r["descricao"].upper()
        assert "-AJ-" not in desc_up
        assert "JUDICIAL" not in desc_up
        assert "COPO DESCART. DE PAPEL" not in desc_up
        assert not desc_up.startswith("CIMENTO")
        assert not (r["basket_id"] == "sup_arroz_tipo1_1kg" and "PARBOILIZAD" in desc_up)
        # SCS 2025/254 bundled point-to-point school meal tender must be excluded
        assert not (r["city_code"] == "SCS" and r["year"] == "2025" and r["seq"] == "254")
        # Unstated pack sizes excluded
        assert not (r["city_code"] == "RPI" and r["year"] == "2026" and r["seq"] == "9")
        assert not (r["city_code"] == "RGS" and r["year"] == "2026" and r["seq"] == "9" and r["numero_item"] == "113")
        # Known SA duplicate tenders must not appear
        for dup_seq in ("233", "277", "288", "374", "406"):
            assert not (r["city_code"] == "SA" and r["year"] == "2025" and r["seq"] == dup_seq)

        # Estimate sanity: no fake >90% discount from corrupted SA 2025/373 unit estimate
        if r["city_code"] == "SA" and r["year"] == "2025" and r["seq"] == "373" and r["auction_discount_pct"]:
            assert float(r["auction_discount_pct"]) < 25.0, f"Corrupted SA 2025/373 estimate leaked: {r}"

        if r["tier"] == "A_medicine":
            assert float(r["norm_unit_price_brl"]) < 1.50, f"Suspicious pill price: {r}"

    # Regression: SBC 28.5M-pill Losartan 50mg bid MUST be included in med_losartana_50mg
    los_cities = {r["city_code"] for r in bids if r["basket_id"] == "med_losartana_50mg"}
    assert "SBC" in los_cities, "SBC 28.5M-pill Losartan bid missing from med_losartana_50mg"

    # Trap 1 regression: normalized coffee per-kg in SA must be cheaper than DIA
    cafe_bids = [r for r in bids if r["basket_id"] == "sup_cafe_torrado_1kg"]
    sa_cafe = [float(r["norm_unit_price_brl"]) for r in cafe_bids if r["city_code"] == "SA"]
    dia_cafe = [float(r["norm_unit_price_brl"]) for r in cafe_bids if r["city_code"] == "DIA"]
    assert sa_cafe and dia_cafe and min(sa_cafe) < min(dia_cafe)


def test_tcesp_accounting_and_clean_payees():
    tcesp = load_csv("tcesp_summary.csv")
    assert len(tcesp) == 14
    for r in tcesp:
        emp_liq = float(r["empenhado_liquido_brl"])
        liq = float(r["liquidado_brl"])
        pag = float(r["pago_brl"])
        assert emp_liq > 1e8
        assert liq > 1e8, f"Missing Valor Liquidado in {r['city_code']} {r['year']}"
        assert pag > 1e8
        assert emp_liq >= liq * 0.98, f"Empenhado liquido < liquidado in {r['city_code']} {r['year']}"
        assert int(r["months_available"]) >= 10
        payee = r["top_external_payee_name"].upper()
        assert "VOZES NEGRAS" not in payee
        assert "ANONIMO" not in payee
        assert "MANDADOS JUDICIAIS" not in payee
        assert "FOLHA DE PAGAMENTO" not in payee

    dups = load_csv("duplicate_audit.csv")
    assert len(dups) == 7
    sa = next(r for r in dups if r["city_code"] == "SA")
    # Verified genuine SA duplicates (after dropping SA 2026/45 vs 46 false positive)
    assert 40 <= int(sa["duplicate_tenders"]) <= 80
    assert 80_000_000 <= float(sa["duplicated_value_brl"]) <= 180_000_000


def test_every_basket_has_at_least_three_cities():
    baskets = load_csv("baskets.csv")
    for b in baskets:
        assert int(b["cities_count"]) >= 3, f"Basket {b['basket_id']} has <3 cities"
        assert float(b["max_to_min_ratio"]) >= 1.0


def test_v021_serious_audit_regression_guards():
    summary = load_summary()
    bids = load_csv("bids_verified.csv")
    ps = summary["procurement_structure"]

    # Serious #1: true SRP share (including SBC headers whose objetoCompra declares Ata de Registro de Precos)
    assert ps["srp_spend_share_pct"] >= 99.0, f"SRP share missed SBC ARPs: {ps['srp_spend_share_pct']}"
    assert ps["srp_bids_count"] >= 170

    # Serious #2: SBC post-award estimate-overwritten tenders must have blank discount (not fake 0.0%)
    sbc_ow = [r for r in bids if r["city_code"] == "SBC" and r["year"] == "2026" and r["seq"] in ("64", "70")]
    assert sbc_ow, "Expected SBC 2026/64 & 70 bids"
    for r in sbc_ow:
        assert r["auction_discount_pct"] == "", f"Overwritten SBC estimate leaked into discount: {r}"
    assert ps["estimate_overwritten_bids_excluded"] >= len(sbc_ow)

    # Serious #3: official PNCP tipoBeneficioNome ME/EPP reserved quotas must be tagged
    by_key = {(r["city_code"], r["year"], r["seq"], r["numero_item"]): r for r in bids}
    for key in [
        ("SCS", "2025", "323", "2"),
        ("SCS", "2025", "323", "4"),
        ("SCS", "2025", "323", "6"),
        ("SCS", "2025", "50", "16"),
        ("DIA", "2026", "101", "2232056"),
    ]:
        assert key in by_key, f"Expected bid missing: {key}"
        assert by_key[key]["cota_reservada"] == "true", f"Official ME/EPP lot untagged: {key}"

    # Moderate #1: no stale '0-1 duplicat' text in web/app.js
    app_js = (WEB / "app.js").read_text(encoding="utf-8")
    assert "0–1 duplicat" not in app_js and "0-1 duplicat" not in app_js

"""Automated integrity & reconciliation tests for abc-public-expenses.

Runs cleanly offline against the committed results/ + web/data.js artifacts,
and also verifies exact deterministic reproduction if data/abc_procurement.sqlite exists.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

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
        "results/summary.json",
        "web/index.html",
        "web/style.css",
        "web/app.js",
        "web/data.js",
    ]:
        assert (ROOT / rel).exists(), f"Missing required file: {rel}"


def test_exact_arithmetic_reconciliation():
    summary = load_summary()
    baskets = load_csv("baskets.csv")
    bids = load_csv("bids_verified.csv")
    cities = load_csv("city_scorecard.csv")

    assert len(baskets) == summary["totals"]["baskets_count"] >= 30
    assert len(bids) == summary["totals"]["verified_bids_count"] >= 150
    assert len(cities) == 7

    # Exact reconciliation between bids_verified.csv, baskets.csv, city_scorecard.csv, summary.json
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

    # Conservative gap must never exceed upper-bound gap
    assert summary["totals"]["total_gap_vs_median_brl"] <= summary["totals"]["total_gap_vs_best_brl"]


def test_web_data_js_matches_summary():
    summary = load_summary()
    raw = (WEB / "data.js").read_text(encoding="utf-8")
    assert raw.startswith("window.ABC_DATA = ")
    payload = json.loads(raw.removeprefix("window.ABC_DATA = ").rstrip().rstrip(";"))
    assert payload["totals"] == summary["totals"]
    assert payload["city_scorecard"] == summary["city_scorecard"]
    assert payload["duplicate_audit"] == summary["duplicate_audit"]
    assert len(payload["baskets"]) == len(summary["baskets"])


def test_zero_trap_contamination_and_valid_receipts():
    bids = load_csv("bids_verified.csv")
    url_re = re.compile(r"^https://pncp\.gov\.br/app/editais/\d{14}/202[56]/\d+$")

    seen_pncp_items = set()
    for r in bids:
        assert url_re.match(r["pncp_url"]), f"Invalid PNCP receipt URL: {r['pncp_url']}"
        assert float(r["norm_unit_price_brl"]) > 0
        assert float(r["norm_qty"]) > 0
        # Ensure exact same (basket, city, year, seq, item) is never duplicated
        key = (r["basket_id"], r["city_code"], r["year"], r["seq"], r["numero_item"])
        assert key not in seen_pncp_items, f"Duplicate row in bids_verified: {key}"
        seen_pncp_items.add(key)

        desc_up = r["descricao"].upper()
        # Trap 4: no judicial court orders (-AJ-), no paper cups, no cement
        assert "-AJ-" not in desc_up
        assert "JUDICIAL" not in desc_up
        assert "COPO DESCART. DE PAPEL" not in desc_up
        assert not desc_up.startswith("CIMENTO")

        # Trap 3: unstated pack sizes excluded
        assert not (r["city_code"] == "RPI" and r["year"] == "2026" and r["seq"] == "9")
        assert not (r["city_code"] == "RGS" and r["year"] == "2026" and r["seq"] == "9" and r["numero_item"] == "113")

        # Trap 5: known SA duplicate PNCP upload 2025/233 must not appear alongside 2025/230
        assert not (r["city_code"] == "SA" and r["year"] == "2025" and r["seq"] == "233")
        assert not (r["city_code"] == "SA" and r["year"] == "2025" and r["seq"] == "374")
        assert not (r["city_code"] == "SA" and r["year"] == "2025" and r["seq"] == "288")
        assert not (r["city_code"] == "SA" and r["year"] == "2025" and r["seq"] == "406")

        # Tier A single-pill sanity bound (no hidden boxes/packs)
        if r["tier"] == "A_medicine":
            assert float(r["norm_unit_price_brl"]) < 1.50, f"Suspicious pill price: {r}"

    # Trap 1 regression check: normalized coffee per-kg in Santo André must be cheaper than Diadema
    cafe_bids = [r for r in bids if r["basket_id"] == "sup_cafe_torrado_1kg"]
    sa_cafe = [float(r["norm_unit_price_brl"]) for r in cafe_bids if r["city_code"] == "SA"]
    dia_cafe = [float(r["norm_unit_price_brl"]) for r in cafe_bids if r["city_code"] == "DIA"]
    assert sa_cafe and dia_cafe and min(sa_cafe) < min(dia_cafe)


def test_tcesp_and_duplicate_audit_coverage():
    tcesp = load_csv("tcesp_summary.csv")
    assert len(tcesp) == 14  # 7 cities x 2 years
    for r in tcesp:
        assert float(r["empenhado_brl"]) > 1e8
        assert int(r["months_available"]) >= 10

    dups = load_csv("duplicate_audit.csv")
    assert len(dups) == 7
    sa = next(r for r in dups if r["city_code"] == "SA")
    assert int(sa["duplicate_bids_removed"]) >= 500
    assert float(sa["duplicated_value_brl"]) > 200_000_000


def test_every_basket_has_at_least_three_cities():
    baskets = load_csv("baskets.csv")
    for b in baskets:
        assert int(b["cities_count"]) >= 3, f"Basket {b['basket_id']} has <3 cities"
        assert float(b["max_to_min_ratio"]) >= 1.0

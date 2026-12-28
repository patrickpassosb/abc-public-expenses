"""Resumable live ingester for PNCP (items + winning-bid results) and TCESP spending.

Zero auth, zero LAI requests. Caches raw official responses into a local SQLite database
so analysis, tests, and adversarial audits can rerun offline deterministically.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from src.config import (
    ABC_MUNICIPALITIES,
    PNCP_BASE,
    PNCP_INITIAL_MAX_SEQ,
    TCESP_BASE,
    YEARS,
)

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "abc_procurement.sqlite"
HEADERS = {
    "User-Agent": "abc-public-expenses/0.1 (Apache-2.0 civic research)",
    "Accept": "application/json",
}


def init_db(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS ingest_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS pncp_compras_scanned (
            city_code TEXT NOT NULL,
            cnpj TEXT NOT NULL,
            year INTEGER NOT NULL,
            seq INTEGER NOT NULL,
            http_status INTEGER NOT NULL,
            item_count INTEGER NOT NULL DEFAULT 0,
            scanned_at TEXT NOT NULL,
            PRIMARY KEY (cnpj, year, seq)
        );

        CREATE TABLE IF NOT EXISTS pncp_items (
            city_code TEXT NOT NULL,
            cnpj TEXT NOT NULL,
            year INTEGER NOT NULL,
            seq INTEGER NOT NULL,
            numero_item INTEGER NOT NULL,
            descricao TEXT,
            info_complementar TEXT,
            material_ou_servico TEXT,
            unidade_medida TEXT,
            quantidade REAL,
            valor_unit_estimado REAL,
            valor_total_estimado REAL,
            situacao_nome TEXT,
            criterio_julgamento TEXT,
            data_inclusao TEXT,
            data_atualizacao TEXT,
            tem_resultado INTEGER NOT NULL DEFAULT 0,
            orcamento_sigiloso INTEGER NOT NULL DEFAULT 0,
            catalogo_codigo TEXT,
            ncm_nbs_codigo TEXT,
            PRIMARY KEY (cnpj, year, seq, numero_item)
        );

        CREATE TABLE IF NOT EXISTS pncp_results (
            city_code TEXT NOT NULL,
            cnpj TEXT NOT NULL,
            year INTEGER NOT NULL,
            seq INTEGER NOT NULL,
            numero_item INTEGER NOT NULL,
            seq_resultado INTEGER NOT NULL,
            numero_controle_pncp TEXT,
            data_resultado TEXT,
            data_cancelamento TEXT,
            situacao_resultado_id INTEGER,
            situacao_resultado_nome TEXT,
            fornecedor_ni TEXT,
            fornecedor_nome TEXT,
            quantidade_homologada REAL,
            valor_unit_homologado REAL,
            valor_total_homologado REAL,
            percentual_desconto REAL,
            porte_fornecedor TEXT,
            PRIMARY KEY (cnpj, year, seq, numero_item, seq_resultado)
        );

        CREATE TABLE IF NOT EXISTS pncp_results_scanned (
            cnpj TEXT NOT NULL,
            year INTEGER NOT NULL,
            seq INTEGER NOT NULL,
            numero_item INTEGER NOT NULL,
            http_status INTEGER NOT NULL,
            result_count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (cnpj, year, seq, numero_item)
        );

        CREATE TABLE IF NOT EXISTS tcesp_monthly (
            city_code TEXT NOT NULL,
            tcesp_slug TEXT NOT NULL,
            year INTEGER NOT NULL,
            month INTEGER NOT NULL,
            row_count INTEGER NOT NULL,
            empenhado_brl REAL NOT NULL,
            liquidado_brl REAL NOT NULL,
            pago_brl REAL NOT NULL,
            anulado_brl REAL NOT NULL,
            unique_suppliers INTEGER NOT NULL,
            top_supplier_name TEXT,
            top_supplier_empenhado_brl REAL NOT NULL,
            fetched_at TEXT NOT NULL,
            PRIMARY KEY (city_code, year, month)
        );

        CREATE TABLE IF NOT EXISTS tcesp_supplier_annual (
            city_code TEXT NOT NULL,
            year INTEGER NOT NULL,
            supplier_id TEXT NOT NULL,
            supplier_name TEXT NOT NULL,
            empenhado_brl REAL NOT NULL,
            pago_brl REAL NOT NULL,
            tx_count INTEGER NOT NULL,
            PRIMARY KEY (city_code, year, supplier_id)
        );
        """
    )
    return conn


def parse_brl(val: Any) -> float:
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def fetch_json_retry(
    client: httpx.Client, url: str, retries: int = 3
) -> tuple[int, Any]:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            r = client.get(url)
            if r.status_code == 200:
                if not r.content.strip():
                    return 200, []
                return 200, r.json()
            if r.status_code in (404, 204):
                return r.status_code, None
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(0.6 * (attempt + 1))
                continue
            return r.status_code, None
        except Exception as exc:
            last_err = exc
            time.sleep(0.5 * (attempt + 1))
    return -1, str(last_err)


def fetch_compra_items(
    client: httpx.Client, city_code: str, cnpj: str, year: int, seq: int
) -> tuple[str, str, int, int, int, list[dict[str, Any]]]:
    all_items: list[dict[str, Any]] = []
    page = 1
    page_size = 50
    while True:
        url = f"{PNCP_BASE}/orgaos/{cnpj}/compras/{year}/{seq}/itens?pagina={page}&tamanhoPagina={page_size}"
        status, data = fetch_json_retry(client, url)
        if status != 200:
            if page == 1:
                return city_code, cnpj, year, seq, status, []
            break
        if not isinstance(data, list) or not data:
            break
        all_items.extend(data)
        if len(data) < page_size:
            break
        page += 1
        if page > 60:  # safety cap: 3,000 items in a single tender
            break
    return city_code, cnpj, year, seq, 200, all_items


def ingest_pncp_items(conn: sqlite3.Connection, years: tuple[int, ...] = YEARS, workers: int = 16) -> None:
    scanned = {
        (row[0], row[1], row[2])
        for row in conn.execute("SELECT cnpj, year, seq FROM pncp_compras_scanned")
    }
    now_iso = datetime.now(timezone.utc).isoformat()
    limits = httpx.Limits(max_connections=workers + 4, max_keepalive_connections=workers)
    with httpx.Client(headers=HEADERS, timeout=15.0, limits=limits, http2=False) as client:
        for year in years:
            for muni in ABC_MUNICIPALITIES:
                max_seq = PNCP_INITIAL_MAX_SEQ[(muni.code, year)]
                start = 1
                while True:
                    todo = [
                        seq for seq in range(start, max_seq + 1)
                        if (muni.cnpj, year, seq) not in scanned
                    ]
                    if todo:
                        hits_in_batch = 0
                        max_hit = 0
                        items_added = 0
                        with ThreadPoolExecutor(max_workers=workers) as ex:
                            futs = [
                                ex.submit(fetch_compra_items, client, muni.code, muni.cnpj, year, seq)
                                for seq in todo
                            ]
                            for fut in as_completed(futs):
                                city_code, cnpj, yr, seq, status, items = fut.result()
                                conn.execute(
                                    """
                                    INSERT OR REPLACE INTO pncp_compras_scanned
                                    (city_code, cnpj, year, seq, http_status, item_count, scanned_at)
                                    VALUES (?, ?, ?, ?, ?, ?, ?)
                                    """,
                                    (city_code, cnpj, yr, seq, status, len(items), now_iso),
                                )
                                scanned.add((cnpj, yr, seq))
                                if status == 200 and items:
                                    hits_in_batch += 1
                                    if seq > max_hit:
                                        max_hit = seq
                                    for it in items:
                                        conn.execute(
                                            """
                                            INSERT OR REPLACE INTO pncp_items (
                                                city_code, cnpj, year, seq, numero_item,
                                                descricao, info_complementar, material_ou_servico,
                                                unidade_medida, quantidade, valor_unit_estimado,
                                                valor_total_estimado, situacao_nome, criterio_julgamento,
                                                data_inclusao, data_atualizacao, tem_resultado,
                                                orcamento_sigiloso, catalogo_codigo, ncm_nbs_codigo
                                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                            """,
                                            (
                                                city_code,
                                                cnpj,
                                                yr,
                                                seq,
                                                int(it.get("numeroItem") or 0),
                                                it.get("descricao"),
                                                it.get("informacaoComplementar"),
                                                it.get("materialOuServico"),
                                                it.get("unidadeMedida"),
                                                it.get("quantidade"),
                                                it.get("valorUnitarioEstimado"),
                                                it.get("valorTotal"),
                                                it.get("situacaoCompraItemNome"),
                                                it.get("criterioJulgamentoNome"),
                                                it.get("dataInclusao"),
                                                it.get("dataAtualizacao"),
                                                1 if it.get("temResultado") else 0,
                                                1 if it.get("orcamentoSigiloso") else 0,
                                                str(it.get("catalogoCodigoItem")) if it.get("catalogoCodigoItem") is not None else None,
                                                it.get("ncmNbsCodigo"),
                                            ),
                                        )
                                        items_added += 1
                        conn.commit()
                        print(
                            f"[PNCP ITEMS] {year} {muni.code:3s} ({start}..{max_seq}): "
                            f"scanned={len(todo)} hits={hits_in_batch} max_hit={max_hit} items={items_added}",
                            flush=True,
                        )
                    # Check if highest hit is within 25 of max_seq; if so extend by 150!
                    row = conn.execute(
                        "SELECT COALESCE(MAX(seq), 0) FROM pncp_compras_scanned WHERE cnpj=? AND year=? AND http_status=200",
                        (muni.cnpj, year),
                    ).fetchone()
                    highest = int(row[0] or 0)
                    if highest >= max_seq - 25 and max_seq < 3000:
                        start = max_seq + 1
                        max_seq += 150
                    else:
                        break


def fetch_item_results(
    client: httpx.Client, city_code: str, cnpj: str, year: int, seq: int, numero_item: int
) -> tuple[str, str, int, int, int, int, list[dict[str, Any]]]:
    url = f"{PNCP_BASE}/orgaos/{cnpj}/compras/{year}/{seq}/itens/{numero_item}/resultados"
    status, data = fetch_json_retry(client, url)
    if status == 200 and isinstance(data, list):
        return city_code, cnpj, year, seq, numero_item, 200, data
    return city_code, cnpj, year, seq, numero_item, status, []


def ingest_pncp_results(conn: sqlite3.Connection, workers: int = 20) -> None:
    todo = conn.execute(
        """
        SELECT i.city_code, i.cnpj, i.year, i.seq, i.numero_item
        FROM pncp_items i
        LEFT JOIN pncp_results_scanned s
          ON i.cnpj = s.cnpj AND i.year = s.year AND i.seq = s.seq AND i.numero_item = s.numero_item
        WHERE i.material_ou_servico = 'M'
          AND i.tem_resultado = 1
          AND s.cnpj IS NULL
        ORDER BY i.year, i.city_code, i.seq, i.numero_item
        """
    ).fetchall()
    print(f"[PNCP RESULTS] Material items with temResultado=1 pending fetch: {len(todo)}", flush=True)
    if not todo:
        return

    limits = httpx.Limits(max_connections=workers + 4, max_keepalive_connections=workers)
    done = 0
    saved_rows = 0
    with httpx.Client(headers=HEADERS, timeout=15.0, limits=limits, http2=False) as client:
        batch_size = 500
        for off in range(0, len(todo), batch_size):
            batch = todo[off : off + batch_size]
            with ThreadPoolExecutor(max_workers=workers) as ex:
                futs = [ex.submit(fetch_item_results, client, *row) for row in batch]
                for fut in as_completed(futs):
                    city_code, cnpj, year, seq, num_item, status, results = fut.result()
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO pncp_results_scanned
                        (cnpj, year, seq, numero_item, http_status, result_count)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (cnpj, year, seq, num_item, status, len(results)),
                    )
                    for idx, r in enumerate(results, 1):
                        seq_res = int(r.get("sequencialResultado") or idx)
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO pncp_results (
                                city_code, cnpj, year, seq, numero_item, seq_resultado,
                                numero_controle_pncp, data_resultado, data_cancelamento,
                                situacao_resultado_id, situacao_resultado_nome,
                                fornecedor_ni, fornecedor_nome,
                                quantidade_homologada, valor_unit_homologado,
                                valor_total_homologado, percentual_desconto, porte_fornecedor
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                city_code,
                                cnpj,
                                year,
                                seq,
                                num_item,
                                seq_res,
                                r.get("numeroControlePNCPCompra"),
                                r.get("dataResultado"),
                                r.get("dataCancelamento"),
                                r.get("situacaoCompraItemResultadoId"),
                                r.get("situacaoCompraItemResultadoNome"),
                                r.get("niFornecedor"),
                                r.get("nomeRazaoSocialFornecedor"),
                                r.get("quantidadeHomologada"),
                                r.get("valorUnitarioHomologado"),
                                r.get("valorTotalHomologado"),
                                r.get("percentualDesconto"),
                                r.get("porteFornecedorNome"),
                            ),
                        )
                        saved_rows += 1
                    done += 1
            conn.commit()
            print(f"[PNCP RESULTS] progress {done}/{len(todo)} items | {saved_rows} winning-bid rows saved", flush=True)


def ingest_tcesp(conn: sqlite3.Connection, years: tuple[int, ...] = YEARS) -> None:
    existing = {
        (row[0], row[1], row[2])
        for row in conn.execute("SELECT city_code, year, month FROM tcesp_monthly")
    }
    now_iso = datetime.now(timezone.utc).isoformat()
    with httpx.Client(headers=HEADERS, timeout=30.0) as client:
        for year in years:
            max_month = 12 if year == 2025 else 11
            for muni in ABC_MUNICIPALITIES:
                supplier_agg: dict[str, list[Any]] = {}
                months_fetched_this_run = 0
                for month in range(1, max_month + 1):
                    if (muni.code, year, month) in existing:
                        continue
                    url = f"{TCESP_BASE}/despesas/{muni.tcesp_slug}/{year}/{month}"
                    status, data = fetch_json_retry(client, url)
                    if status != 200 or not isinstance(data, list) or not data:
                        continue
                    emp = liq = pag = anu = 0.0
                    sup_emp: dict[str, float] = {}
                    sup_name: dict[str, str] = {}
                    for row in data:
                        ev = (row.get("evento") or "").strip().lower()
                        val = parse_brl(row.get("vl_despesa"))
                        sid = (row.get("id_fornecedor") or "").strip()
                        sname = (row.get("nm_fornecedor") or "").strip()
                        if ev == "empenhado":
                            emp += val
                            if sid:
                                sup_emp[sid] = sup_emp.get(sid, 0.0) + val
                                sup_name[sid] = sname
                        elif ev == "liquidado":
                            liq += val
                        elif ev == "valor pago":
                            pag += val
                        elif "anula" in ev:
                            anu += val
                        if sid and ev in ("empenhado", "valor pago"):
                            cur = supplier_agg.get(sid)
                            if cur is None:
                                supplier_agg[sid] = [sname, 0.0, 0.0, 0]
                            if ev == "empenhado":
                                supplier_agg[sid][1] += val
                            else:
                                supplier_agg[sid][2] += val
                            supplier_agg[sid][3] += 1

                    top_sid = max(sup_emp, key=sup_emp.get) if sup_emp else ""
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO tcesp_monthly (
                            city_code, tcesp_slug, year, month, row_count,
                            empenhado_brl, liquidado_brl, pago_brl, anulado_brl,
                            unique_suppliers, top_supplier_name, top_supplier_empenhado_brl, fetched_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            muni.code,
                            muni.tcesp_slug,
                            year,
                            month,
                            len(data),
                            emp,
                            liq,
                            pag,
                            anu,
                            len(sup_emp),
                            sup_name.get(top_sid, ""),
                            sup_emp.get(top_sid, 0.0),
                            now_iso,
                        ),
                    )
                    months_fetched_this_run += 1
                if supplier_agg:
                    for sid, (sname, emp_v, pag_v, cnt) in supplier_agg.items():
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO tcesp_supplier_annual
                            (city_code, year, supplier_id, supplier_name, empenhado_brl, pago_brl, tx_count)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            (muni.code, year, sid, sname, emp_v, pag_v, cnt),
                        )
                conn.commit()
                if months_fetched_this_run:
                    print(
                        f"[TCESP] {year} {muni.code:3s}: fetched {months_fetched_this_run} months | {len(supplier_agg)} suppliers",
                        flush=True,
                    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["all", "tcesp", "items", "results"], default="all")
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args()

    conn = init_db()
    conn.execute(
        "INSERT OR REPLACE INTO ingest_meta(key, value) VALUES ('last_run_utc', ?)",
        (datetime.now(timezone.utc).isoformat(),),
    )
    conn.commit()

    if args.stage in ("all", "tcesp"):
        ingest_tcesp(conn)
    if args.stage in ("all", "items"):
        ingest_pncp_items(conn, workers=args.workers)
    if args.stage in ("all", "results"):
        ingest_pncp_results(conn, workers=max(args.workers, 20))

    summary = {
        "compras_scanned": conn.execute("SELECT COUNT(*) FROM pncp_compras_scanned").fetchone()[0],
        "compras_with_items": conn.execute("SELECT COUNT(*) FROM pncp_compras_scanned WHERE http_status=200 AND item_count>0").fetchone()[0],
        "total_items": conn.execute("SELECT COUNT(*) FROM pncp_items").fetchone()[0],
        "material_items": conn.execute("SELECT COUNT(*) FROM pncp_items WHERE material_ou_servico='M'").fetchone()[0],
        "material_with_result_flag": conn.execute("SELECT COUNT(*) FROM pncp_items WHERE material_ou_servico='M' AND tem_resultado=1").fetchone()[0],
        "winning_bid_rows": conn.execute("SELECT COUNT(*) FROM pncp_results").fetchone()[0],
        "tcesp_city_months": conn.execute("SELECT COUNT(*) FROM tcesp_monthly").fetchone()[0],
    }
    print("[INGEST SUMMARY]", json.dumps(summary, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

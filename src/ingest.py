"""Resumable live ingester for PNCP (headers, items, winning-bid results) and TCESP spending.

Zero auth, zero LAI requests. Caches raw official responses into a local SQLite database
so analysis, tests, and adversarial audits can rerun offline deterministically.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from src.config import (
    ABC_MUNICIPALITIES,
    MUNICIPALITY_BY_CODE,
    PNCP_BASE,
    PNCP_INITIAL_MAX_SEQ,
    TCESP_BASE,
    YEARS,
)

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "abc_procurement.sqlite"
PNCP_CONSULTA_BASE = "https://pncp.gov.br/api/consulta/v1"
HEADERS = {
    "User-Agent": "abc-public-expenses/0.2 (Apache-2.0 civic research)",
    "Accept": "application/json",
}


def norm_key(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode("ascii")
    return " ".join(s.lower().split())


def digits_only(s: str | None) -> str:
    return "".join(ch for ch in (s or "") if ch.isdigit())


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

        CREATE TABLE IF NOT EXISTS pncp_compras_headers (
            city_code TEXT NOT NULL,
            cnpj TEXT NOT NULL,
            year INTEGER NOT NULL,
            seq INTEGER NOT NULL,
            http_status INTEGER NOT NULL,
            numero_compra TEXT,
            processo TEXT,
            modalidade_id INTEGER,
            modalidade_nome TEXT,
            modo_disputa_nome TEXT,
            srp INTEGER,
            situacao_compra_nome TEXT,
            unidade_orgao_nome TEXT,
            objeto_compra TEXT,
            valor_total_estimado REAL,
            valor_total_homologado REAL,
            data_publicacao_pncp TEXT,
            fetched_at TEXT NOT NULL,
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
            tipo_beneficio_nome TEXT,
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
            reforco_brl REAL NOT NULL DEFAULT 0.0,
            anulado_brl REAL NOT NULL,
            empenhado_liquido_brl REAL NOT NULL DEFAULT 0.0,
            liquidado_brl REAL NOT NULL,
            pago_brl REAL NOT NULL,
            unique_suppliers INTEGER NOT NULL,
            top_external_supplier_name TEXT,
            top_external_supplier_empenhado_brl REAL NOT NULL DEFAULT 0.0,
            fetched_at TEXT NOT NULL,
            PRIMARY KEY (city_code, year, month)
        );

        CREATE TABLE IF NOT EXISTS tcesp_supplier_monthly (
            city_code TEXT NOT NULL,
            year INTEGER NOT NULL,
            month INTEGER NOT NULL,
            supplier_id TEXT NOT NULL,
            supplier_name TEXT NOT NULL,
            empenhado_brl REAL NOT NULL,
            reforco_brl REAL NOT NULL,
            anulado_brl REAL NOT NULL,
            pago_brl REAL NOT NULL,
            tx_count INTEGER NOT NULL,
            PRIMARY KEY (city_code, year, month, supplier_id)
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
    client: httpx.Client, url: str, retries: int = 4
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
                time.sleep(0.8 * (attempt + 1))
                continue
            return r.status_code, None
        except Exception as exc:
            last_err = exc
            time.sleep(0.8 * (attempt + 1))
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
        if page > 60:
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
                                                orcamento_sigiloso, catalogo_codigo, ncm_nbs_codigo,
                                                tipo_beneficio_nome
                                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                                                it.get("tipoBeneficioNome"),
                                            ),
                                        )
                                        items_added += 1
                        conn.commit()
                        print(
                            f"[PNCP ITEMS] {year} {muni.code:3s} ({start}..{max_seq}): "
                            f"scanned={len(todo)} hits={hits_in_batch} max_hit={max_hit} items={items_added}",
                            flush=True,
                        )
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


def fetch_compra_header(
    client: httpx.Client, city_code: str, cnpj: str, year: int, seq: int
) -> tuple[str, str, int, int, int, dict[str, Any] | None]:
    url = f"{PNCP_CONSULTA_BASE}/orgaos/{cnpj}/compras/{year}/{seq}"
    for attempt in range(6):
        try:
            r = client.get(url)
            if r.status_code == 200:
                return city_code, cnpj, year, seq, 200, r.json()
            if r.status_code == 404:
                return city_code, cnpj, year, seq, 404, None
            if r.status_code == 429:
                wait_s = 45.0 if attempt == 0 else 65.0
                print(f"[PNCP HEADERS] 429 on {city_code} {year}/{seq} (attempt {attempt+1}), sleeping {wait_s:.0f}s...", flush=True)
                time.sleep(wait_s)
                continue
            time.sleep(2.0 * (attempt + 1))
        except Exception:
            time.sleep(2.0 * (attempt + 1))
    return city_code, cnpj, year, seq, -1, None


def get_targeted_header_compras(conn: sqlite3.Connection) -> list[tuple[str, str, int, int]]:
    """Return minimal exact (city_code, cnpj, year, seq) set needing official PNCP headers:
    (a) every compra involved in any cross-seq (supplier, qty, unit_price) candidate duplicate pair, AND
    (b) every compra containing any candidate Tier A bulk oral pill (>=50k qty, pill unit) or Tier B supply.
    """
    targets: set[tuple[str, str, int, int]] = set()
    rows = conn.execute(
        """
        SELECT i.city_code, i.cnpj, i.year, i.seq, r.fornecedor_ni,
               ROUND(r.quantidade_homologada, 2), ROUND(r.valor_unit_homologado, 4),
               COALESCE(i.descricao, ''), COALESCE(i.unidade_medida, '')
        FROM pncp_items i JOIN pncp_results r
          ON i.cnpj=r.cnpj AND i.year=r.year AND i.seq=r.seq AND i.numero_item=r.numero_item
        WHERE i.material_ou_servico='M' AND r.data_cancelamento IS NULL
          AND r.situacao_resultado_id=1 AND r.valor_unit_homologado > 0
          AND r.quantidade_homologada > 0
        """
    ).fetchall()

    pill_u = {"COMPRIMIDO", "COM", "CMP", "CO", "CAPSULA", "CAP", "CAPS", "CP", "CPR", "UN", "UNIDADE", "FR"}
    by_sig: dict[tuple[Any, ...], set[int]] = defaultdict(set)
    for city, cnpj, yr, seq, fni, q, p, desc, um in rows:
        by_sig[(city, cnpj, yr, fni or "", q, p)].add(seq)
        d = norm_key(desc).upper()
        u = norm_key(um).upper()
        if q >= 50_000 and u in pill_u and p < 2.0 and ("MG" in d or "MCG" in d or "UI" in d):
            targets.add((city, cnpj, yr, seq))
        elif (
            (d.startswith("ALCOOL") and "70" in d and q >= 500)
            or (d.startswith("COPO") and "200" in d and "ML" in d)
            or (d.startswith("LUVA") and "PROCEDIMENTO" in d and "LATEX" in d and q >= 500)
            or (d.startswith("PAPEL") and "SULFITE" in d and "A4" in d and "75" in d)
            or (d.startswith("ACUCAR") and "REFINADO" in d and q >= 500)
            or (d.startswith("FEIJAO") and "CARIOCA" in d and q >= 1000)
            or (d.startswith("ARROZ") and q >= 1000)
            or (d.startswith("CAFE") and "TORRADO" in d and q >= 500)
            or (d.startswith("AGUA SANITARIA") and q >= 200)
        ):
            targets.add((city, cnpj, yr, seq))

    for (city, cnpj, yr, _fni, _q, _p), seqs in by_sig.items():
        if len(seqs) >= 2:
            for s in seqs:
                targets.add((city, cnpj, yr, s))

    done = {
        (r[0], r[1], r[2])
        for r in conn.execute("SELECT cnpj, year, seq FROM pncp_compras_headers WHERE http_status = 200")
    }
    return sorted(t for t in targets if (t[1], t[2], t[3]) not in done)


def ingest_pncp_headers(
    conn: sqlite3.Connection, workers: int = 1, targeted: bool = True, delay_s: float = 0.6
) -> None:
    """Fetch official PNCP compra headers strictly sequentially (avoids F5 WAF 429)."""
    conn.execute("DELETE FROM pncp_compras_headers WHERE http_status != 200")
    conn.commit()

    if targeted:
        todo = get_targeted_header_compras(conn)
    else:
        todo = conn.execute(
            """
            SELECT DISTINCT r.city_code, r.cnpj, r.year, r.seq
            FROM pncp_results r
            LEFT JOIN pncp_compras_headers h
              ON r.cnpj = h.cnpj AND r.year = h.year AND r.seq = h.seq
            WHERE h.cnpj IS NULL OR h.http_status != 200
            ORDER BY r.year, r.city_code, r.seq
            """
        ).fetchall()
    print(f"[PNCP HEADERS] Compras pending header fetch (targeted={targeted}, sequential): {len(todo)}", flush=True)
    if not todo:
        return

    now_iso = datetime.now(timezone.utc).isoformat()
    done = 0
    ok_cnt = 0
    with httpx.Client(headers=HEADERS, timeout=20.0, follow_redirects=True) as client:
        for city_code, cnpj, year, seq in todo:
            city_code, cnpj, year, seq, status, d = fetch_compra_header(client, city_code, cnpj, year, seq)
            if status == 200 and d:
                ok_cnt += 1
                uo = d.get("unidadeOrgao") or {}
                conn.execute(
                    """
                    INSERT OR REPLACE INTO pncp_compras_headers (
                        city_code, cnpj, year, seq, http_status,
                        numero_compra, processo, modalidade_id, modalidade_nome,
                        modo_disputa_nome, srp, situacao_compra_nome,
                        unidade_orgao_nome, objeto_compra,
                        valor_total_estimado, valor_total_homologado,
                        data_publicacao_pncp, fetched_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        city_code,
                        cnpj,
                        year,
                        seq,
                        200,
                        d.get("numeroCompra"),
                        d.get("processo"),
                        d.get("modalidadeId"),
                        d.get("modalidadeNome"),
                        d.get("modoDisputaNome"),
                        1 if d.get("srp") else 0,
                        d.get("situacaoCompraNome"),
                        uo.get("nomeUnidade") if isinstance(uo, dict) else None,
                        d.get("objetoCompra"),
                        d.get("valorTotalEstimado"),
                        d.get("valorTotalHomologado"),
                        d.get("dataPublicacaoPncp"),
                        now_iso,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO pncp_compras_headers (
                        city_code, cnpj, year, seq, http_status, fetched_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (city_code, cnpj, year, seq, status, now_iso),
                )
            conn.commit()
            done += 1
            if done % 10 == 0 or done == len(todo):
                print(f"[PNCP HEADERS] progress {done}/{len(todo)} | ok={ok_cnt}", flush=True)
            time.sleep(delay_s)


def fetch_tcesp_month(
    client: httpx.Client, city_code: str, tcesp_slug: str, own_cnpj: str, year: int, month: int
) -> dict[str, Any] | None:
    url = f"{TCESP_BASE}/despesas/{tcesp_slug}/{year}/{month}"
    status, data = fetch_json_retry(client, url, retries=4)
    if status != 200 or not isinstance(data, list) or not data:
        return None

    emp = ref = anu = liq = pag = 0.0
    # Per-supplier monthly aggregates: sid -> [Counter(names), emp, ref, anu, pag, tx_count]
    sup: dict[str, list[Any]] = {}
    own_digits = digits_only(own_cnpj)

    for row in data:
        ev = norm_key(row.get("evento"))
        val = parse_brl(row.get("vl_despesa"))
        sid = (row.get("id_fornecedor") or "").strip()
        sname = (row.get("nm_fornecedor") or "").strip()

        if ev == "empenhado":
            emp += val
        elif ev == "reforco":
            ref += val
        elif "anula" in ev:
            anu += val
        elif ev in ("valor liquidado", "liquidado"):
            liq += val
        elif ev == "valor pago":
            pag += val

        if sid:
            cur = sup.get(sid)
            if cur is None:
                cur = [Counter(), 0.0, 0.0, 0.0, 0.0, 0]
                sup[sid] = cur
            if sname:
                cur[0][sname] += 1
            if ev == "empenhado":
                cur[1] += val
            elif ev == "reforco":
                cur[2] += val
            elif "anula" in ev:
                cur[3] += val
            elif ev == "valor pago":
                cur[4] += val
            cur[5] += 1

    # Identify top external supplier (excluding own municipal CNPJ and ANONIMO/blank entries)
    ext_best_name = ""
    ext_best_val = 0.0
    sup_rows = []
    for sid, (name_cnt, s_emp, s_ref, s_anu, s_pag, s_tx) in sup.items():
        canon_name = name_cnt.most_common(1)[0][0] if name_cnt else ""
        sup_rows.append((sid, canon_name, s_emp, s_ref, s_anu, s_pag, s_tx))
        sid_digits = digits_only(sid)
        is_own = bool(own_digits and sid_digits and own_digits in sid_digits)
        is_anon = "ANONIMO" in canon_name.upper() or not canon_name
        net_s = s_emp + s_ref - s_anu
        if not is_own and not is_anon and net_s > ext_best_val:
            ext_best_val = net_s
            ext_best_name = canon_name

    return {
        "city_code": city_code,
        "tcesp_slug": tcesp_slug,
        "year": year,
        "month": month,
        "row_count": len(data),
        "empenhado_brl": emp,
        "reforco_brl": ref,
        "anulado_brl": anu,
        "empenhado_liquido_brl": emp + ref - anu,
        "liquidado_brl": liq,
        "pago_brl": pag,
        "unique_suppliers": len(sup),
        "top_external_supplier_name": ext_best_name,
        "top_external_supplier_empenhado_brl": ext_best_val,
        "sup_rows": sup_rows,
    }


def ingest_tcesp(
    conn: sqlite3.Connection,
    years: tuple[int, ...] = YEARS,
    force: bool = False,
    workers: int = 8,
) -> None:
    if force:
        conn.execute("DROP TABLE IF EXISTS tcesp_monthly")
        conn.execute("DROP TABLE IF EXISTS tcesp_supplier_annual")
        conn.execute("DROP TABLE IF EXISTS tcesp_supplier_monthly")
        conn.commit()
        # Recreate updated schema cleanly
        init_db(DB_PATH).close()

    existing = {
        (row[0], row[1], row[2])
        for row in conn.execute("SELECT city_code, year, month FROM tcesp_monthly")
    }
    tasks = []
    for year in years:
        max_month = 12 if year == 2025 else 11
        for muni in ABC_MUNICIPALITIES:
            for month in range(1, max_month + 1):
                if (muni.code, year, month) not in existing:
                    tasks.append((muni.code, muni.tcesp_slug, muni.cnpj, year, month))

    print(f"[TCESP] City-months pending fetch: {len(tasks)}", flush=True)
    if not tasks:
        return

    now_iso = datetime.now(timezone.utc).isoformat()
    limits = httpx.Limits(max_connections=workers + 4, max_keepalive_connections=workers)
    done = 0
    saved = 0
    with httpx.Client(headers=HEADERS, timeout=35.0, limits=limits) as client:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(fetch_tcesp_month, client, *t) for t in tasks]
            for fut in as_completed(futs):
                res = fut.result()
                done += 1
                if res is not None:
                    saved += 1
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO tcesp_monthly (
                            city_code, tcesp_slug, year, month, row_count,
                            empenhado_brl, reforco_brl, anulado_brl, empenhado_liquido_brl,
                            liquidado_brl, pago_brl, unique_suppliers,
                            top_external_supplier_name, top_external_supplier_empenhado_brl, fetched_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            res["city_code"],
                            res["tcesp_slug"],
                            res["year"],
                            res["month"],
                            res["row_count"],
                            res["empenhado_brl"],
                            res["reforco_brl"],
                            res["anulado_brl"],
                            res["empenhado_liquido_brl"],
                            res["liquidado_brl"],
                            res["pago_brl"],
                            res["unique_suppliers"],
                            res["top_external_supplier_name"],
                            res["top_external_supplier_empenhado_brl"],
                            now_iso,
                        ),
                    )
                    conn.executemany(
                        """
                        INSERT OR REPLACE INTO tcesp_supplier_monthly (
                            city_code, year, month, supplier_id, supplier_name,
                            empenhado_brl, reforco_brl, anulado_brl, pago_brl, tx_count
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (res["city_code"], res["year"], res["month"], *sr)
                            for sr in res["sup_rows"]
                        ],
                    )
                if done % 20 == 0 or done == len(tasks):
                    conn.commit()
                    print(f"[TCESP] progress {done}/{len(tasks)} | saved={saved} city-months", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["all", "tcesp", "items", "results", "headers"], default="all")
    ap.add_argument("--force-tcesp", action="store_true")
    ap.add_argument("--all-headers", action="store_true")
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args()

    conn = init_db()
    conn.execute(
        "INSERT OR REPLACE INTO ingest_meta(key, value) VALUES ('last_run_utc', ?)",
        (datetime.now(timezone.utc).isoformat(),),
    )
    conn.commit()

    if args.stage in ("all", "tcesp"):
        ingest_tcesp(conn, force=args.force_tcesp, workers=8)
    if args.stage in ("all", "items"):
        ingest_pncp_items(conn, workers=args.workers)
    if args.stage in ("all", "results"):
        ingest_pncp_results(conn, workers=max(args.workers, 20))
    if args.stage in ("all", "headers"):
        ingest_pncp_headers(conn, workers=4, targeted=not args.all_headers)

    summary = {
        "compras_scanned": conn.execute("SELECT COUNT(*) FROM pncp_compras_scanned").fetchone()[0],
        "compras_with_items": conn.execute("SELECT COUNT(*) FROM pncp_compras_scanned WHERE http_status=200 AND item_count>0").fetchone()[0],
        "headers_ok": conn.execute("SELECT COUNT(*) FROM pncp_compras_headers WHERE http_status=200").fetchone()[0],
        "headers_err": conn.execute("SELECT COUNT(*) FROM pncp_compras_headers WHERE http_status!=200").fetchone()[0],
        "total_items": conn.execute("SELECT COUNT(*) FROM pncp_items").fetchone()[0],
        "material_items": conn.execute("SELECT COUNT(*) FROM pncp_items WHERE material_ou_servico='M'").fetchone()[0],
        "winning_bid_rows": conn.execute("SELECT COUNT(*) FROM pncp_results").fetchone()[0],
        "tcesp_city_months": conn.execute("SELECT COUNT(*) FROM tcesp_monthly").fetchone()[0],
    }
    print("[INGEST SUMMARY]", json.dumps(summary, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

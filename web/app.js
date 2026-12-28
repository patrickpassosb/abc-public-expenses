(() => {
  const D = window.ABC_DATA;
  if (!D) return;

  const params = new URLSearchParams(window.location.search);
  let lang = params.get("lang") === "en" ? "en" : "pt";
  let activeFilter = "all";
  let searchQuery = "";
  const openBaskets = params.get("collapse") === "1"
    ? new Set()
    : new Set([D.baskets[0]?.basket_id, D.baskets[1]?.basket_id].filter(Boolean));

  const fmtDec = (n, digits = 2) =>
    Number(n || 0).toLocaleString(lang === "pt" ? "pt-BR" : "en-US", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });

  const fmtInt = (n) => Number(n || 0).toLocaleString(lang === "pt" ? "pt-BR" : "en-US");

  const fmtBRL = (v, digits = 0) => "R$ " + fmtDec(v, digits);

  const fmtCompactBRL = (v) => {
    const n = Number(v || 0);
    if (n >= 1e9) return `R$ ${fmtDec(n / 1e9, 2)}${lang === "pt" ? " bi" : "B"}`;
    if (n >= 1e6) return `R$ ${fmtDec(n / 1e6, 2)}${lang === "pt" ? " mi" : "M"}`;
    if (n >= 1e3) return `R$ ${fmtDec(n / 1e3, 1)}k`;
    return fmtBRL(n, 0);
  };

  const fmtPrice = (v) => {
    const n = Number(v || 0);
    return "R$ " + fmtDec(n, n < 1 ? 4 : 2);
  };

  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  function getStrings() {
    const t = D.totals;
    const st = D.ingest_stats;
    const ps = D.procurement_structure;
    const tcespNetAll = st.tcesp_2025_empenhado_liquido_brl + st.tcesp_2026_ytd_empenhado_liquido_brl;

    return lang === "pt"
      ? {
          brand: "Grande ABC · Compras Públicas",
          eyebrow: "100% DADOS PÚBLICOS OFICIAIS (PNCP + TCESP · 2025–2026 · ZERO LAI)",
          hero_title: `Cidades vizinhas no Grande ABC pagam até ${fmtDec(t.max_verified_ratio, 1)}× diferente pelo mesmo remédio ou insumo.`,
          hero_sub: `Auditoria neutra e reproduzível de ${fmtInt(st.winning_bid_rows_dedup)} lances homologados deduplicados no PNCP (${fmtInt(st.winning_bid_rows_raw)} brutos) e ${fmtCompactBRL(tcespNetAll)} em empenhos líquidos no TCESP nos 7 municípios do Grande ABC. Sem acusações de fraude — apenas matemática verificável com recibo oficial clicável para apoiar compras compartilhadas (Marketplace Grande ABC).`,
          epistemic_banner: `<strong>Nota metodológica:</strong> Valores do PNCP são tetos homologados (${fmtDec(ps.srp_spend_share_pct, 1)}% do valor nas cestas é Ata de Registro de Preços / SRP), não necessariamente caixa 100% gasto. Execução fiscal real do TCESP (Empenhado Líquido, Liquidado e Pago) aparece separada abaixo. Cada lance tem link direto para o edital oficial no <code>pncp.gov.br</code>.`,
          action_title: "O que pode ser feito hoje com custo R$ 0",
          action_lead:
            "A Lei 14.133/2021 (Art. 23) já autoriza prefeituras a usar preços homologados no PNCP de cidades vizinhas como referência antes de abrir o pregão:",
          baskets_title: `${t.baskets_count} itens idênticos comparados em pregões competitivos`,
          baskets_lead:
            "Clique em qualquer item para ver todos os lances homologados, fornecedor, desconto no pregão e o link oficial do PNCP.",
          f_all: `Todos (${t.baskets_count})`,
          f_med: `Remédios SUS (${t.tier_a_medicines_count})`,
          f_sup: `Insumos & Alimentos (${t.tier_b_supplies_count})`,
          cities_title: "Placar das 7 cidades: todas ganham em uns itens e pagam caro em outros",
          cities_lead:
            "Nenhuma prefeitura compra sempre melhor — por isso o compartilhamento de preços no Consórcio ABC gera ganho para todas.",
          coverage_note:
            "<strong>Nota de cobertura por CNPJ:</strong> Esta auditoria consulta o CNPJ principal de cada Prefeitura no PNCP. <strong>Diadema</strong> e <strong>São Caetano do Sul</strong> compram a maior parte dos medicamentos via entidades separadas (ex.: Fundação do ABC — maior recebedora externa de SBC e SCS no TCESP), portanto aparecem apenas em cestas de insumos/alimentos. Os valores de dispersão são calculados por lote homologado (incluindo cotas reservadas ME/EPP da LC 123/2006).",
          tcesp_title: "Contexto fiscal real — TCESP (2025 completo + 2026 jan–out, empenho líquido = empenhado + reforço − anulação)",
          traps_title: "5 armadilhas de dados que filtramos (e que enganam robôs ingênuos)",
          traps_lead:
            "Publicar erro de unidade, modalidade ou duplicata destrói credibilidade. Abaixo estão os 5 falsos positivos reais que encontramos no PNCP bruto e corrigimos ou excluímos antes dos cálculos.",
          footer_text:
            "Código aberto Apache-2.0 · Fontes oficiais: PNCP (pncp.gov.br) e TCESP (transparencia.tce.sp.gov.br) · Pesquisa cívica independente · Reproduza tudo localmente com <code>uv run python -m src.benchmark</code>.",
          th_city: "Cidade",
          th_baskets: "Cestas (Rem./Ins.)",
          th_cheapest: "Menor preço",
          th_highest: "Maior preço",
          th_index: "Índice vs. mediana",
          th_spend: "Homologado",
          th_gap_med: "Acima da mediana",
          th_gap_best: "Acima do menor",
          th_pop: "Pop. (Censo 2022)",
          th_emp25: "Emp. líq. 2025",
          th_liq25: "Liquidado 2025",
          th_pag25: "Pago 2025",
          th_emp26: "Emp. líq. 2026 (10m)",
          th_dups: "Duplicatas PNCP removidas",
          search_ph: "Filtrar item (ex.: Enalapril, Álcool)...",
        }
      : {
          brand: "Grande ABC · Public Expenses",
          eyebrow: "100% OFFICIAL PUBLIC DATA (PNCP + TCESP · 2025–2026 · ZERO FOIA WAIT)",
          hero_title: `Neighboring cities in Grande ABC pay up to ${fmtDec(t.max_verified_ratio, 1)}× different unit prices for the exact same medicine or supply.`,
          hero_sub: `Neutral, reproducible audit of ${fmtInt(st.winning_bid_rows_dedup)} deduplicated PNCP winning bids (${fmtInt(st.winning_bid_rows_raw)} raw) and ${fmtCompactBRL(tcespNetAll)} in net TCESP municipal commitments across all 7 Grande ABC cities. No fraud accusations — verifiable unit-matched math with official PNCP receipts built to support shared regional purchasing (Marketplace Grande ABC).`,
          epistemic_banner: `<strong>Method note:</strong> PNCP amounts are contracted ceilings (${fmtDec(ps.srp_spend_share_pct, 1)}% of basket value is Ata de Registro de Preços / SRP), not guaranteed cash outflow. Actual TCESP fiscal execution (Net Committed, Liquidated, Paid) is reported separately below. Every bid links directly to its official <code>pncp.gov.br</code> receipt.`,
          action_title: "What cities can do today at R$ 0 cost",
          action_lead:
            "Brazil's Procurement Law 14.133/2021 (Art. 23) already allows cities to benchmark tender reference prices against neighboring cities' PNCP winning bids before opening an auction:",
          baskets_title: `${t.baskets_count} identical items compared across competitive auctions`,
          baskets_lead:
            "Click any item to inspect every winning bid, winning supplier, auction discount, and clickable official PNCP receipt.",
          f_all: `All (${t.baskets_count})`,
          f_med: `SUS Medicines (${t.tier_a_medicines_count})`,
          f_sup: `Supplies & Food (${t.tier_b_supplies_count})`,
          cities_title: "7-city scorecard: every city wins on some items and overpays on others",
          cities_lead:
            "No single city gets the best price on everything — making regional price benchmarking via Consórcio ABC positive-sum for all 7 mayors.",
          coverage_note:
            "<strong>CNPJ coverage note:</strong> This audit queries each City Hall's main municipal CNPJ on PNCP. <strong>Diadema</strong> and <strong>São Caetano do Sul</strong> procure most bulk medicines via separate entities (e.g., Fundação do ABC — top external payee in SBC and SCS on TCESP), so they appear only in supply/food baskets here. Dispersion gaps are summed per winning lot (including statutory LC 123/2006 ME/EPP reserved quotas).",
          tcesp_title: "Fiscal context — TCESP actual municipal execution (2025 full year + 2026 Jan–Oct; net committed = committed + additions − cancellations)",
          traps_title: "5 data traps we caught and excluded (that fool naïve scrapers)",
          traps_lead:
            "Publishing a unit-conversion bug, modality mismatch, or duplicate upload destroys credibility. Here are the 5 real false positives we caught in raw PNCP feeds and fixed or excluded before computing totals.",
          footer_text:
            "Apache-2.0 open source · Official sources: PNCP (pncp.gov.br) & TCESP (transparencia.tce.sp.gov.br) · Independent civic research · Reproduce locally with <code>uv run python -m src.benchmark</code>.",
          th_city: "City",
          th_baskets: "Baskets (Med/Sup)",
          th_cheapest: "Lowest price",
          th_highest: "Highest price",
          th_index: "Index vs. median",
          th_spend: "Contracted",
          th_gap_med: "Above median",
          th_gap_best: "Above best",
          th_pop: "Pop. (2022 Census)",
          th_emp25: "Net Comm. 2025",
          th_liq25: "Liquidated 2025",
          th_pag25: "Paid 2025",
          th_emp26: "Net Comm. 2026 (10m)",
          th_dups: "PNCP duplicates removed",
          search_ph: "Filter item (e.g., Enalapril, Alcohol)...",
        };
  }

  function renderKPIs() {
    const t = D.totals;
    const saDup = D.duplicate_audit.find((x) => x.city_code === "SA");
    const widest = D.baskets.reduce((a, b) => (b.max_to_min_ratio > a.max_to_min_ratio ? b : a), D.baskets[0]);

    const cards =
      lang === "pt"
        ? [
            {
              label: "Acima da mediana (conservador)",
              value: fmtCompactBRL(t.total_gap_vs_median_brl),
              sub: `${fmtDec(t.pct_of_basket_spend_vs_median, 1)}% de ${fmtCompactBRL(t.total_contracted_brl)} em ${t.baskets_count} itens idênticos`,
            },
            {
              label: "Teto vs. menor preço vizinho",
              value: fmtCompactBRL(t.total_gap_vs_best_brl),
              sub: `${fmtDec(t.pct_of_basket_spend_vs_best, 1)}% se todas pagassem o menor lance da região`,
            },
            {
              label: "Maior dispersão verificada",
              value: `${fmtDec(widest.max_to_min_ratio, 1)}×`,
              sub: `${widest.label_pt.split(" (")[0]}: ${fmtPrice(widest.min_unit_price_brl)} (${widest.min_bid_city}) vs. ${fmtPrice(widest.max_unit_price_brl)} (${widest.max_bid_city})`,
            },
            {
              label: "Duplicatas PNCP confirmadas",
              value: `${saDup ? saDup.duplicate_bids_removed : 0} itens`,
              sub: `${fmtCompactBRL(saDup ? saDup.duplicated_value_brl : 0)} em ${saDup ? saDup.duplicate_tenders : 0} editais duplicados de Santo André (validados por processo)`,
            },
          ]
        : [
            {
              label: "Above regional median (conservative)",
              value: fmtCompactBRL(t.total_gap_vs_median_brl),
              sub: `${fmtDec(t.pct_of_basket_spend_vs_median, 1)}% of ${fmtCompactBRL(t.total_contracted_brl)} across ${t.baskets_count} identical items`,
            },
            {
              label: "Ceiling vs. best neighbor bid",
              value: fmtCompactBRL(t.total_gap_vs_best_brl),
              sub: `${fmtDec(t.pct_of_basket_spend_vs_best, 1)}% if all cities matched the lowest regional bid`,
            },
            {
              label: "Widest verified price gap",
              value: `${fmtDec(widest.max_to_min_ratio, 1)}×`,
              sub: `${widest.label_en.split(" (")[0]}: ${fmtPrice(widest.min_unit_price_brl)} (${widest.min_bid_city}) vs. ${fmtPrice(widest.max_unit_price_brl)} (${widest.max_bid_city})`,
            },
            {
              label: "Header-verified PNCP duplicates",
              value: `${saDup ? saDup.duplicate_bids_removed : 0} items`,
              sub: `${fmtCompactBRL(saDup ? saDup.duplicated_value_brl : 0)} across ${saDup ? saDup.duplicate_tenders : 0} duplicate Santo André tenders (verified by processo)`,
            },
          ];

    document.getElementById("kpi-grid").innerHTML = cards
      .map(
        (c) => `
      <div class="kpi-card">
        <div class="kpi-label">${esc(c.label)}</div>
        <div class="kpi-value">${esc(c.value)}</div>
        <div class="kpi-sub">${esc(c.sub)}</div>
      </div>`
      )
      .join("");
  }

  function renderActions() {
    const ps = D.procurement_structure;
    const saDup = D.duplicate_audit.find((x) => x.city_code === "SA");
    const otherDups = D.duplicate_audit
      .filter((x) => x.city_code !== "SA")
      .reduce((acc, x) => acc + x.duplicate_tenders, 0);
    const top5NamesPt = D.baskets.slice(0, 5).map((b) => b.label_pt.split(" (")[0]).join(", ");
    const top5NamesEn = D.baskets.slice(0, 5).map((b) => b.label_en.split(" (")[0]).join(", ");

    const items =
      lang === "pt"
        ? [
            {
              tag: "Passo 1 · Custo R$ 0",
              title: "Checar a mediana do ABC antes de publicar o edital",
              body: `Nos ${ps.discount_valid_bids_n} lances com estimativa pré-pregão válida (excluindo ${ps.estimate_overwritten_bids_excluded} itens em que o ERP sobrescreveu a estimativa após a homologação), o desconto mediano foi de ${fmtDec(ps.pregao_median_discount_pct, 1)}%, mas ${ps.above_median_low_disc_bids ?? ps.above_median_low_discount_bids} lances fecharam acima da mediana com menos de 10% de desconto (ex.: Enalapril 20 mg em SA: teto R$ 0,22 → R$ 0,21 vs. R$ 0,035 em SBC).`,
            },
            {
              tag: "Passo 2 · Marketplace Grande ABC",
              title: "Compra conjunta nos 5 itens de maior impacto",
              body: `Só 5 itens (${top5NamesPt}) concentram ${fmtCompactBRL(ps.top5_gap_vs_median_brl)} (${fmtDec(ps.top5_gap_share_pct, 1)}%) de toda a dispersão acima da mediana nas ${D.totals.baskets_count} cestas (${fmtDec(ps.cota_reservada_gap_share_pct, 1)}% do total vem de cotas reservadas ME/EPP da LC 123/2006).`,
            },
            {
              tag: "Passo 3 · Higiene de dados",
              title: "Corrigir duplicidade do conector PNCP em Santo André",
              body: `Validado por nº oficial de processo e compra: o conector de Santo André publicou ${saDup?.duplicate_tenders ?? 0} editais em duplicidade (${saDup?.duplicate_bids_removed ?? 0} lances / ${fmtCompactBRL(saDup?.duplicated_value_brl ?? 0)}). As outras 6 cidades somam ${otherDups} duplicatas.`,
            },
          ]
        : [
            {
              tag: "Step 1 · R$ 0 cost",
              title: "Check the ABC median before publishing any tender",
              body: `Across ${ps.discount_valid_bids_n} bids with clean pre-auction estimates (excluding ${ps.estimate_overwritten_bids_excluded} items whose ERP overwrote the estimate post-award), median auction discount was ${fmtDec(ps.pregao_median_discount_pct, 1)}%, yet ${ps.above_median_low_discount_bids} bids closed above the regional median with <10% discount (e.g., SA Enalapril 20 mg: R$ 0.22 cap → R$ 0.21 vs. R$ 0.035 in SBC).`,
            },
            {
              tag: "Step 2 · Marketplace Grande ABC",
              title: "Pool regional purchasing on the top 5 items",
              body: `Just 5 items (${top5NamesEn}) account for ${fmtCompactBRL(ps.top5_gap_vs_median_brl)} (${fmtDec(ps.top5_gap_share_pct, 1)}%) of all above-median dispersion across ${D.totals.baskets_count} baskets (${fmtDec(ps.cota_reservada_gap_share_pct, 1)}% of the total reflects statutory LC 123/2006 ME/EPP reserved quotas).`,
            },
            {
              tag: "Step 3 · Data hygiene",
              title: "Fix Santo André's duplicate PNCP upload connector",
              body: `Verified via official processo & numeroCompra headers: Santo André's ERP double-posted ${saDup?.duplicate_tenders ?? 0} tenders (${saDup?.duplicate_bids_removed ?? 0} winning bids / ${fmtCompactBRL(saDup?.duplicated_value_brl ?? 0)}). The other 6 cities have ${otherDups} duplicates combined.`,
            },
          ];

    document.getElementById("action-grid").innerHTML = items
      .map(
        (a) => `
      <div class="action-item">
        <span class="action-num">${esc(a.tag)}</span>
        <h3>${esc(a.title)}</h3>
        <p>${esc(a.body)}</p>
      </div>`
      )
      .join("");
  }

  function renderBaskets() {
    const q = searchQuery.trim().toLowerCase();
    const list = D.baskets.filter((b) => {
      if (activeFilter !== "all" && b.tier !== activeFilter) return false;
      if (!q) return true;
      const hay = `${b.label_pt} ${b.label_en} ${b.cities_list} ${b.category_pt}`.toLowerCase();
      return hay.includes(q);
    });

    const el = document.getElementById("baskets-list");
    if (!list.length) {
      el.innerHTML = `<p class="section-lead">${lang === "pt" ? "Nenhum item encontrado." : "No matching items."}</p>`;
      return;
    }

    el.innerHTML = list
      .map((b) => {
        const isOpen = openBaskets.has(b.basket_id);
        const label = lang === "pt" ? b.label_pt : b.label_en;
        const unit = lang === "pt" ? b.norm_unit_pt : b.norm_unit_en;
        const caveat = lang === "pt" ? b.caveat_pt : b.caveat_en;
        const spreadCls = b.max_to_min_ratio >= 2.0 ? "high" : b.max_to_min_ratio >= 1.4 ? "mid" : "";
        const bids = D.bids_by_basket[b.basket_id] || [];
        const maxCityPrice = Math.max(...Object.values(b.city_prices));
        const minCityPrice = Math.min(...Object.values(b.city_prices));

        const cityBars = Object.entries(b.city_prices)
          .map(([cc, price]) => {
            const pct = Math.max(8, Math.round((price / maxCityPrice) * 100));
            const cls = price === minCityPrice ? "best" : price === maxCityPrice && b.max_to_min_ratio >= 1.4 ? "high" : "";
            const cname = D.city_scorecard.find((x) => x.city_code === cc)?.city_name || cc;
            return `
              <div class="bar-row">
                <div><strong>${esc(cc)}</strong> · ${esc(cname)}</div>
                <div class="bar-track"><div class="bar-fill ${cls}" style="width:${pct}%"></div></div>
                <div class="num"><strong>${fmtPrice(price)}</strong></div>
              </div>`;
          })
          .join("");

        const bidRows = bids
          .map((r) => {
            const cotaTag = r.cota_res
              ? `<span class="tag-cota">${lang === "pt" ? "Cota Res." : "ME/EPP"}</span>`
              : "";
            return `
          <tr>
            <td class="nowrap"><strong>${esc(r.city)}</strong>${cotaTag}</td>
            <td class="nowrap">${esc(r.date || "—")}</td>
            <td class="num">${fmtInt(r.qty)}</td>
            <td class="num">${r.est_price !== "" ? fmtPrice(r.est_price) : "—"}</td>
            <td class="num"><strong>${fmtPrice(r.unit_price)}</strong></td>
            <td class="num">${r.disc_pct !== "" ? fmtDec(r.disc_pct, 1) + "%" : "—"}</td>
            <td class="num">${fmtCompactBRL(r.total_brl)}</td>
            <td class="supplier-cell" title="${esc(r.supplier)}">${esc(r.supplier || "—")}</td>
            <td><a class="receipt-link" href="${esc(r.url)}" target="_blank" rel="noopener">PNCP ${r.year}/${r.seq} ↗</a></td>
          </tr>`;
          })
          .join("");

        const spanNote = b.date_span_days > 365
          ? (lang === "pt" ? ` · Janela: ${b.date_span_days} dias (>12m)` : ` · Span: ${b.date_span_days} days (>12m)`)
          : "";

        return `
        <div class="basket-row ${isOpen ? "open" : ""}" data-id="${esc(b.basket_id)}">
          <div class="basket-summary" role="button" tabindex="0">
            <div>
              <div class="basket-name">${esc(label)}</div>
              <div class="basket-meta">${b.cities_count} ${lang === "pt" ? "cidades" : "cities"} (${esc(b.cities_list)}) · ${b.bids_count} ${lang === "pt" ? "lances" : "bids"} · ${esc(unit)}</div>
            </div>
            <div class="basket-range-col">
              <span class="spread-pill ${spreadCls}">${fmtDec(b.max_to_min_ratio, 2)}×</span>
              <div class="basket-meta">${fmtPrice(b.min_unit_price_brl)} → ${fmtPrice(b.max_unit_price_brl)}</div>
            </div>
            <div class="basket-spend-col">
              <div class="gap-val">${fmtCompactBRL(b.total_contracted_brl)}</div>
              <div class="gap-sub">${lang === "pt" ? "homologado" : "contracted"}</div>
            </div>
            <div>
              <div class="gap-val">${fmtCompactBRL(b.gap_vs_median_brl)}</div>
              <div class="gap-sub">${lang === "pt" ? "acima da mediana" : "above median"} · ${lang === "pt" ? "teto" : "max"} ${fmtCompactBRL(b.gap_vs_best_brl)}</div>
            </div>
            <div class="chev">▸</div>
          </div>
          <div class="basket-detail">
            <p class="caveat-line"><strong>${lang === "pt" ? "Critério de equivalência:" : "Equivalence rule:"}</strong> ${esc(caveat)} ${lang === "pt" ? "Mediana regional:" : "Regional median:"} <strong>${fmtPrice(b.regional_median_brl)}</strong>${spanNote}. <em>${lang === "pt" ? "Barras = média ponderada por cidade; tabela = lances individuais." : "Bars = quantity-weighted city average; table = individual winning bids."}</em></p>
            <div class="bar-chart">${cityBars}</div>
            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>${lang === "pt" ? "Cidade" : "City"}</th>
                    <th>${lang === "pt" ? "Data" : "Date"}</th>
                    <th class="num">${lang === "pt" ? "Qtd. norm." : "Norm. qty"}</th>
                    <th class="num">${lang === "pt" ? "Estimado" : "Estimated"}</th>
                    <th class="num">${lang === "pt" ? "Homologado" : "Winning"}</th>
                    <th class="num">${lang === "pt" ? "Desconto" : "Discount"}</th>
                    <th class="num">${lang === "pt" ? "Total" : "Total"}</th>
                    <th>${lang === "pt" ? "Fornecedor" : "Supplier"}</th>
                    <th>${lang === "pt" ? "Recibo oficial" : "Official receipt"}</th>
                  </tr>
                </thead>
                <tbody>${bidRows}</tbody>
              </table>
            </div>
          </div>
        </div>`;
      })
      .join("");

    el.querySelectorAll(".basket-summary").forEach((hdr) => {
      const toggle = () => {
        const row = hdr.closest(".basket-row");
        const id = row.dataset.id;
        if (openBaskets.has(id)) openBaskets.delete(id);
        else openBaskets.add(id);
        row.classList.toggle("open");
      };
      hdr.addEventListener("click", toggle);
      hdr.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          toggle();
        }
      });
    });
  }

  function renderCities() {
    document.getElementById("city-tbody").innerHTML = D.city_scorecard
      .map((c) => {
        const idxCls = c.price_index_vs_median < 0.99 ? "pill-good" : c.price_index_vs_median > 1.05 ? "pill-bad" : "";
        return `
        <tr>
          <td><strong>${esc(c.city_code)}</strong> · ${esc(c.city_name)}</td>
          <td class="num">${c.baskets_present} (${c.med_baskets_present}/${c.sup_baskets_present})</td>
          <td class="num pill-good">${c.baskets_cheapest}</td>
          <td class="num">${c.baskets_highest}</td>
          <td class="num ${idxCls}">${fmtDec(c.price_index_vs_median, 2)}×</td>
          <td class="num">${fmtCompactBRL(c.contracted_brl)}</td>
          <td class="num"><strong>${fmtCompactBRL(c.gap_vs_median_brl)}</strong></td>
          <td class="num">${fmtCompactBRL(c.gap_vs_best_brl)}</td>
        </tr>`;
      })
      .join("");

    const t25 = Object.fromEntries(D.tcesp_summary.filter((r) => r.year === 2025).map((r) => [r.city_code, r]));
    const t26 = Object.fromEntries(D.tcesp_summary.filter((r) => r.year === 2026).map((r) => [r.city_code, r]));
    const dups = Object.fromEntries(D.duplicate_audit.map((r) => [r.city_code, r]));
    const ordered = Object.values(t25).sort((a, b) => b.empenhado_liquido_brl - a.empenhado_liquido_brl);

    document.getElementById("tcesp-tbody").innerHTML = ordered
      .map((r) => {
        const r26 = t26[r.city_code];
        const dup = dups[r.city_code];
        const dupText =
          dup && dup.duplicate_bids_removed > 0
            ? `${dup.duplicate_bids_removed} (${fmtCompactBRL(dup.duplicated_value_brl)})`
            : "0";
        return `
        <tr>
          <td><strong>${esc(r.city_code)}</strong> · ${esc(r.city_name)}</td>
          <td class="num">${fmtInt(r.population_2022)}</td>
          <td class="num">${fmtCompactBRL(r.empenhado_liquido_brl)}</td>
          <td class="num">${fmtCompactBRL(r.liquidado_brl)}</td>
          <td class="num">${fmtCompactBRL(r.pago_brl)}</td>
          <td class="num">${r26 ? fmtCompactBRL(r26.empenhado_liquido_brl) : "—"}</td>
          <td class="num ${dup && dup.duplicate_bids_removed > 10 ? "pill-bad" : ""}">${esc(dupText)}</td>
        </tr>`;
      })
      .join("");
  }

  function renderTraps() {
    document.getElementById("traps-grid").innerHTML = D.traps_excluded
      .map(
        (tr) => `
      <div class="trap-card">
        <h3>${esc(lang === "pt" ? tr.title_pt : tr.title_en)}</h3>
        <p class="trap-naive"><strong>${lang === "pt" ? "Erro ingênuo:" : "Naïve error:"}</strong> ${esc(lang === "pt" ? tr.naive_claim_pt : tr.naive_claim_en)}</p>
        <p class="trap-truth"><strong>${lang === "pt" ? "Fato verificado:" : "Verified fact:"}</strong> ${esc(lang === "pt" ? tr.verified_truth_pt : tr.verified_truth_en)}</p>
      </div>`
      )
      .join("");
  }

  function applyLang(nextLang) {
    lang = nextLang;
    document.documentElement.lang = lang === "pt" ? "pt-BR" : "en";
    document.getElementById("lang-pt").classList.toggle("active", lang === "pt");
    document.getElementById("lang-en").classList.toggle("active", lang === "en");
    const dict = getStrings();
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.getAttribute("data-i18n");
      if (dict[k]) el.innerHTML = dict[k];
    });
    document.getElementById("search-input").placeholder = dict.search_ph;
    renderKPIs();
    renderActions();
    renderBaskets();
    renderCities();
    renderTraps();
  }

  document.getElementById("lang-pt").addEventListener("click", () => applyLang("pt"));
  document.getElementById("lang-en").addEventListener("click", () => applyLang("en"));

  document.querySelectorAll(".filter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      activeFilter = btn.dataset.filter;
      renderBaskets();
    });
  });

  document.getElementById("search-input").addEventListener("input", (e) => {
    searchQuery = e.target.value;
    renderBaskets();
  });

  applyLang(lang);
})();

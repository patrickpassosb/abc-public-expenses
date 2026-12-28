(() => {
  const D = window.ABC_DATA;
  if (!D) return;

  const params = new URLSearchParams(window.location.search);
  let lang = params.get("lang") === "en" ? "en" : "pt";
  let activeFilter = "all";
  let searchQuery = "";
  const openBaskets = new Set([D.baskets[0]?.basket_id, D.baskets[1]?.basket_id].filter(Boolean));

  const I18N = {
    pt: {
      brand: "Grande ABC · Compras Públicas",
      eyebrow: "100% DADOS PÚBLICOS OFICIAIS (PNCP + TCESP · 2025–2026 · ZERO LAI)",
      hero_title: "Cidades vizinhas no Grande ABC pagam até 6× diferente pelo mesmo remédio ou insumo.",
      hero_sub:
        "Auditoria neutra e reproduzível de 12.773 lances homologados no PNCP e R$ 40,8 bilhões em empenhos no TCESP nos 7 municípios do Grande ABC. Sem acusações de fraude — apenas matemática verificável com recibo oficial clicável para apoiar compras compartilhadas (Marketplace Grande ABC).",
      epistemic_banner:
        "<strong>Nota metodológica:</strong> Valores do PNCP representam tetos homologados (incluindo Atas de Registro de Preços), não necessariamente caixa 100% gasto. Gasto efetivo municipal (TCESP Empenhado/Pago) aparece separado abaixo. Cada linha tem link direto para o edital oficial no <code>pncp.gov.br</code>.",
      action_title: "O que pode ser feito hoje com custo R$ 0",
      action_lead:
        "A Lei 14.133/2021 (Art. 23) já autoriza prefeituras a usar preços homologados no PNCP como teto de referência. Nossos dados mostram por que isso importa:",
      baskets_title: "40 itens idênticos comparados entre as 7 cidades",
      baskets_lead:
        "Clique em qualquer item para ver todos os lances homologados, fornecedor, desconto no pregão e o link oficial do PNCP.",
      f_all: "Todos (40)",
      f_med: "Remédios SUS (30)",
      f_sup: "Insumos & Alimentos (10)",
      cities_title: "Placar das 7 cidades: todas ganham em uns itens e pagam caro em outros",
      cities_lead:
        "Nenhuma prefeitura compra sempre melhor — por isso o compartilhamento de preços no Consórcio ABC gera ganho para todas.",
      tcesp_title: "Contexto fiscal real — TCESP (Empenhado e Pago, 2025 completo + 2026 jan–out)",
      traps_title: "5 armadilhas de dados que filtramos (e que enganam robôs ingênuos)",
      traps_lead:
        "Publicar erro de unidade ou duplicata destrói credibilidade. Abaixo estão os 5 falsos positivos reais que encontramos nos dados brutos do PNCP e corrigimos ou excluímos antes dos cálculos.",
      footer_text:
        "Código aberto Apache-2.0 · Fontes oficiais: PNCP (pncp.gov.br) e TCESP (transparencia.tce.sp.gov.br) · Sem financiamento governamental ou partidário · Reproduza tudo localmente com <code>uv run python -m src.benchmark</code>.",
      th_city: "Cidade",
      th_baskets: "Cestas",
      th_cheapest: "Menor preço",
      th_highest: "Maior preço",
      th_index: "Índice vs. mediana",
      th_spend: "Homologado nas cestas",
      th_gap_med: "Acima da mediana",
      th_gap_best: "Acima do menor",
      th_pop: "Pop. (Censo 2022)",
      th_emp25: "Empenhado 2025",
      th_pag25: "Pago 2025",
      th_pc25: "Empenhado/hab 2025",
      th_emp26: "Empenhado 2026 (10m)",
      th_dups: "Duplicatas PNCP removidas",
      search_ph: "Filtrar item (ex.: Enalapril, Álcool)...",
    },
    en: {
      brand: "Grande ABC · Public Expenses",
      eyebrow: "100% OFFICIAL PUBLIC DATA (PNCP + TCESP · 2025–2026 · ZERO FOIA WAIT)",
      hero_title: "Neighboring cities in Grande ABC pay up to 6× different unit prices for the exact same medicine or supply.",
      hero_sub:
        "Neutral, reproducible audit of 12,773 winning PNCP bids and R$ 40.8B in TCESP municipal commitments across all 7 Grande ABC cities. No fraud accusations — verifiable unit-matched math with official PNCP receipts built to support regional shared purchasing (Marketplace Grande ABC).",
      epistemic_banner:
        "<strong>Method note:</strong> PNCP amounts represent contracted / registered price-registry ceilings (Valor Homologado), not guaranteed cash outflow. Actual municipal budget execution (TCESP Empenhado/Pago) is reported separately below. Every bid links directly to its official <code>pncp.gov.br</code> receipt.",
      action_title: "What cities can do today at R$ 0 cost",
      action_lead:
        "Brazil's Procurement Law 14.133/2021 (Art. 23) already allows cities to cap tender reference prices using peer PNCP winning bids. The data shows why:",
      baskets_title: "40 identical items compared across the 7 cities",
      baskets_lead:
        "Click any item to inspect every winning bid, winning supplier, auction discount, and clickable official PNCP receipt.",
      f_all: "All (40)",
      f_med: "SUS Medicines (30)",
      f_sup: "Supplies & Food (10)",
      cities_title: "7-city scorecard: every city wins on some items and overpays on others",
      cities_lead:
        "No single city gets the best price on everything — making regional price benchmarking via Consórcio ABC positive-sum for all 7 mayors.",
      tcesp_title: "Fiscal context — TCESP actual municipal execution (2025 full year + 2026 Jan–Oct)",
      traps_title: "5 data traps we caught and excluded (that fool naïve scrapers)",
      traps_lead:
        "Publishing a unit-conversion bug or double-counted upload destroys credibility. Here are the 5 real false positives we caught in raw PNCP feeds and fixed or excluded before computing totals.",
      footer_text:
        "Apache-2.0 open source · Official sources: PNCP (pncp.gov.br) & TCESP (transparencia.tce.sp.gov.br) · Independent civic research · Reproduce locally with <code>uv run python -m src.benchmark</code>.",
      th_city: "City",
      th_baskets: "Baskets",
      th_cheapest: "Lowest price",
      th_highest: "Highest price",
      th_index: "Index vs. median",
      th_spend: "Basket contracted",
      th_gap_med: "Above median",
      th_gap_best: "Above best",
      th_pop: "Pop. (2022 Census)",
      th_emp25: "Committed 2025",
      th_pag25: "Paid 2025",
      th_pc25: "Committed/capita 2025",
      th_emp26: "Committed 2026 (10m)",
      th_dups: "PNCP duplicates removed",
      search_ph: "Filter item (e.g., Enalapril, Alcohol)...",
    },
  };

  const fmtBRL = (v, digits = 0) =>
    "R$ " + Number(v || 0).toLocaleString(lang === "pt" ? "pt-BR" : "en-US", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });

  const fmtDec = (n, digits = 2) =>
    Number(n || 0).toLocaleString(lang === "pt" ? "pt-BR" : "en-US", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });

  const fmtCompactBRL = (v) => {
    const n = Number(v || 0);
    if (n >= 1e9) return `R$ ${fmtDec(n / 1e9, 2)}${lang === "pt" ? " bi" : "B"}`;
    if (n >= 1e6) return `R$ ${fmtDec(n / 1e6, 2)}${lang === "pt" ? " mi" : "M"}`;
    if (n >= 1e3) return `R$ ${fmtDec(n / 1e3, 1)}k`;
    return fmtBRL(n, 0);
  };

  const fmtPrice = (v) => {
    const n = Number(v || 0);
    const digits = n < 1 ? 4 : 2;
    return "R$ " + n.toLocaleString(lang === "pt" ? "pt-BR" : "en-US", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });
  };

  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  function renderKPIs() {
    const t = D.totals;
    const saDup = D.duplicate_audit.find((x) => x.city_code === "SA");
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
              value: "6,0×",
              sub: "Enalapril 20 mg: R$ 0,035 (SBC) vs. R$ 0,210 (SA) — mesma molécula",
            },
            {
              label: "Duplicatas PNCP limpas",
              value: `${saDup ? saDup.duplicate_bids_removed : 0} itens`,
              sub: `${fmtCompactBRL(saDup ? saDup.duplicated_value_brl : 0)} duplicados em ${saDup ? saDup.duplicate_tenders : 0} editais de Santo André`,
            },
          ]
        : [
            {
              label: "Above regional median (conservative)",
              value: fmtCompactBRL(t.total_gap_vs_median_brl),
              sub: `${t.pct_of_basket_spend_vs_median}% of ${fmtCompactBRL(t.total_contracted_brl)} across ${t.baskets_count} identical items`,
            },
            {
              label: "Ceiling vs. best neighbor bid",
              value: fmtCompactBRL(t.total_gap_vs_best_brl),
              sub: `${t.pct_of_basket_spend_vs_best}% if all cities matched the lowest regional bid`,
            },
            {
              label: "Widest verified price gap",
              value: "6.0×",
              sub: "Enalapril 20 mg: R$ 0.035 (SBC) vs. R$ 0.210 (SA) — exact same pill",
            },
            {
              label: "PNCP duplicate uploads cleaned",
              value: `${saDup ? saDup.duplicate_bids_removed : 0} items`,
              sub: `${fmtCompactBRL(saDup ? saDup.duplicated_value_brl : 0)} double-posted across ${saDup ? saDup.duplicate_tenders : 0} Santo André tenders`,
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
    const diag = D.reference_price_diagnostic;
    const saDup = D.duplicate_audit.find((x) => x.city_code === "SA");
    const items =
      lang === "pt"
        ? [
            {
              tag: "Passo 1 · Custo R$ 0",
              title: "Travar o preço estimado pela mediana do ABC",
              body: `Lances que terminaram acima da mediana tiveram desconto mediano de só ${fmtDec(diag.above_median_auction_discount_pct, 1)}% (vs. ${fmtDec(diag.below_median_auction_discount_pct, 1)}% nos baratos). Exemplo: em Enalapril 20 mg, SBC estimou R$ 0,0351 e pagou R$ 0,035; Santo André estimou R$ 0,22 e pagou R$ 0,21.`,
            },
            {
              tag: "Passo 2 · Marketplace Grande ABC",
              title: "Compra conjunta nos 10 itens de maior dispersão",
              body: "Só 5 itens (Sinvastatina 20 mg, Enalapril 20 mg, Álcool 70% 1 L, Álcool Gel 500 mL e Luvas Látex cx/100) concentram R$ 2,49 milhões (69%) de toda a dispersão acima da mediana — todas as cidades ganham.",
            },
            {
              tag: "Passo 3 · Higiene de dados",
              title: "Corrigir duplicidade do conector PNCP em Santo André",
              body: `O conector de Santo André publicou ${saDup?.duplicate_tenders ?? 52} editais em duplicidade (${saDup?.duplicate_bids_removed ?? 594} lances / ${fmtCompactBRL(saDup?.duplicated_value_brl ?? 0)}), inflando relatórios automáticos de transparência. As outras 6 cidades têm 0–1 duplicata.`,
            },
          ]
        : [
            {
              tag: "Step 1 · R$ 0 cost",
              title: "Auto-cap pre-tender estimates at the ABC median",
              body: `Above-median winning bids had a median auction discount of only ${diag.above_median_auction_discount_pct}% (vs. ${diag.below_median_auction_discount_pct}% for cheaper bids). Example: SBC capped Enalapril 20 mg at R$ 0.0351 and paid R$ 0.035; Santo André capped at R$ 0.22 and paid R$ 0.21.`,
            },
            {
              tag: "Step 2 · Marketplace Grande ABC",
              title: "Pool regional purchasing on the top 10 items",
              body: "Just 5 items (Simvastatin 20 mg, Enalapril 20 mg, 70% Liquid Alcohol 1 L, 70% Gel 500 mL, and Latex Gloves 100-box) account for R$ 2.49M (69%) of all above-median dispersion — every city saves.",
            },
            {
              tag: "Step 3 · Data hygiene",
              title: "Fix Santo André's duplicate PNCP upload connector",
              body: `Santo André's ERP pushed ${saDup?.duplicate_tenders ?? 52} duplicate tenders (${saDup?.duplicate_bids_removed ?? 594} winning bids / ${fmtCompactBRL(saDup?.duplicated_value_brl ?? 0)}), inflating raw PNCP dashboards. The other 6 cities have 0–1 duplicates.`,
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
          .map(
            (r) => `
          <tr>
            <td><strong>${esc(r.city)}</strong></td>
            <td class="nowrap">${esc(r.date || "—")}</td>
            <td class="num">${Number(r.qty).toLocaleString(lang === "pt" ? "pt-BR" : "en-US")}</td>
            <td class="num">${r.est_price !== "" ? fmtPrice(r.est_price) : "—"}</td>
            <td class="num"><strong>${fmtPrice(r.unit_price)}</strong></td>
            <td class="num">${r.disc_pct !== "" ? fmtDec(r.disc_pct, 1) + "%" : "—"}</td>
            <td class="num">${fmtCompactBRL(r.total_brl)}</td>
            <td>${esc((r.supplier || "").slice(0, 38))}</td>
            <td><a class="receipt-link" href="${esc(r.url)}" target="_blank" rel="noopener">PNCP ${r.year}/${r.seq} ↗</a></td>
          </tr>`
          )
          .join("");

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
              <div class="gap-sub">${lang === "pt" ? "acima da mediana" : "above median"} (${lang === "pt" ? "teto" : "max"} ${fmtCompactBRL(b.gap_vs_best_brl)})</div>
            </div>
            <div class="chev">▸</div>
          </div>
          <div class="basket-detail">
            <p class="caveat-line"><strong>${lang === "pt" ? "Critério de equivalência:" : "Equivalence rule:"}</strong> ${esc(caveat)} ${lang === "pt" ? "Mediana regional:" : "Regional median:"} <strong>${fmtPrice(b.regional_median_brl)}</strong> · <em>${lang === "pt" ? "Barras = média ponderada por cidade; tabela = lances individuais." : "Bars = quantity-weighted city average; table = individual winning bids."}</em></p>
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
          <td class="num">${c.baskets_present}</td>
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
    const ordered = Object.values(t25).sort((a, b) => b.empenhado_brl - a.empenhado_brl);

    document.getElementById("tcesp-tbody").innerHTML = ordered
      .map((r) => {
        const r26 = t26[r.city_code];
        const dup = dups[r.city_code];
        const dupText = dup && dup.duplicate_bids_removed > 0
          ? `${dup.duplicate_bids_removed} (${fmtCompactBRL(dup.duplicated_value_brl)})`
          : "0";
        return `
        <tr>
          <td><strong>${esc(r.city_code)}</strong> · ${esc(r.city_name)}</td>
          <td class="num">${r.population_2022.toLocaleString(lang === "pt" ? "pt-BR" : "en-US")}</td>
          <td class="num">${fmtCompactBRL(r.empenhado_brl)}</td>
          <td class="num">${fmtCompactBRL(r.pago_brl)}</td>
          <td class="num">${fmtBRL(r.empenhado_per_capita_brl, 0)}</td>
          <td class="num">${r26 ? fmtCompactBRL(r26.empenhado_brl) : "—"}</td>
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
    const dict = I18N[lang];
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

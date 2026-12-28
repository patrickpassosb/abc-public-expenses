(() => {
  const D = window.ABC_DATA;
  if (!D) return;

  const params = new URLSearchParams(window.location.search);
  let lang = params.get("lang") === "en" ? "en" : "pt";
  let activeFilter = "all";
  let activeCity = "";
  let searchQuery = "";
  const openBaskets = new Set();

  const fmtDec = (n, digits = 2) =>
    Number(n || 0).toLocaleString(lang === "pt" ? "pt-BR" : "en-US", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });

  const fmtInt = (n) => Number(n || 0).toLocaleString(lang === "pt" ? "pt-BR" : "en-US");

  const fmtCompactBRL = (v) => {
    const n = Number(v || 0);
    if (n >= 1e9) return `R$ ${fmtDec(n / 1e9, 2)}${lang === "pt" ? " bi" : "B"}`;
    if (n >= 1e6) return `R$ ${fmtDec(n / 1e6, 2)}${lang === "pt" ? " mi" : "M"}`;
    if (n >= 1e3) return `R$ ${fmtDec(n / 1e3, 1)}${lang === "pt" ? " mil" : "k"}`;
    return "R$ " + fmtDec(n, 0);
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

  const CITY_SHORT = {
    SA: "Santo André",
    SBC: "São Bernardo",
    SCS: "São Caetano",
    DIA: "Diadema",
    MAU: "Mauá",
    RPI: "Ribeirão Pires",
    RGS: "R. Grande Serra",
  };

  const PLAIN_NAMES = {
    pt: {
      "Sinvastatina 20MG (comprimido/cápsula)": "Remédio de colesterol (Sinvastatina 20 mg)",
      "Enalapril 20MG (comprimido/cápsula)": "Remédio de pressão (Enalapril 20 mg)",
      "Álcool Etílico 70% Líquido (frasco 1 L)": "Álcool 70% líquido (1 litro)",
    },
    en: {
      "Sinvastatina 20MG (tablet/capsule)": "Cholesterol pill (Simvastatin 20 mg)",
      "Enalapril 20MG (tablet/capsule)": "Blood-pressure pill (Enalapril 20 mg)",
      "70% Liquid Ethyl Alcohol (1 L bottle)": "70% rubbing alcohol (1 L bottle)",
    },
  };

  function getStrings() {
    const t = D.totals;
    const st = D.ingest_stats;
    const ps = D.procurement_structure;
    const tcespNetAll = st.tcesp_2025_empenhado_liquido_brl + st.tcesp_2026_ytd_empenhado_liquido_brl;

    return lang === "pt"
      ? {
          brand: "Grande ABC · Compras Públicas",
          gh_top: "Código e dados (GitHub) ↗",
          open_title: "Código, dados e recibos 100% públicos (GitHub)",
          open_sub: "Todo o código em Python, filtros PNCP/TCESP, testes e planilhas verificadas são abertos para auditoria e reprodução.",
          hero_title: `As 7 cidades do ABC pagam até ${fmtDec(t.max_verified_ratio, 0)}× diferente pelo mesmo remédio — e podem economizar milhões gastando R$ 0.`,
          hero_sub: `Comparamos recibos oficiais já publicados pelas 7 prefeituras (2025–2026). Sem acusar fraude: toda cidade compra bem em uns itens e paga caro em outros.`,
          roi_title: "Quanto cada cidade economiza",
          roi_lead: "Se cada prefeitura igualasse a média da região — ou o menor preço já conseguido por uma cidade vizinha (nos 37 itens idênticos). Clique em uma cidade para ver os itens dela.",
          roi_foot: "* Diadema (6 itens) e São Caetano (3 itens) compram a maior parte dos remédios via entidades separadas (ex.: Fundação do ABC), então os valores acima refletem apenas insumos.",
          baskets_title: `Compare os ${t.baskets_count} itens idênticos`,
          baskets_lead: `Clique em qualquer linha para ver cada cidade, fornecedor e abrir o recibo oficial no portal do governo.`,
          f_all: `Todos (${t.baskets_count})`,
          f_med: `Remédios (${t.tier_a_medicines_count})`,
          f_sup: `Insumos (${t.tier_b_supplies_count})`,
          search_ph: "Buscar item (ex.: Enalapril, Álcool)...",
          tech_summary: "Ver nota técnica completa, placar das 7 cidades, TCESP e metodologia",
          epistemic_banner: `<strong>Nota técnica completa (v0.2.1):</strong> Analisamos ${fmtInt(st.winning_bid_rows_dedup)} lances homologados deduplicados no PNCP (${fmtInt(st.winning_bid_rows_raw)} brutos) e ${fmtCompactBRL(tcespNetAll)} em empenhos líquidos no TCESP. Valores do PNCP são tetos registrados (${fmtDec(ps.srp_spend_share_pct, 1)}% em Ata de Registro de Preços / SRP), não necessariamente caixa 100% gasto; ${fmtDec(ps.cota_reservada_gap_share_pct, 1)}% da dispersão vem de cotas reservadas ME/EPP da LC 123/2006. Nos ${ps.discount_valid_bids_n} lances com estimativa pré-pregão válida (excluindo ${ps.estimate_overwritten_bids_excluded} itens em que o ERP de SBC sobrescreveu a estimativa após a homologação), o desconto mediano foi de ${fmtDec(ps.pregao_median_discount_pct, 1)}%, mas ${ps.above_median_low_discount_bids} fecharam acima da mediana com &lt;10% de desconto.`,
          cities_title: "Placar das 7 cidades",
          cities_lead: "Nenhuma prefeitura compra sempre melhor — por isso consultar o preço vizinho ajuda todas.",
          coverage_note: "<strong>Cobertura por CNPJ:</strong> Consulta ao CNPJ principal de cada Prefeitura no PNCP. Diadema e São Caetano compram a maior parte dos medicamentos via entidades separadas (ex.: Fundação do ABC), aparecendo aqui apenas em insumos/alimentos.",
          tcesp_title: "Execução fiscal real no TCESP (2025 completo + 2026 jan–out)",
          traps_title: "5 erros de dados públicos que filtramos antes do cálculo",
          traps_lead: "Falsos positivos reais encontrados no portal bruto e corrigidos ou removidos para evitar números inflados.",
          footer_text: "Código aberto (Apache-2.0) · Dados oficiais PNCP (pncp.gov.br) e TCESP · Reproduzível com <code>uv run python -m src.benchmark</code>.",
          th_city: "Cidade",
          th_baskets: "Itens (Rem./Ins.)",
          th_cheapest: "Menor preço",
          th_highest: "Maior preço",
          th_index: "Índice vs. média",
          th_spend: "Registrado",
          th_gap_med: "Acima da média",
          th_gap_best: "Acima do menor",
          th_pop: "Pop. (2022)",
          th_emp25: "Emp. líq. 2025",
          th_liq25: "Liquidado 2025",
          th_pag25: "Pago 2025",
          th_emp26: "Emp. líq. 2026",
          th_dups: "Duplicatas PNCP",
        }
      : {
          brand: "Grande ABC · Public Expenses",
          gh_top: "Code & data (GitHub) ↗",
          open_title: "100% open code, data & receipts (GitHub)",
          open_sub: "Every Python script, PNCP/TCESP cleaning rule, test suite, and verified CSV is public for audit and replication.",
          hero_title: `Neighboring ABC cities pay up to ${fmtDec(t.max_verified_ratio, 0)}× different prices for the exact same medicine — and can save millions at R$ 0 cost.`,
          hero_sub: `Built from official signed purchase receipts already published by all 7 city halls (2025–2026). No fraud accusations: every city gets bargains on some items and overpays on others.`,
          roi_title: "How much each city saves",
          roi_lead: "If each city matched the regional middle price — or the cheapest price already won next door (across the 37 identical items). Click any city to filter to its items.",
          roi_foot: "* Diadema (6 items) and São Caetano (3 items) buy most bulk medicines via separate entities (e.g., Fundação do ABC), so their figures above reflect supplies only.",
          baskets_title: `Compare all ${t.baskets_count} identical items`,
          baskets_lead: `Click any row to see each city's price, winning supplier, and open the official government receipt.`,
          f_all: `All (${t.baskets_count})`,
          f_med: `Medicines (${t.tier_a_medicines_count})`,
          f_sup: `Supplies (${t.tier_b_supplies_count})`,
          search_ph: "Search item (e.g., Enalapril, Alcohol)...",
          tech_summary: "View full technical audit, 7-city scorecard, TCESP fiscal table & methodology",
          epistemic_banner: `<strong>Full technical note (v0.2.1):</strong> Analyzed ${fmtInt(st.winning_bid_rows_dedup)} deduplicated PNCP winning bids (${fmtInt(st.winning_bid_rows_raw)} raw) and ${fmtCompactBRL(tcespNetAll)} in net TCESP commitments. PNCP figures are registered ceilings (${fmtDec(ps.srp_spend_share_pct, 1)}% price-registration Atas / SRP), not guaranteed 100% cash outflow; ${fmtDec(ps.cota_reservada_gap_share_pct, 1)}% of the above-median gap reflects statutory LC 123/2006 small-business reserved quotas. Across ${ps.discount_valid_bids_n} bids with clean pre-auction estimates (excluding ${ps.estimate_overwritten_bids_excluded} SBC bids whose ERP overwrote estimates post-award), median auction discount was ${fmtDec(ps.pregao_median_discount_pct, 1)}%, yet ${ps.above_median_low_discount_bids} closed above the regional median with &lt;10% discount.`,
          cities_title: "7-city scorecard",
          cities_lead: "No single city wins on everything — making regional price-checking positive-sum for all 7 mayors.",
          coverage_note: "<strong>CNPJ coverage note:</strong> Queries each City Hall's main municipal CNPJ on PNCP. Diadema and São Caetano procure most bulk medicines through separate entities (e.g., Fundação do ABC), so they appear only in supply/food items here.",
          tcesp_title: "Actual fiscal execution on TCESP (full 2025 + Jan–Oct 2026)",
          traps_title: "5 raw public-data traps caught and excluded",
          traps_lead: "Real false positives caught in raw government feeds and fixed or removed before computing totals.",
          footer_text: "Open source (Apache-2.0) · Official PNCP (pncp.gov.br) & TCESP data · Reproduce locally with <code>uv run python -m src.benchmark</code>.",
          th_city: "City",
          th_baskets: "Items (Med/Sup)",
          th_cheapest: "Cheapest",
          th_highest: "Priciest",
          th_index: "Index vs. median",
          th_spend: "Contracted",
          th_gap_med: "Above median",
          th_gap_best: "Above best",
          th_pop: "Pop. (2022)",
          th_emp25: "Net Comm. 2025",
          th_liq25: "Liquidated 2025",
          th_pag25: "Paid 2025",
          th_emp26: "Net Comm. 2026",
          th_dups: "PNCP duplicates",
        };
  }

  function renderSummary() {
    const t = D.totals;
    const ps = D.procurement_structure;
    const saDup = D.duplicate_audit.find((x) => x.city_code === "SA");

    document.getElementById("roi-card").innerHTML =
      lang === "pt"
        ? `
          <span class="pill solid">Custo R$ 0 · ${t.baskets_count} itens idênticos</span>
          <div class="big-num-row">
            <span class="big-num">${fmtCompactBRL(t.total_gap_vs_median_brl)}</span>
            <span class="big-lbl">acima da média da região</span>
          </div>
          <p class="big-sub">Ou até <strong>${fmtCompactBRL(t.total_gap_vs_best_brl)}</strong> se cada cidade pagasse o menor preço já conseguido por uma vizinha (em ${fmtCompactBRL(t.total_contracted_brl)} registrados).</p>
          <ul class="clean-bullets">
            <li><span class="chk">✓</span><span><strong>Só 5 itens = ${fmtDec(ps.top5_gap_share_pct, 0)}% do ganho (${fmtCompactBRL(ps.top5_gap_vs_median_brl)}):</strong> 2 remédios básicos, álcool 70%, álcool em gel e luvas.</span></li>
            <li><span class="chk">✓</span><span><strong>Já é permitido por lei hoje:</strong> basta checar o menor preço da cidade vizinha antes de comprar — ou comprar junto pelo <strong>Consórcio ABC</strong>.</span></li>
            <li><span class="chk">✓</span><span><strong>Todas ganham:</strong> São Bernardo teve o melhor preço no remédio de pressão; Mauá no de colesterol; Santo André no café e paracetamol.</span></li>
          </ul>`
        : `
          <span class="pill solid">R$ 0 cost · ${t.baskets_count} identical items</span>
          <div class="big-num-row">
            <span class="big-num">${fmtCompactBRL(t.total_gap_vs_median_brl)}</span>
            <span class="big-lbl">above the regional median</span>
          </div>
          <p class="big-sub">Up to <strong>${fmtCompactBRL(t.total_gap_vs_best_brl)}</strong> if every city matched the lowest price already won next door (across ${fmtCompactBRL(t.total_contracted_brl)} contracted).</p>
          <ul class="clean-bullets">
            <li><span class="chk">✓</span><span><strong>Just 5 items = ${fmtDec(ps.top5_gap_share_pct, 0)}% of the gap (${fmtCompactBRL(ps.top5_gap_vs_median_brl)}):</strong> 2 common pills, rubbing alcohol, hand gel, and exam gloves.</span></li>
            <li><span class="chk">✓</span><span><strong>Already legal today (R$ 0):</strong> check what the neighboring city paid before buying — or pool the top 5 items via <strong>Consórcio ABC</strong>.</span></li>
            <li><span class="chk">✓</span><span><strong>Every city wins:</strong> São Bernardo got the cheapest blood-pressure pill; Mauá the cheapest cholesterol pill; Santo André the cheapest coffee &amp; paracetamol.</span></li>
          </ul>`;

    const top3 = D.baskets.slice(0, 3);
    const exHtml = top3
      .map((b) => {
        const rawLbl = lang === "pt" ? b.label_pt : b.label_en;
        const name = PLAIN_NAMES[lang][rawLbl] || rawLbl;
        const minCity = CITY_SHORT[b.min_bid_city] || b.min_bid_city;
        const maxCity = CITY_SHORT[b.max_bid_city] || b.max_bid_city;
        const lowPct = Math.max(12, Math.round((b.min_unit_price_brl / b.max_unit_price_brl) * 100));
        return `
          <button class="ex-btn" type="button" data-jump="${esc(b.basket_id)}">
            <div class="ex-top">
              <span class="ex-name">${esc(name)}</span>
              <span class="ex-ratio">${fmtDec(b.max_to_min_ratio, 2)}× · +${fmtCompactBRL(b.gap_vs_median_brl)}</span>
            </div>
            <div class="ex-bars">
              <div class="ex-bar-line">
                <span>${esc(minCity)}</span>
                <div class="ex-track"><div class="ex-fill low" style="width:${lowPct}%"></div></div>
                <span class="ex-price">${fmtPrice(b.min_unit_price_brl)}</span>
              </div>
              <div class="ex-bar-line">
                <span>${esc(maxCity)}</span>
                <div class="ex-track"><div class="ex-fill high" style="width:100%"></div></div>
                <span class="ex-price">${fmtPrice(b.max_unit_price_brl)}</span>
              </div>
            </div>
          </button>`;
      })
      .join("");

    document.getElementById("examples-card").innerHTML = `
      <span class="pill soft">${lang === "pt" ? "3 exemplos reais (recibo oficial)" : "3 real examples (official receipts)"}</span>
      <div class="ex-list">${exHtml}</div>
      <p class="ex-foot">${lang === "pt" ? "Clique em qualquer exemplo para abrir o contrato oficial no portal do governo." : "Click any example to jump straight to its official government receipt below."}</p>`;

    document.querySelectorAll("[data-jump]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-jump");
        activeFilter = "all";
        searchQuery = "";
        document.getElementById("search-input").value = "";
        document.querySelectorAll(".filter-btn").forEach((b) => b.classList.toggle("active", b.dataset.filter === "all"));
        openBaskets.add(id);
        renderBaskets();
        const row = document.querySelector(`.basket-row[data-id="${CSS.escape(id)}"]`);
        if (row) row.scrollIntoView({ behavior: "smooth", block: "center" });
      });
    });

    document.getElementById("it-strip").innerHTML =
      lang === "pt"
        ? `<strong>Bônus técnico (Santo André):</strong> o sistema da prefeitura enviou <strong>${saDup?.duplicate_tenders ?? 0} contratos duplicados</strong> ao portal federal (${fmtCompactBRL(saDup?.duplicated_value_brl ?? 0)} contados 2×; nas outras 6 cidades foram 0). Correção simples para a equipe de TI.`
        : `<strong>Bonus IT fix (Santo André):</strong> the city's software accidentally uploaded <strong>${saDup?.duplicate_tenders ?? 0} contracts twice</strong> to the federal portal (${fmtCompactBRL(saDup?.duplicated_value_brl ?? 0)} double-counted; the other 6 cities had 0). Easy one-afternoon fix for municipal IT.`;
  }

  function renderCityROI() {
    const sorted = [...D.city_scorecard].sort((a, b) => b.gap_vs_best_brl - a.gap_vs_best_brl);
    const maxBest = Math.max(...sorted.map((c) => c.gap_vs_best_brl), 1);

    document.getElementById("roi-legend").innerHTML =
      lang === "pt"
        ? `<span class="roi-lg"><span class="roi-sw med"></span>Pagando a média do ABC</span><span class="roi-lg"><span class="roi-sw best"></span>Pagando o menor preço vizinho</span>`
        : `<span class="roi-lg"><span class="roi-sw med"></span>At regional middle price</span><span class="roi-lg"><span class="roi-sw best"></span>At cheapest neighbor price</span>`;

    document.getElementById("roi-list").innerHTML = sorted
      .map((c) => {
        const pctBest = Math.max(4, Math.round((c.gap_vs_best_brl / maxBest) * 100));
        const pctMed = Math.max(2, Math.round((c.gap_vs_median_brl / maxBest) * 100));
        const savePctBest = c.contracted_brl > 0 ? (c.gap_vs_best_brl / c.contracted_brl) * 100 : 0;
        const supOnly = c.med_baskets_present === 0;
        const itemTag =
          lang === "pt"
            ? (supOnly ? `${c.baskets_present} insumos*` : `${c.baskets_present} itens · menor preço em ${c.baskets_cheapest}`)
            : (supOnly ? `${c.baskets_present} supplies*` : `${c.baskets_present} items · cheapest on ${c.baskets_cheapest}`);
        const isAct = activeCity === c.city_code;
        return `
          <button class="roi-row ${isAct ? "active" : ""}" type="button" data-city="${esc(c.city_code)}" aria-pressed="${isAct}">
            <div>
              <div class="roi-city-name">${esc(c.city_name)}</div>
              <div class="roi-city-meta">${esc(itemTag)}</div>
            </div>
            <div class="roi-track" aria-hidden="true">
              <div class="roi-bar-best" style="width:${pctBest}%"></div>
              <div class="roi-bar-med" style="width:${pctMed}%"></div>
            </div>
            <div class="roi-nums">
              <div class="roi-best-val">${lang === "pt" ? "até " : "up to "}${fmtCompactBRL(c.gap_vs_best_brl)} <span style="color:var(--teal-dark);font-weight:700">(${fmtDec(savePctBest, 0)}%)</span></div>
              <div class="roi-med-val">${fmtCompactBRL(c.gap_vs_median_brl)} ${lang === "pt" ? "na média" : "at median"}</div>
            </div>
          </button>`;
      })
      .join("");

    document.querySelectorAll(".roi-row").forEach((btn) => {
      btn.addEventListener("click", () => {
        const cc = btn.getAttribute("data-city");
        activeCity = activeCity === cc ? "" : cc;
        renderCityROI();
        renderBaskets();
        if (activeCity) {
          document.getElementById("baskets-section").scrollIntoView({ behavior: "smooth", block: "start" });
        }
      });
    });
  }

  function renderBaskets() {
    const clearBtn = document.getElementById("clear-city-btn");
    if (clearBtn) {
      if (activeCity) {
        clearBtn.hidden = false;
        const cn = CITY_SHORT[activeCity] || activeCity;
        clearBtn.textContent = lang === "pt" ? `Cidade: ${cn} ×` : `City: ${cn} ×`;
      } else {
        clearBtn.hidden = true;
      }
    }

    const q = searchQuery.trim().toLowerCase();
    const cityGapFor = (b, cc) =>
      (D.bids_by_basket[b.basket_id] || [])
        .filter((r) => r.city === cc)
        .reduce((acc, r) => acc + Number(r.gap_best_brl || 0), 0);

    let list = D.baskets.filter((b) => {
      if (activeFilter !== "all" && b.tier !== activeFilter) return false;
      if (activeCity && !(b.city_prices && activeCity in b.city_prices)) return false;
      if (!q) return true;
      const hay = `${b.label_pt} ${b.label_en} ${b.cities_list} ${b.category_pt}`.toLowerCase();
      return hay.includes(q);
    });

    if (activeCity) {
      list = [...list].sort((a, b) => cityGapFor(b, activeCity) - cityGapFor(a, activeCity));
    }

    const el = document.getElementById("baskets-list");
    if (!list.length) {
      el.innerHTML = `<p style="padding:16px;margin:0;color:var(--muted)">${lang === "pt" ? "Nenhum item encontrado." : "No matching items."}</p>`;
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
        const minC = CITY_SHORT[b.min_bid_city] || b.min_bid_city;
        const maxC = CITY_SHORT[b.max_bid_city] || b.max_bid_city;

        const cityBars = Object.entries(b.city_prices)
          .map(([cc, price]) => {
            const pct = Math.max(8, Math.round((price / maxCityPrice) * 100));
            const cls = price === minCityPrice ? "best" : price === maxCityPrice && b.max_to_min_ratio >= 1.4 ? "high" : "";
            const cname = CITY_SHORT[cc] || cc;
            return `
              <div class="bar-row">
                <div><strong>${esc(cname)}</strong></div>
                <div class="bar-track"><div class="bar-fill ${cls}" style="width:${pct}%"></div></div>
                <div class="num"><strong>${fmtPrice(price)}</strong></div>
              </div>`;
          })
          .join("");

        const bidRows = bids
          .map((r) => {
            const cotaTag = r.cota_res
              ? `<span class="tag-cota">${lang === "pt" ? "Cota ME/EPP" : "Small-biz"}</span>`
              : "";
            return `
              <tr>
                <td class="nowrap"><strong>${esc(CITY_SHORT[r.city] || r.city)}</strong>${cotaTag}</td>
                <td class="nowrap">${esc(r.date || "—")}</td>
                <td class="num">${fmtInt(r.qty)}</td>
                <td class="num"><strong>${fmtPrice(r.unit_price)}</strong></td>
                <td class="num">${fmtCompactBRL(r.total_brl)}</td>
                <td class="supplier-cell" title="${esc(r.supplier)}">${esc(r.supplier || "—")}</td>
                <td><a class="receipt-link" href="${esc(r.url)}" target="_blank" rel="noopener">${lang === "pt" ? "Recibo" : "Receipt"} ↗</a></td>
              </tr>`;
          })
          .join("");

        const cityGapBest = activeCity ? cityGapFor(b, activeCity) : null;
        const headlineGap = activeCity ? fmtCompactBRL(cityGapBest) : fmtCompactBRL(b.gap_vs_median_brl);
        const headlineSub = activeCity
          ? (lang === "pt" ? `economia em ${CITY_SHORT[activeCity] || activeCity}` : `saved in ${CITY_SHORT[activeCity] || activeCity}`)
          : (lang === "pt" ? "acima da média" : "above median");
        const metaLine = activeCity
          ? `${CITY_SHORT[activeCity] || activeCity} ${fmtPrice(b.city_prices[activeCity])} · ${lang === "pt" ? "menor vizinho:" : "best neighbor:"} ${esc(minC)} ${fmtPrice(b.min_unit_price_brl)}`
          : `${b.cities_count} ${lang === "pt" ? "cidades" : "cities"} · ${esc(minC)} ${fmtPrice(b.min_unit_price_brl)} → ${esc(maxC)} ${fmtPrice(b.max_unit_price_brl)}`;

        return `
        <div class="basket-row ${isOpen ? "open" : ""}" data-id="${esc(b.basket_id)}">
          <div class="basket-summary" role="button" tabindex="0" aria-expanded="${isOpen}">
            <div>
              <div class="basket-name">${esc(label)}</div>
              <div class="basket-meta">${metaLine}</div>
            </div>
            <div class="spread-col">
              <span class="spread-pill ${spreadCls}">${fmtDec(b.max_to_min_ratio, 2)}×</span>
            </div>
            <div class="gap-col">
              <div class="gap-val">${headlineGap}</div>
              <div class="gap-sub">${headlineSub}</div>
            </div>
            <div class="chev">▸</div>
          </div>
          <div class="basket-detail">
            <div class="bar-chart">${cityBars}</div>
            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>${lang === "pt" ? "Cidade" : "City"}</th>
                    <th>${lang === "pt" ? "Data" : "Date"}</th>
                    <th class="num">${lang === "pt" ? "Qtd." : "Qty"}</th>
                    <th class="num">${lang === "pt" ? "Preço unit." : "Unit price"}</th>
                    <th class="num">${lang === "pt" ? "Total" : "Total"}</th>
                    <th>${lang === "pt" ? "Fornecedor" : "Supplier"}</th>
                    <th>${lang === "pt" ? "Portal oficial" : "Official link"}</th>
                  </tr>
                </thead>
                <tbody>${bidRows}</tbody>
              </table>
            </div>
            <p class="caveat-line"><strong>${lang === "pt" ? "Regra:" : "Rule:"}</strong> ${esc(caveat)} · ${lang === "pt" ? "Unidade:" : "Unit:"} ${esc(unit)} · ${lang === "pt" ? "Mediana:" : "Median:"} <strong>${fmtPrice(b.regional_median_brl)}</strong>.</p>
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
        const nowOpen = openBaskets.has(id);
        row.classList.toggle("open", nowOpen);
        hdr.setAttribute("aria-expanded", String(nowOpen));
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

  function renderTechnical() {
    document.getElementById("city-tbody").innerHTML = D.city_scorecard
      .map((c) => {
        const idxCls = c.price_index_vs_median < 0.99 ? "pill-good" : c.price_index_vs_median > 1.05 ? "pill-bad" : "";
        return `
        <tr>
          <td><strong>${esc(c.city_name)}</strong></td>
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
          <td><strong>${esc(r.city_name)}</strong></td>
          <td class="num">${fmtInt(r.population_2022)}</td>
          <td class="num">${fmtCompactBRL(r.empenhado_liquido_brl)}</td>
          <td class="num">${fmtCompactBRL(r.liquidado_brl)}</td>
          <td class="num">${fmtCompactBRL(r.pago_brl)}</td>
          <td class="num">${r26 ? fmtCompactBRL(r26.empenhado_liquido_brl) : "—"}</td>
          <td class="num ${dup && dup.duplicate_bids_removed > 10 ? "pill-bad" : ""}">${esc(dupText)}</td>
        </tr>`;
      })
      .join("");

    document.getElementById("traps-grid").innerHTML = D.traps_excluded
      .map(
        (tr) => `
      <div class="trap-card">
        <h4>${esc(lang === "pt" ? tr.title_pt : tr.title_en)}</h4>
        <p><strong>${lang === "pt" ? "Erro ingênuo:" : "Naïve error:"}</strong> ${esc(lang === "pt" ? tr.naive_claim_pt : tr.naive_claim_en)}</p>
        <p><strong>${lang === "pt" ? "Fato verificado:" : "Verified fact:"}</strong> ${esc(lang === "pt" ? tr.verified_truth_pt : tr.verified_truth_en)}</p>
      </div>`
      )
      .join("");
  }

  function renderOpenBox(dict) {
    const links =
      lang === "pt"
        ? [
            { primary: true, label: "Código no GitHub ↗", url: "https://github.com/patrickpassosb/abc-public-expenses" },
            { label: "Fontes (PNCP + TCESP) ↗", url: "https://github.com/patrickpassosb/abc-public-expenses/blob/main/docs/SOURCES.md" },
            { label: "Planilhas verificadas (CSV) ↗", url: "https://github.com/patrickpassosb/abc-public-expenses/tree/main/results" },
            { label: "Protocolo metodológico ↗", url: "https://github.com/patrickpassosb/abc-public-expenses/blob/main/RESEARCH_CHARTER.md" },
          ]
        : [
            { primary: true, label: "View code on GitHub ↗", url: "https://github.com/patrickpassosb/abc-public-expenses" },
            { label: "Sources (PNCP + TCESP) ↗", url: "https://github.com/patrickpassosb/abc-public-expenses/blob/main/docs/SOURCES.md" },
            { label: "Verified spreadsheets (CSV) ↗", url: "https://github.com/patrickpassosb/abc-public-expenses/tree/main/results" },
            { label: "Research charter ↗", url: "https://github.com/patrickpassosb/abc-public-expenses/blob/main/RESEARCH_CHARTER.md" },
          ];
    document.getElementById("open-box").innerHTML = `
      <div class="open-head">
        <div class="open-title">${esc(dict.open_title)}</div>
        <div class="open-sub">${esc(dict.open_sub)}</div>
      </div>
      <div class="open-links">
        ${links.map((l) => `<a class="open-chip${l.primary ? " primary" : ""}" href="${l.url}" target="_blank" rel="noopener">${esc(l.label)}</a>`).join("")}
      </div>`;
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
    renderSummary();
    renderCityROI();
    renderBaskets();
    renderOpenBox(dict);
    renderTechnical();
  }

  document.getElementById("clear-city-btn").addEventListener("click", () => {
    activeCity = "";
    renderCityROI();
    renderBaskets();
  });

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

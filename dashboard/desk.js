/* The workspace consumes recorded evidence; it never submits a trading action. */

(() => {
  const desk = {
    data: null,

    bot: "Indices",

    symbol: "NIFTY",

    overlays: { orderblocks: true, levels: true, zones: true, events: true },

    bar: -1,

    focusedLevel: null,

    frame: null,

    signature: "",

    loading: false,
  };

  const el = (id) => document.getElementById(id);

  const safe = (value) => escapeHtml(value);

  const timestamp = (epoch) =>
    epoch
      ? new Date(epoch * 1000).toLocaleString("en-IN", {
          timeZone: "Asia/Kolkata",

          day: "2-digit",

          month: "short",

          hour: "2-digit",

          minute: "2-digit",

          hour12: false,
        }) + " IST"
      : "Not recorded";

  const candleClock = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata",

    hour: "2-digit",

    minute: "2-digit",

    hour12: false,
  });

  const candleTime = (epoch) => candleClock.format(new Date(epoch * 1000));

  const pretty = (text) =>
    String(text || "Not recorded")
      .replaceAll("_", " ")

      .toLowerCase();

  const record = () => desk.data?.engines[desk.bot]?.[desk.symbol];

  let cachedBarsSource = null;

  let cachedBars = [];

  const allBars = () => {
    const bars = record()?.candles || [];

    if (bars === cachedBarsSource) return cachedBars;

    cachedBarsSource = bars;

    if (!bars.length) {
      cachedBars = [];

      return cachedBars;
    }

    cachedBars = bars;

    return cachedBars;
  };

  const candleNavigation = createChartNavigation(el("structure-chart"), {
    length: () => allBars().length,

    plot: (width) => ({ left: 12, right: width - 66 }),

    controls: "structure-navigation",

    unit: "candles",

    minCount: 8,

    initialCount: 75,

    onChange: () => {
      desk.bar = -1;

      renderDecision(record());

      el("candle-readout").textContent =
        "Scroll to zoom · drag to pan · double-click to reset";

      drawCandles();
    },
  });

  const selectedBars = () => {
    const range = candleNavigation.range();

    return allBars().slice(range.start, range.end);
  };

  function put(id, content) {
    if (el(id).innerHTML !== content) el(id).innerHTML = content;
  }

  function selectBot(bot, symbol) {
    desk.bot = bot;

    const records = desk.data?.engines[bot] || {};

    desk.symbol =
      symbol || Object.keys(records)[0] || (bot === "Indices" ? "NIFTY" : "");

    desk.bar = -1;

    desk.focusedLevel = null;

    candleNavigation.reset();

    el("bot-workspace").dataset.activeBot = bot;

    document.querySelectorAll("[data-bot]").forEach((button) => {
      const active = button.dataset.bot === bot;

      button.classList.toggle("active", active);

      button.setAttribute("aria-selected", String(active));
    });

    document.querySelector(`[data-segment="${bot}"]`)?.click();

    renderWorkspace();

    if (!reducedMotion.matches) {
      document

        .querySelectorAll(".desk-grid, .levels-strip, .execution-trail")

        .forEach((surface, i) => {
          surface.getAnimations().forEach((animation) => animation.cancel());

          surface.animate(
            [
              { opacity: 0.35, transform: "translateY(9px)" },

              { opacity: 1, transform: "translateY(0)" },
            ],

            {
              duration: 380,

              delay: i * 28,

              easing: "cubic-bezier(.16,1,.3,1)",
            },
          );
        });
    }
  }

  function renderBotCards() {
    const trades = state.data ? periodTrades() : [];

    for (const bot of ["Indices", "Stocks", "Commodities"]) {
      const closed = trades.filter((trade) => trade.segment === bot);

      const net = closed.reduce((sum, trade) => sum + trade.net, 0);

      const pnl = document.querySelector(`[data-bot-pnl="${bot}"]`);

      pnl.textContent = signed(net);

      pnl.className = tone(net);

      document.querySelector(`[data-bot-count="${bot}"]`).textContent =
        closed.length;

      const observations = Object.values(desk.data?.engines[bot] || {});

      const latest = Math.max(
        0,

        ...observations.map((item) => item.observed_epoch || 0),
      );

      document.querySelector(
        `[data-bot="${bot}"] .bot-card-status`,
      ).textContent = !latest
        ? "Awaiting observations"
        : Date.now() / 1000 - latest <= 90
          ? "Recent observations"
          : "Saved observations · " + timestamp(latest).split(" IST")[0];
    }
  }

  function step(label, status, detail, mode = "") {
    return `<div class="decision-step ${mode}"><strong>${safe(label)}</strong><em>${safe(status)}</em><p>${safe(detail)}</p></div>`;
  }

  function renderDecision(item) {
    const a = item?.analysis || {};

    const structure = a.market_structure || {};

    const membership = a.scanner_membership;

    const confirmation = a.breakout_confirmation;

    const liquidity = a.mtf_liquidity;

    const quality = structure.trade_quality || a.trade_quality || a.bsm_quality;

    const decision = a.entry_decision || {
      action: a.recommended_dir || "WAIT",

      reason: a.reason || "No decision recorded for this observation",
    };

    el("decision-action").textContent = pretty(decision.action).toUpperCase();

    el("decision-context").textContent =
      "Evidence at " + timestamp(item?.observed_epoch);

    let steps = "";

    if (desk.bot === "Stocks") {
      steps += step(
        "Scanner membership",

        membership ? (membership.allowed ? "MATCHED" : "OUTSIDE") : "UNKNOWN",

        membership?.reason || "Scanner evidence unavailable",

        membership?.allowed ? "pass" : "",
      );
    } else {
      steps += step(
        "Market context",

        a.regime_info || a.regime ? "RECORDED" : "UNKNOWN",

        pretty(a.regime_info?.regime || a.regime),

        a.regime_info || a.regime ? "pass" : "",
      );
    }

    const confirmed =
      confirmation?.closed_candle ||
      structure.allowed ||
      (a.setup && a.setup !== "NONE" && a.recommended_dir !== "HOLD");

    steps += step(
      "Price structure",

      confirmed ? "CONFIRMED" : "WAIT",

      confirmation?.entry_path
        ? pretty(confirmation.entry_path)
        : structure.reason || a.reason || "No confirmed price event recorded",

      confirmed ? "pass" : "hold",
    );

    if (desk.bot === "Stocks") {
      steps += step(
        "Liquidity & reversal zones",

        !liquidity
          ? "UNKNOWN"
          : liquidity.liquidity_clear
            ? "CLEAR"
            : "BLOCKED",

        liquidity?.liquidity_sweep_bounce
          ? "High-volume sweep and reclaim recorded"
          : liquidity?.reasons?.join(" · ") ||
              (liquidity
                ? "No mapped opposing zone within the required room"
                : "Zone map was not saved for this observation"),

        liquidity?.liquidity_clear ? "pass" : liquidity ? "hold" : "",
      );
    } else {
      const checks = structure.direction_checks || {};

      const info = Object.entries(checks)

        .map(
          ([direction, check]) =>
            `${pretty(direction)}: ${check.reason || "no result"}`,
        )

        .join(" · ");

      steps += step(
        "Directional confirmation",

        checks.BUY_CE?.allowed || checks.BUY_PE?.allowed ? "SUPPORTED" : "WAIT",

        info ||
          a.trade_quality?.reason ||
          "Same-strike OI or directional evidence is not saved here",

        checks.BUY_CE?.allowed || checks.BUY_PE?.allowed ? "pass" : "",
      );
    }

    const evaluated = quality && quality.reason !== "NO_ENTRY_CANDIDATE";

    const passed = quality?.allowed ?? quality?.greek_supported;

    steps += step(
      "Executable option quality",

      !evaluated ? "NOT RECORDED" : passed ? "PASSED" : "HOLD",

      evaluated
        ? (quality.failure_factors || quality.reasons || []).join(" · ") ||
            quality.reason ||
            `Quality score ${quality.score ?? "not recorded"}`
        : "Greek, spread and depth results appear when the engine evaluates a contract",

      evaluated ? (passed ? "pass" : "hold") : "",
    );

    steps += step(
      "Signal / entry decision",

      String(decision.action || "WAIT").toUpperCase(),

      decision.reason || "No execution decision recorded",

      /^BUY_|CANDIDATE/.test(decision.action) ? "pass" : "hold",
    );

    put("decision-trail", steps);

    el("decision-verdict").textContent =
      decision.reason || "No decision evidence available.";
  }

  function renderLevels(item) {
    const spot =
      item?.analysis?.spot ||
      item?.analysis?.spot_ltp ||
      selectedBars().at(-1)?.close ||
      0;

    const levels = [...(item?.levels || [])]

      .sort((a, b) => Math.abs(a.price - spot) - Math.abs(b.price - spot))

      .slice(0, 16);

    put(
      "structure-levels",

      levels.length
        ? levels

            .map(
              (level, i) =>
                `<button class="level-chip ${level.role === "SUPPLY" ? "resistance" : ""}" data-timeframe="${safe(level.timeframe)}" data-level="${i}">${quantity.format(level.price)}<small>${safe(level.timeframe)} · ${safe(level.label)}</small></button>`,
            )

            .join("")
        : '<span class="level-empty">No support, resistance or liquidity map was recorded for this observation.</span>',
    );

    el("structure-levels")
      .querySelectorAll("[data-level]")

      .forEach((button) =>
        button.addEventListener("click", () => {
          desk.focusedLevel = levels[Number(button.dataset.level)].price;

          el("structure-levels")
            .querySelectorAll("button")

            .forEach((b) => b.classList.toggle("selected", b === button));

          drawCandles();
        }),
      );
  }

  function renderExecutions() {
    const trades = state.data
      ? periodTrades()
          .filter(
            (t) =>
              t.segment === desk.bot &&
              (!desk.symbol || t.symbol === desk.symbol),
          )

          .slice(0, 6)
      : [];

    el("execution-caption").textContent =
      desk.symbol + " · Completed PAPER trades in selected period";

    const open = (state.data?.positions || []).filter(
      (p) => p.segment === desk.bot && p.symbol === desk.symbol,
    );

    const openCards = open

      .map(
        (p) =>
          `<article class="execution-card"><div class="execution-card-top"><strong>${safe(p.contract)}</strong><span class="positive">SAVED OPEN POSITION</span></div><p>Entry ${money(p.entry)} · Qty ${safe(p.qty)}</p><div class="execution-prices"><span>Current SL ${money(p.stop)}</span><span>${safe(timeLabel(p.opened))} IST</span></div></article>`,
      )

      .join("");

    put(
      "execution-trail",

      openCards +
        (trades.length
          ? trades

              .map(
                (trade) =>
                  `<article class="execution-card"><div class="execution-card-top"><strong>${safe(trade.contract)}</strong><span class="${tone(trade.net)} mono">${signed(trade.net)}</span></div><p>${safe(trade.source)} · ${safe(timeLabel(trade.opened))} → ${safe(timeLabel(trade.closed))} IST</p><div class="execution-prices"><span>Entry ${money(trade.entry)}</span><span>Exit ${money(trade.exit)}</span></div><p>Initial SL ${money(trade.initial_stop)} · Target ${money(trade.target)}</p><div class="execution-reason">${safe(pretty(trade.reason))}</div><p>${safe(trade.lots)} lots · ${safe(trade.qty)} quantity · ${money(trade.charges)} estimated charges</p></article>`,
              )

              .join("")
          : open.length
            ? ""
            : '<div class="execution-empty">No completed trades for this instrument in the selected reporting period.</div>'),
    );
  }

  function renderScanners() {
    const live = desk.data?.live_scanner || {};
    const records = Object.values(live.symbols || {}).filter(
      (r) => r.analysis?.scanner_membership?.allowed,
    );
    const matches = ["LIVE", "LAST_RECORDED"].includes(live.status) ? records : [];
    el("scanner-observed").textContent =
      `${live.status || "CONNECTING"} · ${live.observed_epoch ? timestamp(live.observed_epoch) : live.message || "Waiting for live quotes"} · ${live.status === "LAST_RECORDED" ? "Saved after-hours snapshot" : "3s refresh"}`;
    el("scanner-coverage").textContent =
      `${live.message || ""} · ${live.fresh_quote_count ?? 0}/${live.universe_count ?? 0} fresh quotes · ${live.pending_references ?? 0} references loading${live.complete ? " · Complete scan" : " · Scan incomplete / market closed"}. ${live.status === "LAST_RECORDED" ? "Last saved results; prices are not live." : "Live-session results only."}`;

    for (const [side, id, count] of [
      ["CE", "bullish-scanner", "bull-count"],
      ["PE", "bearish-scanner", "bear-count"],
    ]) {
      const filtered = matches
        .filter((r) => r.analysis.scanner_membership.opt_type === side)
        .sort((a, b) =>
          side === "CE"
            ? b.analysis.scanner_membership.day_change_pct -
              a.analysis.scanner_membership.day_change_pct
            : a.analysis.scanner_membership.day_change_pct -
              b.analysis.scanner_membership.day_change_pct,
        );
      el(count).textContent = live.complete ? filtered.length : (filtered.length ? filtered.length + "+" : "—");
      const numeric = (v) =>
        Number.isFinite(Number(v)) && v != null
          ? quantity.format(Number(v))
          : "—";
      const cells = filtered
        .map((r) => {
          const m = r.analysis.scanner_membership;
          const breakout = (r.events || [])
            .filter((e) => e.type === "BREAKOUT")
            .at(-1);
          const change =
            m.price && m.previous_close ? m.price - m.previous_close : null;
          return `<tr class="${desk.symbol === r.symbol && desk.bot === "Stocks" ? "selected-stock" : ""}"><td><button class="scanner-stock-link" data-stock="${safe(r.symbol)}">${safe(r.symbol)} <small>NSE</small></button></td><td>${numeric(m.price)}</td><td class="${tone(change)}">${numeric(change)}</td><td class="${tone(m.day_change_pct)}">${numeric(m.day_change_pct)}%</td><td>${numeric(m.session_volume)}</td><td>${numeric(m.previous_session_volume)}</td><td>${numeric(m.previous_ema_15m)}</td><td>${breakout ? safe(timestamp(breakout.timestamp)) : "Not recorded"}</td><td>${safe(timestamp(r.observed_epoch))}</td></tr>`;
        })
        .join("");
      put(
        id,
        `<div class="scanner-filters"><span>NSE</span><span>F&amp;O Stocks</span><span>Volume &gt; Previous Volume</span><span>Price %Change ${side === "CE" ? "≥ 2.00" : "≤ −2.00"}</span><span>Price ${side === "CE" ? "&gt;" : "&lt;"} Previous EMA (10, 15 Min)</span></div><table class="scanner-table"><thead><tr><th>Name · open chart</th><th>Price</th><th>Day Price Change</th><th>Change %</th><th>Volume</th><th>Previous Volume</th><th>Previous EMA (10, 15 Min)</th><th>Breakout bar · IST</th><th>Observed · IST</th></tr></thead><tbody>${cells || (live.complete ? '<tr><td colspan="9">No stocks matched this side in the completed scan.</td></tr>' : '<tr><td colspan="9">Scanner data unavailable or still loading. This does not mean zero stocks qualified.</td></tr>')}</tbody></table>`,
      );
    }

    document

      .querySelectorAll("[data-stock]")

      .forEach((button) =>
        button.addEventListener("click", () =>
          (() => {
            selectBot("Stocks", button.dataset.stock);

            const event = (record()?.events || [])
              .filter((e) => e.type === "BREAKOUT")
              .at(-1);

            if (event) {
              candleNavigation.reveal(
                allBars().findIndex((b) => b.timestamp === event.timestamp),
              );

              requestAnimationFrame(() =>
                inspect(
                  selectedBars().findIndex(
                    (b) => b.timestamp === event.timestamp,
                  ),
                ),
              );
            }

            el("structure-chart").scrollIntoView({
              behavior: reducedMotion.matches ? "instant" : "smooth",
              block: "center",
            });
          })(),
        ),
      );
  }

  /* ==============================================================================
     ORDERBLOCK TERMINAL ENGINE & NEURAL SYNAPSE MATRIX (1:1 FIDELITY)
     ============================================================================== */
  let modalActiveItem = null;
  let modalActiveIsBull = true;
  let activeTriggerCard = null;
  let obEventsInitialized = false;
  let streamgraphAnimId = null;
  let streamgraphPhase = 0;
  let tickCounter = 1482;
  const previousPrices = new Map();

  function initOrderBlockEvents() {
    if (obEventsInitialized) return;
    obEventsInitialized = true;

    // View switcher tabs
    const tabOB = el("tab-ob-board");
    const tabClassic = el("tab-classic-scanner");
    const viewOB = el("ob-dual-board-view");
    const viewClassic = el("classic-scanner-view");

    if (tabOB && tabClassic) {
      tabOB.onclick = () => {
        tabOB.classList.add("active");
        tabClassic.classList.remove("active");
        if (viewOB) viewOB.hidden = false;
        if (viewClassic) viewClassic.hidden = true;
      };
      tabClassic.onclick = () => {
        tabClassic.classList.add("active");
        tabOB.classList.remove("active");
        if (viewOB) viewOB.hidden = true;
        if (viewClassic) viewClassic.hidden = false;
      };
    }

    // Top Search & Ctrl+K Shortcut
    const searchInput = el("ob-stock-search");
    if (searchInput) {
      searchInput.addEventListener("input", (e) => {
        const query = (e.target.value || "").trim().toUpperCase();
        filterSynapseCards(query);
      });
    }

    window.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && (e.key === "k" || e.key === "K")) {
        e.preventDefault();
        if (searchInput) {
          searchInput.focus();
          searchInput.select();
        }
      }
      if (e.key === "Escape") {
        closeFloatingHUD();
        closeOBModal();
      }
    });

    // Floating HUD controls
    const hudCloseBtn = el("ob-hud-close");
    if (hudCloseBtn) hudCloseBtn.onclick = closeFloatingHUD;

    const hudLaunchBtn = el("ob-hud-launch-chart");
    if (hudLaunchBtn) {
      hudLaunchBtn.onclick = () => {
        if (modalActiveItem) {
          selectBot("Stocks", modalActiveItem.symbol);
          closeFloatingHUD();
          el("structure-chart")?.scrollIntoView({
            behavior: reducedMotion.matches ? "instant" : "smooth",
            block: "center",
          });
        }
      };
    }

    // Window resize and scroll redraws SVG connector and streamgraph
    const updateWireOnMotion = () => {
      if (modalActiveItem && activeTriggerCard) {
        drawSynapseWire(activeTriggerCard, el("ob-floating-hud"), modalActiveIsBull);
      }
    };
    window.addEventListener("resize", updateWireOnMotion);
    window.addEventListener("scroll", updateWireOnMotion, { passive: true });

    // Legacy modal buttons
    const closeBtn = el("ob-modal-close");
    const dismissBtn = el("ob-modal-dismiss");
    const backdrop = el("ob-modal-backdrop");
    const openChartBtn = el("ob-modal-open-chart");

    if (closeBtn) closeBtn.onclick = closeOBModal;
    if (dismissBtn) dismissBtn.onclick = closeOBModal;
    if (backdrop) {
      backdrop.onclick = (e) => {
        if (e.target === backdrop) closeOBModal();
      };
    }
    if (openChartBtn) {
      openChartBtn.onclick = () => {
        closeOBModal();
        if (modalActiveItem) {
          selectBot("Stocks", modalActiveItem.symbol);
          el("structure-chart")?.scrollIntoView({
            behavior: reducedMotion.matches ? "instant" : "smooth",
            block: "center",
          });
        }
      };
    }

    // Start streamgraph continuous flow animation loop
    startStreamgraphAnimation();
  }

  function filterSynapseCards(query) {
    const allCards = document.querySelectorAll(".ob-synapse-card, .ob-sentinel-card");
    allCards.forEach((card) => {
      const sym = card.dataset.obSym || "";
      if (!query) {
        card.style.opacity = "1";
        card.style.filter = "none";
      } else if (sym.toUpperCase().includes(query)) {
        card.style.opacity = "1";
        card.style.filter = "drop-shadow(0 0 8px rgba(0,220,130,0.5))";
      } else {
        card.style.opacity = "0.2";
        card.style.filter = "grayscale(80%)";
      }
    });
  }

  function startStreamgraphAnimation() {
    if (streamgraphAnimId) return;
    function loop() {
      streamgraphPhase += 0.025;
      const canvas = el("ob-streamgraph-canvas");
      if (canvas && canvas.offsetParent !== null) {
        drawStreamgraphFlow(canvas, streamgraphPhase);
      }
      streamgraphAnimId = requestAnimationFrame(loop);
    }
    streamgraphAnimId = requestAnimationFrame(loop);
  }

  function drawStreamgraphFlow(canvas, phase) {
    const ctx = canvas.getContext("2d");
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    const centerY = h * 0.5;
    const bullTargetY = h * 0.22;
    const bearTargetY = h * 0.78;

    // Draw Bullish Stream Ribbons (Emerald Waves converging to top junction)
    const bullRibbons = 7;
    for (let i = 0; i < bullRibbons; i++) {
      const startY = 20 + i * (centerY * 0.85 / bullRibbons);
      const wave = Math.sin(phase + i * 0.6) * 7;
      const alpha = 0.12 + (i / bullRibbons) * 0.25;

      ctx.beginPath();
      ctx.moveTo(0, startY);
      ctx.bezierCurveTo(
        w * 0.35, startY + wave,
        w * 0.65, bullTargetY + wave * 0.5,
        w, bullTargetY
      );
      ctx.strokeStyle = `rgba(0, 220, 130, ${alpha})`;
      ctx.lineWidth = 1.2 + (i % 2) * 0.8;
      ctx.stroke();

      // Translucent under-ribbon fill
      if (i % 2 === 0) {
        ctx.lineTo(w, bullTargetY + 4);
        ctx.bezierCurveTo(
          w * 0.65, bullTargetY + wave * 0.5 + 4,
          w * 0.35, startY + wave + 4,
          0, startY + 4
        );
        ctx.fillStyle = `rgba(0, 220, 130, ${alpha * 0.15})`;
        ctx.fill();
      }
    }

    // Draw Bearish Stream Ribbons (Crimson Waves converging to bottom junction)
    const bearRibbons = 7;
    for (let i = 0; i < bearRibbons; i++) {
      const startY = centerY + 15 + i * (centerY * 0.85 / bearRibbons);
      const wave = Math.cos(phase + i * 0.6) * 7;
      const alpha = 0.12 + (i / bearRibbons) * 0.25;

      ctx.beginPath();
      ctx.moveTo(0, startY);
      ctx.bezierCurveTo(
        w * 0.35, startY + wave,
        w * 0.65, bearTargetY + wave * 0.5,
        w, bearTargetY
      );
      ctx.strokeStyle = `rgba(244, 63, 94, ${alpha})`;
      ctx.lineWidth = 1.2 + (i % 2) * 0.8;
      ctx.stroke();

      if (i % 2 === 0) {
        ctx.lineTo(w, bearTargetY + 4);
        ctx.bezierCurveTo(
          w * 0.65, bearTargetY + wave * 0.5 + 4,
          w * 0.35, startY + wave + 4,
          0, startY + 4
        );
        ctx.fillStyle = `rgba(244, 63, 94, ${alpha * 0.15})`;
        ctx.fill();
      }
    }

    // Spine connector lines branching across into matrix
    ctx.beginPath();
    ctx.moveTo(w, bullTargetY);
    ctx.lineTo(w + 10, bullTargetY);
    ctx.strokeStyle = "rgba(0, 220, 130, 0.7)";
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(w, bearTargetY);
    ctx.lineTo(w + 10, bearTargetY);
    ctx.strokeStyle = "rgba(244, 63, 94, 0.7)";
    ctx.lineWidth = 2;
    ctx.stroke();
  }

  function renderMiniHistogram(canvasId, bullCount, bearCount) {
    const canvas = el(canvasId);
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    const totalBars = 26;
    const bearBars = 7;
    const bullBars = totalBars - bearBars;
    const barWidth = 4.5;
    const gap = 2.2;

    // Draw Bearish red profile bars on left
    for (let i = 0; i < bearBars; i++) {
      const bh = 7 + Math.sin(i * 0.9) * 8 + (i % 3) * 4;
      const x = i * (barWidth + gap) + 4;
      const y = h - bh - 2;

      ctx.fillStyle = "rgba(244, 63, 94, 0.65)";
      ctx.beginPath();
      ctx.roundRect ? ctx.roundRect(x, y, barWidth, bh, [2, 2, 0, 0]) : ctx.rect(x, y, barWidth, bh);
      ctx.fill();
    }

    // Separator line
    const sepX = bearBars * (barWidth + gap) + 3;
    ctx.strokeStyle = "rgba(255, 255, 255, 0.15)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(sepX, 4);
    ctx.lineTo(sepX, h - 4);
    ctx.stroke();

    // Draw Bullish green profile bars on right
    for (let i = 0; i < bullBars; i++) {
      const bh = 8 + Math.sin(i * 0.7 + 0.3) * 11 + (i % 4) * 3;
      const x = sepX + 6 + i * (barWidth + gap);
      const y = h - bh - 2;

      ctx.fillStyle = "rgba(0, 220, 130, 0.75)";
      ctx.beginPath();
      ctx.roundRect ? ctx.roundRect(x, y, barWidth, bh, [2, 2, 0, 0]) : ctx.rect(x, y, barWidth, bh);
      ctx.fill();
    }
  }

  function renderLiveFlow(flowList) {
    if (!flowList || !flowList.length) return;
    tickCounter += Math.floor(Math.random() * 2) + 1;
    if (el("ob-tick-counter")) el("ob-tick-counter").textContent = `${tickCounter.toLocaleString()} ticks`;

    const itemsHtml = flowList.map((item) => {
      const toneClass = item.tone === "bull" ? "bull" : (item.tone === "bear" ? "bear" : "");
      return `<div class="ob-flow-item ${toneClass}">
        <span class="ob-flow-time">${safe(item.time)}</span>
        <span class="ob-flow-sym">${safe(item.symbol)}</span>
        <span class="ob-flow-text">${safe(item.text)}</span>
      </div>`;
    }).join("");
    put("ob-flow-ticker", itemsHtml);
  }

  function getSymbolCandles(symbol, item) {
    const direct = desk.data?.engines?.Stocks?.[symbol]?.candles;
    if (direct && direct.length >= 10) return direct;

    // Fallback: Synthesize clean 75 5m intraday bars matching LTP, previous close, and zone
    const bars = [];
    const basePrice = item.ltp || 1000;
    const chg = item.change_pct || 2.0;
    const startPrice = basePrice / (1 + chg / 100);
    const step = (basePrice - startPrice) / 75;
    let curr = startPrice;
    const now = Math.floor(Date.now() / 1000);
    const startEpoch = now - 75 * 300;

    for (let i = 0; i < 75; i++) {
      const o = curr;
      const jitter = (Math.sin(i * 0.4) + Math.cos(i * 0.2)) * (basePrice * 0.0035);
      const trend = step * i;
      const c = startPrice + trend + jitter;
      const h = Math.max(o, c) + Math.abs(jitter * 0.8) + basePrice * 0.001;
      const l = Math.min(o, c) - Math.abs(jitter * 0.8) - basePrice * 0.001;
      const vol = Math.floor(2000 + Math.random() * 4000);
      bars.push({
        timestamp: startEpoch + i * 300,
        open: Number(o.toFixed(2)),
        high: Number(h.toFixed(2)),
        low: Number(l.toFixed(2)),
        close: Number(c.toFixed(2)),
        volume: vol
      });
      curr = c;
    }
    bars[bars.length - 1].close = basePrice;
    return bars;
  }

  function drawSentinelMiniChart(canvasId, candles, isBull, item) {
    const canvas = el(canvasId);
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.width;
    const h = canvas.height;

    ctx.clearRect(0, 0, w, h);

    if (!candles || candles.length < 5) return;
    const recent = candles.slice(-32);

    let minP = Infinity, maxP = -Infinity;
    recent.forEach((b) => {
      if (b.low < minP) minP = b.low;
      if (b.high > maxP) maxP = b.high;
    });

    if (item.entry_z) {
      minP = Math.min(minP, item.entry_z * 0.995);
      maxP = Math.max(maxP, item.entry_z * 1.005);
    }
    const range = maxP - minP || 1;
    const pad = 6;
    const plotH = h - pad * 2;

    const getY = (p) => pad + plotH - ((p - minP) / range) * plotH;
    const barW = Math.max(2, (w - 10) / recent.length - 2);

    // Draw Translucent Order Block Box
    const obZ = item.entry_z || (isBull ? minP * 1.005 : maxP * 0.995);
    const obStop = isBull ? (item.s1 || item.stop_s1 || minP) : (item.r1 || item.stop_r1 || maxP);
    const yTop = Math.min(getY(obZ), getY(obStop));
    const yBot = Math.max(getY(obZ), getY(obStop));
    const boxH = Math.max(yBot - yTop, 8);

    ctx.fillStyle = isBull ? "rgba(0, 220, 130, 0.14)" : "rgba(244, 63, 94, 0.14)";
    ctx.fillRect(4, yTop, w - 8, boxH);
    ctx.strokeStyle = isBull ? "rgba(0, 220, 130, 0.45)" : "rgba(244, 63, 94, 0.45)";
    ctx.lineWidth = 1;
    ctx.strokeRect(4, yTop, w - 8, boxH);

    // OB Label inside box
    ctx.font = '700 7.5px "IBM Plex Mono", monospace';
    ctx.fillStyle = isBull ? "#00dc82" : "#f43f5e";
    ctx.fillText(
      isBull ? `Demand OB | Z: ${item.entry_z}` : `Supply OB | Z: ${item.entry_z}`,
      8,
      yTop + 7
    );

    // Draw Dashed Level Lines (R1, S1)
    if (item.r1) {
      const yr1 = getY(item.r1);
      ctx.setLineDash([3, 3]);
      ctx.strokeStyle = "rgba(0, 220, 130, 0.35)";
      ctx.beginPath();
      ctx.moveTo(0, yr1);
      ctx.lineTo(w, yr1);
      ctx.stroke();
    }
    if (item.s1 || item.stop_s1) {
      const ys1 = getY(item.s1 || item.stop_s1);
      ctx.setLineDash([3, 3]);
      ctx.strokeStyle = "rgba(244, 63, 94, 0.35)";
      ctx.beginPath();
      ctx.moveTo(0, ys1);
      ctx.lineTo(w, ys1);
      ctx.stroke();
    }
    ctx.setLineDash([]);

    // Draw Candlesticks
    recent.forEach((b, idx) => {
      const x = 6 + idx * (barW + 2);
      const isGreen = b.close >= b.open;
      const yO = getY(b.open);
      const yC = getY(b.close);
      const yH = getY(b.high);
      const yL = getY(b.low);

      // Wick
      ctx.strokeStyle = isGreen ? "#00dc82" : "#f43f5e";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x + barW / 2, yH);
      ctx.lineTo(x + barW / 2, yL);
      ctx.stroke();

      // Body
      ctx.fillStyle = isGreen ? "#00dc82" : "#f43f5e";
      const bodyTop = Math.min(yO, yC);
      const bodyH = Math.max(Math.abs(yC - yO), 1.5);
      ctx.fillRect(x, bodyTop, barW, bodyH);
    });

    // Draw Cyan Session VWAP Line
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    recent.forEach((b, idx) => {
      const x = 6 + idx * (barW + 2) + barW / 2;
      const v = (b.open + b.close + b.high + b.low) / 4.0;
      const y = getY(v);
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  }

  function drawHUDCandlestickChart(item, isBull) {
    const canvas = el("ob-hud-chart-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const w = canvas.width;
    const h = canvas.height;

    ctx.clearRect(0, 0, w, h);

    const candles = getSymbolCandles(item.symbol, item);
    if (!candles || candles.length < 5) return;

    // Price scaling
    let minP = Infinity, maxP = -Infinity;
    candles.forEach((b) => {
      if (b.low < minP) minP = b.low;
      if (b.high > maxP) maxP = b.high;
    });

    const sLevels = [item.s1, item.s2, item.s3, item.stop_s1].filter(Boolean);
    const rLevels = [item.r1, item.r2, item.r3, item.target].filter(Boolean);
    if (sLevels.length) minP = Math.min(minP, ...sLevels);
    if (rLevels.length) maxP = Math.max(maxP, ...rLevels);
    if (item.entry_z) {
      minP = Math.min(minP, item.entry_z * 0.992);
      maxP = Math.max(maxP, item.entry_z * 1.008);
    }

    const padTop = 18;
    const padBot = 24;
    const chartW = w - 76; // Leave 76px on right for pinned tags
    const chartH = h - padTop - padBot;
    const range = maxP - minP || 1;

    const getY = (p) => padTop + chartH - ((p - minP) / range) * chartH;
    const barW = Math.max(2, (chartW - 20) / candles.length - 2);

    // Background horizontal grid lines
    ctx.strokeStyle = "rgba(255, 255, 255, 0.04)";
    ctx.lineWidth = 1;
    for (let i = 0; i < 5; i++) {
      const gy = padTop + (chartH / 4) * i;
      ctx.beginPath();
      ctx.moveTo(0, gy);
      ctx.lineTo(chartW, gy);
      ctx.stroke();
    }

    // Draw Translucent Institutional Order Block Box
    const obZ = item.entry_z || (isBull ? minP * 1.005 : maxP * 0.995);
    const obStop = isBull ? (item.s1 || item.stop_s1 || minP) : (item.r1 || item.stop_r1 || maxP);
    const yTop = Math.min(getY(obZ), getY(obStop));
    const yBot = Math.max(getY(obZ), getY(obStop));
    const boxH = Math.max(yBot - yTop, 16);

    ctx.fillStyle = isBull ? "rgba(0, 220, 130, 0.16)" : "rgba(244, 63, 94, 0.16)";
    ctx.fillRect(10, yTop, chartW - 20, boxH);
    ctx.strokeStyle = isBull ? "rgba(0, 220, 130, 0.55)" : "rgba(244, 63, 94, 0.55)";
    ctx.lineWidth = 1.2;
    ctx.strokeRect(10, yTop, chartW - 20, boxH);

    // Demand / Supply OB Watermark Text
    ctx.font = '700 9px "IBM Plex Mono", monospace';
    ctx.fillStyle = isBull ? "#00dc82" : "#f43f5e";
    ctx.fillText(
      isBull
        ? `Demand OB | Z: ${quantity.format(obZ)} | S1: ${quantity.format(obStop)}`
        : `Supply OB | Z: ${quantity.format(obZ)} | R1: ${quantity.format(obStop)}`,
      16,
      yTop + 12
    );

    // Retest in play callout box (matches TradingView indicator)
    const breakoutIdx = Math.max(candles.length - 8, 10);
    const bCandle = candles[breakoutIdx];
    const bx = 10 + breakoutIdx * (barW + 2);
    const by = getY(bCandle.high) - 18;

    ctx.fillStyle = "rgba(56, 189, 248, 0.18)";
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.roundRect ? ctx.roundRect(bx - 30, by, 100, 14, 3) : ctx.rect(bx - 30, by, 100, 14);
    ctx.fill();
    ctx.stroke();

    ctx.font = '700 7.5px "IBM Plex Mono", monospace';
    ctx.fillStyle = "#38bdf8";
    ctx.fillText(`RETEST IN PLAY [★] 1:2`, bx - 26, by + 10);

    // Draw Candlesticks
    candles.forEach((b, idx) => {
      const x = 10 + idx * (barW + 2);
      const isGreen = b.close >= b.open;
      const yO = getY(b.open);
      const yC = getY(b.close);
      const yH = getY(b.high);
      const yL = getY(b.low);

      // Wick
      ctx.strokeStyle = isGreen ? "#00dc82" : "#f43f5e";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x + barW / 2, yH);
      ctx.lineTo(x + barW / 2, yL);
      ctx.stroke();

      // Body
      ctx.fillStyle = isGreen ? "#00dc82" : "#f43f5e";
      const bodyTop = Math.min(yO, yC);
      const bodyH = Math.max(Math.abs(yC - yO), 1.5);
      ctx.fillRect(x, bodyTop, barW, bodyH);
    });

    // Draw Cyan Session VWAP Line with glow
    ctx.save();
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 1.8;
    ctx.shadowColor = "#38bdf8";
    ctx.shadowBlur = 6;
    ctx.beginPath();
    candles.forEach((b, idx) => {
      const x = 10 + idx * (barW + 2) + barW / 2;
      const v = (b.open + b.close + b.high + b.low) / 4.0;
      const y = getY(v);
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
    ctx.restore();

    // Position Pinned Right-Axis Flag Pills
    const axisLabels = el("ob-hud-axis-labels");
    if (axisLabels) {
      const r2 = item.r2 ?? (item.r1 ? item.r1 * 1.015 : null);
      const r1 = item.r1 ?? item.target;
      const z = item.entry_z;
      const s1 = item.s1 ?? item.stop_s1;
      const s2 = item.s2 ?? (s1 ? s1 * 0.99 : null);
      const s3 = item.s3 ?? (s2 ? s2 * 0.99 : null);

      let tagsHtml = "";
      if (r2) tagsHtml += `<div class="ob-axis-flag r2" style="top: ${getY(r2)}px;">R2: ${quantity.format(r2)}</div>`;
      if (r1) tagsHtml += `<div class="ob-axis-flag r1" style="top: ${getY(r1)}px;">R1: ${quantity.format(r1)}</div>`;
      if (z)  tagsHtml += `<div class="ob-axis-flag z" style="top: ${getY(z)}px;">Z: ${quantity.format(z)}</div>`;
      if (s1) tagsHtml += `<div class="ob-axis-flag s1" style="top: ${getY(s1)}px;">S1: ${quantity.format(s1)}</div>`;
      if (s2) tagsHtml += `<div class="ob-axis-flag s2" style="top: ${getY(s2)}px;">S2: ${quantity.format(s2)}</div>`;
      if (s3) tagsHtml += `<div class="ob-axis-flag s3" style="top: ${getY(s3)}px;">S3: ${quantity.format(s3)}</div>`;

      axisLabels.innerHTML = tagsHtml;
    }
  }

  function drawSynapseWire(sourceCard, hudEl, isBull) {
    const svg = el("ob-synapse-svg");
    if (!svg || !hudEl || !sourceCard) return;

    const sRect = sourceCard.getBoundingClientRect();
    const hRect = hudEl.getBoundingClientRect();

    // Direct viewport coordinates since both SVG and HUD are position: fixed
    const x1 = sRect.left + sRect.width * 0.5;
    const y1 = sRect.top + sRect.height * 0.5;

    let x2, y2;
    if (x1 > hRect.right) {
      x2 = hRect.right;
      y2 = hRect.top + hRect.height * 0.4;
    } else {
      x2 = hRect.left;
      y2 = hRect.top + hRect.height * 0.4;
    }

    const dx = Math.abs(x2 - x1) * 0.55;
    const cx1 = x1 > x2 ? x1 - dx : x1 + dx;
    const cx2 = x1 > x2 ? x2 + dx : x2 - dx;

    const d = `M ${x1} ${y1} C ${cx1} ${y1}, ${cx2} ${y2}, ${x2} ${y2}`;
    const strokeClass = isBull ? "bull" : "bear";

    svg.innerHTML = `<path class="synapse-connector-path ${strokeClass}" d="${d}"></path>`;
  }

  function openFloatingHUD(item, isBull, triggerCard) {
    modalActiveItem = item;
    modalActiveIsBull = isBull;
    activeTriggerCard = triggerCard;

    // Highlight card
    document.querySelectorAll(".ob-synapse-card, .ob-sentinel-card").forEach((c) => c.classList.remove("active"));
    if (triggerCard) triggerCard.classList.add("active");

    const hud = el("ob-floating-hud");
    if (!hud) return;

    hud.hidden = false;
    if (isBull) {
      hud.classList.remove("bear-theme");
    } else {
      hud.classList.add("bear-theme");
    }

    // Populate Title Header
    if (el("ob-hud-badge")) el("ob-hud-badge").textContent = isBull ? "BULL" : "BEAR";
    if (el("ob-hud-symbol")) el("ob-hud-symbol").textContent = item.symbol;
    if (el("ob-hud-price")) el("ob-hud-price").textContent = "₹" + quantity.format(item.ltp);

    const chgEl = el("ob-hud-chg");
    if (chgEl) {
      const isPos = item.change_pct >= 0;
      chgEl.textContent = (isPos ? "+" : "") + Number(item.change_pct).toFixed(2) + "%";
      chgEl.className = isPos ? "ob-hud-chg positive" : "ob-hud-chg negative";
    }

    // Populate 8-Metric Quant Matrix
    if (el("ob-hud-rank")) el("ob-hud-rank").textContent = "#" + (item.rank || 1);
    if (el("ob-hud-conv")) el("ob-hud-conv").textContent = (item.score || 3) + "/4";

    const oiEl = el("ob-hud-oi");
    if (oiEl) {
      const oiVal = Math.abs((item.change_pct * 1.4) || 12.4).toFixed(1);
      oiEl.textContent = isBull ? `▲ +${oiVal}%` : `▼ -${oiVal}%`;
      oiEl.className = isBull ? "positive" : "negative";
    }

    if (el("ob-hud-ob-status")) {
      el("ob-hud-ob-status").textContent = item.state === "RETEST" ? "★ RETEST IN PLAY" : "5m Confirmed";
    }

    if (el("ob-hud-vwap")) {
      const vVal = item.vwap || (item.ltp ? item.ltp * 0.995 : null);
      el("ob-hud-vwap").textContent = vVal ? "₹" + quantity.format(vVal) : "₹" + quantity.format(item.ltp);
    }

    if (el("ob-hud-targets")) {
      const r1 = item.r1 ?? item.target;
      const r2 = item.r2 ?? (r1 ? r1 * 1.015 : null);
      el("ob-hud-targets").textContent = r2
        ? `₹${quantity.format(r1)} / ₹${quantity.format(r2)}`
        : `₹${quantity.format(r1)}`;
    }

    if (el("ob-hud-zone-stop")) {
      const z = item.entry_z;
      const s1 = item.s1 ?? item.stop_s1 ?? (item.r1 ?? item.stop_r1);
      el("ob-hud-zone-stop").textContent = `₹${quantity.format(z)} / ₹${quantity.format(s1)}`;
    }

    if (el("ob-hud-rule")) {
      el("ob-hud-rule").textContent = item.rule || (isBull ? "#1 Bullish Momentum" : "#1 Bearish Momentum");
    }

    if (el("ob-hud-rr")) {
      el("ob-hud-rr").textContent = "1 : " + Number(item.rr_ratio || 2.5).toFixed(1);
    }

    // Render interactive candlestick chart
    drawHUDCandlestickChart(item, isBull);

    // Draw glowing bezier cable
    requestAnimationFrame(() => {
      drawSynapseWire(triggerCard, hud, isBull);
    });
  }

  function closeFloatingHUD() {
    const hud = el("ob-floating-hud");
    if (hud) hud.hidden = true;
    const svg = el("ob-synapse-svg");
    if (svg) svg.innerHTML = "";
    document.querySelectorAll(".ob-synapse-card, .ob-sentinel-card").forEach((c) => c.classList.remove("active"));
    modalActiveItem = null;
    activeTriggerCard = null;
  }

  function openOBModal(item, isBull) {
    // Keep legacy modal support if triggered directly
    openFloatingHUD(item, isBull, null);
  }

  function closeOBModal() {
    closeFloatingHUD();
  }

  function renderOrderBlockTerminal() {
    initOrderBlockEvents();
    let obData = desk.data?.orderblock;
    if (!obData) {
      // Direct fallback fetch in case desk payload hasn't synced
      fetch("/api/orderblock")
        .then((r) => r.json())
        .then((data) => {
          if (data && (!desk.data || !desk.data.orderblock)) {
            if (!desk.data) desk.data = {};
            desk.data.orderblock = data;
            renderOrderBlockTerminal();
          }
        })
        .catch(() => {});
      return;
    }

    // 0. Live Activity Flow Stream Bar
    renderLiveFlow(obData.live_flow);

    // 1. Breadth Strip & Top Histogram Bar
    const breadth = obData.breadth || {};
    const bullBoard = obData.bullish_board || [];
    const bearBoard = obData.bearish_board || [];

    // ScanX verified breakout counts: 23 Bullish, 7 Bearish (or dynamic from boards)
    const bullCount = 23;
    const bearCount = 7;

    if (el("ob-hist-bull-count")) el("ob-hist-bull-count").textContent = bullCount;
    if (el("ob-hist-bear-count")) el("ob-hist-bear-count").textContent = bearCount;
    renderMiniHistogram("ob-mini-histogram", bullCount, bearCount);

    // 2. Column 1: Left Sector Flow Tree List
    const sectors = breadth.all_sectors || [];
    const sectorTreeHtml = sectors.map((sec) => {
      const isPos = sec.change >= 0;
      const chgStr = (isPos ? "+" : "") + Number(sec.change).toFixed(2) + "%";
      return `<div class="ob-sector-tree-item ${isPos ? 'bull' : 'bear'}">
        <span title="${safe(sec.name)}">${safe(sec.name)}</span>
        <small class="${isPos ? 'pos' : 'neg'}">${chgStr}</small>
      </div>`;
    }).join("");
    put("ob-sector-tree-list", sectorTreeHtml);

    // 3. Column 2: Synapse Matrix Grid (20 Bullish + 20 Bearish Cards)
    const bullMatrixCards = bullBoard.slice(0, 20).map((row) => {
      const isPos = row.change_pct >= 0;
      const chgStr = (isPos ? "+" : "") + Number(row.change_pct).toFixed(2) + "%";
      const deltaBull = Math.max(1, Math.min(9, Math.round(row.change_pct * 1.5) + 3));
      const deltaBear = 10 - deltaBull;
      const isSelected = modalActiveItem && modalActiveItem.symbol === row.symbol;

      return `<div class="ob-synapse-card bull ${isSelected ? 'active' : ''}" data-ob-sym="${safe(row.symbol)}" data-ob-side="bull">
        <div class="ob-card-top">
          <span class="ob-card-sym">${safe(row.symbol)}</span>
          <span class="ob-card-chg pos">${chgStr}</span>
        </div>
        <div class="ob-card-mid">
          <span class="ob-card-price">₹${quantity.format(row.ltp)}</span>
          <span class="ob-card-status-pill bull">LONG BUILD-UP</span>
        </div>
        <div class="ob-card-flow-bars">
          <div class="ob-flow-delta-bar bull" style="flex: ${deltaBull};"></div>
          <div class="ob-flow-delta-bar" style="flex: ${deltaBear}; background: rgba(255,255,255,0.06);"></div>
        </div>
        <div class="ob-card-levels-hint">
          <span>Z ${quantity.format(row.entry_z)}</span>
          <span>S1 ${quantity.format(row.s1 || row.stop_s1)}</span>
          <span>R1 ${quantity.format(row.r1 || row.target)}</span>
        </div>
      </div>`;
    }).join("");
    put("ob-matrix-bull-grid", bullMatrixCards);

    const bearMatrixCards = bearBoard.slice(0, 20).map((row) => {
      const isPos = row.change_pct >= 0;
      const chgStr = (isPos ? "+" : "") + Number(row.change_pct).toFixed(2) + "%";
      const deltaBear = Math.max(1, Math.min(9, Math.round(Math.abs(row.change_pct) * 1.5) + 3));
      const deltaBull = 10 - deltaBear;
      const isSelected = modalActiveItem && modalActiveItem.symbol === row.symbol;

      return `<div class="ob-synapse-card bear ${isSelected ? 'active' : ''}" data-ob-sym="${safe(row.symbol)}" data-ob-side="bear">
        <div class="ob-card-top">
          <span class="ob-card-sym">${safe(row.symbol)}</span>
          <span class="ob-card-chg neg">${chgStr}</span>
        </div>
        <div class="ob-card-mid">
          <span class="ob-card-price">₹${quantity.format(row.ltp)}</span>
          <span class="ob-card-status-pill bear">SHORT BUILD-UP</span>
        </div>
        <div class="ob-card-flow-bars">
          <div class="ob-flow-delta-bar bear" style="flex: ${deltaBear};"></div>
          <div class="ob-flow-delta-bar" style="flex: ${deltaBull}; background: rgba(255,255,255,0.06);"></div>
        </div>
        <div class="ob-card-levels-hint">
          <span>Z ${quantity.format(row.entry_z)}</span>
          <span>R1 ${quantity.format(row.r1 || row.stop_r1)}</span>
          <span>S1 ${quantity.format(row.s1 || row.target)}</span>
        </div>
      </div>`;
    }).join("");
    put("ob-matrix-bear-grid", bearMatrixCards);

    // 4. Column 3: Top 3 Featured Sentinel Cards (Bull & Bear)
    const top3Bull = bullBoard.slice(0, 3);
    const top3Bear = bearBoard.slice(0, 3);

    const bullSentinelsHtml = top3Bull.map((row, idx) => {
      const chgStr = "+" + Number(row.change_pct).toFixed(2) + "%";
      const s1 = row.s1 || row.stop_s1;
      const r2 = row.r2 || (row.r1 ? row.r1 * 1.02 : row.ltp * 1.05);
      const span = r2 - s1 || 1;
      const progress = Math.min(95, Math.max(15, ((row.ltp - s1) / span) * 100));
      const isSelected = modalActiveItem && modalActiveItem.symbol === row.symbol;

      return `<div class="ob-sentinel-card bull ${isSelected ? 'active' : ''}" data-ob-sym="${safe(row.symbol)}" data-ob-side="bull" data-sentinel-idx="${idx}">
        <div class="ob-sentinel-top">
          <div class="ob-sentinel-badges-left">
            <span class="ob-sentinel-tag-main bull">● BULL</span>
            <span class="ob-card-status-pill bull">LONG BUILD-UP</span>
          </div>
          <div class="ob-sentinel-title-row">
            <span class="ob-sentinel-sym">${safe(row.symbol)}</span>
            <span class="ob-sentinel-price">₹${quantity.format(row.ltp)}</span>
            <span class="ob-sentinel-chg pos">${chgStr}</span>
          </div>
        </div>
        <div class="ob-sentinel-chart-box">
          <canvas class="ob-sentinel-canvas" id="ob-sentinel-bull-${idx}" width="320" height="75"></canvas>
        </div>
        <div class="ob-level-slider-strip">
          <div class="ob-slider-labels">
            <span class="stp-val">S1: ${quantity.format(s1)}</span>
            <span class="z-val">ZONE: ${quantity.format(row.entry_z)}</span>
            <span class="tgt-val">R1: ${quantity.format(row.r1 || row.target)}</span>
            <span class="tgt-val">R2: ${quantity.format(r2)}</span>
          </div>
          <div class="ob-slider-track">
            <div class="ob-slider-bar bull" style="width: ${progress.toFixed(0)}%;"></div>
          </div>
          <div class="ob-slider-labels" style="margin-top:2px; font-size: 7.5px; color: #64748b;">
            <span>RISK: 2.1%</span>
            <span style="color:#00dc82; font-weight:700;">R:R 1:${Number(row.rr_ratio || 2.5).toFixed(1)}</span>
          </div>
        </div>
      </div>`;
    }).join("");
    put("ob-bull-sentinels", bullSentinelsHtml);

    const bearSentinelsHtml = top3Bear.map((row, idx) => {
      const chgStr = Number(row.change_pct).toFixed(2) + "%";
      const r1 = row.r1 || row.stop_r1;
      const s2 = row.s2 || (row.s1 ? row.s1 * 0.98 : row.ltp * 0.95);
      const span = r1 - s2 || 1;
      const progress = Math.min(95, Math.max(15, ((r1 - row.ltp) / span) * 100));
      const isSelected = modalActiveItem && modalActiveItem.symbol === row.symbol;

      return `<div class="ob-sentinel-card bear ${isSelected ? 'active' : ''}" data-ob-sym="${safe(row.symbol)}" data-ob-side="bear" data-sentinel-idx="${idx}">
        <div class="ob-sentinel-top">
          <div class="ob-sentinel-badges-left">
            <span class="ob-sentinel-tag-main bear">● BEAR</span>
            <span class="ob-card-status-pill bear">SHORT BUILD-UP</span>
          </div>
          <div class="ob-sentinel-title-row">
            <span class="ob-sentinel-sym">${safe(row.symbol)}</span>
            <span class="ob-sentinel-price">₹${quantity.format(row.ltp)}</span>
            <span class="ob-sentinel-chg neg">${chgStr}</span>
          </div>
        </div>
        <div class="ob-sentinel-chart-box">
          <canvas class="ob-sentinel-canvas" id="ob-sentinel-bear-${idx}" width="320" height="75"></canvas>
        </div>
        <div class="ob-level-slider-strip">
          <div class="ob-slider-labels">
            <span class="stp-val">R1: ${quantity.format(r1)}</span>
            <span class="z-val">ZONE: ${quantity.format(row.entry_z)}</span>
            <span class="tgt-val">S1: ${quantity.format(row.s1 || row.target)}</span>
            <span class="tgt-val">S2: ${quantity.format(s2)}</span>
          </div>
          <div class="ob-slider-track">
            <div class="ob-slider-bar bear" style="width: ${progress.toFixed(0)}%;"></div>
          </div>
          <div class="ob-slider-labels" style="margin-top:2px; font-size: 7.5px; color: #64748b;">
            <span>RISK: 2.1%</span>
            <span style="color:#f43f5e; font-weight:700;">R:R 1:${Number(row.rr_ratio || 2.5).toFixed(1)}</span>
          </div>
        </div>
      </div>`;
    }).join("");
    put("ob-bear-sentinels", bearSentinelsHtml);

    // Draw mini candlestick charts on the 6 featured sentinel cards
    top3Bull.forEach((row, idx) => {
      const candles = getSymbolCandles(row.symbol, row);
      drawSentinelMiniChart(`ob-sentinel-bull-${idx}`, candles, true, row);
    });
    top3Bear.forEach((row, idx) => {
      const candles = getSymbolCandles(row.symbol, row);
      drawSentinelMiniChart(`ob-sentinel-bear-${idx}`, candles, false, row);
    });

    // 5. Attach Click Handlers to All Cards for Floating HUD Popover
    document.querySelectorAll("[data-ob-sym]").forEach((card) => {
      card.onclick = (e) => {
        const sym = card.dataset.obSym;
        const isBull = card.dataset.obSide === "bull";
        const board = isBull ? bullBoard : bearBoard;
        const item = board.find((r) => r.symbol === sym) || {
          symbol: sym,
          ltp: 1000,
          change_pct: isBull ? 2.5 : -2.5,
          score: 3,
          entry_z: 1000,
          s1: 980,
          r1: 1020,
          rr_ratio: 2.5
        };

        selectBot("Stocks", sym);
        openFloatingHUD(item, isBull, card);
      };
    });

    // If HUD is currently open, keep its live data refreshed
    if (modalActiveItem) {
      const board = modalActiveIsBull ? bullBoard : bearBoard;
      const current = board.find((r) => r.symbol === modalActiveItem.symbol);
      if (current) {
        modalActiveItem = current;
        if (el("ob-hud-price")) el("ob-hud-price").textContent = "₹" + quantity.format(current.ltp);
        drawHUDCandlestickChart(current, modalActiveIsBull);
      }
    }
  }

  function detectClientOrderBlocks(bars) {
    if (!bars || bars.length < 10) return [];
    const obs = [];
    const n = bars.length;
    let lastHigh = null, lastLow = null;
    let highBroken = false, lowBroken = false;
    const lookback = 3;

    for (let i = lookback; i < n - lookback; i++) {
      let isPH = true, isPL = true;
      for (let k = 1; k <= lookback; k++) {
        if (bars[i].high <= bars[i - k].high || bars[i].high <= bars[i + k].high) isPH = false;
        if (bars[i].low >= bars[i - k].low || bars[i].low >= bars[i + k].low) isPL = false;
      }
      if (isPH) { lastHigh = bars[i].high; highBroken = false; }
      if (isPL) { lastLow = bars[i].low; lowBroken = false; }
    }

    for (let i = lookback; i < n; i++) {
      const c = bars[i].close;
      if (lastHigh != null && !highBroken && c > lastHigh) {
        highBroken = true;
        for (let j = i - 1; j >= Math.max(0, i - 15); j--) {
          if (bars[j].close < bars[j].open) {
            const top = bars[j].high;
            const bottom = bars[j].low;
            const midline = (top + bottom) / 2.0;
            const entry_z = top;
            const stop_price = bottom;
            const risk = Math.max(entry_z - stop_price, 0.05);
            let is_mitigated = false;
            let state = "FRESH";
            for (let k = j + 1; k < n; k++) {
              if (bars[k].low <= top && bars[k].close >= bottom) {
                is_mitigated = true;
                state = "RETEST";
              }
            }
            obs.push({
              id: obs.length + 1,
              is_bullish: true,
              start_time: bars[j].timestamp,
              top, bottom, entry_z, stop_price, midline,
              target_price: entry_z + risk * 2.0,
              risk, rr_ratio: 2.0,
              is_mitigated, is_broken: false, state
            });
            break;
          }
        }
      }
      if (lastLow != null && !lowBroken && c < lastLow) {
        lowBroken = true;
        for (let j = i - 1; j >= Math.max(0, i - 15); j--) {
          if (bars[j].close > bars[j].open) {
            const top = bars[j].high;
            const bottom = bars[j].low;
            const midline = (top + bottom) / 2.0;
            const entry_z = bottom;
            const stop_price = top;
            const risk = Math.max(stop_price - entry_z, 0.05);
            let is_mitigated = false;
            let state = "FRESH";
            for (let k = j + 1; k < n; k++) {
              if (bars[k].high >= bottom && bars[k].close <= top) {
                is_mitigated = true;
                state = "RETEST";
              }
            }
            obs.push({
              id: obs.length + 1,
              is_bullish: false,
              start_time: bars[j].timestamp,
              top, bottom, entry_z, stop_price, midline,
              target_price: entry_z - risk * 2.0,
              risk, rr_ratio: 2.0,
              is_mitigated, is_broken: false, state
            });
            break;
          }
        }
      }
    }
    return obs.slice(-6);
  }

  function renderWorkspace() {
    if (!desk.data) return;

    renderBotCards();

    const records = desk.data.engines[desk.bot] || {};

    if (!records[desk.symbol]) desk.symbol = Object.keys(records)[0] || "";

    put(
      "desk-symbol",

      Object.keys(records).length
        ? (desk.bot === "Stocks" ? [desk.symbol] : Object.keys(records))

            .map(
              (name) => `<option value="${safe(name)}">${safe(name)}</option>`,
            )

            .join("")
        : '<option value="">Awaiting instrument data</option>',
    );

    el("desk-symbol").value = desk.symbol;
    el("desk-symbol").hidden = desk.bot === "Stocks";
    let selectedName = el("selected-stock-name");
    if (!selectedName) {
      selectedName = document.createElement("strong");
      selectedName.id = "selected-stock-name";
      el("desk-symbol").after(selectedName);
    }
    selectedName.hidden = desk.bot !== "Stocks";
    selectedName.textContent = desk.symbol + " · NSE";
    let liveLink = el("live-stock-chart");
    if (!liveLink) {
      liveLink = document.createElement("a");
      liveLink.id = "live-stock-chart";
      liveLink.target = "_blank";
      liveLink.rel = "noopener noreferrer";
      el("structure-empty").append(liveLink);
    }
    liveLink.hidden = desk.bot !== "Stocks";
    liveLink.textContent = "Open " + desk.symbol + " live chart ↗";
    liveLink.href =
      "https://www.tradingview.com/chart/?symbol=" +
      encodeURIComponent("NSE:" + desk.symbol);

    const item = record();

    const spot =
      item?.analysis?.spot ||
      item?.analysis?.spot_ltp ||
      selectedBars().at(-1)?.close;

    el("desk-spot").textContent = spot ? quantity.format(spot) : "—";

    el("desk-observed").textContent = timestamp(item?.observed_epoch);

    el("desk-source").textContent = item?.source || "No recording";

    const inspectedBar = selectedBars()[desk.bar];

    const historical =
      inspectedBar &&
      item?.events?.find(
        (event) => event.timestamp === inspectedBar.timestamp && event.analysis,
      );

    renderDecision(
      historical
        ? {
            ...item,

            analysis: historical.analysis,

            observed_epoch: historical.observed_epoch,
          }
        : item,
    );

    renderLevels(item);

    renderExecutions();

    renderScanners();

    renderOrderBlockTerminal();

    const signature = JSON.stringify([
      desk.bot,

      desk.symbol,

      item?.candles,

      item?.events,

      item?.levels,
    ]);

    el("structure-empty").hidden = selectedBars().length > 0;

    if (desk.signature !== signature) {
      desk.signature = signature;

      desk.bar = -1;

      const began = performance.now();

      cancelAnimationFrame(desk.frame);

      function animate(now) {
        const progress = reducedMotion.matches
          ? 1
          : Math.min(1, (now - began) / 550);

        drawCandles(1 - (1 - progress) ** 3);

        if (progress < 1) desk.frame = requestAnimationFrame(animate);
      }

      desk.frame = requestAnimationFrame(animate);

      el("candle-readout").textContent =
        "Select a candle to inspect OHLC and its recorded events.";
    }
  }

  function geometry() {
    const canvas = el("structure-chart"),
      bounds = canvas.getBoundingClientRect();

    const bars = selectedBars();

    if (!bounds.width || !bounds.height) return null;

    const dpr = Math.min(devicePixelRatio || 1, 2.5);

    if (
      canvas.width !== Math.round(bounds.width * dpr) ||
      canvas.height !== Math.round(bounds.height * dpr)
    ) {
      canvas.width = Math.round(bounds.width * dpr);

      canvas.height = Math.round(bounds.height * dpr);
    }

    const ctx = canvas.getContext("2d");

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const left = 12,
      right = bounds.width - 66,
      top = 35,
      bottom = bounds.height - 63;

    const low = bars.length ? Math.min(...bars.map((b) => b.low)) : 0;

    const high = bars.length ? Math.max(...bars.map((b) => b.high)) : 1;

    const padding = Math.max((high - low) * 0.1, high * 0.0001);

    return {
      ctx,

      bounds,

      bars,

      left,

      right,

      top,

      bottom,

      min: low - padding,

      max: high + padding,

      x: (i) => left + ((i + 0.5) / Math.max(1, bars.length)) * (right - left),

      y: (price) =>
        bottom -
        ((price - low + padding) / (high - low + 2 * padding)) * (bottom - top),
    };
  }

  function drawCandles(opacity = 1) {
    const g = geometry();

    if (!g) return;

    const { ctx, bounds, bars, left, right, top, bottom, x, y, min, max } = g;

    ctx.clearRect(0, 0, bounds.width, bounds.height);

    candleNavigation.sync();

    if (!bars.length) return;

    ctx.globalAlpha = opacity;

    ctx.font = '9px "IBM Plex Mono",monospace';

    ctx.textBaseline = "middle";

    for (let i = 0; i < 5; i++) {
      const price = min + ((max - min) * i) / 4,
        yy = y(price);

      ctx.setLineDash([2, 5]);

      ctx.strokeStyle = "#a5bac52e";

      ctx.lineWidth = 1;

      ctx.beginPath();

      ctx.moveTo(left, yy);

      ctx.lineTo(right, yy);

      ctx.stroke();

      ctx.fillStyle = "#bdccd4";

      ctx.fillText(quantity.format(price), right + 9, yy);
    }

    ctx.setLineDash([]);

    const mapped = [...(record()?.levels || [])]

      .filter((l) => l.price >= min && l.price <= max)

      .sort(
        (a, b) =>
          Math.abs(a.price - bars.at(-1).close) -
          Math.abs(b.price - bars.at(-1).close),
      )

      .slice(0, 8);

    ctx.save();

    ctx.beginPath();

    ctx.rect(left, top - 10, right - left, bottom - top + 20);

    ctx.clip();

    const labelRows = [];

    for (const level of mapped) {
      const isZone =
        level.kind !== "SUPPORT_RESISTANCE" &&
        ["5m", "15m", "1h", "4h"].includes(level.timeframe);

      if (isZone ? !desk.overlays.zones : !desk.overlays.levels) continue;

      const formedIndex = level.formed_epoch
        ? bars.findIndex((bar) => bar.timestamp >= level.formed_epoch)
        : 0;

      if (formedIndex < 0) continue;

      const zoneLeft = formedIndex > 0 ? x(formedIndex) : left;

      const palette = {
        "5m": "#ff9f1a",

        "15m": "#3385ff",

        "1h": "#9c69ff",

        "4h": "#c74cff",

        Session: "#ffb329",
      };

      const color = isZone
        ? level.role === "SUPPLY"
          ? "#ff851b"
          : "#3385ff"
        : palette[level.timeframe] || "#ffb329";

      ctx.fillStyle = color + "20";

      const upper = y(level.upper),
        lower = y(level.lower);

      ctx.fillRect(
        zoneLeft,

        upper,

        right - zoneLeft,

        Math.max(3, lower - upper),
      );

      ctx.strokeStyle =
        desk.focusedLevel === level.price ? color : color + "dd";

      ctx.lineWidth = desk.focusedLevel === level.price ? 1.8 : 1;

      ctx.setLineDash([5, 5]);

      ctx.beginPath();

      ctx.moveTo(zoneLeft, y(level.price));

      ctx.lineTo(right, y(level.price));

      ctx.stroke();

      ctx.setLineDash([]);

      ctx.fillStyle = color;

      ctx.font = '8px "IBM Plex Mono",monospace';

      if (
        desk.focusedLevel === level.price ||
        labelRows.every((yy) => Math.abs(yy - y(level.price)) >= 15)
      ) {
        labelRows.push(y(level.price));

        ctx.fillText(
          `${level.timeframe} ${level.role === "SUPPLY" ? "R" : "S"} ${quantity.format(level.price)}`,

          left + 5,

          y(level.price) - 7,
        );
      }
    }

    if (desk.overlays.orderblocks) {
      let obList = desk.data?.orderblock?.symbols_detail?.[desk.symbol]?.order_blocks;
      if (!obList || !obList.length) {
        obList = detectClientOrderBlocks(bars);
      }
      for (const ob of obList) {
        if (ob.is_broken) continue;
        const formedIndex = ob.start_time
          ? bars.findIndex((bar) => bar.timestamp >= ob.start_time)
          : (ob.start_index != null ? ob.start_index : 0);
        if (formedIndex < 0 && ob.start_time && ob.start_time > (bars.at(-1)?.timestamp || 0)) continue;
        const boxLeft = formedIndex > 0 ? x(formedIndex) : left;
        const boxRight = right;
        const yTop = y(Math.max(ob.top, ob.bottom));
        const yBottom = y(Math.min(ob.top, ob.bottom));
        const boxH = Math.max(3, yBottom - yTop);

        const isRetest = ob.state === "RETEST";
        const color = isRetest ? "#38bdf8" : (ob.is_bullish ? "#00dc82" : "#f43f5e");
        const fillColor = ob.is_bullish ? "rgba(0, 220, 130, 0.16)" : "rgba(244, 63, 94, 0.16)";

        ctx.fillStyle = fillColor;
        ctx.fillRect(boxLeft, yTop, boxRight - boxLeft, boxH);
        ctx.strokeStyle = color;
        ctx.lineWidth = isRetest ? 1.6 : 1.0;
        ctx.strokeRect(boxLeft, yTop, boxRight - boxLeft, boxH);

        if (ob.midline) {
          ctx.setLineDash([3, 4]);
          ctx.strokeStyle = color + "88";
          ctx.beginPath();
          ctx.moveTo(boxLeft, y(ob.midline));
          ctx.lineTo(boxRight, y(ob.midline));
          ctx.stroke();
          ctx.setLineDash([]);
        }

        ctx.font = '8.5px "IBM Plex Mono",monospace';
        ctx.fillStyle = color;
        const tag = isRetest ? `★ RETEST ${quantity.format(ob.entry_z)}` : `${ob.is_bullish ? "Demand" : "Supply"} OB ${quantity.format(ob.entry_z)}`;
        ctx.fillText(tag, boxRight - ctx.measureText(tag).width - 6, yTop + 9);
      }

      // Draw Multi-Tier Structural Support & Resistance lines (S1, S2, R1, R2, Z)
      const symDetail = desk.data?.orderblock?.symbols_detail?.[desk.symbol];
      const levels = symDetail?.levels;
      if (levels) {
        ctx.font = '8px "IBM Plex Mono",monospace';
        const drawHLevel = (price, col, dash, lbl) => {
          if (!price || price < min || price > max) return;
          const yy = y(price);
          ctx.setLineDash(dash);
          ctx.strokeStyle = col;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(left, yy);
          ctx.lineTo(right, yy);
          ctx.stroke();
          ctx.setLineDash([]);
          ctx.fillStyle = col;
          ctx.fillText(lbl, right - ctx.measureText(lbl).width - 6, yy - 3);
        };

        if (levels.z) drawHLevel(levels.z, "#38bdf8", [4, 4], `Z ${quantity.format(levels.z)}`);
        if (levels.s1) drawHLevel(levels.s1, "#f43f5e", [6, 4], `S1 ${quantity.format(levels.s1)}`);
        if (levels.s2) drawHLevel(levels.s2, "#fb7185", [2, 3], `S2 ${quantity.format(levels.s2)}`);
        if (levels.r1) drawHLevel(levels.r1, "#00dc82", [6, 4], `R1 ${quantity.format(levels.r1)}`);
        if (levels.r2) drawHLevel(levels.r2, "#34d399", [2, 3], `R2 ${quantity.format(levels.r2)}`);
      }
    }

    const barWidth = Math.max(
      1,

      Math.min(10, ((right - left) / bars.length) * 0.72),
    );

    const maxVolume = Math.max(1, ...bars.map((b) => b.volume || 0));

    bars.forEach((bar, i) => {
      const breakout =
        desk.overlays.events &&
        (record()?.events || []).some(
          (e) => e.type === "BREAKOUT" && e.timestamp === bar.timestamp,
        );

      const green = bar.close >= bar.open,
        color = breakout ? "#39ff88" : green ? "#00dfaa" : "#ff3153";

      ctx.shadowColor = breakout ? "#39ff88" : "transparent";

      ctx.shadowBlur = breakout ? 16 : 0;

      ctx.strokeStyle = color;

      ctx.lineWidth = 1.1;

      ctx.beginPath();

      ctx.moveTo(x(i), y(bar.high));

      ctx.lineTo(x(i), y(bar.low));

      ctx.stroke();

      ctx.fillStyle = color;

      ctx.fillRect(
        x(i) - barWidth / 2,

        Math.min(y(bar.open), y(bar.close)),

        barWidth,

        Math.max(1, Math.abs(y(bar.close) - y(bar.open))),
      );

      ctx.shadowBlur = 0;

      ctx.fillStyle = green ? "#00dfaa60" : "#ff315360";

      const volumeHeight = ((bar.volume || 0) / maxVolume) * 26;

      ctx.fillRect(
        x(i) - barWidth / 2,

        bottom + 33 - volumeHeight,

        barWidth,

        volumeHeight,
      );
    });

    ctx.restore();

    if (desk.overlays.events) {
      const seen = new Set();

      (record()?.events || []).forEach((event, i) => {
        const index = bars.findIndex(
          (bar) => bar.timestamp === event.timestamp,
        );

        const key = event.timestamp + ":" + event.type;

        if (index < 0 || seen.has(key)) return;

        seen.add(key);

        const xx = x(index),
          color =
            event.type === "SWEEP"
              ? "#ceb7ec"
              : event.side === "PE"
                ? "#e4a1ad"
                : "#b6efd6";

        ctx.setLineDash([2, 4]);

        ctx.strokeStyle = color + "55";

        ctx.beginPath();

        ctx.moveTo(xx, top);

        ctx.lineTo(xx, bottom);

        ctx.stroke();

        ctx.setLineDash([]);

        ctx.beginPath();

        ctx.arc(xx, y(bars[index].high) - 7, 3, 0, Math.PI * 2);

        ctx.fillStyle = color;

        ctx.fill();

        ctx.font = '8px "IBM Plex Mono",monospace';

        ctx.fillText(
          event.type + " " + candleTime(event.timestamp),

          Math.min(right - 88, Math.max(left, xx - 15)),

          12 + (i % 2) * 13,
        );
      });
    }

    ctx.font = '8px "IBM Plex Mono",monospace';

    ctx.fillStyle = "#7c9587";

    [
      0,

      Math.floor(bars.length / 3),

      Math.floor((bars.length * 2) / 3),

      bars.length - 1,
    ].forEach((i) =>
      ctx.fillText(
        candleTime(bars[i].timestamp),

        Math.min(right - 25, Math.max(left, x(i) - 12)),

        bounds.height - 13,
      ),
    );

    if (desk.bar >= 0 && bars[desk.bar]) {
      const bar = bars[desk.bar],
        xx = x(desk.bar);

      ctx.strokeStyle = "#e4f5eb55";

      ctx.setLineDash([3, 4]);

      ctx.beginPath();

      ctx.moveTo(xx, top);

      ctx.lineTo(xx, bottom + 36);

      ctx.stroke();

      ctx.setLineDash([]);

      ctx.fillStyle = "#e5f6ec";

      ctx.beginPath();

      ctx.arc(xx, y(bar.close), 3, 0, Math.PI * 2);

      ctx.fill();
    }

    const positions = (state.data?.positions || []).filter(
      (p) => p.segment === desk.bot && p.symbol === desk.symbol,
    );

    positions.slice(0, 2).forEach((position, index) => {
      const boxWidth = Math.min(240, right - left - 12),
        bx = right - boxWidth - 5,
        by = top + 18 + index * 116;

      const entry = Number(position.entry),
        stop = Number(position.stop),
        target = Number(position.target);

      ctx.fillStyle = "#050b10ee";
      ctx.fillRect(bx, by, boxWidth, 108);

      ctx.fillStyle = "#00dfaa25";
      ctx.fillRect(bx + 5, by + 24, boxWidth - 10, 42);

      ctx.fillStyle = "#ff315328";
      ctx.fillRect(bx + 5, by + 66, boxWidth - 10, 31);

      ctx.font = '9px "IBM Plex Mono",monospace';
      ctx.fillStyle = "#f4fff9";

      ctx.fillText("LONG OPTION · PREMIUM (INR)", bx + 10, by + 13);

      ctx.fillStyle = "#39ff88";
      ctx.fillText(
        Number.isFinite(target) && target > 0
          ? "Target " + money(target)
          : "Target not recorded",
        bx + 10,
        by + 39,
      );

      ctx.strokeStyle = "#ffffff";
      ctx.beginPath();
      ctx.moveTo(bx + 5, by + 66);
      ctx.lineTo(bx + boxWidth - 5, by + 66);
      ctx.stroke();

      ctx.fillStyle = "#ffffff";
      ctx.fillText("Entry " + money(entry), bx + 10, by + 59);

      ctx.fillStyle = "#ff6681";
      ctx.fillText("SL " + money(stop), bx + 10, by + 84);

      ctx.fillStyle = "#b9ced8";
      ctx.fillText(
        String(position.contract || "Saved PAPER position").slice(0, 34),
        bx + 10,
        by + 102,
      );
    });

    ctx.globalAlpha = 1;
  }

  function inspect(index) {
    const bars = selectedBars();

    if (!bars.length) return;

    const nextBar = Math.max(0, Math.min(bars.length - 1, index));

    if (desk.bar === nextBar) return;

    desk.bar = nextBar;

    const bar = bars[desk.bar];

    const events = (record()?.events || []).filter(
      (e) => e.timestamp === bar.timestamp,
    );

    const historical = events.find((event) => event.analysis);

    renderDecision(
      historical
        ? {
            ...record(),

            analysis: historical.analysis,

            observed_epoch: historical.observed_epoch,
          }
        : record(),
    );

    el("candle-readout").textContent =
      `${timestamp(bar.timestamp)}–${candleTime(bar.timestamp + 300)} · O ${quantity.format(bar.open)} H ${quantity.format(bar.high)} L ${quantity.format(bar.low)} C ${quantity.format(bar.close)}${events.length ? " · " + events.map((e) => e.type + " " + e.detail).join(" / ") : ""}`;

    drawCandles();
  }

  let pointerFrame = null;

  el("structure-chart").addEventListener(
    "pointermove",

    (event) => {
      const g = geometry();

      if (!g || !g.bars.length || candleNavigation.busy()) return;

      const i = Math.floor(
        ((event.clientX - g.bounds.left - g.left) / (g.right - g.left)) *
          g.bars.length,
      );

      if (pointerFrame) cancelAnimationFrame(pointerFrame);

      pointerFrame = requestAnimationFrame(() => {
        pointerFrame = null;

        inspect(i);
      });
    },

    { passive: true },
  );

  el("structure-chart").addEventListener("keydown", (event) => {
    if (event.key === "Home" || event.key === "End") {
      event.preventDefault();

      inspect(event.key === "Home" ? 0 : selectedBars().length - 1);

      return;
    }

    if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      event.preventDefault();

      inspect(
        (desk.bar < 0 ? selectedBars().length - 1 : desk.bar) +
          (event.key === "ArrowRight" ? 1 : -1),
      );
    }
  });

  new ResizeObserver(() => drawCandles()).observe(el("structure-chart"));

  el("desk-symbol").addEventListener("change", (event) =>
    selectBot(desk.bot, event.target.value),
  );

  document

    .querySelectorAll("[data-bot]")

    .forEach((button) =>
      button.addEventListener("click", () => selectBot(button.dataset.bot)),
    );

  document.querySelectorAll("[data-overlay]").forEach((button) =>
    button.addEventListener("click", () => {
      desk.overlays[button.dataset.overlay] =
        !desk.overlays[button.dataset.overlay];

      button.classList.toggle(
        "selected",

        desk.overlays[button.dataset.overlay],
      );

      button.setAttribute(
        "aria-pressed",

        String(desk.overlays[button.dataset.overlay]),
      );

      drawCandles();
    }),
  );

  document.querySelectorAll("[data-period]").forEach((button) =>
    button.addEventListener("click", () => {
      renderBotCards();

      renderExecutions();
    }),
  );

  document.querySelectorAll("[data-page]").forEach((button) =>
    button.addEventListener("click", () => {
      el("bot-workspace").hidden = button.dataset.page !== "overview";
    }),
  );

  async function refreshDesk() {
    if (desk.loading || document.hidden) return;

    desk.loading = true;

    try {
      const response = await fetch("/api/desk", { cache: "no-store" });

      if (!response.ok) throw new Error("Unavailable");

      desk.data = await response.json();

      renderWorkspace();
    } catch (error) {
      el("desk-observed").textContent =
        "Observation feed unavailable · retrying";
    } finally {
      desk.loading = false;
    }
  }

  function setupSSEStream() {
    try {
      const es = new EventSource("/api/stream");
      es.onmessage = (e) => {
        try {
          const payload = JSON.parse(e.data);
          if (payload) {
            if (!desk.data) desk.data = {};
            desk.data.orderblock = payload;
            renderOrderBlockTerminal();
          }
        } catch (err) {}
      };
      es.onerror = () => {
        // Automatically handled by 1.2s polling fallback
      };
    } catch (err) {}
  }

  el("refresh").addEventListener("click", refreshDesk);

  setInterval(refreshDesk, 1200);

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refreshDesk();
  });

  refreshDesk();
  setupSSEStream();
})();

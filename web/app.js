const state = {
  csrf: "",
  scanRoots: [],
  system: null,
  systemPanel: "cpu",
  tradingPanel: "daily-plan",
  tradingPlanView: "day",
  settings: null,
  levels: [],
  dailyPlans: {},
  trades: [],
  cashFlows: [],
  currentCapital: 0,
  historyPage: 1,
  historyPageSize: 10,
  reportMonth: new Date(new Date().getFullYear(), new Date().getMonth(), 1),
  planMonth: new Date(new Date().getFullYear(), new Date().getMonth(), 1),
  selectedPlanDate: null,
  dailyTradingPlanDate: null,
  marketView: "news",
  newsMarket: "all",
  newsSource: "all",
  newsSentiment: "all",
  newsSort: "latest",
  newsLanguage: "en",
  savedNews: [],
  marketNews: [],
  marketSources: {},
  economicEvents: [],
  economicCalendarStatus: {},
  calendarPeriod: "today",
  calendarCountry: "United States",
  nextEconomicEvent: null,
};
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const labels = {
  status: {
    draft: "Bản nháp",
    waiting: "Đang chờ",
    active: "Đã kích hoạt",
    completed: "Hoàn thành",
    cancelled: "Đã hủy",
  },
  direction: { buy: "Buy", sell: "Sell", both: "Hai chiều", wait: "Chờ" },
  trend: {
    bullish: "Tăng",
    bearish: "Giảm",
    sideways: "Sideway",
    unclear: "Chưa rõ",
  },
};

function escapeHtml(value) {
  return String(value ?? "").replace(
    /[&<>'"]/g,
    (char) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" })[
        char
      ],
  );
}
function bytes(value) {
  if (!value) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(
    Math.floor(Math.log(value) / Math.log(1024)),
    units.length - 1,
  );
  return `${(value / 1024 ** index).toFixed(index > 1 ? 1 : 0)} ${units[index]}`;
}
function duration(seconds) {
  if (seconds == null) return "Không rõ";
  const days = Math.floor(seconds / 86400),
    hours = Math.floor((seconds % 86400) / 3600);
  return days ? `${days} ngày ${hours} giờ` : `${hours} giờ`;
}
function showToast(message, error = false) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.className = `toast${error ? " error" : ""}`;
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => toast.classList.add("hidden"), 3500);
}
async function api(path, options = {}) {
  const { retryCsrf = true, ...fetchOptions } = options,
    config = { ...fetchOptions, headers: { ...(fetchOptions.headers || {}) } },
    isWrite = config.method && config.method !== "GET";
  if (isWrite)
    config.headers["X-Dashboard-Token"] = state.csrf;
  if (config.body) config.headers["Content-Type"] = "application/json";
  const response = await fetch(path, config);
  let body = {};
  try {
    body = await response.json();
  } catch (_) {}
  if (response.status === 403 && isWrite && retryCsrf) {
    const freshConfig = await api("/api/config", { retryCsrf: false });
    state.csrf = freshConfig.csrf_token;
    return api(path, { ...options, retryCsrf: false });
  }
  if (!response.ok) throw new Error(body.error || `HTTP ${response.status}`);
  return body;
}

$$(".tab").forEach((button) =>
  button.addEventListener("click", () => {
    $$(".tab").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    $$(".tab-panel").forEach((item) => item.classList.remove("active"));
    $(`#${button.dataset.tab}Tab`).classList.add("active");
  }),
);
$$("[data-system-panel]").forEach((button) =>
  button.addEventListener("click", () => {
    state.systemPanel = button.dataset.systemPanel;
    $$("[data-system-panel]").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    renderSystemDetail();
  }),
);
$$("[data-trading-panel]").forEach((button) =>
  button.addEventListener("click", () => {
    state.tradingPanel = button.dataset.tradingPanel;
    $$("[data-trading-panel]").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    $$(".trading-panel").forEach((item) =>
      item.classList.toggle(
        "active",
        item.id === `${state.tradingPanel}TradingPanel`,
      ),
    );
    if (state.tradingPanel === "daily-plan")
      activateTradingPlanView(state.tradingPlanView);
  }),
);
function activateTradingPlanView(view) {
  state.tradingPlanView = view;
  $$("[data-trading-plan-view]").forEach((item) =>
    item.classList.toggle("active", item.dataset.tradingPlanView === view),
  );
  $$("[data-trading-plan-section]").forEach((item) => {
    const active = item.dataset.tradingPlanSection === view;
    item.classList.toggle("active", active);
    item.hidden = !active;
  });
  if (view === "day") renderDailyTradingPlan();
  else {
    renderLevels();
    renderDailyPlanCalendar();
  }
}
$$("[data-trading-plan-view]").forEach((button) =>
  button.addEventListener("click", () =>
    activateTradingPlanView(button.dataset.tradingPlanView),
  ),
);
$("#dailyTradingPlanDateInput").addEventListener("change", (event) => {
  state.dailyTradingPlanDate = event.target.value || localToday();
  renderDailyTradingPlan();
});

function metricCard(label, value, note, severity = "normal") {
  return `<div class="metric-card ${severity}"><div class="metric-label">${label}</div><div class="metric-value">${value}</div><div class="metric-note">${note}</div></div>`;
}
function renderSystem() {
  const data = state.system;
  $("#systemEmpty").classList.add("hidden");
  $("#systemResults").classList.remove("hidden");
  $("#metricCards").innerHTML = [
    metricCard(
      "CPU",
      data.cpu.percent == null ? "N/A" : `${data.cpu.percent}%`,
      `${data.host.cpu_count} core · Load ${data.cpu.load_average.join(" / ") || "N/A"}`,
      data.cpu.severity,
    ),
    metricCard(
      "RAM",
      `${data.memory.percent}%`,
      `${bytes(data.memory.used)} / ${bytes(data.memory.total)}`,
      data.memory.severity,
    ),
    metricCard(
      "Ổ đĩa",
      `${data.disk.percent}%`,
      `Còn ${bytes(data.disk.available)}`,
      data.disk.severity,
    ),
    metricCard(
      "Uptime",
      duration(data.host.uptime_seconds),
      `${escapeHtml(data.host.hostname)} · ${escapeHtml(data.host.release)}`,
      "normal",
    ),
  ].join("");
  const alerts = [];
  if (data.disk.severity !== "normal")
    alerts.push([
      data.disk.severity,
      `Ổ đĩa đã dùng ${data.disk.percent}%, chỉ còn ${bytes(data.disk.available)}.`,
    ]);
  if (data.memory.severity !== "normal")
    alerts.push([
      data.memory.severity,
      `RAM đang sử dụng ${data.memory.percent}%.`,
    ]);
  if (data.systemd.available && data.systemd.counts.failed)
    alerts.push([
      "danger",
      `${data.systemd.counts.failed} dịch vụ systemd đang lỗi.`,
    ]);
  $("#alerts").innerHTML = alerts
    .map(
      ([kind, text]) => `<div class="alert ${kind}">${escapeHtml(text)}</div>`,
    )
    .join("");
  $("#connectionBadge").textContent =
    `Đã kiểm tra ${new Date(data.checked_at).toLocaleTimeString("vi-VN")}`;
  $("#connectionBadge").className = "badge normal";
  renderSystemDetail();
}
function processTable(rows, sort) {
  return `<table><thead><tr><th>PID</th><th>Tiến trình</th><th>User</th><th>CPU</th><th>RAM</th><th>Dung lượng RAM</th><th>Thời gian</th></tr></thead><tbody>${rows.map((row) => `<tr><td>${row.pid}</td><td><code>${escapeHtml(row.command)}</code></td><td>${escapeHtml(row.user)}</td><td>${row.cpu_percent}%</td><td>${row.memory_percent}%</td><td>${bytes(row.memory_bytes)}</td><td>${escapeHtml(row.elapsed)}</td></tr>`).join("")}</tbody></table>`;
}
function renderSystemDetail() {
  const root = $("#systemDetail"),
    data = state.system;
  if (!data) return;
  if (state.systemPanel === "cpu") root.innerHTML = processTable(data.top_cpu);
  if (state.systemPanel === "memory")
    root.innerHTML = processTable(data.top_memory);
  if (state.systemPanel === "systemd") {
    if (!data.systemd.available)
      root.innerHTML = `<div class="empty-state">${escapeHtml(data.systemd.reason)}</div>`;
    else
      root.innerHTML = `<p class="muted">Active ${data.systemd.counts.active} · Inactive ${data.systemd.counts.inactive} · Failed ${data.systemd.counts.failed}</p><table><thead><tr><th>Dịch vụ</th><th>Trạng thái</th><th>Khởi động cùng máy</th><th>Mô tả</th></tr></thead><tbody>${data.systemd.services.map((item) => `<tr><td><code>${escapeHtml(item.name)}</code></td><td><span class="status-dot ${escapeHtml(item.active)}"></span>${escapeHtml(item.active)} / ${escapeHtml(item.sub)}</td><td>${escapeHtml(item.enabled)}</td><td>${escapeHtml(item.description)}</td></tr>`).join("")}</tbody></table>`;
  }
  if (state.systemPanel === "docker") {
    if (!data.docker.available)
      root.innerHTML = `<div class="empty-state">${escapeHtml(data.docker.reason)}</div>`;
    else
      root.innerHTML = `<p class="muted">Docker ${escapeHtml(data.docker.version)} · ${data.docker.counts.running}/${data.docker.counts.total} container đang chạy</p><table><thead><tr><th>Loại</th><th>Tổng</th><th>Đang dùng</th><th>Dung lượng</th><th>Có thể thu hồi</th></tr></thead><tbody>${data.docker.usage.map((item) => `<tr><td>${escapeHtml(item.Type)}</td><td>${escapeHtml(item.TotalCount)}</td><td>${escapeHtml(item.Active)}</td><td>${escapeHtml(item.Size)}</td><td>${escapeHtml(item.Reclaimable)}</td></tr>`).join("")}</tbody></table>`;
  }
  if (state.systemPanel === "directories") {
    root.innerHTML = `<div class="directory-toolbar"><select id="scanPath">${state.scanRoots.map((path) => `<option>${escapeHtml(path)}</option>`).join("")}</select><button id="scanBtn" class="button secondary">Phân tích dung lượng</button></div><div id="directoryResult" class="empty-state">Chọn phạm vi rồi bắt đầu phân tích. Thao tác có thể mất vài phút.</div>`;
    $("#scanBtn").addEventListener("click", scanDirectories);
  }
}
async function scanDirectories() {
  const button = $("#scanBtn"),
    path = $("#scanPath").value;
  button.disabled = true;
  button.textContent = "Đang quét…";
  try {
    const result = await api("/api/system/directories", {
      method: "POST",
      body: JSON.stringify({ path }),
    });
    $("#directoryResult").className = "";
    $("#directoryResult").innerHTML =
      `<p class="muted">Tổng cộng ${bytes(result.total)} trong ${escapeHtml(result.path)}</p><table><thead><tr><th>Thư mục</th><th>Dung lượng</th><th>Tỷ lệ</th></tr></thead><tbody>${result.entries.map((item) => `<tr><td><code>${escapeHtml(item.path)}</code></td><td>${bytes(item.size)}</td><td>${result.total ? ((item.size / result.total) * 100).toFixed(1) : 0}%</td></tr>`).join("")}</tbody></table>${result.partial_errors.length ? `<p class="muted">Một số đường dẫn không đọc được do giới hạn quyền.</p>` : ""}`;
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = "Phân tích dung lượng";
  }
}
$("#quickCheckBtn").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  button.textContent = "Đang đo CPU trong 30 giây…";
  try {
    state.system = await api("/api/system/quick", {
      method: "POST",
      body: "{}",
    });
    renderSystem();
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = "Kiểm tra ngay";
  }
});

function readNumber(id) {
  return parseNumberValue($(id).value);
}
function parseNumberValue(value) {
  const text = String(value ?? "").trim();
  if (!text) return null;
  const normalized = text.includes(",") && !text.includes(".")
    ? text.replace(",", ".")
    : text;
  const number = Number(normalized);
  return Number.isFinite(number) ? number : text;
}
function newId() {
  return globalThis.crypto?.randomUUID
    ? globalThis.crypto.randomUUID()
    : `id-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}
function money(value) {
  return value == null
    ? "—"
    : `${new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value)} $`;
}
function numberInput(field, value, extra = "") {
  return `<input data-field="${field}" type="number" min="0" step="any" value="${value ?? ""}" ${extra}>`;
}

function emptyPhase() {
  return {
    entry_start: "",
    entry_end: "",
    target_expect_from: null,
    target_expect_to: null,
    max_drawdown: null,
    max_position: null,
    strategy: "",
    instruments: {
      XAU: { size: 0.01, stop_loss_usd: null, take_profit_usd: null },
      NAS100: { size: 0.1, stop_loss_usd: null, take_profit_usd: null },
      SP500: { size: 0.1, stop_loss_usd: null, take_profit_usd: null },
    },
  };
}
function phaseForm(name, value = emptyPhase()) {
  return `<section class="phase-editor" data-phase="${name}">
    <h3>${name.toUpperCase()}</h3>
    <div class="phase-time"><label>Từ<input data-field="entry_start" type="time" value="${escapeHtml(value.entry_start || "")}"></label><label>Đến<input data-field="entry_end" type="time" value="${escapeHtml(value.entry_end || "")}"></label></div>
    <div class="phase-targets"><label>Target Expect From ($)<input data-field="target_expect_from" type="number" min="0" step="any" value="${value.target_expect_from ?? value.target_total ?? ""}"></label><label>Target Expect To ($)<input data-field="target_expect_to" type="number" min="0" step="any" value="${value.target_expect_to ?? value.target_total ?? ""}"></label><label>Max Drawdown ($)<input data-field="max_drawdown" type="number" min="0" step="any" value="${value.max_drawdown ?? ""}"></label><label>Max Position<input data-field="max_position" type="number" min="0" step="1" value="${value.max_position ?? ""}"></label></div>
    <label>Chiến lược<textarea data-field="strategy" rows="2">${escapeHtml(value.strategy || "")}</textarea></label>
    <div class="instrument-head"><span>Cặp</span><span>Size</span><span>SL $</span><span>TP $</span></div>
    ${["XAU", "NAS100", "SP500"]
      .map((symbol) => {
        const item =
          value.instruments?.[symbol] || emptyPhase().instruments[symbol];
        return `<div class="instrument-row" data-symbol="${symbol}"><b>${symbol === "SP500" ? "S&P500" : symbol}</b>${numberInput("size", item.size, "required")}${numberInput("stop_loss_usd", item.stop_loss_usd)}${numberInput("take_profit_usd", item.take_profit_usd)}</div>`;
      })
      .join("")}
  </section>`;
}
function phaseTime(value = {}) {
  return value.entry_start || value.entry_end
    ? `${escapeHtml(value.entry_start || "—")} – ${escapeHtml(value.entry_end || "—")}`
    : "—";
}
function targetExpect(value = {}) {
  const from = value.target_expect_from ?? value.target_total,
    to = value.target_expect_to ?? value.target_total;
  return from == null && to == null ? "—" : `${money(from)} – ${money(to)}`;
}
function phaseInfo(value = {}, name = "P") {
  const instruments = value.instruments || emptyPhase().instruments;
  const rows = ["XAU", "NAS100", "SP500"]
    .map((symbol) => {
      const item = instruments[symbol] || {};
      return `<div class="phase-info-instrument"><b>${symbol === "SP500" ? "S&P500" : symbol}</b><span>Size ${item.size ?? "—"}</span><span>SL ${money(item.stop_loss_usd)}</span><span>TP ${money(item.take_profit_usd)}</span></div>`;
    })
    .join("");
  return `<span class="phase-info" tabindex="0" aria-label="Xem chi tiết ${name}">ⓘ<span class="phase-tooltip" role="tooltip"><strong>${name} · ${phaseTime(value)}</strong><span>Target Expect: ${targetExpect(value)}</span><span>Max Drawdown: ${money(value.max_drawdown)}</span><span>Max Position: ${value.max_position ?? "—"}</span><span>Chiến lược: ${escapeHtml(value.strategy || "—")}</span><span class="phase-tooltip-title">Cấu hình sản phẩm</span>${rows}</span></span>`;
}

function tradingSession(now = new Date()) {
  const start = new Date(now);
  start.setHours(0, 0, 0, 0);
  const end = new Date(start);
  end.setDate(end.getDate() + 1);
  return { start, end, key: localDateValue(start) };
}

function tradingSessionForDate(dateValue) {
  const start = new Date(`${dateValue}T00:00`);
  const end = new Date(start);
  end.setDate(end.getDate() + 1);
  return { start, end, key: dateValue };
}

function selectedDailyTradingPlanDate() {
  return state.dailyTradingPlanDate || localToday();
}

function phaseWindow(sessionStart, phase) {
  if (!phase.entry_start || !phase.entry_end) return null;
  const atTime = (value) => {
    const [hours, minutes] = value.split(":").map(Number),
      date = new Date(sessionStart);
    date.setHours(hours, minutes, 0, 0);
    if (date < sessionStart) date.setDate(date.getDate() + 1);
    return date;
  };
  const start = atTime(phase.entry_start),
    end = atTime(phase.entry_end);
  if (end <= start) end.setDate(end.getDate() + 1);
  return { start, end };
}

function phaseTradePerformance(
  phase,
  window,
  now = new Date(),
  passTarget = null,
  options = {},
) {
  const { stopOnPass = true, stopAt = null } = options;
  if (!window)
    return {
      pnl: 0,
      peak: 0,
      trough: 0,
      trades: 0,
      entries: 0,
      passAt: null,
      riskFailedAt: null,
      effectiveEnd: null,
    };
  const endLimit = new Date(
    Math.min(window.end, now, stopAt ? new Date(stopAt) : window.end),
  );
  const trades = state.trades
    .filter((trade) => {
      if (trade.pnl == null || !trade.closed_at) return false;
      const closed = new Date(trade.closed_at);
      return closed > window.start && closed <= endLimit;
    })
    .sort((a, b) => a.closed_at.localeCompare(b.closed_at));
  let pnl = 0,
    peak = 0,
    trough = 0,
    processedTrades = 0,
    passAt = null,
    riskFailedAt = null;
  for (const trade of trades) {
    pnl += trade.pnl;
    peak = Math.max(peak, pnl);
    trough = Math.min(trough, pnl);
    processedTrades += 1;
    const closed = new Date(trade.closed_at);
    if (
      phase.max_drawdown != null &&
      trough <= -Number(phase.max_drawdown)
    ) {
      riskFailedAt = closed;
      break;
    }
    if (passAt == null && passTarget != null && peak >= Number(passTarget)) {
      passAt = closed;
      if (stopOnPass) break;
    }
  }
  const effectiveEnd = (stopOnPass && passAt) || riskFailedAt || endLimit;
  const entries = state.trades.filter((trade) => {
    if (!trade.opened_at) return false;
    const opened = new Date(trade.opened_at);
    return opened > window.start && opened <= effectiveEnd;
  }).length;
  return {
    pnl,
    peak,
    trough,
    trades: processedTrades,
    entries,
    passAt,
    riskFailedAt,
    effectiveEnd,
  };
}

function capitalAt(moment) {
  const initialCapital = Number(state.settings?.initial_cap || 0),
    closedPnl = state.trades
      .filter(
        (trade) =>
          trade.pnl != null &&
          trade.closed_at &&
          new Date(trade.closed_at) <= moment,
      )
      .reduce((sum, trade) => sum + trade.pnl, 0),
    cashFlow = state.cashFlows
      .filter((item) => new Date(item.occurred_at) <= moment)
      .reduce(
        (sum, item) =>
          sum + (item.direction === "deposit" ? item.amount : -item.amount),
        0,
      );
  return initialCapital + closedPnl + cashFlow;
}

function levelForCapital(orderedLevels, capital) {
  const eligible = orderedLevels.filter(
    (item) => Number(item.level.cap || 0) <= capital,
  );
  return eligible[eligible.length - 1] || orderedLevels[0];
}

function cumulativeRiskFailure(anchor, window, maxDrawdown, now = new Date()) {
  if (!anchor || !window || maxDrawdown == null)
    return { riskFailedAt: null, trough: 0 };
  const endLimit = new Date(Math.min(window.end, now)),
    trades = state.trades
      .filter((trade) => {
        if (trade.pnl == null || !trade.closed_at) return false;
        const closed = new Date(trade.closed_at);
        return closed > anchor && closed <= endLimit;
      })
      .sort((a, b) => a.closed_at.localeCompare(b.closed_at));
  let pnl = 0,
    trough = 0;
  for (const trade of trades) {
    pnl += trade.pnl;
    trough = Math.min(trough, pnl);
    if (trough <= -Number(maxDrawdown))
      return { riskFailedAt: new Date(trade.closed_at), trough };
  }
  return { riskFailedAt: null, trough };
}

function nextMinute(value) {
  const result = new Date(value);
  result.setSeconds(0, 0);
  result.setMinutes(result.getMinutes() + 1);
  return result;
}

function phaseClock(value, isEnd = false) {
  const hours = value.getHours(),
    minutes = value.getMinutes();
  if (isEnd && hours === 23 && minutes === 59) return "24:00";
  return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}`;
}

function updateDailyPlanCountdowns(now = new Date()) {
  $$('[data-countdown-to]').forEach((element) => {
    const remaining = Math.max(Number(element.dataset.countdownTo) - now, 0),
      totalSeconds = Math.floor(remaining / 1000),
      hours = String(Math.floor(totalSeconds / 3600)).padStart(2, "0"),
      minutes = String(Math.floor((totalSeconds % 3600) / 60)).padStart(2, "0"),
      seconds = String(totalSeconds % 60).padStart(2, "0");
    element.textContent = `${hours}:${minutes}:${seconds}`;
  });
}

function normalizeDailyPlanState(plan = {}) {
  return {
    max_drawdown: plan?.max_drawdown ?? null,
    hourly_plans: Array.isArray(plan?.hourly_plans)
      ? plan.hourly_plans.map((item) => ({
          id: item.id || newId(),
          start_time: item.start_time || "",
          end_time: item.end_time || "",
          target: item.target ?? null,
          max_drawdown: item.max_drawdown ?? null,
          max_trades: item.max_trades ?? null,
          max_concurrent_trades: item.max_concurrent_trades ?? null,
          hourly_trade_limit: item.hourly_trade_limit ?? null,
          allow_pyramiding: Boolean(item.allow_pyramiding),
          strategy: item.strategy || "",
          instruments: {
            XAU: item.instruments?.XAU ?? 0.01,
            NAS100: item.instruments?.NAS100 ?? 0.1,
            SP500: item.instruments?.SP500 ?? 0.1,
          },
        }))
      : [],
  };
}

function hourlyPlanWindow(sessionStart, plan) {
  if (!plan.start_time || !plan.end_time) return null;
  const atTime = (value) => {
    const [hours, minutes] = value.split(":").map(Number),
      result = new Date(sessionStart);
    result.setHours(hours, minutes, 0, 0);
    return result;
  };
  const start = atTime(plan.start_time),
    end = atTime(plan.end_time);
  if (end <= start) end.setDate(end.getDate() + 1);
  return { start, end };
}

function hourlyPlanPerformance(window, now = new Date()) {
  if (!window) {
    return {
      pnl: 0,
      peak: 0,
      trough: 0,
      entries: 0,
      trades: 0,
      openTrades: 0,
      closedOpenedTrades: 0,
      riskAlerts: [],
    };
  }
  const endLimit = new Date(Math.min(window.end, now)),
    closed = state.trades
      .filter((trade) => {
        if (trade.pnl == null || !trade.closed_at) return false;
        const closedAt = new Date(trade.closed_at);
        return closedAt > window.start && closedAt <= endLimit;
      })
      .sort((a, b) => a.closed_at.localeCompare(b.closed_at));
  let pnl = 0,
    peak = 0,
    trough = 0,
    wins = 0,
    losses = 0;
  closed.forEach((trade) => {
    pnl += trade.pnl;
    if (trade.pnl > 0) wins += 1;
    if (trade.pnl < 0) losses += 1;
    peak = Math.max(peak, pnl);
    trough = Math.min(trough, pnl);
  });
  const openedTrades = state.trades.filter((trade) => {
    if (!trade.opened_at) return false;
    const opened = new Date(trade.opened_at);
    return opened > window.start && opened <= endLimit;
  });
  const openTrades = openedTrades.filter((trade) => !trade.closed_at).length,
    closedOpenedTrades = openedTrades.filter((trade) => Boolean(trade.closed_at)).length;
  return {
    pnl,
    peak,
    trough,
    entries: openedTrades.length,
    trades: closed.length,
    openTrades,
    closedOpenedTrades,
    openedTrades,
    endLimit,
    maxConcurrentTrades: maxConcurrentTrades(openedTrades, endLimit),
    maxTradesPerHour: maxTradesPerHour(openedTrades),
    wins,
    losses,
  };
}

function maxConcurrentTrades(trades, endLimit) {
  const events = [];
  trades.forEach((trade) => {
    const opened = new Date(trade.opened_at),
      closed = trade.closed_at ? new Date(trade.closed_at) : endLimit,
      cappedClose = closed > endLimit ? endLimit : closed;
    if (cappedClose <= opened) return;
    events.push([opened.getTime(), 1]);
    events.push([cappedClose.getTime(), -1]);
  });
  let current = 0,
    peak = 0;
  events
    .sort((a, b) => a[0] - b[0] || a[1] - b[1])
    .forEach(([, delta]) => {
      current += delta;
      peak = Math.max(peak, current);
    });
  return peak;
}

function maxTradesPerHour(trades) {
  const openedTimes = trades
    .map((trade) => new Date(trade.opened_at).getTime())
    .sort((a, b) => a - b);
  let peak = 0,
    left = 0;
  openedTimes.forEach((time, right) => {
    while (time - openedTimes[left] > 60 * 60 * 1000) left += 1;
    peak = Math.max(peak, right - left + 1);
  });
  return peak;
}

function hourlyPlanRiskAlerts(plan, performance) {
  const alerts = [],
    totalTrades = performance.entries,
    maxTrades = plan.max_trades == null ? null : Number(plan.max_trades),
    maxConcurrent =
      plan.max_concurrent_trades == null ? null : Number(plan.max_concurrent_trades),
    hourlyLimit =
      plan.hourly_trade_limit == null ? null : Number(plan.hourly_trade_limit);
  if (maxTrades != null && totalTrades > maxTrades) {
    alerts.push(`Vượt tổng số lệnh: ${totalTrades} / ${maxTrades}`);
  }
  if (maxConcurrent != null && performance.maxConcurrentTrades > maxConcurrent) {
    alerts.push(
      `Vượt lệnh cùng lúc: ${performance.maxConcurrentTrades} / ${maxConcurrent}`,
    );
  }
  if (hourlyLimit != null && performance.maxTradesPerHour > hourlyLimit) {
    alerts.push(`Vượt lệnh/giờ: ${performance.maxTradesPerHour} / ${hourlyLimit}`);
  }
  const instruments = plan.instruments || {};
  (performance.openedTrades || []).forEach((trade) => {
    const symbol = trade.symbol,
      limit = instruments[symbol],
      size = Number(trade.size || 0);
    if (limit != null && size > Number(limit)) {
      alerts.push(
        `${symbol === "SP500" ? "S&P 500" : symbol} vượt khối lượng: ${size} / ${limit}`,
      );
    }
  });
  return [...new Set(alerts)];
}

function planMetric(label, value, tone = null) {
  return `<div class="daily-plan-card-item"><dt>${label}</dt><dd class="${tone > 0 ? "positive" : tone < 0 ? "negative" : ""}">${value}</dd></div>`;
}

function readonlyPlanField(label, value) {
  return `<div class="daily-plan-card-item"><dt>${label}</dt><dd>${escapeHtml(value ?? "—")}</dd></div>`;
}

function planTimeRangeValue(plan) {
  const value =
    plan.start_time || plan.end_time
      ? `${plan.start_time || "00:00"} - ${plan.end_time || "00:00"}`
      : "";
  return value || "—";
}

function editablePlanSize(planId, symbol, value) {
  const label = symbol === "SP500" ? "S&P 500" : symbol;
  return `<span class="daily-session-size-field">${label}: ${escapeHtml(value ?? "—")}</span>`;
}

function parseHourlyTimeRange(value) {
  const match = String(value || "").match(
    /^\s*(\d{2}:\d{2})\s*[-–]\s*(\d{2}:\d{2})\s*$/,
  );
  if (!match) return null;
  return { start_time: match[1], end_time: match[2] };
}

function hourlyRangeToMinutes(range) {
  const toMinutes = (value) => {
    const [hours, minutes] = value.split(":").map(Number);
    return hours * 60 + minutes;
  };
  const start = toMinutes(range.start_time);
  let end = toMinutes(range.end_time);
  if (end <= start) end += 24 * 60;
  return { start, end };
}

function hourlyRangesOverlap(first, second) {
  const a = hourlyRangeToMinutes(first),
    b = hourlyRangeToMinutes(second);
  return a.start < b.end && b.start < a.end;
}

function hasOverlappingHourlyPlan(plans, range, excludeId = null) {
  return plans.some((plan) => {
    if (excludeId && plan.id === excludeId) return false;
    if (!plan.start_time || !plan.end_time) return false;
    return hourlyRangesOverlap(plan, range);
  });
}

function defaultHourlyPlan(plans) {
  const previous = plans[plans.length - 1],
    start = previous?.end_time || "00:00",
    [hours] = start.split(":").map(Number),
    end = `${String((Number.isFinite(hours) ? hours + 4 : 4) % 24).padStart(2, "0")}:00`;
  return {
    id: newId(),
    start_time: start,
    end_time: end,
    target: previous?.target ?? null,
    max_drawdown: previous?.max_drawdown ?? null,
    max_trades: previous?.max_trades ?? null,
    max_concurrent_trades: previous?.max_concurrent_trades ?? null,
    hourly_trade_limit: previous?.hourly_trade_limit ?? null,
    allow_pyramiding: Boolean(previous?.allow_pyramiding),
    strategy: previous?.strategy || "",
    instruments: {
      XAU: previous?.instruments?.XAU ?? 0.01,
      NAS100: previous?.instruments?.NAS100 ?? 0.1,
      SP500: previous?.instruments?.SP500 ?? 0.1,
    },
  };
}

function openHourlyPlanDialog(date, planId = null) {
  const plans = normalizeDailyPlanState(state.dailyPlans[date]).hourly_plans,
    existing = planId ? plans.find((plan) => plan.id === planId) : null,
    draft = existing || defaultHourlyPlan(plans);
  $("#hourlyPlanDialogTitle").textContent = existing ? "Sửa plan giờ" : "Tạo plan giờ";
  $("#saveHourlyPlanBtn").textContent = existing ? "Lưu plan giờ" : "Tạo plan giờ";
  $("#hourlyPlanTimeRange").value = `${draft.start_time} - ${draft.end_time}`;
  $("#hourlyPlanTarget").value = draft.target ?? "";
  $("#hourlyPlanMaxDrawdown").value = draft.max_drawdown ?? "";
  $("#hourlyPlanMaxTrades").value = draft.max_trades ?? "";
  $("#hourlyPlanMaxConcurrentTrades").value = draft.max_concurrent_trades ?? "";
  $("#hourlyPlanHourlyTradeLimit").value = draft.hourly_trade_limit ?? "";
  $("#hourlyPlanAllowPyramiding").checked = Boolean(draft.allow_pyramiding);
  $("#hourlyPlanStrategy").value = draft.strategy;
  $("#hourlyPlanXau").value = draft.instruments.XAU;
  $("#hourlyPlanNas").value = draft.instruments.NAS100;
  $("#hourlyPlanSp").value = draft.instruments.SP500;
  $("#hourlyPlanForm").dataset.date = date;
  $("#hourlyPlanForm").dataset.planId = existing?.id || "";
  $("#hourlyPlanDialog").showModal();
  $("#hourlyPlanTimeRange").focus();
}

async function persistDailyTradingPlan(date, plan, message = "Đã lưu kế hoạch giao dịch") {
  const result = await api("/api/trading/daily-plans", {
    method: "PUT",
    body: JSON.stringify({ date, ...plan }),
  });
  state.dailyPlans[result.date] = {
    max_drawdown: result.max_drawdown,
    hourly_plans: result.hourly_plans,
  };
  renderDailyPlanCalendar();
  renderDailyTradingPlan();
  showToast(message);
}

function bindDailyTradingPlanActions(date) {
  $("#dailyMaxDrawdownInput")?.addEventListener("change", async () => {
    const plan = normalizeDailyPlanState(state.dailyPlans[date]);
    plan.max_drawdown = readNumber("#dailyMaxDrawdownInput");
    try {
      await persistDailyTradingPlan(date, plan, "Đã lưu Max Drawdown");
    } catch (error) {
      showToast(error.message, true);
    }
  });
  $("#addHourlyPlanBtn")?.addEventListener("click", () =>
    openHourlyPlanDialog(date),
  );
  $$(".edit-hourly-plan").forEach((button) =>
    button.addEventListener("click", () =>
      openHourlyPlanDialog(date, button.dataset.planId),
    ),
  );
  $$(".delete-hourly-plan").forEach((button) =>
    button.addEventListener("click", async () => {
      const plan = normalizeDailyPlanState(state.dailyPlans[date]);
      plan.hourly_plans = plan.hourly_plans.filter(
        (item) => item.id !== button.dataset.planId,
      );
      try {
        await persistDailyTradingPlan(date, plan, "Đã xóa plan giờ");
      } catch (error) {
        showToast(error.message, true);
      }
    }),
  );
}

function openDailyTradingPlanDate(date) {
  state.dailyTradingPlanDate = date || localToday();
  state.tradingPanel = "daily-plan";
  state.tradingPlanView = "day";
  $$("[data-trading-panel]").forEach((item) =>
    item.classList.toggle("active", item.dataset.tradingPanel === "daily-plan"),
  );
  $$(".trading-panel").forEach((item) =>
    item.classList.toggle("active", item.id === "daily-planTradingPanel"),
  );
  activateTradingPlanView("day");
}

function renderDailyTradingPlan() {
  const root = $("#dailyTradingPlanContent"),
    now = new Date(),
    selectedDate = selectedDailyTradingPlanDate(),
    session = tradingSessionForDate(selectedDate),
    today = localToday(),
    isFuturePlan = selectedDate > today,
    isTodayPlan = selectedDate === today,
    effectiveNow = isTodayPlan ? now : isFuturePlan ? session.start : session.end,
    nextSessionDate = new Date(session.end);
  state.dailyTradingPlanDate = selectedDate;
  $("#dailyTradingPlanDateInput").value = selectedDate;
  $("#dailyTradingPlanDate").textContent =
    `Phiên giao dịch 00:00 ${session.start.toLocaleDateString("vi-VN")} – 00:00 ${nextSessionDate.toLocaleDateString("vi-VN")}`;
  const sessionStartCapital = capitalAt(session.start),
    dailyPlan = normalizeDailyPlanState(state.dailyPlans[session.key]),
    plans = dailyPlan.hourly_plans,
    target = plans.reduce((sum, item) => sum + Number(item.target || 0), 0),
    sessionClosed = state.trades.filter(
      (trade) => {
        if (trade.pnl == null || !trade.closed_at) return false;
        const closed = new Date(trade.closed_at);
        return closed > session.start && closed <= session.end && closed <= effectiveNow;
      },
    ),
    sessionPnl = sessionClosed.reduce((sum, trade) => sum + trade.pnl, 0),
    currentCapital = sessionStartCapital + sessionPnl,
    remainingTarget = target - sessionPnl,
    wins = sessionClosed.filter((trade) => trade.pnl > 0).length,
    losses = sessionClosed.filter((trade) => trade.pnl < 0).length;
  const statusLabels = {
    passed: "Đạt target",
    active: "Đang thực hiện",
    waiting: "Chờ khung giờ",
    future: "Chờ ngày plan",
    failed: "Chưa đạt Target",
    "risk-failed": "Vượt ngưỡng",
    unconfigured: "Chưa cấu hình",
  };
  const metrics = [
    ["Vốn bắt đầu", money(sessionStartCapital), "Lấy từ mốc 00:00"],
    ["Vốn hiện tại", money(currentCapital), "Vốn bắt đầu + P&L"],
    ["Target", money(target), "Tổng target các plan giờ"],
    ["P&L từ 00:00", signedMoney(sessionPnl), `${sessionClosed.length} đóng · ${wins} win · ${losses} loss`, sessionPnl],
    ["Target còn lại", signedMoney(remainingTarget), "Target - P&L", remainingTarget],
  ];
  root.innerHTML = `<div class="daily-trading-metrics">${metrics
    .map(([label, value, note, tone]) => `<article><span>${label}</span><strong class="${tone > 0 ? "positive" : tone < 0 ? "negative" : ""}">${value}</strong><small>${note}</small></article>`)
    .join("")}
    <article class="daily-max-drawdown-card editable"><span>Max Drawdown</span><input id="dailyMaxDrawdownInput" class="daily-max-drawdown-input" type="number" min="0" step="any" value="${dailyPlan.max_drawdown ?? ""}"><small>Nhập tay</small></article></div>
    <div class="daily-session-heading"><div><p class="eyebrow">Plan giao dịch theo giờ</p><h3>Các mốc trong ngày</h3></div><button id="addHourlyPlanBtn" type="button" class="button primary small">+ Tạo plan giờ</button></div>
    ${plans.length ? `<div class="daily-session-grid">${plans
      .map(
        (plan, index) => {
        const window = hourlyPlanWindow(session.start, plan),
          performance = hourlyPlanPerformance(window, effectiveNow),
          riskAlerts = hourlyPlanRiskAlerts(plan, performance),
          active = isTodayPlan && window && now >= window.start && now <= window.end,
          targetValue = plan.target == null ? null : Number(plan.target),
          status = riskAlerts.length ? "risk-failed" : !window || targetValue == null ? "unconfigured" : isFuturePlan ? "future" : active ? "active" : effectiveNow < window.start ? "waiting" : performance.pnl >= targetValue ? "passed" : "failed",
          title = window ? `${phaseClock(window.start)} – ${phaseClock(window.end, true)}` : "Chưa có khung giờ";
        return `<article class="daily-session-card phase-${status}${active ? " active-session" : ""}" data-plan-id="${escapeHtml(plan.id)}"><div class="daily-session-title"><h3>${title}</h3><span>${statusLabels[status]}</span></div><div class="daily-plan-card-grid">
          ${readonlyPlanField("Mốc thời gian", planTimeRangeValue(plan))}
          ${readonlyPlanField("Target", plan.target ?? "—")}
          ${planMetric("P&L phase", signedMoney(performance.pnl), performance.pnl)}
          ${planMetric("Đỉnh/Đáy P&L", `${signedMoney(performance.peak)} / ${signedMoney(performance.trough)}`, performance.peak || performance.trough)}
          ${planMetric("Lệnh đang thực hiện/đóng/max", `${performance.openTrades} / ${performance.closedOpenedTrades} / ${plan.max_trades ?? "—"}`)}
          ${planMetric("Win / Loss", `${performance.wins} / ${performance.losses}`)}
        </div><div class="daily-session-sizes">${["XAU", "NAS100", "SP500"].map((symbol) => editablePlanSize(plan.id, symbol, plan.instruments?.[symbol])).join("")}</div><div class="daily-session-strategy"><span>Chiến lược giao dịch</span><p>${escapeHtml(plan.strategy || "—")}</p></div>${riskAlerts.length ? `<div class="daily-session-alerts"><span>Cảnh báo vượt ngưỡng</span>${riskAlerts.map((alert) => `<p>${escapeHtml(alert)}</p>`).join("")}</div>` : ""}<button type="button" class="icon-button edit-hourly-plan" data-plan-id="${escapeHtml(plan.id)}" aria-label="Sửa plan giờ" title="Sửa plan giờ">✎</button><button type="button" class="icon-button delete-hourly-plan" data-plan-id="${escapeHtml(plan.id)}" aria-label="Xóa plan giờ" title="Xóa plan giờ">×</button></article>`;
      })
      .join("")}</div>` : `<div class="empty-state">Chưa có plan giờ. Bấm “Tạo plan giờ” để tạo card đầu tiên.</div>`}`;
  bindDailyTradingPlanActions(session.key);
}
function renderLevels() {
  $("#levelTableBody").innerHTML = state.levels
    .map((level, index) => {
      const phases = [
        level.p1 || emptyPhase(),
        level.p2 || emptyPhase(),
        level.p3 || emptyPhase(),
      ];
      const actions = `<div class="row-actions level-actions"><button class="icon-button edit-level" data-index="${index}" type="button" aria-label="Sửa Level" title="Sửa">✎</button><button class="icon-button clone-level" data-index="${index}" type="button" aria-label="Clone Level" title="Clone">⧉</button><button class="icon-button move-level-up" data-index="${index}" type="button" aria-label="Đưa lên" title="Đưa lên">↑</button><button class="icon-button move-level-down" data-index="${index}" type="button" aria-label="Đưa xuống" title="Đưa xuống">↓</button><button class="icon-button delete-level" data-index="${index}" type="button" aria-label="Xóa Level" title="Xóa">×</button></div>`;
      return `<tr class="level-summary-row"><td rowspan="4" class="level-number">L${index + 1}</td><td rowspan="4" class="level-cap">${money(level.cap)}</td><td rowspan="4" class="level-goals"><div><span>Target Expect</span><strong>${money(level.target_expect)}</strong></div><div><span>Max Drawdown</span><strong>${money(level.max_drawdown)}</strong></div><div><span>Standard Size</span><strong>${level.standard_size ?? "—"}</strong></div></td>${phases.map((phase, phaseIndex) => `<td class="phase-time-summary"><div class="phase-time-content"><span>${phaseTime(phase)}</span>${phaseInfo(phase, `P${phaseIndex + 1}`)}</div></td>`).join("")}<td rowspan="4">${actions}</td></tr>
      <tr class="level-detail-row">${phases.map((phase) => `<td><span>Target Expect:</span> <strong>${targetExpect(phase)}</strong></td>`).join("")}</tr>
      <tr class="level-detail-row">${phases.map((phase) => `<td><span>Max Drawdown:</span> <strong>${money(phase.max_drawdown)}</strong></td>`).join("")}</tr>
      <tr class="level-detail-row">${phases.map((phase) => `<td><span>Max Position:</span> <strong>${phase.max_position ?? "—"}</strong></td>`).join("")}</tr>`;
    })
    .join("");
  $("#levelEmpty").classList.toggle("hidden", state.levels.length > 0);
  $(".level-table-wrap").classList.toggle("hidden", state.levels.length === 0);
  $$(".edit-level").forEach((button) =>
    button.addEventListener("click", () =>
      openLevel(Number(button.dataset.index)),
    ),
  );
  $$(".clone-level").forEach((button) =>
    button.addEventListener("click", () =>
      cloneLevel(Number(button.dataset.index)),
    ),
  );
  $$(".move-level-up").forEach((button) =>
    button.addEventListener("click", () =>
      moveLevel(Number(button.dataset.index), -1),
    ),
  );
  $$(".move-level-down").forEach((button) =>
    button.addEventListener("click", () =>
      moveLevel(Number(button.dataset.index), 1),
    ),
  );
  $$(".delete-level").forEach((button) =>
    button.addEventListener("click", () =>
      deleteLevel(Number(button.dataset.index)),
    ),
  );
}
function collectPhase(root) {
  const instruments = {};
  $$(".instrument-row", root).forEach(
    (row) =>
      (instruments[row.dataset.symbol] = {
        size: parseNumberValue($('[data-field="size"]', row).value),
        stop_loss_usd: parseNumberValue($('[data-field="stop_loss_usd"]', row).value),
        take_profit_usd: parseNumberValue($('[data-field="take_profit_usd"]', row).value),
      }),
  );
  return {
    entry_start: $('[data-field="entry_start"]', root).value,
    entry_end: $('[data-field="entry_end"]', root).value,
    target_expect_from: parseNumberValue($('[data-field="target_expect_from"]', root).value),
    target_expect_to: parseNumberValue($('[data-field="target_expect_to"]', root).value),
    max_drawdown: parseNumberValue($('[data-field="max_drawdown"]', root).value),
    max_position: parseNumberValue($('[data-field="max_position"]', root).value),
    strategy: $('[data-field="strategy"]', root).value,
    instruments,
  };
}
async function persistLevels(message = "Đã lưu kế hoạch giao dịch tháng") {
  const result = await api("/api/trading/levels", {
    method: "PUT",
    body: JSON.stringify({ levels: state.levels }),
  });
  state.levels = result.levels;
  renderLevels();
  renderDailyTradingPlan();
  showToast(message);
}
function openLevel(index = -1) {
  const level = index >= 0 ? state.levels[index] : null;
  $("#levelForm").reset();
  $("#levelId").value = level?.id || "";
  $("#levelDialogTitle").textContent = level
    ? `Sửa Level L${index + 1}`
    : "Thêm Level";
  $("#levelCap").value = level?.cap ?? "";
  $("#levelTargetExpect").value = level?.target_expect ?? "";
  $("#levelMaxDrawdown").value = level?.max_drawdown ?? "";
  $("#levelStandardSize").value = level?.standard_size ?? "";
  $("#levelPhaseForms").innerHTML = ["p1", "p2", "p3"]
    .map((name) => phaseForm(name, level?.[name] || emptyPhase()))
    .join("");
  $("#levelDialog").showModal();
}
async function moveLevel(index, offset) {
  const destination = index + offset;
  if (destination < 0 || destination >= state.levels.length) return;
  [state.levels[index], state.levels[destination]] = [
    state.levels[destination],
    state.levels[index],
  ];
  try {
    await persistLevels("Đã sắp xếp Level");
  } catch (error) {
    showToast(error.message, true);
    await loadJournal();
  }
}
async function cloneLevel(index) {
  const previous = [...state.levels],
    cloned = JSON.parse(JSON.stringify(state.levels[index]));
  cloned.id = newId();
  state.levels.splice(index + 1, 0, cloned);
  try {
    await persistLevels(`Đã clone Level L${index + 1}`);
  } catch (error) {
    state.levels = previous;
    renderLevels();
    showToast(error.message, true);
  }
}
async function deleteLevel(index) {
  if (!confirm(`Xóa Level L${index + 1}?`)) return;
  const previous = state.levels;
  state.levels = state.levels.filter((_, itemIndex) => itemIndex !== index);
  try {
    await persistLevels("Đã xóa Level");
  } catch (error) {
    state.levels = previous;
    renderLevels();
    showToast(error.message, true);
  }
}

async function loadCashFlowsSafely() {
  try {
    return await api("/api/trading/cash-flows");
  } catch (_) {
    return { cash_flows: [] };
  }
}

async function loadJournal() {
  const [settings, levels, dailyPlanData, tradeData, cashFlowData] = await Promise.all([
    api("/api/trading/settings"),
    api("/api/trading/levels"),
    api("/api/trading/daily-plans"),
    api("/api/trading/trades"),
    loadCashFlowsSafely(),
  ]);
  state.settings = settings;
  state.levels = levels.levels;
  state.dailyPlans = dailyPlanData.daily_plans;
  state.trades = tradeData.trades;
  state.cashFlows = cashFlowData.cash_flows;
  state.currentCapital = tradeData.current_cap;
  $("#initialCap").value = settings.initial_cap;
  $("#contractXau").value = settings.contract_sizes.XAU;
  $("#contractNas").value = settings.contract_sizes.NAS100;
  $("#contractSp").value = settings.contract_sizes.SP500;
  renderLevels();
  renderDailyPlanCalendar();
  renderDailyTradingPlan();
  renderHistory();
  renderCashFlows();
  renderReport();
}
$("#saveSettingsBtn").addEventListener("click", async () => {
  try {
    state.settings = await api("/api/trading/settings", {
      method: "PUT",
      body: JSON.stringify({
        initial_cap: readNumber("#initialCap"),
        contract_sizes: {
          XAU: readNumber("#contractXau"),
          NAS100: readNumber("#contractNas"),
          SP500: readNumber("#contractSp"),
        },
      }),
    });
    await loadTrades();
    showToast("Đã lưu cấu hình");
  } catch (error) {
    showToast(error.message, true);
  }
});
$("#toggleSettingsBtn").addEventListener("click", (event) => {
  const content = $("#settingsContent"),
    expanded = event.currentTarget.getAttribute("aria-expanded") === "true";
  content.classList.toggle("hidden", expanded);
  event.currentTarget.setAttribute("aria-expanded", String(!expanded));
  event.currentTarget.setAttribute(
    "aria-label",
    expanded ? "Mở cấu hình" : "Thu gọn cấu hình",
  );
  event.currentTarget.textContent = expanded ? "+" : "−";
});
$("#addLevelBtn").addEventListener("click", () => openLevel());
$("#closeLevelDialogBtn").addEventListener("click", () =>
  $("#levelDialog").close(),
);
$("#cancelLevelBtn").addEventListener("click", () => $("#levelDialog").close());
$("#levelForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const id = $("#levelId").value,
    existingIndex = state.levels.findIndex((level) => level.id === id);
  const level = {
    id: id || newId(),
    cap: readNumber("#levelCap"),
    target_expect: readNumber("#levelTargetExpect"),
    max_drawdown: readNumber("#levelMaxDrawdown"),
    standard_size: readNumber("#levelStandardSize"),
    p1: collectPhase($('[data-phase="p1"]', $("#levelPhaseForms"))),
    p2: collectPhase($('[data-phase="p2"]', $("#levelPhaseForms"))),
    p3: collectPhase($('[data-phase="p3"]', $("#levelPhaseForms"))),
  };
  const previous = [...state.levels];
  if (existingIndex >= 0) state.levels[existingIndex] = level;
  else state.levels.push(level);
  try {
    await persistLevels(
      existingIndex >= 0 ? "Đã cập nhật Level" : "Đã thêm Level",
    );
    $("#levelDialog").close();
  } catch (error) {
    state.levels = previous;
    renderLevels();
    showToast(error.message, true);
  }
});

$("#closeHourlyPlanDialogBtn").addEventListener("click", () =>
  $("#hourlyPlanDialog").close(),
);
$("#cancelHourlyPlanBtn").addEventListener("click", () =>
  $("#hourlyPlanDialog").close(),
);
$("#hourlyPlanForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const date = event.currentTarget.dataset.date,
    editingPlanId = event.currentTarget.dataset.planId || "",
    range = parseHourlyTimeRange($("#hourlyPlanTimeRange").value);
  if (!range) {
    showToast("Mốc thời gian cần có dạng 00:00 - 08:00", true);
    return;
  }
  const plan = normalizeDailyPlanState(state.dailyPlans[date]);
  if (hasOverlappingHourlyPlan(plan.hourly_plans, range, editingPlanId)) {
    showToast("Khung giờ này đã trùng với plan giờ đã có", true);
    return;
  }
  const hourlyPlan = {
    id: editingPlanId || newId(),
    ...range,
    target: readNumber("#hourlyPlanTarget"),
    max_drawdown: readNumber("#hourlyPlanMaxDrawdown"),
    max_trades: readNumber("#hourlyPlanMaxTrades"),
    max_concurrent_trades: readNumber("#hourlyPlanMaxConcurrentTrades"),
    hourly_trade_limit: readNumber("#hourlyPlanHourlyTradeLimit"),
    allow_pyramiding: $("#hourlyPlanAllowPyramiding").checked,
    strategy: $("#hourlyPlanStrategy").value.trim(),
    instruments: {
      XAU: readNumber("#hourlyPlanXau"),
      NAS100: readNumber("#hourlyPlanNas"),
      SP500: readNumber("#hourlyPlanSp"),
    },
  };
  if (editingPlanId) {
    plan.hourly_plans = plan.hourly_plans.map((item) =>
      item.id === editingPlanId ? hourlyPlan : item,
    );
  } else {
    plan.hourly_plans.push(hourlyPlan);
  }
  try {
    await persistDailyTradingPlan(
      date,
      plan,
      editingPlanId ? "Đã lưu plan giờ" : "Đã tạo plan giờ",
    );
    $("#hourlyPlanDialog").close();
  } catch (error) {
    showToast(error.message, true);
  }
});

function bucketKey(openedAt, bucket) {
  const date = new Date(openedAt);
  const hours =
    bucket === "4h"
      ? Math.floor(date.getHours() / 4) * 4
      : bucket === "1d"
        ? 0
        : date.getHours();
  const day = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
  return bucket === "1d" ? day : `${day} ${String(hours).padStart(2, "0")}:00`;
}
function filteredTrades(startSelector, endSelector) {
  const start = $(startSelector).value,
    end = $(endSelector).value;
  return state.trades.filter((trade) => {
    const day = trade.opened_at.slice(0, 10);
    return (!start || day >= start) && (!end || day <= end);
  });
}
function holdingLabel(minutes) {
  if (minutes == null) return "—";
  if (minutes < 60) return `${Math.round(minutes)} phút`;
  const hours = minutes / 60;
  return hours < 24
    ? `${hours.toFixed(1)} giờ`
    : `${(hours / 24).toFixed(1)} ngày`;
}
function median(values) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b),
    middle = Math.floor(sorted.length / 2);
  return sorted.length % 2
    ? sorted[middle]
    : (sorted[middle - 1] + sorted[middle]) / 2;
}
function analysisSeries(closed) {
  let cap = Number(state.settings?.initial_cap || 0);
  return [...closed]
    .sort(
      (a, b) =>
        a.closed_at.localeCompare(b.closed_at) ||
        a.created_at.localeCompare(b.created_at) ||
        a.id.localeCompare(b.id),
    )
    .map((trade) => ({ ...trade, analysis_cap: (cap += trade.pnl) }));
}
function drawdown(closed) {
  if (!closed.length) return { amount: 0, percent: 0 };
  let peak = Number(state.settings?.initial_cap || 0),
    best = { amount: 0, percent: 0 };
  closed.forEach((trade) => {
    peak = Math.max(peak, trade.analysis_cap);
    const amount = peak - trade.analysis_cap,
      percent = peak > 0 ? (amount / peak) * 100 : 0;
    if (percent > best.percent) best = { amount, percent };
  });
  return best;
}
function barChart(entries) {
  if (!entries.length) return `<div class="chart-empty">Chưa có dữ liệu</div>`;
  const width = 700,
    height = 210,
    pad = 28,
    max = Math.max(...entries.map((item) => item[1]), 1),
    slot = (width - pad * 2) / entries.length;
  return `<svg viewBox="0 0 ${width} ${height}" role="img">${entries
    .map(([label, value], index) => {
      const h = (value / max) * 145,
        x = pad + index * slot + slot * 0.15,
        y = 165 - h;
      return `<g><rect x="${x}" y="${y}" width="${slot * 0.7}" height="${h}" rx="4"/><text x="${x + slot * 0.35}" y="${y - 6}" text-anchor="middle">${value}</text><text x="${x + slot * 0.35}" y="190" text-anchor="middle">${escapeHtml(label.slice(5))}</text></g>`;
    })
    .join("")}</svg>`;
}
function lineChart(trades) {
  if (!trades.length) return `<div class="chart-empty">Chưa có dữ liệu</div>`;
  const values = [
    Number(state.settings?.initial_cap || 0),
    ...trades.map((item) => item.analysis_cap),
  ];
  const width = 900,
    height = 230,
    pad = 28,
    min = Math.min(...values),
    max = Math.max(...values),
    range = max - min || 1;
  const points = values
    .map(
      (value, index) =>
        `${pad + (index * (width - pad * 2)) / Math.max(values.length - 1, 1)},${height - pad - ((value - min) / range) * (height - pad * 2)}`,
    )
    .join(" ");
  return `<svg viewBox="0 0 ${width} ${height}" role="img"><polyline points="${points}" fill="none" stroke="var(--accent)" stroke-width="3"/><text x="${pad}" y="18">${escapeHtml(money(max))}</text><text x="${pad}" y="${height - 6}">${escapeHtml(money(min))}</text></svg>`;
}
function outcomeBars(wins, losses, flat) {
  const entries = [
      ["Thắng", wins, "outcome-win"],
      ["Thua", losses, "outcome-loss"],
      ["Hòa", flat, "outcome-flat"],
    ],
    maximum = Math.max(wins, losses, flat, 1);
  return `<svg viewBox="0 0 430 210" role="img">${entries.map(([label, value, className], index) => `<g><text x="10" y="${48 + index * 58}">${label}</text><rect class="${className}" x="70" y="${28 + index * 58}" width="${(value / maximum) * 300}" height="28" rx="6"/><text x="${80 + (value / maximum) * 300}" y="${48 + index * 58}">${value}</text></g>`).join("")}</svg>`;
}
function signedMoney(value) {
  const absolute = money(Math.abs(value));
  return `${value > 0 ? "+" : value < 0 ? "−" : ""}${absolute}`;
}
function localDateValue(date) {
  const offset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 10);
}
function applyReportRange(days) {
  const end = new Date(),
    start = new Date();
  start.setDate(end.getDate() - days + 1);
  $("#reportStart").value = localDateValue(start);
  $("#reportEnd").value = localDateValue(end);
  $("#reportCustomRange").classList.add("hidden");
  $$("[data-report-days]").forEach((button) =>
    button.classList.toggle(
      "active",
      Number(button.dataset.reportDays) === days,
    ),
  );
  $("#customReportRange").classList.remove("active");
}
function renderPnlCalendar() {
  const year = state.reportMonth.getFullYear(),
    month = state.reportMonth.getMonth();
  $("#reportMonthLabel").textContent =
    `${year}-${String(month + 1).padStart(2, "0")}`;
  const daily = {};
  state.trades
    .filter((trade) => trade.pnl != null && trade.closed_at)
    .forEach((trade) => {
      const key = trade.closed_at.slice(0, 10),
        date = new Date(`${key}T00:00`);
      if (date.getFullYear() === year && date.getMonth() === month)
        daily[key] = (daily[key] || 0) + trade.pnl;
    });
  const firstOffset = (new Date(year, month, 1).getDay() + 6) % 7,
    daysInMonth = new Date(year, month + 1, 0).getDate(),
    cells = [];
  for (let index = 0; index < firstOffset; index += 1)
    cells.push(`<div class="calendar-day calendar-blank"></div>`);
  for (let day = 1; day <= daysInMonth; day += 1) {
    const key = `${year}-${String(month + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`,
      pnl = daily[key] || 0;
    cells.push(
      `<div class="calendar-day ${pnl > 0 ? "profit-day" : pnl < 0 ? "loss-day" : "flat-day"}"><strong>${day}</strong><span>${pnl > 0 ? "+" : ""}${pnl.toFixed(2)}</span></div>`,
    );
  }
  $("#reportCalendar").innerHTML = cells.join("");

  const monthPrefix = `${year}-${String(month + 1).padStart(2, "0")}`,
    monthTrades = state.trades.filter((trade) =>
      trade.opened_at.startsWith(monthPrefix),
    ),
    monthClosed = state.trades.filter(
      (trade) => trade.pnl != null && trade.closed_at?.startsWith(monthPrefix),
    ),
    monthPnl = monthClosed.reduce((sum, trade) => sum + trade.pnl, 0),
    monthWins = monthClosed.filter((trade) => trade.pnl > 0).length;
  const initialCap = Number(state.settings?.initial_cap || 0),
    roi = initialCap ? (monthPnl / initialCap) * 100 : 0;
  const allClosed = state.trades
    .filter((trade) => trade.cap_after != null)
    .sort(
      (a, b) =>
        a.closed_at.localeCompare(b.closed_at) ||
        a.created_at.localeCompare(b.created_at) ||
        a.id.localeCompare(b.id),
    );
  const currentCapital =
      state.currentCapital ??
      (allClosed.length
        ? allClosed[allClosed.length - 1].cap_after
        : initialCap),
    allOpen = state.trades.filter((trade) => trade.pnl == null).length;
  $("#reportSummary").innerHTML = [
    ["P&L giao dịch tháng ($)", signedMoney(monthPnl), monthPnl],
    ["ROI", `${roi.toFixed(2)}%`, roi],
    [
      "Tỷ lệ thắng",
      `${monthClosed.length ? ((monthWins / monthClosed.length) * 100).toFixed(2) : "0.00"}%`,
      null,
    ],
    ["Tổng vị thế", monthTrades.length, null],
    ["Vốn còn lại", money(currentCapital), currentCapital - initialCap],
    ["Lệnh đang mở", allOpen, null],
  ]
    .map(
      ([label, value, tone]) =>
        `<div><span>${label}</span><strong class="${tone > 0 ? "positive" : tone < 0 ? "negative" : ""}">${value}</strong></div>`,
    )
    .join("");
}

function renderDailyPlanCalendar() {
  const year = state.planMonth.getFullYear(),
    month = state.planMonth.getMonth(),
    monthPrefix = `${year}-${String(month + 1).padStart(2, "0")}`;
  $("#planMonthLabel").textContent = monthPrefix;
  const firstOffset = (new Date(year, month, 1).getDay() + 6) % 7,
    daysInMonth = new Date(year, month + 1, 0).getDate(),
    cells = [];
  for (let index = 0; index < firstOffset; index += 1)
    cells.push(`<div class="calendar-day calendar-blank"></div>`);
  for (let day = 1; day <= daysInMonth; day += 1) {
    const key = `${monthPrefix}-${String(day).padStart(2, "0")}`,
      plan = state.dailyPlans[key],
      hasPlan = plan != null,
      target = normalizeDailyPlanState(plan).hourly_plans.reduce(
        (sum, item) => sum + Number(item.target || 0),
        0,
      ),
      isToday = key === localToday(),
      isSelected = key === state.selectedPlanDate;
    cells.push(
      `<button type="button" class="calendar-day daily-plan-day${hasPlan ? " has-plan" : ""}${isToday ? " today" : ""}${isSelected ? " selected" : ""}" data-date="${key}" aria-label="Xem plan ngày ${day}"><strong>${day}</strong><span>${hasPlan ? `${target.toFixed(2)} $` : "Chưa đặt"}</span></button>`,
    );
  }
  $("#dailyPlanCalendar").innerHTML = cells.join("");
  $$(".daily-plan-day").forEach((button) =>
    button.addEventListener("click", () => selectDailyPlan(button.dataset.date)),
  );
  renderDailyPlanDetail();
}

function selectDailyPlan(date) {
  state.selectedPlanDate = date;
  renderDailyPlanCalendar();
}

function dailyPlanDateLabel(date) {
  return new Date(`${date}T00:00`).toLocaleDateString("vi-VN", {
    weekday: "long",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
}

function cloneableDailyPlanDates(targetDate) {
  return Object.keys(state.dailyPlans)
    .filter((date) => date < targetDate && state.dailyPlans[date] != null)
    .sort((a, b) => b.localeCompare(a));
}

function cloneDailyPlanPayload(sourcePlan) {
  const plan = normalizeDailyPlanState(sourcePlan);
  return {
    max_drawdown: plan.max_drawdown,
    hourly_plans: plan.hourly_plans.map((item) => ({
      ...item,
      id: newId(),
      instruments: { ...item.instruments },
    })),
  };
}

function renderDailyPlanDetail() {
  const root = $("#dailyPlanDetail"),
    date = state.selectedPlanDate;
  if (!date) {
    root.innerHTML = "";
    root.classList.add("is-empty");
    return;
  }
  root.classList.remove("is-empty");
  const hasExistingPlan = state.dailyPlans[date] != null,
    plan = normalizeDailyPlanState(state.dailyPlans[date]);
  const target = plan.hourly_plans.reduce(
    (sum, item) => sum + Number(item.target || 0),
    0,
  );
  if (hasExistingPlan) {
    root.innerHTML = `<div class="daily-plan-detail-heading"><div><p class="eyebrow">Kế hoạch giao dịch</p><h3>${escapeHtml(dailyPlanDateLabel(date))}</h3></div><button id="viewDailyTradingPlanBtn" type="button" class="button primary small">Xem/Sửa</button></div>
      <div class="daily-plan-detail-list">
        <div><span>Tổng Target</span><strong>${money(target)}</strong></div>
        <div><span>Số plan giờ</span><strong>${plan.hourly_plans.length}</strong></div>
        <div><span>Max Drawdown</span><strong>${money(plan.max_drawdown)}</strong></div>
      </div>
      ${plan.hourly_plans.length ? `<div class="daily-plan-hour-list">${plan.hourly_plans
        .map((item) => `<div><span>${escapeHtml(planTimeRangeValue(item))}</span><strong>${money(item.target)}</strong></div>`)
        .join("")}</div>` : `<div class="empty-state">Ngày này chưa có plan giờ.</div>`}
      <button id="deleteDailyPlanBtn" type="button" class="button danger small daily-plan-delete-btn">Xóa kế hoạch</button>`;
    $("#viewDailyTradingPlanBtn").addEventListener("click", () =>
      openDailyTradingPlanDate(date),
    );
    $("#deleteDailyPlanBtn").addEventListener("click", deleteSelectedDailyPlan);
    return;
  }
  root.innerHTML = `<div class="daily-plan-detail-heading"><div><p class="eyebrow">Chưa có kế hoạch</p><h3>${escapeHtml(dailyPlanDateLabel(date))}</h3></div></div>
    <div class="daily-plan-empty-note">Ngày này chưa có kế hoạch giao dịch.</div>
    ${cloneableDailyPlanDates(date).length ? `<form id="cloneDailyPlanForm" class="daily-plan-clone-form"><label>Clone từ ngày đã có plan<select id="cloneDailyPlanSource">${cloneableDailyPlanDates(date).map((sourceDate) => `<option value="${sourceDate}">${escapeHtml(dailyPlanDateLabel(sourceDate))}</option>`).join("")}</select></label><div class="daily-plan-empty-actions"><button type="submit" class="button secondary small">Clone kế hoạch</button><button id="viewDailyTradingPlanBtn" type="button" class="button primary small">Tạo kế hoạch giao dịch</button></div></form>` : `<p class="muted daily-plan-clone-note">Chưa có ngày trước đó nào có plan để clone.</p><div class="daily-plan-empty-actions"><button id="viewDailyTradingPlanBtn" type="button" class="button primary small">Tạo kế hoạch giao dịch</button></div>`}`;
  $("#viewDailyTradingPlanBtn").addEventListener("click", () =>
    openDailyTradingPlanDate(date),
  );
  $("#cloneDailyPlanForm")?.addEventListener("submit", cloneSelectedDailyPlan);
}

async function cloneSelectedDailyPlan(event) {
  event.preventDefault();
  const targetDate = state.selectedPlanDate,
    sourceDate = $("#cloneDailyPlanSource").value,
    sourcePlan = state.dailyPlans[sourceDate];
  if (!targetDate || !sourcePlan) return;
  try {
    const result = await api("/api/trading/daily-plans", {
      method: "PUT",
      body: JSON.stringify({
        date: targetDate,
        ...cloneDailyPlanPayload(sourcePlan),
      }),
    });
    state.dailyPlans[result.date] = {
      max_drawdown: result.max_drawdown,
      hourly_plans: result.hourly_plans,
    };
    renderDailyPlanCalendar();
    renderDailyTradingPlan();
    showToast(`Đã clone kế hoạch từ ${sourceDate}`);
  } catch (error) {
    showToast(error.message, true);
  }
}

async function deleteSelectedDailyPlan() {
  const date = state.selectedPlanDate;
  if (!date) return;
  try {
    await api(`/api/trading/daily-plans/${date}`, { method: "DELETE" });
    delete state.dailyPlans[date];
    renderDailyPlanCalendar();
    renderDailyTradingPlan();
    showToast("Đã xóa kế hoạch giao dịch");
  } catch (error) {
    showToast(error.message, true);
  }
}

function renderSymbolRanking(trades) {
  const totals = { XAU: 0, NAS100: 0, SP500: 0 };
  trades
    .filter((trade) => trade.pnl != null)
    .forEach((trade) => (totals[trade.symbol] += trade.pnl));
  const rows = Object.entries(totals).sort((a, b) => b[1] - a[1]),
    maximum = Math.max(...rows.map(([, value]) => Math.abs(value)), 1);
  $("#symbolRanking").innerHTML = rows
    .map(
      ([symbol, value]) =>
        `<div class="ranking-row"><strong>${symbol === "SP500" ? "S&P500" : symbol}</strong><progress class="${value >= 0 ? "ranking-positive" : "ranking-negative"}" max="${maximum}" value="${Math.abs(value)}"></progress><span class="${value > 0 ? "positive" : value < 0 ? "negative" : ""}">${signedMoney(value)}</span></div>`,
    )
    .join("");
}
function renderHistory() {
  const filtered = filteredTrades("#historyStart", "#historyEnd"),
    bucket = $("#historyBucket").value;
  const totalPages = Math.max(
    1,
    Math.ceil(filtered.length / state.historyPageSize),
  );
  state.historyPage = Math.min(Math.max(state.historyPage, 1), totalPages);
  const startIndex = (state.historyPage - 1) * state.historyPageSize,
    trades = filtered.slice(startIndex, startIndex + state.historyPageSize);
  const keys = [
      ...new Set(filtered.map((trade) => bucketKey(trade.opened_at, bucket))),
    ].sort(),
    colorByKey = Object.fromEntries(keys.map((key, index) => [key, index % 6]));
  $("#tradeTableBody").innerHTML = trades
    .map((trade) => {
      const opened = new Date(trade.opened_at),
        closedAt = trade.closed_at ? new Date(trade.closed_at) : null;
      return `<tr class="bucket-${colorByKey[bucketKey(trade.opened_at, bucket)]}"><td>${opened.toLocaleDateString("vi-VN")}</td><td>${opened.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })}</td><td><code>${trade.symbol === "SP500" ? "S&P500" : trade.symbol}</code></td><td><span class="direction ${trade.direction}">${trade.direction.toUpperCase()}</span></td><td>${trade.size}</td><td>${trade.open_price}</td><td>${closedAt ? closedAt.toLocaleString("vi-VN", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—"}</td><td>${trade.close_price ?? "—"}</td><td>${money(trade.fee)}</td><td class="${trade.pnl > 0 ? "positive" : trade.pnl < 0 ? "negative" : ""}">${money(trade.pnl)}</td><td>${money(trade.cap_after)}</td><td class="note-cell">${escapeHtml(trade.note || "—")}</td><td><div class="row-actions"><button class="button secondary small edit-trade" data-id="${trade.id}">Sửa</button><button class="button danger small delete-trade" data-id="${trade.id}">Xóa</button></div></td></tr>`;
    })
    .join("");
  $("#tradeEmpty").classList.toggle("hidden", filtered.length > 0);
  $(".trade-table-wrap").classList.toggle("hidden", filtered.length === 0);
  $("#historyPageInfo").textContent = filtered.length
    ? `${startIndex + 1}–${Math.min(startIndex + state.historyPageSize, filtered.length)} / ${filtered.length} record · Trang ${state.historyPage}/${totalPages}`
    : "0 record";
  $("#previousHistoryPage").disabled = state.historyPage <= 1;
  $("#nextHistoryPage").disabled = state.historyPage >= totalPages;
  $("#historyPageSize").value = String(state.historyPageSize);
  $$(".edit-trade").forEach((button) =>
    button.addEventListener("click", () =>
      openTrade(state.trades.find((trade) => trade.id === button.dataset.id)),
    ),
  );
  $$(".delete-trade").forEach((button) =>
    button.addEventListener("click", () => deleteTrade(button.dataset.id)),
  );
}
function renderCashFlows() {
  $("#cashFlowTableBody").innerHTML = state.cashFlows
    .map((item) => {
      const [date, time] = localParts(item.occurred_at),
        isDeposit = item.direction === "deposit";
      return `<tr><td>${new Date(`${date}T00:00`).toLocaleDateString("vi-VN")}</td><td>${escapeHtml(time.slice(0, 5))}</td><td><span class="direction ${isDeposit ? "buy" : "sell"}">${isDeposit ? "NẠP" : "RÚT"}</span></td><td class="${isDeposit ? "positive" : "negative"}">${isDeposit ? "+" : "−"}${money(item.amount)}</td><td><div class="row-actions"><button class="button secondary small edit-cash-flow" data-id="${item.id}">Sửa</button><button class="button danger small delete-cash-flow" data-id="${item.id}">Xóa</button></div></td></tr>`;
    })
    .join("");
  $("#cashFlowEmpty").classList.toggle("hidden", state.cashFlows.length > 0);
  $(".cash-flow-table-wrap").classList.toggle(
    "hidden",
    state.cashFlows.length === 0,
  );
  $$(".edit-cash-flow").forEach((button) =>
    button.addEventListener("click", () =>
      openCashFlow(
        state.cashFlows.find((item) => item.id === button.dataset.id),
      ),
    ),
  );
  $$(".delete-cash-flow").forEach((button) =>
    button.addEventListener("click", () => deleteCashFlow(button.dataset.id)),
  );
}
function renderReport() {
  const trades = filteredTrades("#reportStart", "#reportEnd"),
    closed = trades.filter((trade) => trade.pnl != null),
    analysisClosed = analysisSeries(closed),
    bucket = $("#reportBucket").value;
  const wins = closed.filter((item) => item.pnl > 0).length,
    losses = closed.filter((item) => item.pnl < 0).length,
    flat = closed.length - wins - losses,
    openCount = trades.length - closed.length,
    holdings = closed.map((item) => item.holding_minutes),
    dd = drawdown(analysisClosed);
  const remainingCapital = analysisClosed.length
    ? analysisClosed[analysisClosed.length - 1].analysis_cap
    : Number(state.settings?.initial_cap || 0);
  $("#journalMetrics").innerHTML = [
    metricCard(
      "Vốn còn lại",
      money(remainingCapital),
      "Cap sau các lệnh đã đóng",
    ),
    metricCard(
      "Lệnh đang mở",
      openCount,
      `${trades.length} lệnh trong phạm vi`,
    ),
    metricCard("Lệnh đã đóng", closed.length, `${wins} thắng · ${losses} thua`),
    metricCard(
      "Thời gian giữ TB",
      holdingLabel(
        holdings.length
          ? holdings.reduce((a, b) => a + b, 0) / holdings.length
          : null,
      ),
      `Trung vị ${holdingLabel(median(holdings))}`,
    ),
    metricCard(
      "P&L",
      money(closed.reduce((sum, item) => sum + item.pnl, 0)),
      `${wins} thắng · ${losses} thua`,
    ),
    metricCard(
      "Max Drawdown",
      money(dd.amount),
      `${dd.percent.toFixed(2)}%`,
      dd.amount ? "danger" : "normal",
    ),
  ].join("");
  const frequency = Object.entries(
    trades.reduce((map, trade) => {
      const key = bucketKey(trade.opened_at, bucket);
      map[key] = (map[key] || 0) + 1;
      return map;
    }, {}),
  ).sort(([a], [b]) => a.localeCompare(b));
  $("#frequencyChart").innerHTML = barChart(frequency);
  $("#outcomeChart").innerHTML = closed.length
    ? outcomeBars(wins, losses, flat)
    : `<div class="chart-empty">Chưa có dữ liệu</div>`;
  $("#equityChart").innerHTML = lineChart(analysisClosed);
  renderPnlCalendar();
  renderSymbolRanking(trades);
}
async function loadTrades() {
  const result = await api("/api/trading/trades");
  state.trades = result.trades;
  state.currentCapital = result.current_cap;
  renderHistory();
  renderReport();
  renderDailyTradingPlan();
}
async function refreshFinancialData() {
  const [tradeData, cashFlowData] = await Promise.all([
    api("/api/trading/trades"),
    loadCashFlowsSafely(),
  ]);
  state.trades = tradeData.trades;
  state.currentCapital = tradeData.current_cap;
  state.cashFlows = cashFlowData.cash_flows;
  renderHistory();
  renderCashFlows();
  renderReport();
  renderDailyTradingPlan();
}
function localParts(value) {
  if (!value) return ["", ""];
  return value.split("T");
}
function localToday() {
  const date = new Date(),
    offset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 10);
}
function openTrade(trade = null) {
  $("#tradeForm").reset();
  $("#tradeId").value = trade?.id || "";
  $("#tradeDialogTitle").textContent = trade ? "Sửa lệnh" : "Thêm lệnh";
  const opened = localParts(trade?.opened_at),
    closed = localParts(trade?.closed_at);
  $("#tradeDate").value = opened[0] || localToday();
  $("#tradeOpenTime").value = opened[1]?.slice(0, 5) || "";
  $("#tradeSymbol").value = trade?.symbol || "XAU";
  $("#tradeDirection").value = trade?.direction || "buy";
  $("#tradeSize").value = trade?.size ?? 0.01;
  $("#tradeOpenPrice").value = trade?.open_price ?? "";
  $("#tradeCloseDate").value = closed[0] || "";
  $("#tradeCloseTime").value = closed[1]?.slice(0, 5) || "";
  $("#tradeClosePrice").value = trade?.close_price ?? "";
  $("#tradeFee").value = trade?.fee ?? 0;
  $("#tradeNote").value = trade?.note || "";
  $("#tradeDialog").showModal();
}
function collectTrade() {
  const closedDate = $("#tradeCloseDate").value,
    closedTime = $("#tradeCloseTime").value;
  return {
    opened_at: `${$("#tradeDate").value}T${$("#tradeOpenTime").value}`,
    symbol: $("#tradeSymbol").value,
    direction: $("#tradeDirection").value,
    size: readNumber("#tradeSize"),
    open_price: readNumber("#tradeOpenPrice"),
    closed_at: closedDate && closedTime ? `${closedDate}T${closedTime}` : "",
    close_price: readNumber("#tradeClosePrice"),
    fee: readNumber("#tradeFee"),
    note: $("#tradeNote").value,
  };
}
function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob),
    link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
async function exportTradeCsv() {
  try {
    const response = await fetch("/api/trading/trades.csv");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    await downloadBlob(await response.blob(), "trading-history.csv");
    showToast("Đã output CSV lịch sử vào lệnh");
  } catch (error) {
    showToast(`Không thể output CSV: ${error.message}`, true);
  }
}
async function importTradeCsv(file) {
  if (!file) return;
  try {
    const csv = await file.text();
    const result = await api("/api/trading/trades/import-csv", {
      method: "POST",
      body: JSON.stringify({ csv }),
    });
    await loadTrades();
    showToast(
      `Đã import ${result.imported} lệnh, cập nhật ${result.updated} lệnh`,
    );
  } catch (error) {
    showToast(error.message, true);
  } finally {
    $("#tradeCsvInput").value = "";
  }
}
async function deleteAllTrades() {
  if (!state.trades.length) {
    showToast("Không có lịch sử giao dịch để xóa");
    return;
  }
  if (
    !confirm(
      `Xóa toàn bộ ${state.trades.length} lệnh? Hành động này không thể hoàn tác.`,
    )
  )
    return;
  const confirmation = prompt('Nhập "XOA" để xác nhận xóa toàn bộ lịch sử giao dịch:');
  if (confirmation !== "XOA") {
    showToast("Đã hủy xóa toàn bộ lịch sử giao dịch");
    return;
  }
  try {
    const result = await api("/api/trading/trades", { method: "DELETE" });
    await loadTrades();
    showToast(`Đã xóa ${result.deleted} lệnh`);
  } catch (error) {
    showToast(error.message, true);
  }
}
$("#newTradeBtn").addEventListener("click", () => openTrade());
$("#exportTradeCsvBtn").addEventListener("click", exportTradeCsv);
$("#importTradeCsvBtn").addEventListener("click", () =>
  $("#tradeCsvInput").click(),
);
$("#tradeCsvInput").addEventListener("change", (event) =>
  importTradeCsv(event.target.files?.[0]),
);
$("#deleteAllTradesBtn").addEventListener("click", deleteAllTrades);
$("#closeTradeDialogBtn").addEventListener("click", () =>
  $("#tradeDialog").close(),
);
$("#cancelTradeBtn").addEventListener("click", () => $("#tradeDialog").close());
$("#tradeSymbol").addEventListener("change", (event) => {
  if (!$("#tradeId").value)
    $("#tradeSize").value = event.target.value === "XAU" ? 0.01 : 0.1;
});
$("#tradeForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const id = $("#tradeId").value;
  try {
    await api(id ? `/api/trading/trades/${id}` : "/api/trading/trades", {
      method: id ? "PUT" : "POST",
      body: JSON.stringify(collectTrade()),
    });
    $("#tradeDialog").close();
    await loadTrades();
    showToast("Đã lưu lệnh");
  } catch (error) {
    showToast(error.message, true);
  }
});
async function deleteTrade(id) {
  if (!confirm("Xóa lệnh này? Cap và Drawdown sẽ được tính lại.")) return;
  try {
    await api(`/api/trading/trades/${id}`, { method: "DELETE" });
    await loadTrades();
    showToast("Đã xóa lệnh");
  } catch (error) {
    showToast(error.message, true);
  }
}
function openCashFlow(item = null) {
  $("#cashFlowForm").reset();
  $("#cashFlowId").value = item?.id || "";
  $("#cashFlowDialogTitle").textContent = item ? "Sửa nạp/rút" : "Thêm nạp/rút";
  const [date, time] = localParts(item?.occurred_at);
  $("#cashFlowDate").value = date || localToday();
  $("#cashFlowTime").value = time?.slice(0, 5) || "";
  $("#cashFlowDirection").value = item?.direction || "deposit";
  $("#cashFlowAmount").value = item?.amount ?? "";
  $("#cashFlowDialog").showModal();
}
$("#newCashFlowBtn").addEventListener("click", () => openCashFlow());
$("#closeCashFlowDialogBtn").addEventListener("click", () =>
  $("#cashFlowDialog").close(),
);
$("#cancelCashFlowBtn").addEventListener("click", () =>
  $("#cashFlowDialog").close(),
);
$("#cashFlowForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const id = $("#cashFlowId").value;
  const payload = {
    occurred_at: `${$("#cashFlowDate").value}T${$("#cashFlowTime").value}`,
    direction: $("#cashFlowDirection").value,
    amount: readNumber("#cashFlowAmount"),
  };
  try {
    await api(
      id ? `/api/trading/cash-flows/${id}` : "/api/trading/cash-flows",
      { method: id ? "PUT" : "POST", body: JSON.stringify(payload) },
    );
    $("#cashFlowDialog").close();
    await refreshFinancialData();
    showToast("Đã lưu thông tin nạp/rút");
  } catch (error) {
    showToast(error.message, true);
  }
});
async function deleteCashFlow(id) {
  if (!confirm("Xóa thông tin nạp/rút này? Vốn hiện tại sẽ được tính lại."))
    return;
  try {
    await api(`/api/trading/cash-flows/${id}`, { method: "DELETE" });
    await refreshFinancialData();
    showToast("Đã xóa thông tin nạp/rút");
  } catch (error) {
    showToast(error.message, true);
  }
}
$$("#historyStart, #historyEnd, #historyBucket").forEach((input) =>
  input.addEventListener("change", () => {
    state.historyPage = 1;
    renderHistory();
  }),
);
$("#historyPageSize").addEventListener("change", (event) => {
  state.historyPageSize = Number(event.target.value);
  state.historyPage = 1;
  renderHistory();
});
$("#previousHistoryPage").addEventListener("click", () => {
  state.historyPage -= 1;
  renderHistory();
});
$("#nextHistoryPage").addEventListener("click", () => {
  state.historyPage += 1;
  renderHistory();
});
$$("#reportStart, #reportEnd, #reportBucket").forEach((input) =>
  input.addEventListener("change", renderReport),
);
$$("[data-report-days]").forEach((button) =>
  button.addEventListener("click", () => {
    applyReportRange(Number(button.dataset.reportDays));
    renderReport();
  }),
);
$("#customReportRange").addEventListener("click", (event) => {
  $("#reportCustomRange").classList.remove("hidden");
  $$("[data-report-days]").forEach((button) =>
    button.classList.remove("active"),
  );
  event.currentTarget.classList.add("active");
});
$("#previousReportMonth").addEventListener("click", () => {
  state.reportMonth = new Date(
    state.reportMonth.getFullYear(),
    state.reportMonth.getMonth() - 1,
    1,
  );
  renderPnlCalendar();
});
$("#nextReportMonth").addEventListener("click", () => {
  state.reportMonth = new Date(
    state.reportMonth.getFullYear(),
    state.reportMonth.getMonth() + 1,
    1,
  );
  renderPnlCalendar();
});
$("#previousPlanMonth").addEventListener("click", () => {
  state.planMonth = new Date(
    state.planMonth.getFullYear(),
    state.planMonth.getMonth() - 1,
    1,
  );
  state.selectedPlanDate = null;
  renderDailyPlanCalendar();
});
$("#nextPlanMonth").addEventListener("click", () => {
  state.planMonth = new Date(
    state.planMonth.getFullYear(),
    state.planMonth.getMonth() + 1,
    1,
  );
  state.selectedPlanDate = null;
  renderDailyPlanCalendar();
});

const fallbackMarketNews = [
  {
    id: "fed-rate",
    source: "Federal Reserve",
    logo: "FED",
    official: true,
    age: "18 phút trước",
    timestamp: 8,
    market: "forex",
    title:
      "Fed giữ quan điểm thận trọng, thị trường giảm kỳ vọng cắt giảm lãi suất sớm",
    summary:
      "Biên bản mới nhất cho thấy các nhà hoạch định chính sách cần thêm bằng chứng lạm phát hạ nhiệt trước khi điều chỉnh lãi suất.",
    assets: ["USD", "XAUUSD", "EURUSD"],
    sentiment: "negative",
    impact: 9,
    watchlist: true,
    reason:
      "Thông điệp lãi suất của Fed có thể tác động trực tiếp đến lợi suất trái phiếu, đồng USD và giá vàng.",
    up: "Nếu dữ liệu lạm phát yếu hơn dự báo, vàng có thể phục hồi khi kỳ vọng nới lỏng quay lại.",
    down: "USD có thể tiếp tục mạnh lên và gây áp lực lên vàng nếu Fed duy trì lập trường cứng rắn.",
  },
  {
    id: "btc-etf",
    source: "Alpha Vantage",
    logo: "AV",
    official: false,
    age: "37 phút trước",
    timestamp: 7,
    market: "crypto",
    title: "Dòng vốn ETF Bitcoin giao ngay tăng trở lại sau ba phiên rút ròng",
    summary:
      "Nhu cầu từ các quỹ tổ chức cải thiện, trong khi Bitcoin giữ được vùng hỗ trợ quan trọng sau nhịp biến động mạnh.",
    assets: ["BTC", "ETH"],
    sentiment: "positive",
    impact: 7,
    watchlist: true,
    reason:
      "Dòng vốn ETF phản ánh nhu cầu tổ chức và thường có tương quan với động lượng ngắn hạn của Bitcoin.",
    up: "Dòng vốn tiếp tục dương có thể củng cố đà phục hồi và kéo theo nhóm tài sản crypto lớn.",
    down: "Đà tăng có thể thất bại nếu dòng vốn đảo chiều hoặc Bitcoin mất vùng hỗ trợ gần nhất.",
  },
  {
    id: "pce-preview",
    source: "Bureau of Economic Analysis",
    logo: "BEA",
    official: true,
    age: "1 giờ trước",
    timestamp: 6,
    market: "forex",
    title:
      "Thị trường chờ dữ liệu Core PCE của Mỹ trước khi định vị cho tuần mới",
    summary:
      "Chỉ số lạm phát ưa thích của Fed được dự báo hạ nhẹ, nhưng một bất ngờ tăng có thể làm thay đổi kỳ vọng chính sách.",
    assets: ["USD", "XAUUSD", "EURUSD"],
    sentiment: "neutral",
    impact: 10,
    watchlist: true,
    reason:
      "Core PCE là thước đo lạm phát được Fed theo dõi sát và có thể tạo biến động lớn trên nhiều thị trường.",
    up: "Số liệu thấp hơn dự báo có thể hỗ trợ vàng, cổ phiếu và các tài sản rủi ro.",
    down: "Số liệu cao hơn dự báo có thể đẩy lợi suất và USD tăng, gây áp lực lên vàng.",
  },
  {
    id: "gold-demand",
    source: "Alpha Vantage",
    logo: "AV",
    official: false,
    age: "2 giờ trước",
    timestamp: 5,
    market: "commodity",
    title: "Nhu cầu trú ẩn giúp giá vàng ổn định trước loạt dữ liệu kinh tế Mỹ",
    summary:
      "Giá vàng giữ nền khi nhà đầu tư cân bằng rủi ro địa chính trị với triển vọng lãi suất duy trì ở mức cao.",
    assets: ["XAUUSD", "USD"],
    sentiment: "positive",
    impact: 6,
    watchlist: true,
    reason:
      "Vàng đang phản ứng đồng thời với nhu cầu trú ẩn và thay đổi kỳ vọng lãi suất Mỹ.",
    up: "Rủi ro địa chính trị tăng hoặc USD suy yếu có thể đưa vàng kiểm tra vùng kháng cự gần.",
    down: "Lợi suất thực tăng sẽ làm chi phí cơ hội nắm giữ vàng cao hơn.",
  },
  {
    id: "ecb-guidance",
    source: "European Central Bank",
    logo: "ECB",
    official: true,
    age: "3 giờ trước",
    timestamp: 4,
    market: "forex",
    title: "ECB nhấn mạnh lộ trình lãi suất sẽ tiếp tục phụ thuộc vào dữ liệu",
    summary:
      "Ngân hàng Trung ương châu Âu chưa cam kết chu kỳ giảm lãi suất cố định và sẽ đánh giá từng cuộc họp.",
    assets: ["EURUSD", "USD"],
    sentiment: "neutral",
    impact: 7,
    watchlist: false,
    reason:
      "Kỳ vọng chênh lệch lãi suất Mỹ–Eurozone là động lực lớn của EURUSD.",
    up: "Lập trường ít ôn hòa hơn dự kiến có thể hỗ trợ đồng EUR.",
    down: "Dữ liệu tăng trưởng yếu sẽ làm tăng áp lực nới lỏng và kéo EUR giảm.",
  },
  {
    id: "nvda-ai",
    source: "Alpha Vantage",
    logo: "AV",
    official: false,
    age: "4 giờ trước",
    timestamp: 3,
    market: "stock",
    title:
      "Cổ phiếu bán dẫn dẫn dắt Nasdaq khi nhu cầu hạ tầng AI duy trì mạnh",
    summary:
      "Nhóm chip phục hồi nhờ kỳ vọng chi tiêu trung tâm dữ liệu tiếp tục tăng trong nửa cuối năm.",
    assets: ["NVDA", "NASDAQ"],
    sentiment: "positive",
    impact: 5,
    watchlist: false,
    reason:
      "Nhóm bán dẫn có tỷ trọng lớn và ảnh hưởng mạnh đến động lượng của Nasdaq.",
    up: "Triển vọng doanh thu AI tích cực có thể tiếp tục nâng định giá nhóm chip.",
    down: "Định giá cao khiến nhóm này nhạy cảm với lợi suất tăng hoặc hướng dẫn doanh thu yếu.",
  },
  {
    id: "oil-supply",
    source: "Energy Information Administration",
    logo: "EIA",
    official: true,
    age: "5 giờ trước",
    timestamp: 2,
    market: "commodity",
    title:
      "Tồn kho dầu thô Mỹ tăng ngoài dự kiến, giá dầu chịu áp lực ngắn hạn",
    summary:
      "Dữ liệu tồn kho cho thấy nguồn cung thương mại tăng trong lúc nhu cầu nhiên liệu chưa tạo được bất ngờ tích cực.",
    assets: ["OIL", "USD"],
    sentiment: "negative",
    impact: 6,
    watchlist: false,
    reason:
      "Biến động tồn kho là tín hiệu ngắn hạn quan trọng đối với cân bằng cung cầu dầu.",
    up: "Nhu cầu mùa hè phục hồi hoặc rủi ro nguồn cung có thể hạn chế đà giảm.",
    down: "Tồn kho tiếp tục tăng sẽ củng cố lo ngại dư cung và gây áp lực lên giá.",
  },
  {
    id: "sec-filing",
    source: "Securities and Exchange Commission",
    logo: "SEC",
    official: true,
    age: "6 giờ trước",
    timestamp: 1,
    market: "stock",
    title:
      "SEC cập nhật yêu cầu công bố rủi ro an ninh mạng đối với doanh nghiệp niêm yết",
    summary:
      "Hướng dẫn mới làm rõ thời điểm và phạm vi thông tin doanh nghiệp cần công bố sau một sự cố trọng yếu.",
    assets: ["SP500", "NASDAQ"],
    sentiment: "neutral",
    impact: 4,
    watchlist: false,
    reason:
      "Thay đổi quy định có thể ảnh hưởng đến chi phí tuân thủ và đánh giá rủi ro doanh nghiệp.",
    up: "Minh bạch tốt hơn có thể hỗ trợ niềm tin dài hạn của nhà đầu tư.",
    down: "Chi phí tuân thủ và rủi ro pháp lý có thể tăng với doanh nghiệp bị ảnh hưởng.",
  },
];

function sentimentLabel(value) {
  return (
    { positive: "Tích cực", negative: "Tiêu cực", neutral: "Trung lập" }[
      value
    ] || value
  );
}
function impactClass(score) {
  return score >= 8
    ? "impact-high"
    : score <= 4
      ? "impact-low"
      : "impact-medium";
}
function localizedNews(item) {
  const translated = item.translations?.[state.newsLanguage];
  return translated || { title: item.title, summary: item.summary };
}
function loadSavedNews() {
  state.savedNews = [];
}
function newsCard(item) {
  const saved = state.savedNews.includes(item.id);
  const content = localizedNews(item);
  return `<article class="news-card ${impactClass(item.impact)}" data-news-id="${item.id}"><div class="news-impact-bar"></div><div class="news-card-body"><div class="news-meta"><div class="news-source-line"><span class="source-logo">${item.logo}</span><span class="${item.official ? "official-source" : ""}">${escapeHtml(item.source)}</span><i>·</i><span>${item.age}</span></div><span class="impact-score"><i></i>${item.impact}/10</span></div><h3>${escapeHtml(content.title)}</h3><p class="news-card-summary">${escapeHtml(content.summary)}</p><div class="news-tags"><span class="sentiment-pill ${item.sentiment}">${sentimentLabel(item.sentiment)}</span>${item.assets.map((asset) => `<span class="news-tag">${escapeHtml(asset)}</span>`).join("")}</div><div class="news-card-footer"><span class="muted">${item.official ? "Nguồn chính thức" : "Tin tổng hợp"}</span><div class="news-card-actions"><button class="save-news-button ${saved ? "saved" : ""}" data-id="${item.id}" type="button" title="${saved ? "Bỏ lưu" : "Lưu tin"}">${saved ? "♥" : "♡"}</button><button class="journal-news-button" data-id="${item.id}" type="button" title="Thêm vào nhật ký">＋</button><button class="read-news-button" data-id="${item.id}" type="button">Xem phân tích →</button></div></div></div></article>`;
}
function currentNewsFilters() {
  return {
    search: $("#newsSearch").value.trim().toLowerCase(),
    impact: Number($("#impactFilter").value),
  };
}
function filteredMarketNews() {
  const filters = currentNewsFilters();
  const filtered = state.marketNews.filter(
    (item) => {
      const content = localizedNews(item);
      return (
      (state.newsMarket === "all" || item.market === state.newsMarket) &&
      (state.newsSource === "all" || item.source_key === state.newsSource) &&
      (state.newsSentiment === "all" ||
        item.sentiment === state.newsSentiment) &&
      item.impact >= filters.impact &&
      (!filters.search ||
        `${content.title} ${content.summary} ${item.source}`
          .toLowerCase()
          .includes(filters.search)) &&
      (state.newsSort !== "watchlist" || item.watchlist)
      );
    },
  );
  return [...filtered].sort((a, b) =>
    state.newsSort === "impact"
      ? b.impact - a.impact || b.timestamp - a.timestamp
      : b.timestamp - a.timestamp,
  );
}
function bindNewsCardActions(root = document) {
  $$(".save-news-button", root).forEach((button) =>
    button.addEventListener("click", () => toggleSavedNews(button.dataset.id)),
  );
  $$(".read-news-button", root).forEach((button) =>
    button.addEventListener("click", () => openNewsDetail(button.dataset.id)),
  );
  $$(".journal-news-button", root).forEach((button) =>
    button.addEventListener("click", () =>
      showToast("Giao diện đã sẵn sàng liên kết tin với nhật ký giao dịch"),
    ),
  );
}
function renderMarketNews() {
  const items = filteredMarketNews();
  $("#marketNewsList").innerHTML = items.map(newsCard).join("");
  $("#marketNewsList").classList.toggle("hidden", !items.length);
  $("#marketNewsEmpty").classList.toggle("hidden", !!items.length);
  $("#newsResultCount").textContent = `${items.length} bản tin`;
  $("#newsCountBadge").textContent = state.marketNews.length;
  bindNewsCardActions($("#marketNewsList"));
}
function renderSavedNews() {
  const items = state.savedNews
    .map((id) => state.marketNews.find((item) => item.id === id))
    .filter(Boolean);
  $("#savedNewsList").innerHTML = items.map(newsCard).join("");
  $("#savedNewsList").classList.toggle("hidden", !items.length);
  $("#savedNewsEmpty").classList.toggle("hidden", !!items.length);
  $("#savedCountBadge").textContent = items.length;
  bindNewsCardActions($("#savedNewsList"));
}
async function toggleSavedNews(id) {
  const saved = !state.savedNews.includes(id);
  try {
    const article = await api(`/api/market/news/${id}/saved`, {
      method: "PUT",
      body: JSON.stringify({ saved }),
    });
    const index = state.marketNews.findIndex((item) => item.id === id);
    if (index >= 0) state.marketNews[index] = article;
    state.savedNews = saved
      ? [...new Set([...state.savedNews, id])]
      : state.savedNews.filter((item) => item !== id);
    renderMarketNews();
    renderSavedNews();
    showToast(saved ? "Đã lưu bản tin vào SQLite" : "Đã bỏ lưu bản tin");
  } catch (error) {
    showToast(error.message, true);
  }
}
function openNewsDetail(id) {
  const item = state.marketNews.find((news) => news.id === id);
  if (!item) return;
  const content = localizedNews(item);
  $("#newsDetailSource").textContent = `${item.source} · ${item.age}`;
  $("#newsDetailContent").innerHTML =
    `<div class="news-tags"><span class="sentiment-pill ${item.sentiment}">${sentimentLabel(item.sentiment)}</span><span class="news-tag">Impact ${item.impact}/10</span>${item.assets.map((asset) => `<span class="news-tag">${escapeHtml(asset)}</span>`).join("")}</div><h2>${escapeHtml(content.title)}</h2><p class="detail-lead">${escapeHtml(content.summary)}</p><div class="detail-insight"><span>Nguồn dữ liệu</span><p>${item.official ? "Thông báo RSS chính thức" : "Alpha Vantage News & Sentiment"}. ${state.newsLanguage === "vi" ? "Bản dịch được lưu trong SQLite để tái sử dụng." : "Đang hiển thị nội dung gốc tiếng Anh."}</p></div><p class="detail-disclaimer">Impact Score của RSS được tính theo nguồn và loại sự kiện; sentiment RSS mặc định là trung lập. Alpha Vantage sử dụng sentiment do nhà cung cấp trả về. Đây không phải khuyến nghị đầu tư.</p><div class="detail-actions"><button class="button secondary save-detail-news" type="button">${state.savedNews.includes(id) ? "♥ Đã lưu" : "♡ Lưu tin"}</button><a class="button primary original-news-link" href="${escapeHtml(item.url || "#")}" target="_blank" rel="noopener noreferrer">Mở bài gốc ↗</a></div>`;
  $(".save-detail-news").addEventListener("click", () => {
    toggleSavedNews(id);
    $("#newsDetailDialog").close();
  });
  $("#newsDetailDialog").showModal();
}
function renderEconomicEvents() {
  const now = new Date();
  const dateKey = (date) =>
    `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
  const eventDateKey = (item) => String(item.event_at || "").slice(0, 10).replaceAll("/", "-");
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const tomorrow = new Date(today);
  tomorrow.setDate(tomorrow.getDate() + 1);
  const monday = new Date(today);
  monday.setDate(monday.getDate() - ((monday.getDay() + 6) % 7));
  const sunday = new Date(monday);
  sunday.setDate(sunday.getDate() + 6);
  const country = state.calendarCountry;
  const highOnly = $("#calendarHighImpactFilter").checked;
  const items = state.economicEvents.filter((item) => {
    const key = eventDateKey(item);
    const inPeriod =
      state.calendarPeriod === "today"
        ? key === dateKey(today)
        : state.calendarPeriod === "tomorrow"
          ? key === dateKey(tomorrow)
          : key >= dateKey(monday) && key <= dateKey(sunday);
    return (
      inPeriod &&
      (country === "all" || item.country === country) &&
      (!highOnly || Number(item.importance) >= 3)
    );
  });
  $("#economicEventList").innerHTML = items
    .map(
      (item) =>
        `<article class="economic-event ${Number(item.importance) >= 3 ? "high" : Number(item.importance) === 2 ? "medium" : "low"}"><div class="event-time"><strong>${escapeHtml(item.time)}</strong><span>GMT+7</span></div><div class="event-region"><strong>${escapeHtml(item.currency)}</strong><span>${escapeHtml(item.country)}</span></div><div class="event-name"><strong>${escapeHtml(item.name)}</strong><span>Tạp Chí Phố Wall</span><div class="event-importance">${[1, 2, 3].map((level) => `<i class="${level <= Number(item.importance) ? "on" : ""}"></i>`).join("")}</div></div><div class="event-value"><span>Kỳ trước</span><strong>${escapeHtml(item.previous)}</strong></div><div class="event-value"><span>Dự báo</span><strong>${escapeHtml(item.forecast)}</strong></div><div class="event-value actual"><span>Thực tế</span><strong>${escapeHtml(item.actual)}</strong></div><a class="event-alert-button" href="${escapeHtml(item.source_url)}" target="_blank" rel="noopener noreferrer">Mở nguồn ↗</a></article>`,
    )
    .join("");
  $("#economicEventList").classList.toggle("hidden", !items.length);
  $("#economicCalendarEmpty").classList.toggle("hidden", !!items.length);
  const rangeDate =
    state.calendarPeriod === "today"
      ? today
      : state.calendarPeriod === "tomorrow"
        ? tomorrow
        : monday;
  $("#calendarRangeTitle").textContent =
    { today: "Hôm nay", tomorrow: "Ngày mai", week: "Tuần này" }[state.calendarPeriod];
  $("#calendarRangeDate").textContent = rangeDate.toLocaleDateString("vi-VN", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
}

let nextEventCountdownTimer = null;

function renderNextEconomicEvent() {
  if (nextEventCountdownTimer) clearInterval(nextEventCountdownTimer);
  const now = Date.now() / 1000;
  const item = [...state.economicEvents]
    .filter(
      (event) =>
        event.country === "United States" &&
        Number(event.importance) >= 3 &&
        Number(event.timestamp) > now,
    )
    .sort((a, b) => Number(a.timestamp) - Number(b.timestamp))[0];
  state.nextEconomicEvent = item || null;
  const reminder = $("#nextEventReminder");
  reminder.classList.remove("positive");
  reminder.textContent = "♢ Nhắc tôi trước 15 phút";
  reminder.disabled = !item;
  reminder.dataset.eventId = item?.id || "";
  if (!item) {
    $("#nextEventName").textContent = "Chưa có sự kiện";
    $("#nextEventDate").textContent = "Không có sự kiện Mỹ ảnh hưởng cao sắp tới";
    $("#nextEventPrevious").textContent = "—";
    $("#nextEventForecast").textContent = "—";
    $("#nextEventActual").textContent = "—";
    $("#nextEventHours").textContent = "—";
    $("#nextEventMinutes").textContent = "—";
    $("#nextEventSeconds").textContent = "—";
    $("#nextEventSummaryName").textContent = "—";
    $("#nextEventSummaryTime").textContent = "Chưa có lịch kinh tế Mỹ quan trọng";
    return;
  }
  $("#nextEventName").textContent = item.name;
  $("#nextEventDate").textContent = `${item.country} · ${item.event_at.slice(0, 10)}`;
  $("#nextEventPrevious").textContent = item.previous;
  $("#nextEventForecast").textContent = item.forecast;
  $("#nextEventActual").textContent = item.actual;
  $("#nextEventSummaryName").textContent = `US ${item.name}`;
  const updateCountdown = () => {
    const remaining = Math.max(0, Number(item.timestamp) - Date.now() / 1000);
    if (remaining <= 0) {
      clearInterval(nextEventCountdownTimer);
      nextEventCountdownTimer = null;
      renderNextEconomicEvent();
      return;
    }
    const hours = Math.floor(remaining / 3600);
    const minutes = Math.floor((remaining % 3600) / 60);
    const seconds = Math.floor(remaining % 60);
    $("#nextEventHours").textContent = String(hours).padStart(2, "0");
    $("#nextEventMinutes").textContent = String(minutes).padStart(2, "0");
    $("#nextEventSeconds").textContent = String(seconds).padStart(2, "0");
    $("#nextEventSummaryTime").textContent =
      `${item.time} · Còn ${hours}g ${minutes}p`;
  };
  updateCountdown();
  nextEventCountdownTimer = setInterval(updateCountdown, 1000);
}

function refreshCalendarCountries() {
  const select = $("#calendarCountryFilter");
  const countries = [...new Set(state.economicEvents.map((item) => item.country).filter(Boolean))].sort();
  select.innerHTML =
    `<option value="all">Tất cả quốc gia</option>` +
    countries.map((item) => `<option value="${escapeHtml(item)}">${escapeHtml(item)}</option>`).join("");
  state.calendarCountry = countries.includes(state.calendarCountry)
    ? state.calendarCountry
    : "all";
  select.value = state.calendarCountry;
}

async function loadEconomicCalendar(forceRefresh = false) {
  $("#calendarDataStatus").textContent = forceRefresh
    ? "Đang kết nối Tạp Chí Phố Wall…"
    : "Đang đọc lịch từ SQLite…";
  try {
    const data = forceRefresh
      ? await api("/api/market/calendar/refresh", { method: "POST", body: JSON.stringify({}) })
      : await api("/api/market/calendar");
    state.economicEvents = Array.isArray(data.events) ? data.events : [];
    state.economicCalendarStatus = data.status || {};
    refreshCalendarCountries();
    renderEconomicEvents();
    renderNextEconomicEvent();
    const lastSuccess = Number(data.status?.last_success_at || 0);
    if (data.status?.ok) {
      $("#calendarDataStatus").textContent = `${state.economicEvents.length} sự kiện trong SQLite`;
      $("#calendarDataNote").innerHTML =
        `Cập nhật thành công ${lastSuccess ? new Date(lastSuccess * 1000).toLocaleString("vi-VN") : ""}. <a href="${escapeHtml(data.source_url)}" target="_blank" rel="noopener noreferrer">Mở nguồn ↗</a>`;
    } else if (data.status?.error) {
      $("#calendarDataStatus").textContent = state.economicEvents.length
        ? "Đang hiển thị dữ liệu cache"
        : "Không cập nhật được Tạp Chí Phố Wall";
      $("#calendarDataNote").innerHTML =
        `${escapeHtml(data.status.error)}. <a href="${escapeHtml(data.source_url)}" target="_blank" rel="noopener noreferrer">Mở nguồn ↗</a>`;
      if (forceRefresh) showToast(data.status.error, true);
    } else {
      $("#calendarDataStatus").textContent = "Chưa cập nhật lịch kinh tế";
    }
  } catch (error) {
    $("#calendarDataStatus").textContent = "Không đọc được lịch kinh tế";
    showToast(error.message, true);
  }
}
function renderMarketWatchlist() {
  const rows = [
    {
      symbol: "XAUUSD",
      name: "Vàng / USD",
      news: 12,
      sentiment: "+68%",
      mark: "AU",
    },
    {
      symbol: "BTCUSD",
      name: "Bitcoin / USD",
      news: 9,
      sentiment: "+54%",
      mark: "₿",
    },
    {
      symbol: "EURUSD",
      name: "Euro / USD",
      news: 7,
      sentiment: "−22%",
      mark: "€",
    },
    {
      symbol: "NASDAQ",
      name: "US Tech 100",
      news: 6,
      sentiment: "+47%",
      mark: "NQ",
    },
  ];
  $("#marketWatchlist").innerHTML = rows
    .map(
      (item) =>
        `<div class="watchlist-row"><div class="watchlist-asset"><span class="asset-mark">${item.mark}</span><div><strong>${item.symbol}</strong><small>${item.name}</small></div></div><div class="watchlist-stats"><strong class="${item.sentiment.startsWith("+") ? "positive" : "negative"}">${item.sentiment}</strong><small>${item.news} tin</small></div></div>`,
    )
    .join("");
}

function renderProviderStatus() {
  const names = {
    alpha_vantage: "Alpha Vantage",
    fed: "Federal Reserve RSS",
    sec: "SEC RSS",
    bls: "BLS RSS",
    ecb: "ECB RSS",
  };
  $("#providerStatus").innerHTML = Object.entries(names)
    .map(([key, name]) => {
      const status = state.marketSources[key] || {};
      const tone = status.ok ? "ready" : "pending";
      const detail = !Object.keys(status).length
        ? "Chưa yêu cầu lấy tin"
        : status.ok
        ? `${status.count || 0} bản tin`
        : status.configured === false
          ? "Chưa cấu hình API key"
          : status.error || "Không kết nối được";
      return `<div title="${escapeHtml(detail)}"><span class="provider-dot ${tone}"></span><p><strong>${name}</strong><small>${escapeHtml(detail)}</small></p></div>`;
    })
    .join("");
}

function renderMarketSummary() {
  const recent = state.marketNews.filter(
    (item) => Date.now() / 1000 - Number(item.timestamp || 0) <= 86400,
  );
  const sentimentItems = recent.filter((item) => item.source_key === "alpha_vantage");
  const positives = sentimentItems.filter((item) => item.sentiment === "positive").length;
  const positivePercent = sentimentItems.length
    ? Math.round((positives / sentimentItems.length) * 100)
    : 0;
  $("#marketSentimentSummary").textContent = sentimentItems.length
    ? positivePercent >= 60
      ? "Tích cực"
      : positivePercent <= 35
        ? "Tiêu cực"
        : "Trung lập"
    : "Chưa có dữ liệu";
  $("#marketSentimentNote").textContent = sentimentItems.length
    ? `${positivePercent}% tin Alpha Vantage tích cực trong 24h`
    : "RSS không cung cấp sentiment";
  $("#marketSentimentMeter").style.width = `${positivePercent}%`;
  const highImpact = recent.filter((item) => item.impact >= 8).length;
  $("#highImpactCount").textContent = String(highImpact);
  $("#highImpactNote").textContent = `${recent.length} tin trong 24 giờ qua`;
  const assetCounts = {};
  state.marketNews.forEach((item) =>
    item.assets.forEach((asset) => {
      assetCounts[asset] = (assetCounts[asset] || 0) + 1;
    }),
  );
  const topAsset = Object.entries(assetCounts).sort((a, b) => b[1] - a[1])[0];
  $("#topNewsAsset").textContent = topAsset?.[0] || "—";
  $("#topNewsAssetNote").textContent = topAsset
    ? `${topAsset[1]} lượt đề cập trong luồng tin`
    : "Chưa nhận diện được tài sản";
}

async function loadMarketNews(forceRefresh = false) {
  $("#marketDataBadge").textContent = forceRefresh
    ? "Đang lấy tin từ các nguồn"
    : "Đang đọc kho tin SQLite";
  try {
    const data = forceRefresh
      ? await api("/api/market/news/refresh", {
          method: "POST",
          body: JSON.stringify({}),
        })
      : await api("/api/market/news");
    state.marketNews = Array.isArray(data.articles) ? data.articles : [];
    state.marketSources = data.sources || {};
    state.savedNews = state.marketNews
      .filter((article) => article.saved)
      .map((article) => article.id);
    renderProviderStatus();
    renderMarketSummary();
    renderMarketNews();
    renderSavedNews();
    const successfulSources = Object.values(state.marketSources).filter(
      (source) => source.ok,
    ).length;
    const totalStored = data.storage?.total ?? state.marketNews.length;
    $("#marketDataBadge").textContent = data.last_fetched_at
      ? `${totalStored} tin trong SQLite · ${successfulSources}/5 nguồn`
      : "Chưa lấy tin · Bấm “Lấy tin mới”";
    $("#marketDataBadge").classList.toggle("live", totalStored > 0);
    $("#marketDataBadge").classList.toggle(
      "error",
      forceRefresh && successfulSources === 0,
    );
    if (forceRefresh && !state.marketNews.length)
      showToast("Chưa lấy được bản tin từ các nguồn đã cấu hình", true);
  } catch (error) {
    state.marketNews = [];
    $("#marketDataBadge").textContent = "Không kết nối được nguồn tin";
    $("#marketDataBadge").classList.add("error");
    renderMarketNews();
    showToast(error.message, true);
  }
}
async function setNewsLanguage(language) {
  if (
    language === state.newsLanguage &&
    (language === "en" || state.marketNews.every((item) => item.translations?.vi))
  )
    return;
  const buttons = $$("#newsLanguageFilters button");
  buttons.forEach((button) => (button.disabled = true));
  let completedCount = 0;
  let translatedCount = 0;
  let totalPending = 0;
  try {
    if (language === "vi") {
      const missingIds = state.marketNews
        .filter((item) => !item.translations?.vi)
        .map((item) => item.id);
      totalPending = missingIds.length;
      state.newsLanguage = "vi";
      buttons.forEach((button) =>
        button.classList.toggle("active", button.dataset.value === "vi"),
      );
      $("#translationStatus").textContent = totalPending
        ? `Cần dịch ${totalPending} tin · Chuẩn bị batch đầu tiên…`
        : "Đang dùng bản dịch đã lưu trong SQLite";
      for (let offset = 0; offset < missingIds.length; offset += 10) {
        const batchIds = missingIds.slice(offset, offset + 10);
        $("#translationStatus").textContent =
          `Đang dịch ${offset + 1}–${offset + batchIds.length}/${totalPending}…`;
        const data = await api("/api/market/news/translate", {
          method: "POST",
          body: JSON.stringify({
            language: "vi",
            article_ids: batchIds,
          }),
        });
        translatedCount += Number(data.translated || 0);
        const translations = Object.entries(data.translations || {});
        if (translations.length !== batchIds.length)
          throw new Error(
            `Batch ${offset / 10 + 1} trả về ${translations.length}/${batchIds.length} bản dịch`,
          );
        completedCount += translations.length;
        translations.forEach(([id, translation]) => {
          const article = state.marketNews.find((item) => item.id === id);
          if (!article) return;
          article.translations = { ...(article.translations || {}), vi: translation };
        });
        $("#translationStatus").textContent =
          `Đã xử lý ${completedCount}/${totalPending} tin · Dịch mới ${translatedCount}`;
        renderMarketNews();
        renderSavedNews();
      }
    }
    state.newsLanguage = language;
    buttons.forEach((button) =>
      button.classList.toggle("active", button.dataset.value === language),
    );
    $("#translationStatus").textContent =
      language === "vi"
        ? totalPending
          ? `Hoàn tất ${completedCount}/${totalPending} tin · Dịch mới ${translatedCount}`
          : "Đang dùng bản dịch đã lưu trong SQLite"
        : "Bản dịch tiếng Việt được lưu trong SQLite";
    renderMarketNews();
    renderSavedNews();
  } catch (error) {
    $("#translationStatus").textContent =
      `Đã xử lý ${completedCount}/${totalPending} tin · Đã dừng do lỗi`;
    renderMarketNews();
    renderSavedNews();
    showToast(error.message, true);
  } finally {
    buttons.forEach((button) => (button.disabled = false));
  }
}
function setMarketView(view) {
  state.marketView = view;
  $$(".market-mode").forEach((button) =>
    button.classList.toggle("active", button.dataset.marketView === view),
  );
  $$(".market-view").forEach((panel) =>
    panel.classList.toggle("active", panel.id === `${view}MarketView`),
  );
  if (view === "saved") renderSavedNews();
}
$$(".market-mode").forEach((button) =>
  button.addEventListener("click", () =>
    setMarketView(button.dataset.marketView),
  ),
);
$$("#marketTypeFilters button").forEach((button) =>
  button.addEventListener("click", () => {
    state.newsMarket = button.dataset.value;
    $$("#marketTypeFilters button").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    renderMarketNews();
  }),
);
$$("#newsSourceFilters button").forEach((button) =>
  button.addEventListener("click", () => {
    state.newsSource = button.dataset.value;
    $$("#newsSourceFilters button").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    renderMarketNews();
  }),
);
$$("#newsLanguageFilters button").forEach((button) =>
  button.addEventListener("click", () => setNewsLanguage(button.dataset.value)),
);
$$("#sentimentFilters button").forEach((button) =>
  button.addEventListener("click", () => {
    state.newsSentiment = button.dataset.value;
    $$("#sentimentFilters button").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    renderMarketNews();
  }),
);
$$("#newsSortFilters button").forEach((button) =>
  button.addEventListener("click", () => {
    state.newsSort = button.dataset.value;
    $$("#newsSortFilters button").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    renderMarketNews();
  }),
);
$("#newsSearch").addEventListener("input", renderMarketNews);
$("#impactFilter").addEventListener("input", (event) => {
  $("#impactFilterValue").textContent = `${event.target.value}+`;
  renderMarketNews();
});
$("#resetNewsFilters").addEventListener("click", () => {
  state.newsMarket = "all";
  state.newsSource = "all";
  state.newsSentiment = "all";
  state.newsSort = "latest";
  $("#newsSearch").value = "";
  $("#impactFilter").value = "1";
  $("#impactFilterValue").textContent = "1+";
  $$(
    "#marketTypeFilters button, #newsSourceFilters button, #sentimentFilters button, #newsSortFilters button",
  ).forEach((button) =>
    button.classList.toggle(
      "active",
      button.dataset.value === "all" || button.dataset.value === "latest",
    ),
  );
  renderMarketNews();
});
$("#marketRefreshBtn").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  button.textContent = "↻ Đang làm mới";
  try {
    await loadMarketNews(true);
    showToast("Đã cập nhật các nguồn tin");
  } finally {
    button.disabled = false;
    button.textContent = "↓ Lấy tin mới";
  }
});
$("#closeNewsDetailBtn").addEventListener("click", () =>
  $("#newsDetailDialog").close(),
);
$$("#calendarPeriods button").forEach((button) =>
  button.addEventListener("click", () => {
    state.calendarPeriod = button.dataset.period;
    $$("#calendarPeriods button").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    renderEconomicEvents();
  }),
);
$("#calendarCountryFilter").addEventListener("change", (event) => {
  state.calendarCountry = event.target.value;
  renderEconomicEvents();
});
$("#calendarHighImpactFilter").addEventListener("change", renderEconomicEvents);
$("#calendarRefreshBtn").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  button.textContent = "↻ Đang cập nhật";
  try {
    await loadEconomicCalendar(true);
  } finally {
    button.disabled = false;
    button.textContent = "↓ Cập nhật lịch";
  }
});
$(".event-reminder").addEventListener("click", (event) => {
  const button = event.currentTarget;
  const active = button.classList.toggle("positive");
  button.textContent = active
    ? "✓ Đã đặt nhắc trước 15 phút"
    : "♢ Nhắc tôi trước 15 phút";
});

loadSavedNews();
renderMarketNews();
renderSavedNews();
renderEconomicEvents();
renderNextEconomicEvent();
renderMarketWatchlist();
applyReportRange(180);

setInterval(updateDailyPlanCountdowns, 1000);
setInterval(() => {
  if (state.tradingPanel === "daily-plan" && state.tradingPlanView === "day")
    renderDailyTradingPlan();
}, 30000);

(async function init() {
  try {
    const config = await api("/api/config");
    state.csrf = config.csrf_token;
    state.scanRoots = config.scan_roots;
    $("#connectionBadge").textContent = config.authentication_enabled
      ? "Đã bảo vệ"
      : "Chỉ truy cập nội bộ";
    $("#connectionBadge").className = "badge normal";
    await Promise.all([loadJournal(), loadMarketNews(), loadEconomicCalendar()]);
  } catch (error) {
    $("#connectionBadge").textContent = "Mất kết nối";
    $("#connectionBadge").className = "badge danger";
    showToast(error.message, true);
  }
})();

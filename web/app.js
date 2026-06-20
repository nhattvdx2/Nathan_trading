const state = { csrf: "", scanRoots: [], system: null, systemPanel: "cpu", tradingPanel: "overview", settings: null, levels: [], trades: [], cashFlows: [], currentCapital: 0, historyPage: 1, historyPageSize: 10, reportMonth: new Date(new Date().getFullYear(), new Date().getMonth(), 1) };
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const labels = {
  status: { draft: "Bản nháp", waiting: "Đang chờ", active: "Đã kích hoạt", completed: "Hoàn thành", cancelled: "Đã hủy" },
  direction: { buy: "Buy", sell: "Sell", both: "Hai chiều", wait: "Chờ" },
  trend: { bullish: "Tăng", bearish: "Giảm", sideways: "Sideway", unclear: "Chưa rõ" }
};

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>'"]/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" })[char]);
}
function bytes(value) {
  if (!value) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1);
  return `${(value / 1024 ** index).toFixed(index > 1 ? 1 : 0)} ${units[index]}`;
}
function duration(seconds) {
  if (seconds == null) return "Không rõ";
  const days = Math.floor(seconds / 86400), hours = Math.floor((seconds % 86400) / 3600);
  return days ? `${days} ngày ${hours} giờ` : `${hours} giờ`;
}
function showToast(message, error = false) {
  const toast = $("#toast"); toast.textContent = message; toast.className = `toast${error ? " error" : ""}`;
  clearTimeout(showToast.timer); showToast.timer = setTimeout(() => toast.classList.add("hidden"), 3500);
}
async function api(path, options = {}) {
  const config = { ...options, headers: { ...(options.headers || {}) } };
  if (config.method && config.method !== "GET") config.headers["X-Dashboard-Token"] = state.csrf;
  if (config.body) config.headers["Content-Type"] = "application/json";
  const response = await fetch(path, config);
  let body = {}; try { body = await response.json(); } catch (_) {}
  if (!response.ok) throw new Error(body.error || `HTTP ${response.status}`);
  return body;
}

$$('.tab').forEach(button => button.addEventListener('click', () => {
  $$('.tab').forEach(item => item.classList.toggle('active', item === button));
  $$('.tab-panel').forEach(item => item.classList.remove('active'));
  $(`#${button.dataset.tab}Tab`).classList.add('active');
}));
$$('[data-system-panel]').forEach(button => button.addEventListener('click', () => {
  state.systemPanel = button.dataset.systemPanel;
  $$('[data-system-panel]').forEach(item => item.classList.toggle('active', item === button));
  renderSystemDetail();
}));
$$('[data-trading-panel]').forEach(button => button.addEventListener('click', () => {
  state.tradingPanel = button.dataset.tradingPanel;
  $$('[data-trading-panel]').forEach(item => item.classList.toggle('active', item === button));
  $$('.trading-panel').forEach(item => item.classList.toggle('active', item.id === `${state.tradingPanel}TradingPanel`));
}));

function metricCard(label, value, note, severity = "normal") {
  return `<div class="metric-card ${severity}"><div class="metric-label">${label}</div><div class="metric-value">${value}</div><div class="metric-note">${note}</div></div>`;
}
function renderSystem() {
  const data = state.system;
  $("#systemEmpty").classList.add("hidden"); $("#systemResults").classList.remove("hidden");
  $("#metricCards").innerHTML = [
    metricCard("CPU", data.cpu.percent == null ? "N/A" : `${data.cpu.percent}%`, `${data.host.cpu_count} core · Load ${data.cpu.load_average.join(" / ") || "N/A"}`, data.cpu.severity),
    metricCard("RAM", `${data.memory.percent}%`, `${bytes(data.memory.used)} / ${bytes(data.memory.total)}`, data.memory.severity),
    metricCard("Ổ đĩa", `${data.disk.percent}%`, `Còn ${bytes(data.disk.available)}`, data.disk.severity),
    metricCard("Uptime", duration(data.host.uptime_seconds), `${escapeHtml(data.host.hostname)} · ${escapeHtml(data.host.release)}`, "normal")
  ].join("");
  const alerts = [];
  if (data.disk.severity !== "normal") alerts.push([data.disk.severity, `Ổ đĩa đã dùng ${data.disk.percent}%, chỉ còn ${bytes(data.disk.available)}.`]);
  if (data.memory.severity !== "normal") alerts.push([data.memory.severity, `RAM đang sử dụng ${data.memory.percent}%.`]);
  if (data.systemd.available && data.systemd.counts.failed) alerts.push(["danger", `${data.systemd.counts.failed} dịch vụ systemd đang lỗi.`]);
  $("#alerts").innerHTML = alerts.map(([kind, text]) => `<div class="alert ${kind}">${escapeHtml(text)}</div>`).join("");
  $("#connectionBadge").textContent = `Đã kiểm tra ${new Date(data.checked_at).toLocaleTimeString("vi-VN")}`;
  $("#connectionBadge").className = "badge normal";
  renderSystemDetail();
}
function processTable(rows, sort) {
  return `<table><thead><tr><th>PID</th><th>Tiến trình</th><th>User</th><th>CPU</th><th>RAM</th><th>Dung lượng RAM</th><th>Thời gian</th></tr></thead><tbody>${rows.map(row => `<tr><td>${row.pid}</td><td><code>${escapeHtml(row.command)}</code></td><td>${escapeHtml(row.user)}</td><td>${row.cpu_percent}%</td><td>${row.memory_percent}%</td><td>${bytes(row.memory_bytes)}</td><td>${escapeHtml(row.elapsed)}</td></tr>`).join("")}</tbody></table>`;
}
function renderSystemDetail() {
  const root = $("#systemDetail"), data = state.system; if (!data) return;
  if (state.systemPanel === "cpu") root.innerHTML = processTable(data.top_cpu);
  if (state.systemPanel === "memory") root.innerHTML = processTable(data.top_memory);
  if (state.systemPanel === "systemd") {
    if (!data.systemd.available) root.innerHTML = `<div class="empty-state">${escapeHtml(data.systemd.reason)}</div>`;
    else root.innerHTML = `<p class="muted">Active ${data.systemd.counts.active} · Inactive ${data.systemd.counts.inactive} · Failed ${data.systemd.counts.failed}</p><table><thead><tr><th>Dịch vụ</th><th>Trạng thái</th><th>Khởi động cùng máy</th><th>Mô tả</th></tr></thead><tbody>${data.systemd.services.map(item => `<tr><td><code>${escapeHtml(item.name)}</code></td><td><span class="status-dot ${escapeHtml(item.active)}"></span>${escapeHtml(item.active)} / ${escapeHtml(item.sub)}</td><td>${escapeHtml(item.enabled)}</td><td>${escapeHtml(item.description)}</td></tr>`).join("")}</tbody></table>`;
  }
  if (state.systemPanel === "docker") {
    if (!data.docker.available) root.innerHTML = `<div class="empty-state">${escapeHtml(data.docker.reason)}</div>`;
    else root.innerHTML = `<p class="muted">Docker ${escapeHtml(data.docker.version)} · ${data.docker.counts.running}/${data.docker.counts.total} container đang chạy</p><table><thead><tr><th>Loại</th><th>Tổng</th><th>Đang dùng</th><th>Dung lượng</th><th>Có thể thu hồi</th></tr></thead><tbody>${data.docker.usage.map(item => `<tr><td>${escapeHtml(item.Type)}</td><td>${escapeHtml(item.TotalCount)}</td><td>${escapeHtml(item.Active)}</td><td>${escapeHtml(item.Size)}</td><td>${escapeHtml(item.Reclaimable)}</td></tr>`).join("")}</tbody></table>`;
  }
  if (state.systemPanel === "directories") {
    root.innerHTML = `<div class="directory-toolbar"><select id="scanPath">${state.scanRoots.map(path => `<option>${escapeHtml(path)}</option>`).join("")}</select><button id="scanBtn" class="button secondary">Phân tích dung lượng</button></div><div id="directoryResult" class="empty-state">Chọn phạm vi rồi bắt đầu phân tích. Thao tác có thể mất vài phút.</div>`;
    $("#scanBtn").addEventListener("click", scanDirectories);
  }
}
async function scanDirectories() {
  const button = $("#scanBtn"), path = $("#scanPath").value; button.disabled = true; button.textContent = "Đang quét…";
  try {
    const result = await api("/api/system/directories", { method: "POST", body: JSON.stringify({ path }) });
    $("#directoryResult").className = "";
    $("#directoryResult").innerHTML = `<p class="muted">Tổng cộng ${bytes(result.total)} trong ${escapeHtml(result.path)}</p><table><thead><tr><th>Thư mục</th><th>Dung lượng</th><th>Tỷ lệ</th></tr></thead><tbody>${result.entries.map(item => `<tr><td><code>${escapeHtml(item.path)}</code></td><td>${bytes(item.size)}</td><td>${result.total ? (item.size / result.total * 100).toFixed(1) : 0}%</td></tr>`).join("")}</tbody></table>${result.partial_errors.length ? `<p class="muted">Một số đường dẫn không đọc được do giới hạn quyền.</p>` : ""}`;
  } catch (error) { showToast(error.message, true); }
  finally { button.disabled = false; button.textContent = "Phân tích dung lượng"; }
}
$("#quickCheckBtn").addEventListener("click", async event => {
  const button = event.currentTarget; button.disabled = true; button.textContent = "Đang kiểm tra…";
  try { state.system = await api("/api/system/quick", { method: "POST", body: "{}" }); renderSystem(); }
  catch (error) { showToast(error.message, true); }
  finally { button.disabled = false; button.textContent = "Kiểm tra ngay"; }
});

function readNumber(id) { const value = $(id).value; return value === "" ? null : Number(value); }
function money(value) { return value == null ? "—" : `${new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value)} $`; }
function numberInput(field, value, extra = "") { return `<input data-field="${field}" type="number" min="0" step="any" value="${value ?? ""}" ${extra}>`; }

function emptyPhase() {
  return { entry_start: "", entry_end: "", target_expect_from: null, target_expect_to: null, max_drawdown: null, max_position: null, strategy: "", instruments: {
    XAU: { size: 0.01, stop_loss_usd: null, take_profit_usd: null },
    NAS100: { size: 0.1, stop_loss_usd: null, take_profit_usd: null },
    SP500: { size: 0.1, stop_loss_usd: null, take_profit_usd: null }
  }};
}
function phaseForm(name, value = emptyPhase()) {
  return `<section class="phase-editor" data-phase="${name}">
    <h3>${name.toUpperCase()}</h3>
    <div class="phase-time"><label>Từ<input data-field="entry_start" type="time" value="${escapeHtml(value.entry_start || "")}"></label><label>Đến<input data-field="entry_end" type="time" value="${escapeHtml(value.entry_end || "")}"></label></div>
    <div class="phase-targets"><label>Target Expect From ($)<input data-field="target_expect_from" type="number" min="0" step="any" value="${value.target_expect_from ?? value.target_total ?? ""}"></label><label>Target Expect To ($)<input data-field="target_expect_to" type="number" min="0" step="any" value="${value.target_expect_to ?? value.target_total ?? ""}"></label><label>Max Drawdown ($)<input data-field="max_drawdown" type="number" min="0" step="any" value="${value.max_drawdown ?? ""}"></label><label>Max Position<input data-field="max_position" type="number" min="0" step="1" value="${value.max_position ?? ""}"></label></div>
    <label>Chiến lược<textarea data-field="strategy" rows="2">${escapeHtml(value.strategy || "")}</textarea></label>
    <div class="instrument-head"><span>Cặp</span><span>Size</span><span>SL $</span><span>TP $</span></div>
    ${["XAU", "NAS100", "SP500"].map(symbol => { const item = value.instruments?.[symbol] || emptyPhase().instruments[symbol]; return `<div class="instrument-row" data-symbol="${symbol}"><b>${symbol === "SP500" ? "S&P500" : symbol}</b>${numberInput("size", item.size, "required")}${numberInput("stop_loss_usd", item.stop_loss_usd)}${numberInput("take_profit_usd", item.take_profit_usd)}</div>`; }).join("")}
  </section>`;
}
function phaseTime(value = {}) { return value.entry_start || value.entry_end ? `${escapeHtml(value.entry_start || "—")} – ${escapeHtml(value.entry_end || "—")}` : "—"; }
function targetExpect(value = {}) {
  const from = value.target_expect_from ?? value.target_total, to = value.target_expect_to ?? value.target_total;
  return from == null && to == null ? "—" : `${money(from)} – ${money(to)}`;
}
function phaseInfo(value = {}, name = "P") {
  const instruments = value.instruments || emptyPhase().instruments;
  const rows = ["XAU", "NAS100", "SP500"].map(symbol => { const item = instruments[symbol] || {}; return `<div class="phase-info-instrument"><b>${symbol === "SP500" ? "S&P500" : symbol}</b><span>Size ${item.size ?? "—"}</span><span>SL ${money(item.stop_loss_usd)}</span><span>TP ${money(item.take_profit_usd)}</span></div>`; }).join("");
  return `<span class="phase-info" tabindex="0" aria-label="Xem chi tiết ${name}">ⓘ<span class="phase-tooltip" role="tooltip"><strong>${name} · ${phaseTime(value)}</strong><span>Target Expect: ${targetExpect(value)}</span><span>Max Drawdown: ${money(value.max_drawdown)}</span><span>Max Position: ${value.max_position ?? "—"}</span><span>Chiến lược: ${escapeHtml(value.strategy || "—")}</span><span class="phase-tooltip-title">Cấu hình sản phẩm</span>${rows}</span></span>`;
}
function renderLevels() {
  $("#levelTableBody").innerHTML = state.levels.map((level, index) => {
    const phases = [level.p1 || emptyPhase(), level.p2 || emptyPhase(), level.p3 || emptyPhase()];
    const actions = `<div class="row-actions level-actions"><button class="icon-button edit-level" data-index="${index}" type="button" aria-label="Sửa Level" title="Sửa">✎</button><button class="icon-button clone-level" data-index="${index}" type="button" aria-label="Clone Level" title="Clone">⧉</button><button class="icon-button move-level-up" data-index="${index}" type="button" aria-label="Đưa lên" title="Đưa lên">↑</button><button class="icon-button move-level-down" data-index="${index}" type="button" aria-label="Đưa xuống" title="Đưa xuống">↓</button><button class="icon-button delete-level" data-index="${index}" type="button" aria-label="Xóa Level" title="Xóa">×</button></div>`;
    return `<tr class="level-summary-row"><td rowspan="4" class="level-number">L${index + 1}</td><td rowspan="4" class="level-cap">${money(level.cap)}</td>${phases.map((phase, phaseIndex) => `<td class="phase-time-summary"><div class="phase-time-content"><span>${phaseTime(phase)}</span>${phaseInfo(phase, `P${phaseIndex + 1}`)}</div></td>`).join("")}<td rowspan="4">${actions}</td></tr>
      <tr class="level-detail-row">${phases.map(phase => `<td><span>Target Expect:</span> <strong>${targetExpect(phase)}</strong></td>`).join("")}</tr>
      <tr class="level-detail-row">${phases.map(phase => `<td><span>Max Drawdown:</span> <strong>${money(phase.max_drawdown)}</strong></td>`).join("")}</tr>
      <tr class="level-detail-row">${phases.map(phase => `<td><span>Max Position:</span> <strong>${phase.max_position ?? "—"}</strong></td>`).join("")}</tr>`;
  }).join("");
  $("#levelEmpty").classList.toggle("hidden", state.levels.length > 0);
  $(".level-table-wrap").classList.toggle("hidden", state.levels.length === 0);
  $$(".edit-level").forEach(button => button.addEventListener("click", () => openLevel(Number(button.dataset.index))));
  $$(".clone-level").forEach(button => button.addEventListener("click", () => cloneLevel(Number(button.dataset.index))));
  $$(".move-level-up").forEach(button => button.addEventListener("click", () => moveLevel(Number(button.dataset.index), -1)));
  $$(".move-level-down").forEach(button => button.addEventListener("click", () => moveLevel(Number(button.dataset.index), 1)));
  $$(".delete-level").forEach(button => button.addEventListener("click", () => deleteLevel(Number(button.dataset.index))));
}
function collectPhase(root) {
  const instruments = {};
  $$(".instrument-row", root).forEach(row => instruments[row.dataset.symbol] = {
    size: Number($('[data-field="size"]', row).value),
    stop_loss_usd: $('[data-field="stop_loss_usd"]', row).value,
    take_profit_usd: $('[data-field="take_profit_usd"]', row).value
  });
  return { entry_start: $('[data-field="entry_start"]', root).value, entry_end: $('[data-field="entry_end"]', root).value, target_expect_from: $('[data-field="target_expect_from"]', root).value, target_expect_to: $('[data-field="target_expect_to"]', root).value, max_drawdown: $('[data-field="max_drawdown"]', root).value, max_position: $('[data-field="max_position"]', root).value, strategy: $('[data-field="strategy"]', root).value, instruments };
}
async function persistLevels(message = "Đã lưu Overview") {
  const result = await api("/api/trading/levels", { method: "PUT", body: JSON.stringify({ levels: state.levels }) });
  state.levels = result.levels; renderLevels(); showToast(message);
}
function openLevel(index = -1) {
  const level = index >= 0 ? state.levels[index] : null;
  $("#levelForm").reset(); $("#levelId").value = level?.id || ""; $("#levelDialogTitle").textContent = level ? `Sửa Level L${index + 1}` : "Thêm Level"; $("#levelCap").value = level?.cap ?? "";
  $("#levelPhaseForms").innerHTML = ["p1", "p2", "p3"].map(name => phaseForm(name, level?.[name] || emptyPhase())).join("");
  $("#levelDialog").showModal();
}
async function moveLevel(index, offset) {
  const destination = index + offset; if (destination < 0 || destination >= state.levels.length) return;
  [state.levels[index], state.levels[destination]] = [state.levels[destination], state.levels[index]];
  try { await persistLevels("Đã sắp xếp Level"); } catch (error) { showToast(error.message, true); await loadJournal(); }
}
async function cloneLevel(index) {
  const previous = [...state.levels], cloned = JSON.parse(JSON.stringify(state.levels[index]));
  cloned.id = crypto.randomUUID(); state.levels.splice(index + 1, 0, cloned);
  try { await persistLevels(`Đã clone Level L${index + 1}`); }
  catch (error) { state.levels = previous; renderLevels(); showToast(error.message, true); }
}
async function deleteLevel(index) {
  if (!confirm(`Xóa Level L${index + 1}?`)) return;
  const previous = state.levels; state.levels = state.levels.filter((_, itemIndex) => itemIndex !== index);
  try { await persistLevels("Đã xóa Level"); } catch (error) { state.levels = previous; renderLevels(); showToast(error.message, true); }
}

async function loadCashFlowsSafely() {
  try { return await api("/api/trading/cash-flows"); }
  catch (_) { return { cash_flows: [] }; }
}

async function loadJournal() {
  const [settings, levels, tradeData, cashFlowData] = await Promise.all([api("/api/trading/settings"), api("/api/trading/levels"), api("/api/trading/trades"), loadCashFlowsSafely()]);
  state.settings = settings; state.levels = levels.levels; state.trades = tradeData.trades; state.cashFlows = cashFlowData.cash_flows; state.currentCapital = tradeData.current_cap;
  $("#initialCap").value = settings.initial_cap; $("#contractXau").value = settings.contract_sizes.XAU; $("#contractNas").value = settings.contract_sizes.NAS100; $("#contractSp").value = settings.contract_sizes.SP500;
  renderLevels(); renderHistory(); renderCashFlows(); renderReport();
}
$("#saveSettingsBtn").addEventListener("click", async () => {
  try { state.settings = await api("/api/trading/settings", { method: "PUT", body: JSON.stringify({ initial_cap: readNumber("#initialCap"), contract_sizes: { XAU: readNumber("#contractXau"), NAS100: readNumber("#contractNas"), SP500: readNumber("#contractSp") } }) }); await loadTrades(); showToast("Đã lưu cấu hình"); }
  catch (error) { showToast(error.message, true); }
});
$("#toggleSettingsBtn").addEventListener("click", event => {
  const content = $("#settingsContent"), expanded = event.currentTarget.getAttribute("aria-expanded") === "true";
  content.classList.toggle("hidden", expanded);
  event.currentTarget.setAttribute("aria-expanded", String(!expanded));
  event.currentTarget.setAttribute("aria-label", expanded ? "Mở cấu hình" : "Thu gọn cấu hình");
  event.currentTarget.textContent = expanded ? "+" : "−";
});
$("#addLevelBtn").addEventListener("click", () => openLevel());
$("#closeLevelDialogBtn").addEventListener("click", () => $("#levelDialog").close());
$("#cancelLevelBtn").addEventListener("click", () => $("#levelDialog").close());
$("#levelForm").addEventListener("submit", async event => {
  event.preventDefault();
  const id = $("#levelId").value, existingIndex = state.levels.findIndex(level => level.id === id);
  const level = { id: id || crypto.randomUUID(), cap: readNumber("#levelCap"), p1: collectPhase($('[data-phase="p1"]', $("#levelPhaseForms"))), p2: collectPhase($('[data-phase="p2"]', $("#levelPhaseForms"))), p3: collectPhase($('[data-phase="p3"]', $("#levelPhaseForms"))) };
  const previous = [...state.levels];
  if (existingIndex >= 0) state.levels[existingIndex] = level; else state.levels.push(level);
  try { await persistLevels(existingIndex >= 0 ? "Đã cập nhật Level" : "Đã thêm Level"); $("#levelDialog").close(); }
  catch (error) { state.levels = previous; renderLevels(); showToast(error.message, true); }
});

function bucketKey(openedAt, bucket) {
  const date = new Date(openedAt); const hours = bucket === "4h" ? Math.floor(date.getHours() / 4) * 4 : bucket === "1d" ? 0 : date.getHours();
  const day = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
  return bucket === "1d" ? day : `${day} ${String(hours).padStart(2, "0")}:00`;
}
function filteredTrades(startSelector, endSelector) {
  const start = $(startSelector).value, end = $(endSelector).value;
  return state.trades.filter(trade => { const day = trade.opened_at.slice(0, 10); return (!start || day >= start) && (!end || day <= end); });
}
function holdingLabel(minutes) { if (minutes == null) return "—"; if (minutes < 60) return `${Math.round(minutes)} phút`; const hours = minutes / 60; return hours < 24 ? `${hours.toFixed(1)} giờ` : `${(hours / 24).toFixed(1)} ngày`; }
function median(values) { if (!values.length) return null; const sorted = [...values].sort((a, b) => a - b), middle = Math.floor(sorted.length / 2); return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2; }
function analysisSeries(closed) {
  let cap = Number(state.settings?.initial_cap || 0);
  return [...closed].sort((a, b) => a.closed_at.localeCompare(b.closed_at) || a.created_at.localeCompare(b.created_at) || a.id.localeCompare(b.id)).map(trade => ({ ...trade, analysis_cap: cap += trade.pnl }));
}
function drawdown(closed) {
  if (!closed.length) return { amount: 0, percent: 0 };
  let peak = Number(state.settings?.initial_cap || 0), best = { amount: 0, percent: 0 };
  closed.forEach(trade => { peak = Math.max(peak, trade.analysis_cap); const amount = peak - trade.analysis_cap, percent = peak > 0 ? amount / peak * 100 : 0; if (percent > best.percent) best = { amount, percent }; });
  return best;
}
function barChart(entries) {
  if (!entries.length) return `<div class="chart-empty">Chưa có dữ liệu</div>`;
  const width = 700, height = 210, pad = 28, max = Math.max(...entries.map(item => item[1]), 1), slot = (width - pad * 2) / entries.length;
  return `<svg viewBox="0 0 ${width} ${height}" role="img">${entries.map(([label, value], index) => { const h = value / max * 145, x = pad + index * slot + slot * .15, y = 165 - h; return `<g><rect x="${x}" y="${y}" width="${slot * .7}" height="${h}" rx="4"/><text x="${x + slot * .35}" y="${y - 6}" text-anchor="middle">${value}</text><text x="${x + slot * .35}" y="190" text-anchor="middle">${escapeHtml(label.slice(5))}</text></g>`; }).join("")}</svg>`;
}
function lineChart(trades) {
  if (!trades.length) return `<div class="chart-empty">Chưa có dữ liệu</div>`;
  const values = [Number(state.settings?.initial_cap || 0), ...trades.map(item => item.analysis_cap)];
  const width = 900, height = 230, pad = 28, min = Math.min(...values), max = Math.max(...values), range = max - min || 1;
  const points = values.map((value, index) => `${pad + index * (width - pad * 2) / Math.max(values.length - 1, 1)},${height - pad - (value - min) / range * (height - pad * 2)}`).join(" ");
  return `<svg viewBox="0 0 ${width} ${height}" role="img"><polyline points="${points}" fill="none" stroke="var(--accent)" stroke-width="3"/><text x="${pad}" y="18">${escapeHtml(money(max))}</text><text x="${pad}" y="${height - 6}">${escapeHtml(money(min))}</text></svg>`;
}
function outcomeBars(wins, losses, flat) {
  const entries = [["Thắng", wins, "outcome-win"], ["Thua", losses, "outcome-loss"], ["Hòa", flat, "outcome-flat"]], maximum = Math.max(wins, losses, flat, 1);
  return `<svg viewBox="0 0 430 210" role="img">${entries.map(([label, value, className], index) => `<g><text x="10" y="${48 + index * 58}">${label}</text><rect class="${className}" x="70" y="${28 + index * 58}" width="${value / maximum * 300}" height="28" rx="6"/><text x="${80 + value / maximum * 300}" y="${48 + index * 58}">${value}</text></g>`).join("")}</svg>`;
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
  const end = new Date(), start = new Date(); start.setDate(end.getDate() - days + 1);
  $("#reportStart").value = localDateValue(start); $("#reportEnd").value = localDateValue(end);
  $("#reportCustomRange").classList.add("hidden");
  $$('[data-report-days]').forEach(button => button.classList.toggle("active", Number(button.dataset.reportDays) === days));
  $("#customReportRange").classList.remove("active");
}
function renderPnlCalendar() {
  const year = state.reportMonth.getFullYear(), month = state.reportMonth.getMonth();
  $("#reportMonthLabel").textContent = `${year}-${String(month + 1).padStart(2, "0")}`;
  const daily = {};
  state.trades.filter(trade => trade.pnl != null && trade.closed_at).forEach(trade => {
    const key = trade.closed_at.slice(0, 10), date = new Date(`${key}T00:00`);
    if (date.getFullYear() === year && date.getMonth() === month) daily[key] = (daily[key] || 0) + trade.pnl;
  });
  const firstOffset = (new Date(year, month, 1).getDay() + 6) % 7, daysInMonth = new Date(year, month + 1, 0).getDate(), cells = [];
  for (let index = 0; index < firstOffset; index += 1) cells.push(`<div class="calendar-day calendar-blank"></div>`);
  for (let day = 1; day <= daysInMonth; day += 1) {
    const key = `${year}-${String(month + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`, pnl = daily[key] || 0;
    cells.push(`<div class="calendar-day ${pnl > 0 ? "profit-day" : pnl < 0 ? "loss-day" : "flat-day"}"><strong>${day}</strong><span>${pnl > 0 ? "+" : ""}${pnl.toFixed(2)}</span></div>`);
  }
  $("#reportCalendar").innerHTML = cells.join("");

  const monthPrefix = `${year}-${String(month + 1).padStart(2, "0")}`, monthTrades = state.trades.filter(trade => trade.opened_at.startsWith(monthPrefix)), monthClosed = state.trades.filter(trade => trade.pnl != null && trade.closed_at?.startsWith(monthPrefix)), monthPnl = monthClosed.reduce((sum, trade) => sum + trade.pnl, 0), monthWins = monthClosed.filter(trade => trade.pnl > 0).length;
  const initialCap = Number(state.settings?.initial_cap || 0), roi = initialCap ? monthPnl / initialCap * 100 : 0;
  const allClosed = state.trades.filter(trade => trade.cap_after != null).sort((a, b) => a.closed_at.localeCompare(b.closed_at) || a.created_at.localeCompare(b.created_at) || a.id.localeCompare(b.id));
  const currentCapital = state.currentCapital ?? (allClosed.length ? allClosed[allClosed.length - 1].cap_after : initialCap), allOpen = state.trades.filter(trade => trade.pnl == null).length;
  $("#reportSummary").innerHTML = [
    ["P&L giao dịch tháng ($)", signedMoney(monthPnl), monthPnl], ["ROI", `${roi.toFixed(2)}%`, roi], ["Tỷ lệ thắng", `${monthClosed.length ? (monthWins / monthClosed.length * 100).toFixed(2) : "0.00"}%`, null], ["Tổng vị thế", monthTrades.length, null], ["Vốn còn lại", money(currentCapital), currentCapital - initialCap], ["Lệnh đang mở", allOpen, null]
  ].map(([label, value, tone]) => `<div><span>${label}</span><strong class="${tone > 0 ? "positive" : tone < 0 ? "negative" : ""}">${value}</strong></div>`).join("");
}
function renderSymbolRanking(trades) {
  const totals = { XAU: 0, NAS100: 0, SP500: 0 };
  trades.filter(trade => trade.pnl != null).forEach(trade => totals[trade.symbol] += trade.pnl);
  const rows = Object.entries(totals).sort((a, b) => b[1] - a[1]), maximum = Math.max(...rows.map(([, value]) => Math.abs(value)), 1);
  $("#symbolRanking").innerHTML = rows.map(([symbol, value]) => `<div class="ranking-row"><strong>${symbol === "SP500" ? "S&P500" : symbol}</strong><progress class="${value >= 0 ? "ranking-positive" : "ranking-negative"}" max="${maximum}" value="${Math.abs(value)}"></progress><span class="${value > 0 ? "positive" : value < 0 ? "negative" : ""}">${signedMoney(value)}</span></div>`).join("");
}
function renderHistory() {
  const filtered = filteredTrades("#historyStart", "#historyEnd"), bucket = $("#historyBucket").value;
  const totalPages = Math.max(1, Math.ceil(filtered.length / state.historyPageSize));
  state.historyPage = Math.min(Math.max(state.historyPage, 1), totalPages);
  const startIndex = (state.historyPage - 1) * state.historyPageSize, trades = filtered.slice(startIndex, startIndex + state.historyPageSize);
  const keys = [...new Set(filtered.map(trade => bucketKey(trade.opened_at, bucket)))].sort(), colorByKey = Object.fromEntries(keys.map((key, index) => [key, index % 6]));
  $("#tradeTableBody").innerHTML = trades.map(trade => { const opened = new Date(trade.opened_at), closedAt = trade.closed_at ? new Date(trade.closed_at) : null; return `<tr class="bucket-${colorByKey[bucketKey(trade.opened_at, bucket)]}"><td>${opened.toLocaleDateString("vi-VN")}</td><td>${opened.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })}</td><td><code>${trade.symbol === "SP500" ? "S&P500" : trade.symbol}</code></td><td><span class="direction ${trade.direction}">${trade.direction.toUpperCase()}</span></td><td>${trade.size}</td><td>${trade.open_price}</td><td>${closedAt ? closedAt.toLocaleString("vi-VN", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—"}</td><td>${trade.close_price ?? "—"}</td><td>${money(trade.fee)}</td><td class="${trade.pnl > 0 ? "positive" : trade.pnl < 0 ? "negative" : ""}">${money(trade.pnl)}</td><td>${money(trade.cap_after)}</td><td class="note-cell">${escapeHtml(trade.note || "—")}</td><td><div class="row-actions"><button class="button secondary small edit-trade" data-id="${trade.id}">Sửa</button><button class="button danger small delete-trade" data-id="${trade.id}">Xóa</button></div></td></tr>`; }).join("");
  $("#tradeEmpty").classList.toggle("hidden", filtered.length > 0); $(".trade-table-wrap").classList.toggle("hidden", filtered.length === 0);
  $("#historyPageInfo").textContent = filtered.length ? `${startIndex + 1}–${Math.min(startIndex + state.historyPageSize, filtered.length)} / ${filtered.length} record · Trang ${state.historyPage}/${totalPages}` : "0 record";
  $("#previousHistoryPage").disabled = state.historyPage <= 1;
  $("#nextHistoryPage").disabled = state.historyPage >= totalPages;
  $("#historyPageSize").value = String(state.historyPageSize);
  $$(".edit-trade").forEach(button => button.addEventListener("click", () => openTrade(state.trades.find(trade => trade.id === button.dataset.id))));
  $$(".delete-trade").forEach(button => button.addEventListener("click", () => deleteTrade(button.dataset.id)));
}
function renderCashFlows() {
  $("#cashFlowTableBody").innerHTML = state.cashFlows.map(item => {
    const [date, time] = localParts(item.occurred_at), isDeposit = item.direction === "deposit";
    return `<tr><td>${new Date(`${date}T00:00`).toLocaleDateString("vi-VN")}</td><td>${escapeHtml(time.slice(0, 5))}</td><td><span class="direction ${isDeposit ? "buy" : "sell"}">${isDeposit ? "NẠP" : "RÚT"}</span></td><td class="${isDeposit ? "positive" : "negative"}">${isDeposit ? "+" : "−"}${money(item.amount)}</td><td><div class="row-actions"><button class="button secondary small edit-cash-flow" data-id="${item.id}">Sửa</button><button class="button danger small delete-cash-flow" data-id="${item.id}">Xóa</button></div></td></tr>`;
  }).join("");
  $("#cashFlowEmpty").classList.toggle("hidden", state.cashFlows.length > 0);
  $(".cash-flow-table-wrap").classList.toggle("hidden", state.cashFlows.length === 0);
  $$(".edit-cash-flow").forEach(button => button.addEventListener("click", () => openCashFlow(state.cashFlows.find(item => item.id === button.dataset.id))));
  $$(".delete-cash-flow").forEach(button => button.addEventListener("click", () => deleteCashFlow(button.dataset.id)));
}
function renderReport() {
  const trades = filteredTrades("#reportStart", "#reportEnd"), closed = trades.filter(trade => trade.pnl != null), analysisClosed = analysisSeries(closed), bucket = $("#reportBucket").value;
  const wins = closed.filter(item => item.pnl > 0).length, losses = closed.filter(item => item.pnl < 0).length, flat = closed.length - wins - losses, openCount = trades.length - closed.length, holdings = closed.map(item => item.holding_minutes), dd = drawdown(analysisClosed);
  const remainingCapital = analysisClosed.length ? analysisClosed[analysisClosed.length - 1].analysis_cap : Number(state.settings?.initial_cap || 0);
  $("#journalMetrics").innerHTML = [metricCard("Vốn còn lại", money(remainingCapital), "Cap sau các lệnh đã đóng"), metricCard("Lệnh đang mở", openCount, `${trades.length} lệnh trong phạm vi`), metricCard("Lệnh đã đóng", closed.length, `${wins} thắng · ${losses} thua`), metricCard("Thời gian giữ TB", holdingLabel(holdings.length ? holdings.reduce((a, b) => a + b, 0) / holdings.length : null), `Trung vị ${holdingLabel(median(holdings))}`), metricCard("P&L", money(closed.reduce((sum, item) => sum + item.pnl, 0)), `${wins} thắng · ${losses} thua`), metricCard("Max Drawdown", money(dd.amount), `${dd.percent.toFixed(2)}%`, dd.amount ? "danger" : "normal")].join("");
  const frequency = Object.entries(trades.reduce((map, trade) => { const key = bucketKey(trade.opened_at, bucket); map[key] = (map[key] || 0) + 1; return map; }, {})).sort(([a], [b]) => a.localeCompare(b));
  $("#frequencyChart").innerHTML = barChart(frequency);
  $("#outcomeChart").innerHTML = closed.length ? outcomeBars(wins, losses, flat) : `<div class="chart-empty">Chưa có dữ liệu</div>`;
  $("#equityChart").innerHTML = lineChart(analysisClosed);
  renderPnlCalendar(); renderSymbolRanking(trades);
}
async function loadTrades() { const result = await api("/api/trading/trades"); state.trades = result.trades; state.currentCapital = result.current_cap; renderHistory(); renderReport(); }
async function refreshFinancialData() {
  const [tradeData, cashFlowData] = await Promise.all([api("/api/trading/trades"), loadCashFlowsSafely()]);
  state.trades = tradeData.trades; state.currentCapital = tradeData.current_cap; state.cashFlows = cashFlowData.cash_flows;
  renderHistory(); renderCashFlows(); renderReport();
}
function localParts(value) { if (!value) return ["", ""]; return value.split("T"); }
function localToday() { const date = new Date(), offset = date.getTimezoneOffset() * 60000; return new Date(date.getTime() - offset).toISOString().slice(0, 10); }
function openTrade(trade = null) {
  $("#tradeForm").reset(); $("#tradeId").value = trade?.id || ""; $("#tradeDialogTitle").textContent = trade ? "Sửa lệnh" : "Thêm lệnh";
  const opened = localParts(trade?.opened_at), closed = localParts(trade?.closed_at);
  $("#tradeDate").value = opened[0] || localToday(); $("#tradeOpenTime").value = opened[1]?.slice(0, 5) || "";
  $("#tradeSymbol").value = trade?.symbol || "XAU"; $("#tradeDirection").value = trade?.direction || "buy"; $("#tradeSize").value = trade?.size ?? 0.01; $("#tradeOpenPrice").value = trade?.open_price ?? "";
  $("#tradeCloseDate").value = closed[0] || ""; $("#tradeCloseTime").value = closed[1]?.slice(0, 5) || ""; $("#tradeClosePrice").value = trade?.close_price ?? ""; $("#tradeFee").value = trade?.fee ?? 0; $("#tradeNote").value = trade?.note || "";
  $("#tradeDialog").showModal();
}
function collectTrade() {
  const closedDate = $("#tradeCloseDate").value, closedTime = $("#tradeCloseTime").value;
  return { opened_at: `${$("#tradeDate").value}T${$("#tradeOpenTime").value}`, symbol: $("#tradeSymbol").value, direction: $("#tradeDirection").value, size: readNumber("#tradeSize"), open_price: readNumber("#tradeOpenPrice"), closed_at: closedDate && closedTime ? `${closedDate}T${closedTime}` : "", close_price: readNumber("#tradeClosePrice"), fee: readNumber("#tradeFee"), note: $("#tradeNote").value };
}
$("#newTradeBtn").addEventListener("click", () => openTrade());
$("#closeTradeDialogBtn").addEventListener("click", () => $("#tradeDialog").close()); $("#cancelTradeBtn").addEventListener("click", () => $("#tradeDialog").close());
$("#tradeSymbol").addEventListener("change", event => { if (!$("#tradeId").value) $("#tradeSize").value = event.target.value === "XAU" ? 0.01 : 0.1; });
$("#tradeForm").addEventListener("submit", async event => { event.preventDefault(); const id = $("#tradeId").value; try { await api(id ? `/api/trading/trades/${id}` : "/api/trading/trades", { method: id ? "PUT" : "POST", body: JSON.stringify(collectTrade()) }); $("#tradeDialog").close(); await loadTrades(); showToast("Đã lưu lệnh"); } catch (error) { showToast(error.message, true); } });
async function deleteTrade(id) { if (!confirm("Xóa lệnh này? Cap và Drawdown sẽ được tính lại.")) return; try { await api(`/api/trading/trades/${id}`, { method: "DELETE" }); await loadTrades(); showToast("Đã xóa lệnh"); } catch (error) { showToast(error.message, true); } }
function openCashFlow(item = null) {
  $("#cashFlowForm").reset(); $("#cashFlowId").value = item?.id || ""; $("#cashFlowDialogTitle").textContent = item ? "Sửa nạp/rút" : "Thêm nạp/rút";
  const [date, time] = localParts(item?.occurred_at);
  $("#cashFlowDate").value = date || localToday(); $("#cashFlowTime").value = time?.slice(0, 5) || ""; $("#cashFlowDirection").value = item?.direction || "deposit"; $("#cashFlowAmount").value = item?.amount ?? "";
  $("#cashFlowDialog").showModal();
}
$("#newCashFlowBtn").addEventListener("click", () => openCashFlow());
$("#closeCashFlowDialogBtn").addEventListener("click", () => $("#cashFlowDialog").close());
$("#cancelCashFlowBtn").addEventListener("click", () => $("#cashFlowDialog").close());
$("#cashFlowForm").addEventListener("submit", async event => {
  event.preventDefault(); const id = $("#cashFlowId").value;
  const payload = { occurred_at: `${$("#cashFlowDate").value}T${$("#cashFlowTime").value}`, direction: $("#cashFlowDirection").value, amount: readNumber("#cashFlowAmount") };
  try { await api(id ? `/api/trading/cash-flows/${id}` : "/api/trading/cash-flows", { method: id ? "PUT" : "POST", body: JSON.stringify(payload) }); $("#cashFlowDialog").close(); await refreshFinancialData(); showToast("Đã lưu thông tin nạp/rút"); }
  catch (error) { showToast(error.message, true); }
});
async function deleteCashFlow(id) {
  if (!confirm("Xóa thông tin nạp/rút này? Vốn hiện tại sẽ được tính lại.")) return;
  try { await api(`/api/trading/cash-flows/${id}`, { method: "DELETE" }); await refreshFinancialData(); showToast("Đã xóa thông tin nạp/rút"); }
  catch (error) { showToast(error.message, true); }
}
$$('#historyStart, #historyEnd, #historyBucket').forEach(input => input.addEventListener('change', () => { state.historyPage = 1; renderHistory(); }));
$("#historyPageSize").addEventListener("change", event => { state.historyPageSize = Number(event.target.value); state.historyPage = 1; renderHistory(); });
$("#previousHistoryPage").addEventListener("click", () => { state.historyPage -= 1; renderHistory(); });
$("#nextHistoryPage").addEventListener("click", () => { state.historyPage += 1; renderHistory(); });
$$('#reportStart, #reportEnd, #reportBucket').forEach(input => input.addEventListener('change', renderReport));
$$('[data-report-days]').forEach(button => button.addEventListener("click", () => { applyReportRange(Number(button.dataset.reportDays)); renderReport(); }));
$("#customReportRange").addEventListener("click", event => { $("#reportCustomRange").classList.remove("hidden"); $$('[data-report-days]').forEach(button => button.classList.remove("active")); event.currentTarget.classList.add("active"); });
$("#previousReportMonth").addEventListener("click", () => { state.reportMonth = new Date(state.reportMonth.getFullYear(), state.reportMonth.getMonth() - 1, 1); renderPnlCalendar(); });
$("#nextReportMonth").addEventListener("click", () => { state.reportMonth = new Date(state.reportMonth.getFullYear(), state.reportMonth.getMonth() + 1, 1); renderPnlCalendar(); });
applyReportRange(180);

(async function init() {
  try {
    const config = await api("/api/config"); state.csrf = config.csrf_token; state.scanRoots = config.scan_roots;
    $("#connectionBadge").textContent = config.authentication_enabled ? "Đã bảo vệ" : "Chỉ truy cập nội bộ"; $("#connectionBadge").className = "badge normal";
    await loadJournal();
  } catch (error) { $("#connectionBadge").textContent = "Mất kết nối"; $("#connectionBadge").className = "badge danger"; showToast(error.message, true); }
})();

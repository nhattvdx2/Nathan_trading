import { CommonModule } from "@angular/common";
import { Component, OnInit, computed, inject, signal } from "@angular/core";
import { FormBuilder, ReactiveFormsModule, Validators } from "@angular/forms";
import { forkJoin } from "rxjs";
import { ApiService } from "./core/api.service";
import { CalendarEvent, InstrumentConfig, LevelConfig, MainTab, MarketNewsItem, MarketView, PhaseConfig } from "./core/models";

@Component({
  selector: "app-root",
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  templateUrl: "./app.component.html",
  styleUrl: "./app.component.css",
})
export class AppComponent implements OnInit {
  readonly api = inject(ApiService);
  private readonly fb = inject(FormBuilder);

  readonly mainTab = signal<MainTab>("trading");
  readonly tradingView = signal<"overview" | "history" | "report">("overview");
  readonly marketView = signal<MarketView>("news");
  readonly toast = signal<{ message: string; error: boolean } | null>(null);
  readonly loading = signal(false);
  readonly system = signal<any | null>(null);
  readonly levels = signal<LevelConfig[]>([]);
  readonly trades = signal<any[]>([]);
  readonly tradeStats = signal<any | null>(null);
  readonly settings = signal<any | null>(null);
  readonly marketNews = signal<MarketNewsItem[]>([]);
  readonly calendarEvents = signal<CalendarEvent[]>([]);
  readonly youtubeSummary = signal<any | null>(null);
  readonly youtubeBusy = signal(false);
  readonly editingIndex = signal<number | null>(null);
  readonly showLevelDialog = signal(false);
  readonly showTradeDialog = signal(false);

  readonly savedNews = computed(() => this.marketNews().filter((item) => item.saved));

  readonly levelForm = this.fb.group({
    id: [""],
    cap: ["", Validators.required],
    target_expect: [""],
    max_drawdown: [""],
    standard_size: [""],
    p1: this.phaseGroup(),
    p2: this.phaseGroup(),
    p3: this.phaseGroup(),
  });

  readonly youtubeForm = this.fb.group({
    url: ["", Validators.required],
  });

  readonly tradeForm = this.fb.group({
    date: [new Date().toISOString().slice(0, 10), Validators.required],
    open_time: ["08:00", Validators.required],
    symbol: ["XAU", Validators.required],
    direction: ["buy", Validators.required],
    size: ["0.01", Validators.required],
    open_price: ["", Validators.required],
    close_date: [""],
    close_time: [""],
    close_price: [""],
    fee: ["0", Validators.required],
    note: [""],
  });

  readonly phaseNames = ["p1", "p2", "p3"] as const;
  readonly symbols = ["XAU", "NAS100", "SP500"] as const;

  ngOnInit(): void {
    this.loading.set(true);
    this.api.loadConfig().subscribe({
      next: () => this.loadInitialData(),
      error: (error) => this.showToast(error.message || "Không đọc được cấu hình", true),
    });
  }

  setMainTab(tab: MainTab): void {
    this.mainTab.set(tab);
  }

  setMarketView(view: MarketView): void {
    this.marketView.set(view);
  }

  setTradingView(view: "overview" | "history" | "report"): void {
    this.tradingView.set(view);
  }

  loadInitialData(): void {
    forkJoin({
      settings: this.api.get<any>("/api/trading/settings"),
      levels: this.api.get<{ levels: LevelConfig[] }>("/api/trading/levels"),
      trades: this.api.get<any>("/api/trading/trades"),
      news: this.api.get<any>("/api/market/news"),
      calendar: this.api.get<any>("/api/market/calendar"),
    }).subscribe({
      next: ({ settings, levels, trades, news, calendar }) => {
        this.settings.set(settings);
        this.levels.set(levels.levels || []);
        this.trades.set(trades.trades || []);
        this.tradeStats.set(trades);
        this.marketNews.set(news.articles || []);
        this.calendarEvents.set(calendar.events || []);
        this.loading.set(false);
      },
      error: (error) => {
        this.loading.set(false);
        this.showToast(error.message || "Không tải được dữ liệu", true);
      },
    });
  }

  quickCheck(): void {
    this.loading.set(true);
    this.api.post<any>("/api/system/quick", {}).subscribe({
      next: (result) => {
        this.system.set(result);
        this.loading.set(false);
        this.showToast("Đã kiểm tra VPS");
      },
      error: (error) => {
        this.loading.set(false);
        this.showToast(error.message || "Không kiểm tra được VPS", true);
      },
    });
  }

  refreshNews(): void {
    this.loading.set(true);
    this.api.post<any>("/api/market/news/refresh", {}).subscribe({
      next: (result) => {
        this.marketNews.set(result.articles || []);
        this.loading.set(false);
        this.showToast("Đã cập nhật tin thị trường");
      },
      error: (error) => {
        this.loading.set(false);
        this.showToast(error.message || "Không cập nhật được tin", true);
      },
    });
  }

  refreshCalendar(): void {
    this.loading.set(true);
    this.api.post<any>("/api/market/calendar/refresh", {}).subscribe({
      next: (result) => {
        this.calendarEvents.set(result.events || []);
        this.loading.set(false);
        this.showToast("Đã cập nhật lịch kinh tế");
      },
      error: (error) => {
        this.loading.set(false);
        this.showToast(error.message || "Không cập nhật được lịch", true);
      },
    });
  }

  openLevel(index: number | null = null): void {
    this.editingIndex.set(index);
    const level = index == null ? this.emptyLevel() : this.levels()[index];
    this.levelForm.reset(this.formValue(level));
    this.showLevelDialog.set(true);
  }

  closeLevel(): void {
    this.showLevelDialog.set(false);
  }

  saveLevel(): void {
    if (this.levelForm.invalid) {
      this.levelForm.markAllAsTouched();
      return;
    }
    const value = this.levelForm.getRawValue();
    const level = this.normalizeLevelForm(value);
    const next = [...this.levels()];
    const index = this.editingIndex();
    if (index == null) next.push(level);
    else next[index] = level;

    this.api.put<{ levels: LevelConfig[] }>("/api/trading/levels", { levels: next }).subscribe({
      next: (result) => {
        this.levels.set(result.levels || []);
        this.showLevelDialog.set(false);
        this.showToast(index == null ? "Đã thêm Level" : "Đã cập nhật Level");
      },
      error: (error) => this.showToast(error.message || "Không lưu được Level", true),
    });
  }

  deleteLevel(index: number): void {
    const next = this.levels().filter((_, itemIndex) => itemIndex !== index);
    this.api.put<{ levels: LevelConfig[] }>("/api/trading/levels", { levels: next }).subscribe({
      next: (result) => {
        this.levels.set(result.levels || []);
        this.showToast("Đã xóa Level");
      },
      error: (error) => this.showToast(error.message || "Không xóa được Level", true),
    });
  }

  openTrade(): void {
    this.tradeForm.reset({
      date: new Date().toISOString().slice(0, 10),
      open_time: "08:00",
      symbol: "XAU",
      direction: "buy",
      size: "0.01",
      open_price: "",
      close_date: "",
      close_time: "",
      close_price: "",
      fee: "0",
      note: "",
    });
    this.showTradeDialog.set(true);
  }

  closeTrade(): void {
    this.showTradeDialog.set(false);
  }

  saveTrade(): void {
    if (this.tradeForm.invalid) {
      this.tradeForm.markAllAsTouched();
      return;
    }
    const value = this.tradeForm.getRawValue();
    const closedAt = value.close_date && value.close_time ? `${value.close_date}T${value.close_time}` : "";
    const payload = {
      symbol: value.symbol,
      direction: value.direction,
      size: this.parseNumber(value.size),
      open_price: this.parseNumber(value.open_price),
      opened_at: `${value.date}T${value.open_time}`,
      closed_at: closedAt,
      close_price: this.parseNumber(value.close_price),
      fee: this.parseNumber(value.fee),
      note: value.note || "",
    };
    this.api.post<any>("/api/trading/trades", payload).subscribe({
      next: () => {
        this.showTradeDialog.set(false);
        this.reloadTrades("Đã thêm lệnh");
      },
      error: (error) => this.showToast(error.message || "Không lưu được lệnh", true),
    });
  }

  reloadTrades(message?: string): void {
    this.api.get<any>("/api/trading/trades").subscribe({
      next: (result) => {
        this.trades.set(result.trades || []);
        this.tradeStats.set(result);
        if (message) this.showToast(message);
      },
      error: (error) => this.showToast(error.message || "Không tải được lịch sử lệnh", true),
    });
  }

  reportSummary(): { pnl: number; wins: number; losses: number; closed: number } {
    const closed = this.trades().filter((trade) => trade.pnl != null);
    return {
      pnl: closed.reduce((sum, trade) => sum + Number(trade.pnl || 0), 0),
      wins: closed.filter((trade) => Number(trade.pnl) > 0).length,
      losses: closed.filter((trade) => Number(trade.pnl) < 0).length,
      closed: closed.length,
    };
  }

  summarizeYoutube(): void {
    if (this.youtubeForm.invalid) return;
    this.youtubeBusy.set(true);
    this.api.post<any>("/api/market/news/youtube/summary", this.youtubeForm.getRawValue()).subscribe({
      next: (result) => {
        this.youtubeSummary.set(result);
        this.youtubeBusy.set(false);
        this.showToast(result.cached ? "Đã đọc tóm tắt từ cache" : "Đã tóm tắt video");
      },
      error: (error) => {
        this.youtubeBusy.set(false);
        this.showToast(error.message || "Không tóm tắt được video", true);
      },
    });
  }

  toggleSaved(item: MarketNewsItem): void {
    this.api.put<MarketNewsItem>(`/api/market/news/${item.id}/saved`, { saved: !item.saved }).subscribe({
      next: (updated) => {
        this.marketNews.set(this.marketNews().map((news) => (news.id === updated.id ? updated : news)));
      },
      error: (error) => this.showToast(error.message || "Không lưu được tin", true),
    });
  }

  money(value: unknown): string {
    if (value == null || value === "") return "—";
    const number = Number(value);
    if (!Number.isFinite(number)) return String(value);
    return `${new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(number)} $`;
  }

  signedMoney(value: unknown): string {
    const number = Number(value || 0);
    return `${number > 0 ? "+" : ""}${this.money(number)}`;
  }

  showToast(message: string, error = false): void {
    this.toast.set({ message, error });
    window.setTimeout(() => this.toast.set(null), 3500);
  }

  private phaseGroup() {
    return this.fb.group({
      entry_start: [""],
      entry_end: [""],
      target_expect_from: [""],
      target_expect_to: [""],
      max_drawdown: [""],
      max_position: [""],
      strategy: [""],
      instruments: this.fb.group({
        XAU: this.instrumentGroup("0.01"),
        NAS100: this.instrumentGroup("0.1"),
        SP500: this.instrumentGroup("0.1"),
      }),
    });
  }

  private instrumentGroup(size: string) {
    return this.fb.group({
      size: [size, Validators.required],
      stop_loss_usd: [""],
      take_profit_usd: [""],
    });
  }

  private emptyLevel(): LevelConfig {
    return {
      id: this.newId(),
      cap: "",
      target_expect: "",
      max_drawdown: "",
      standard_size: "",
      p1: this.emptyPhase(),
      p2: this.emptyPhase(),
      p3: this.emptyPhase(),
    };
  }

  private emptyPhase(): PhaseConfig {
    return {
      entry_start: "",
      entry_end: "",
      target_expect_from: "",
      target_expect_to: "",
      max_drawdown: "",
      max_position: "",
      strategy: "",
      instruments: {
        XAU: { size: "0.01", stop_loss_usd: "", take_profit_usd: "" },
        NAS100: { size: "0.1", stop_loss_usd: "", take_profit_usd: "" },
        SP500: { size: "0.1", stop_loss_usd: "", take_profit_usd: "" },
      },
    };
  }

  private formValue(level: LevelConfig): any {
    return {
      ...level,
      p1: this.phaseFormValue(level.p1),
      p2: this.phaseFormValue(level.p2),
      p3: this.phaseFormValue(level.p3),
    };
  }

  private phaseFormValue(phase?: PhaseConfig): PhaseConfig {
    const fallback = this.emptyPhase();
    return {
      ...fallback,
      ...(phase || {}),
      instruments: {
        XAU: { ...fallback.instruments["XAU"], ...(phase?.instruments?.["XAU"] || {}) },
        NAS100: { ...fallback.instruments["NAS100"], ...(phase?.instruments?.["NAS100"] || {}) },
        SP500: { ...fallback.instruments["SP500"], ...(phase?.instruments?.["SP500"] || {}) },
      },
    };
  }

  private normalizeLevelForm(value: any): LevelConfig {
    return {
      id: value.id || this.newId(),
      cap: this.parseNumber(value.cap),
      target_expect: this.parseNumber(value.target_expect),
      max_drawdown: this.parseNumber(value.max_drawdown),
      standard_size: this.parseNumber(value.standard_size),
      p1: this.normalizePhase(value.p1),
      p2: this.normalizePhase(value.p2),
      p3: this.normalizePhase(value.p3),
    };
  }

  private normalizePhase(value: any): PhaseConfig {
    const instruments: Record<string, InstrumentConfig> = {};
    for (const symbol of this.symbols) {
      const item = value.instruments?.[symbol] || {};
      instruments[symbol] = {
        size: this.parseNumber(item.size),
        stop_loss_usd: this.parseNumber(item.stop_loss_usd),
        take_profit_usd: this.parseNumber(item.take_profit_usd),
      };
    }
    return {
      entry_start: value.entry_start || "",
      entry_end: value.entry_end || "",
      target_expect_from: this.parseNumber(value.target_expect_from),
      target_expect_to: this.parseNumber(value.target_expect_to),
      max_drawdown: this.parseNumber(value.max_drawdown),
      max_position: this.parseNumber(value.max_position),
      strategy: value.strategy || "",
      instruments,
    };
  }

  private parseNumber(value: unknown): number | string | null {
    const text = String(value ?? "").trim();
    if (!text) return null;
    const normalized = text.includes(",") && !text.includes(".") ? text.replace(",", ".") : text;
    const number = Number(normalized);
    return Number.isFinite(number) ? number : text;
  }

  private newId(): string {
    return globalThis.crypto?.randomUUID
      ? globalThis.crypto.randomUUID()
      : `id-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
  }
}

import { CommonModule } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import {
  FormArray,
  FormBuilder,
  FormGroup,
  ReactiveFormsModule,
  Validators,
} from '@angular/forms';
import { forkJoin } from 'rxjs';
import { ApiService } from './core/api.service';
import {
  CalendarEvent,
  DailyPlan,
  HourlyPlan,
  InstrumentConfig,
  LevelConfig,
  MainTab,
  MarketNewsItem,
  MarketView,
  PhaseConfig,
  TradingView,
} from './core/models';
import { AppShellComponent } from './layout/app-shell/app-shell.component';
import { MarketIntelligenceComponent } from './features/market-intelligence/market-intelligence.component';
import { SystemHealthComponent } from './features/system-health/system-health.component';
import { TradingWorkspaceComponent } from './features/trading-workspace/trading-workspace.component';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [
    CommonModule,
    ReactiveFormsModule,
    AppShellComponent,
    MarketIntelligenceComponent,
    SystemHealthComponent,
    TradingWorkspaceComponent,
  ],
  templateUrl: './app.component.html',
  styleUrl: './app.component.css',
})
export class AppComponent implements OnInit {
  readonly api = inject(ApiService);
  private readonly fb = inject(FormBuilder);

  readonly mainTab = signal<MainTab>('trading');
  readonly tradingView = signal<TradingView>('history');
  readonly marketView = signal<MarketView>('news');
  readonly toast = signal<{ message: string; error: boolean } | null>(null);
  readonly loading = signal(false);
  readonly system = signal<any | null>(null);
  readonly directoryScan = signal<any | null>(null);
  readonly levels = signal<LevelConfig[]>([]);
  readonly dailyPlans = signal<Record<string, DailyPlan>>({});
  readonly trades = signal<any[]>([]);
  readonly tradeStats = signal<any | null>(null);
  readonly cashFlows = signal<any[]>([]);
  readonly settings = signal<any | null>(null);
  readonly legacyPlans = signal<any[]>([]);
  readonly marketNews = signal<MarketNewsItem[]>([]);
  readonly calendarEvents = signal<CalendarEvent[]>([]);
  readonly youtubeSummary = signal<any | null>(null);
  readonly youtubeBusy = signal(false);
  readonly editingIndex = signal<number | null>(null);
  readonly editingTradeId = signal<string | null>(null);
  readonly editingCashFlowId = signal<string | null>(null);
  readonly editingLegacyPlanId = signal<string | null>(null);
  readonly showLevelDialog = signal(false);
  readonly showTradeDialog = signal(false);
  readonly showCashDialog = signal(false);
  readonly showLegacyPlanDialog = signal(false);
  readonly editingHourlyIndex = signal<number | null>(null);
  readonly newsLanguage = signal<'en' | 'vi'>('en');
  readonly newsFilters = signal({
    market: 'all',
    source: 'all',
    sentiment: 'all',
    minImpact: 1,
    query: '',
    sort: 'latest',
  });
  readonly calendarFilters = signal({
    range: 'week',
    country: 'all',
    highImpactOnly: false,
  });

  readonly selectedDailyDate = signal(new Date().toISOString().slice(0, 10));
  readonly today = new Date().toISOString().slice(0, 10);
  readonly phaseNames = ['p1', 'p2', 'p3'] as const;
  readonly symbols = ['XAU', 'NAS100', 'SP500'] as const;

  readonly savedNews = computed(() =>
    this.marketNews().filter((item) => item.saved),
  );
  readonly newsSources = computed(() =>
    Array.from(
      new Set(
        this.marketNews()
          .map((item) => item.source)
          .filter(Boolean),
      ),
    ).sort(),
  );
  readonly newsMarkets = computed(() =>
    Array.from(
      new Set(
        this.marketNews()
          .map((item) => item.market || 'forex')
          .filter(Boolean),
      ),
    ).sort(),
  );
  readonly calendarCountries = computed(() =>
    Array.from(
      new Set(
        this.calendarEvents()
          .map((item) => item.country)
          .filter(Boolean),
      ),
    ).sort(),
  );
  readonly selectedDailyPlan = computed(
    () => this.dailyPlans()[this.selectedDailyDate()] || this.emptyDailyPlan(),
  );

  readonly filteredNews = computed(() => {
    const filters = this.newsFilters();
    const query = filters.query.trim().toLowerCase();
    const items = this.marketNews().filter((item) => {
      const title = this.newsTitle(item).toLowerCase();
      const summary = this.newsSummary(item).toLowerCase();
      return (
        (filters.market === 'all' ||
          (item.market || 'forex') === filters.market) &&
        (filters.source === 'all' || item.source === filters.source) &&
        (filters.sentiment === 'all' || item.sentiment === filters.sentiment) &&
        Number(item.impact || 0) >= Number(filters.minImpact || 1) &&
        (!query ||
          title.includes(query) ||
          summary.includes(query) ||
          item.assets?.join(' ').toLowerCase().includes(query))
      );
    });
    return [...items].sort((a, b) => {
      if (filters.sort === 'impact')
        return Number(b.impact || 0) - Number(a.impact || 0);
      if (filters.sort === 'watchlist')
        return (
          Number(Boolean((b as any).watchlist)) -
          Number(Boolean((a as any).watchlist))
        );
      return (
        Number((b as any).timestamp || 0) - Number((a as any).timestamp || 0)
      );
    });
  });

  readonly filteredCalendar = computed(() => {
    const filters = this.calendarFilters();
    const now = new Date();
    const todayStart = new Date(
      now.getFullYear(),
      now.getMonth(),
      now.getDate(),
    ).getTime();
    const tomorrowStart = todayStart + 86400000;
    const weekEnd = todayStart + 7 * 86400000;
    return this.calendarEvents().filter((event) => {
      const time = event.timestamp
        ? event.timestamp * 1000
        : new Date(event.event_at).getTime();
      const inRange =
        filters.range === 'all' ||
        (filters.range === 'today' &&
          time >= todayStart &&
          time < tomorrowStart) ||
        (filters.range === 'tomorrow' &&
          time >= tomorrowStart &&
          time < tomorrowStart + 86400000) ||
        (filters.range === 'week' && time >= todayStart && time < weekEnd);
      return (
        inRange &&
        (filters.country === 'all' || event.country === filters.country) &&
        (!filters.highImpactOnly || Number(event.importance || 0) >= 3)
      );
    });
  });

  readonly nextHighImpactEvent = computed(() => {
    const now = Date.now();
    return this.calendarEvents()
      .filter(
        (event) =>
          Number(event.importance || 0) >= 3 &&
          (event.timestamp || 0) * 1000 >= now,
      )
      .sort((a, b) => Number(a.timestamp || 0) - Number(b.timestamp || 0))[0];
  });

  readonly levelForm = this.fb.group({
    id: [''],
    cap: ['', Validators.required],
    target_expect: [''],
    max_drawdown: [''],
    standard_size: [''],
    p1: this.phaseGroup(),
    p2: this.phaseGroup(),
    p3: this.phaseGroup(),
  });

  readonly settingsForm = this.fb.group({
    initial_cap: ['0', Validators.required],
    XAU: ['100', Validators.required],
    NAS100: ['10', Validators.required],
    SP500: ['10', Validators.required],
  });

  readonly dailyForm = this.fb.group({
    date: [this.selectedDailyDate(), Validators.required],
    max_drawdown: [''],
    hourly_plans: this.fb.array<FormGroup>([]),
  });

  readonly youtubeForm = this.fb.group({ url: ['', Validators.required] });
  readonly directoryForm = this.fb.group({ path: ['/', Validators.required] });
  readonly csvImportForm = this.fb.group({ csv: ['', Validators.required] });

  readonly tradeForm = this.fb.group({
    date: [this.today, Validators.required],
    open_time: ['08:00', Validators.required],
    symbol: ['XAU', Validators.required],
    direction: ['buy', Validators.required],
    size: ['0.01', Validators.required],
    open_price: ['', Validators.required],
    close_date: [''],
    close_time: [''],
    close_price: [''],
    fee: ['0', Validators.required],
    note: [''],
  });

  readonly cashForm = this.fb.group({
    date: [this.today, Validators.required],
    time: ['08:00', Validators.required],
    direction: ['deposit', Validators.required],
    amount: ['', Validators.required],
  });

  readonly legacyPlanForm = this.fb.group({
    title: ['', Validators.required],
    direction: ['wait'],
    status: ['draft'],
    trend: ['unclear'],
    analysis_timeframe: ['H4'],
    entry_timeframe: ['M15'],
    market_context: [''],
    key_levels: [''],
    news_notes: [''],
    chart_image_url: [''],
    risk_account_balance: [''],
    risk_percent: [''],
    max_daily_loss: [''],
    max_trades: ['0'],
    result_outcome: [''],
    followed_plan: [false],
    lessons: [''],
  });

  ngOnInit(): void {
    this.loading.set(true);
    this.api.loadConfig().subscribe({
      next: () => this.loadInitialData(),
      error: (error) =>
        this.showToast(error.message || 'Không đọc được cấu hình', true),
    });
  }

  get hourlyPlans(): FormArray<FormGroup> {
    return this.dailyForm.controls.hourly_plans;
  }

  setMainTab(tab: MainTab): void {
    this.mainTab.set(tab);
  }

  setMarketView(view: MarketView): void {
    this.marketView.set(view);
  }

  setTradingView(view: TradingView): void {
    this.tradingView.set(view);
    if (view === 'daily') this.loadDailyIntoForm(this.selectedDailyDate());
  }

  loadInitialData(): void {
    forkJoin({
      settings: this.api.get<any>('/api/trading/settings'),
      levels: this.api.get<{ levels: LevelConfig[] }>('/api/trading/levels'),
      dailyPlans: this.api.get<{ daily_plans: Record<string, DailyPlan> }>(
        '/api/trading/daily-plans',
      ),
      trades: this.api.get<any>('/api/trading/trades'),
      cashFlows: this.api.get<{ cash_flows: any[] }>('/api/trading/cash-flows'),
      plans: this.api.get<{ plans: any[] }>('/api/plans'),
      news: this.api.get<any>('/api/market/news'),
      calendar: this.api.get<any>('/api/market/calendar'),
    }).subscribe({
      next: ({
        settings,
        levels,
        dailyPlans,
        trades,
        cashFlows,
        plans,
        news,
        calendar,
      }) => {
        this.settings.set(settings);
        this.settingsForm.reset({
          initial_cap: String(settings.initial_cap ?? 0),
          XAU: String(settings.contract_sizes?.XAU ?? 100),
          NAS100: String(settings.contract_sizes?.NAS100 ?? 10),
          SP500: String(settings.contract_sizes?.SP500 ?? 10),
        });
        this.levels.set(levels.levels || []);
        this.dailyPlans.set(dailyPlans.daily_plans || {});
        this.loadDailyIntoForm(this.selectedDailyDate());
        this.trades.set(trades.trades || []);
        this.tradeStats.set(trades);
        this.cashFlows.set(cashFlows.cash_flows || []);
        this.legacyPlans.set(plans.plans || []);
        this.marketNews.set(news.articles || []);
        this.calendarEvents.set(calendar.events || []);
        this.loading.set(false);
      },
      error: (error) => {
        this.loading.set(false);
        this.showToast(error.message || 'Không tải được dữ liệu', true);
      },
    });
  }

  quickCheck(): void {
    this.loading.set(true);
    this.api.post<any>('/api/system/quick', {}).subscribe({
      next: (result) => {
        this.system.set(result);
        this.loading.set(false);
        this.showToast('Đã kiểm tra VPS');
      },
      error: (error) => {
        this.loading.set(false);
        this.showToast(error.message || 'Không kiểm tra được VPS', true);
      },
    });
  }

  scanDirectories(): void {
    this.loading.set(true);
    this.api
      .post<any>('/api/system/directories', this.directoryForm.getRawValue())
      .subscribe({
        next: (result) => {
          this.directoryScan.set(result);
          this.loading.set(false);
          this.showToast('Đã phân tích dung lượng thư mục');
        },
        error: (error) => {
          this.loading.set(false);
          this.showToast(error.message || 'Không phân tích được thư mục', true);
        },
      });
  }

  saveSettings(): void {
    const value = this.settingsForm.getRawValue();
    const payload = {
      initial_cap: this.parseNumber(value.initial_cap),
      contract_sizes: {
        XAU: this.parseNumber(value.XAU),
        NAS100: this.parseNumber(value.NAS100),
        SP500: this.parseNumber(value.SP500),
      },
    };
    this.api.put<any>('/api/trading/settings', payload).subscribe({
      next: (settings) => {
        this.settings.set(settings);
        this.reloadTrades('Đã lưu cấu hình vốn');
      },
      error: (error) =>
        this.showToast(error.message || 'Không lưu được cấu hình', true),
    });
  }

  refreshNews(): void {
    this.loading.set(true);
    this.api.post<any>('/api/market/news/refresh', {}).subscribe({
      next: (result) => {
        this.marketNews.set(result.articles || []);
        this.loading.set(false);
        this.showToast('Đã cập nhật tin thị trường');
      },
      error: (error) => {
        this.loading.set(false);
        this.showToast(error.message || 'Không cập nhật được tin', true);
      },
    });
  }

  translateNews(): void {
    const ids = this.filteredNews().map((item) => item.id);
    if (!ids.length) return;
    this.loading.set(true);
    this.api
      .post<any>('/api/market/news/translate', {
        language: 'vi',
        article_ids: ids,
      })
      .subscribe({
        next: (result) => {
          const translations = result.translations || {};
          this.marketNews.set(
            this.marketNews().map((item) => ({
              ...item,
              translations: translations[item.id]
                ? { ...(item.translations || {}), vi: translations[item.id] }
                : item.translations,
            })),
          );
          this.newsLanguage.set('vi');
          this.loading.set(false);
          this.showToast(
            `Đã dịch ${result.translated || 0} tin, dùng cache ${result.cached || 0} tin`,
          );
        },
        error: (error) => {
          this.loading.set(false);
          this.showToast(error.message || 'Không dịch được tin', true);
        },
      });
  }

  refreshCalendar(): void {
    this.loading.set(true);
    this.api.post<any>('/api/market/calendar/refresh', {}).subscribe({
      next: (result) => {
        this.calendarEvents.set(result.events || []);
        this.loading.set(false);
        this.showToast('Đã cập nhật lịch kinh tế');
      },
      error: (error) => {
        this.loading.set(false);
        this.showToast(error.message || 'Không cập nhật được lịch', true);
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
    const level = this.normalizeLevelForm(this.levelForm.getRawValue());
    const next = [...this.levels()];
    const index = this.editingIndex();
    if (index == null) next.push(level);
    else next[index] = level;
    this.saveLevels(
      next,
      index == null ? 'Đã thêm Level' : 'Đã cập nhật Level',
    );
  }

  deleteLevel(index: number): void {
    if (!window.confirm('Xóa Level này?')) return;
    this.saveLevels(
      this.levels().filter((_, itemIndex) => itemIndex !== index),
      'Đã xóa Level',
    );
  }

  cloneLevel(index: number): void {
    const level = structuredClone(this.levels()[index]);
    level.id = this.newId();
    this.saveLevels(
      [
        ...this.levels().slice(0, index + 1),
        level,
        ...this.levels().slice(index + 1),
      ],
      'Đã clone Level',
    );
  }

  moveLevel(index: number, offset: number): void {
    const next = [...this.levels()];
    const target = index + offset;
    if (target < 0 || target >= next.length) return;
    [next[index], next[target]] = [next[target], next[index]];
    this.saveLevels(next, 'Đã đổi thứ tự Level');
  }

  saveLevels(levels: LevelConfig[], message: string): void {
    this.api
      .put<{ levels: LevelConfig[] }>('/api/trading/levels', { levels })
      .subscribe({
        next: (result) => {
          this.levels.set(result.levels || []);
          this.showLevelDialog.set(false);
          this.showToast(message);
        },
        error: (error) =>
          this.showToast(error.message || 'Không lưu được Level', true),
      });
  }

  onDailyDateChange(): void {
    const date = String(this.dailyForm.controls.date.value || this.today);
    this.selectedDailyDate.set(date);
    this.loadDailyIntoForm(date);
  }

  addHourlyPlan(plan?: Partial<HourlyPlan>): void {
    this.hourlyPlans.push(this.hourlyPlanGroup(plan));
  }

  openHourlyPlan(index: number | null = null): void {
    if (index == null) {
      this.addHourlyPlan({
        start_time: '08:00',
        end_time: '12:00',
        target: '',
        max_drawdown: '',
        max_trades: 4,
        max_concurrent_trades: 1,
        hourly_trade_limit: 4,
        allow_pyramiding: false,
        instruments: { XAU: '0.01', NAS100: '0.1', SP500: '0.1' },
      });
      this.editingHourlyIndex.set(this.hourlyPlans.length - 1);
      return;
    }
    this.editingHourlyIndex.set(index);
  }

  closeHourlyPlan(): void {
    this.editingHourlyIndex.set(null);
  }

  removeHourlyPlan(index: number): void {
    if (!window.confirm('Xóa plan giờ này?')) return;
    this.hourlyPlans.removeAt(index);
    if (this.editingHourlyIndex() === index) this.closeHourlyPlan();
  }

  saveDailyPlan(): void {
    const value = this.dailyForm.getRawValue();
    const payload = {
      date: value.date,
      max_drawdown: this.parseNumber(value.max_drawdown),
      hourly_plans: (value.hourly_plans || []).map((plan: any) => ({
        id: plan.id || this.newId(),
        start_time: plan.start_time || '',
        end_time: plan.end_time || '',
        target: this.parseNumber(plan.target),
        max_drawdown: this.parseNumber(plan.max_drawdown),
        max_trades: this.parseNumber(plan.max_trades),
        max_concurrent_trades: this.parseNumber(plan.max_concurrent_trades),
        hourly_trade_limit: this.parseNumber(plan.hourly_trade_limit),
        allow_pyramiding: Boolean(plan.allow_pyramiding),
        strategy: plan.strategy || '',
        instruments: {
          XAU: this.parseNumber(plan.XAU),
          NAS100: this.parseNumber(plan.NAS100),
          SP500: this.parseNumber(plan.SP500),
        },
      })),
    };
    this.api.put<any>('/api/trading/daily-plans', payload).subscribe({
      next: (saved) => {
        this.dailyPlans.set({
          ...this.dailyPlans(),
          [saved.date]: {
            max_drawdown: saved.max_drawdown,
            hourly_plans: saved.hourly_plans || [],
          },
        });
        this.selectedDailyDate.set(saved.date);
        this.loadDailyIntoForm(saved.date);
        this.closeHourlyPlan();
        this.showToast('Đã lưu kế hoạch ngày');
      },
      error: (error) =>
        this.showToast(error.message || 'Không lưu được kế hoạch ngày', true),
    });
  }

  deleteDailyPlan(): void {
    const date = this.selectedDailyDate();
    if (!window.confirm(`Xóa kế hoạch ngày ${date}?`)) return;
    this.api.delete<any>(`/api/trading/daily-plans/${date}`).subscribe({
      next: () => {
        const next = { ...this.dailyPlans() };
        delete next[date];
        this.dailyPlans.set(next);
        this.loadDailyIntoForm(date);
        this.showToast('Đã xóa kế hoạch ngày');
      },
      error: (error) =>
        this.showToast(error.message || 'Không xóa được kế hoạch ngày', true),
    });
  }

  cloneDailyFromPrevious(): void {
    const dates = Object.keys(this.dailyPlans())
      .filter((date) => date < this.selectedDailyDate())
      .sort();
    const previousDate = dates.at(-1);
    if (!previousDate) {
      this.showToast('Không có ngày trước đó để clone', true);
      return;
    }
    const previous = structuredClone(this.dailyPlans()[previousDate]);
    this.dailyForm.patchValue({
      max_drawdown: String(previous.max_drawdown ?? ''),
    });
    this.hourlyPlans.clear();
    previous.hourly_plans.forEach((plan) =>
      this.addHourlyPlan({ ...plan, id: this.newId() }),
    );
    this.showToast(`Đã clone từ ${previousDate}`);
  }

  openTrade(trade?: any): void {
    this.editingTradeId.set(trade?.id || null);
    const opened = this.splitDateTime(trade?.opened_at);
    const closed = this.splitDateTime(trade?.closed_at);
    this.tradeForm.reset({
      date: opened.date || this.today,
      open_time: opened.time || '08:00',
      symbol: trade?.symbol || 'XAU',
      direction: trade?.direction || 'buy',
      size: String(trade?.size ?? '0.01'),
      open_price: String(trade?.open_price ?? ''),
      close_date: closed.date,
      close_time: closed.time,
      close_price: String(trade?.close_price ?? ''),
      fee: String(trade?.fee ?? '0'),
      note: trade?.note || '',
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
    const payload = {
      symbol: value.symbol,
      direction: value.direction,
      size: this.parseNumber(value.size),
      open_price: this.parseNumber(value.open_price),
      opened_at: `${value.date}T${value.open_time}`,
      closed_at:
        value.close_date && value.close_time
          ? `${value.close_date}T${value.close_time}`
          : '',
      close_price: this.parseNumber(value.close_price),
      fee: this.parseNumber(value.fee),
      note: value.note || '',
    };
    const id = this.editingTradeId();
    const request = id
      ? this.api.put<any>(`/api/trading/trades/${id}`, payload)
      : this.api.post<any>('/api/trading/trades', payload);
    request.subscribe({
      next: () => {
        this.showTradeDialog.set(false);
        this.reloadTrades(id ? 'Đã cập nhật lệnh' : 'Đã thêm lệnh');
      },
      error: (error) =>
        this.showToast(error.message || 'Không lưu được lệnh', true),
    });
  }

  deleteTrade(trade: any): void {
    if (!window.confirm('Xóa lệnh này?')) return;
    this.api.delete<any>(`/api/trading/trades/${trade.id}`).subscribe({
      next: () => this.reloadTrades('Đã xóa lệnh'),
      error: (error) =>
        this.showToast(error.message || 'Không xóa được lệnh', true),
    });
  }

  deleteAllTrades(): void {
    if (window.prompt('Nhập "XOA" để xóa toàn bộ lịch sử giao dịch') !== 'XOA')
      return;
    this.api.delete<any>('/api/trading/trades').subscribe({
      next: (result) => this.reloadTrades(`Đã xóa ${result.deleted || 0} lệnh`),
      error: (error) =>
        this.showToast(error.message || 'Không xóa được lịch sử', true),
    });
  }

  importTradesCsv(): void {
    if (this.csvImportForm.invalid) return;
    this.api
      .post<any>(
        '/api/trading/trades/import-csv',
        this.csvImportForm.getRawValue(),
      )
      .subscribe({
        next: (result) => {
          this.csvImportForm.reset();
          this.reloadTrades(
            `Đã import ${result.imported || 0}, cập nhật ${result.updated || 0}`,
          );
        },
        error: (error) =>
          this.showToast(error.message || 'Không import được CSV', true),
      });
  }

  importTradesCsvFromFile(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      this.csvImportForm.setValue({ csv: String(reader.result || '') });
      this.importTradesCsv();
      input.value = '';
    };
    reader.onerror = () => this.showToast('Không đọc được file CSV', true);
    reader.readAsText(file);
  }

  exportTradesCsv(): void {
    window.location.href = '/api/trading/trades.csv';
  }

  reloadTrades(message?: string): void {
    forkJoin({
      trades: this.api.get<any>('/api/trading/trades'),
      cashFlows: this.api.get<{ cash_flows: any[] }>('/api/trading/cash-flows'),
    }).subscribe({
      next: ({ trades, cashFlows }) => {
        this.trades.set(trades.trades || []);
        this.tradeStats.set(trades);
        this.cashFlows.set(cashFlows.cash_flows || []);
        if (message) this.showToast(message);
      },
      error: (error) =>
        this.showToast(error.message || 'Không tải được lịch sử lệnh', true),
    });
  }

  openCashFlow(item?: any): void {
    this.editingCashFlowId.set(item?.id || null);
    const occurred = this.splitDateTime(item?.occurred_at);
    this.cashForm.reset({
      date: occurred.date || this.today,
      time: occurred.time || '08:00',
      direction: item?.direction || 'deposit',
      amount: String(item?.amount ?? ''),
    });
    this.showCashDialog.set(true);
  }

  closeCashFlow(): void {
    this.showCashDialog.set(false);
  }

  saveCashFlow(): void {
    if (this.cashForm.invalid) return;
    const value = this.cashForm.getRawValue();
    const payload = {
      occurred_at: `${value.date}T${value.time}`,
      direction: value.direction,
      amount: this.parseNumber(value.amount),
    };
    const id = this.editingCashFlowId();
    const request = id
      ? this.api.put<any>(`/api/trading/cash-flows/${id}`, payload)
      : this.api.post<any>('/api/trading/cash-flows', payload);
    request.subscribe({
      next: () => {
        this.showCashDialog.set(false);
        this.reloadTrades(id ? 'Đã cập nhật nạp/rút' : 'Đã thêm nạp/rút');
      },
      error: (error) =>
        this.showToast(error.message || 'Không lưu được nạp/rút', true),
    });
  }

  deleteCashFlow(item: any): void {
    if (!window.confirm('Xóa giao dịch nạp/rút này?')) return;
    this.api.delete<any>(`/api/trading/cash-flows/${item.id}`).subscribe({
      next: () => this.reloadTrades('Đã xóa nạp/rút'),
      error: (error) =>
        this.showToast(error.message || 'Không xóa được nạp/rút', true),
    });
  }

  openLegacyPlan(plan?: any): void {
    this.editingLegacyPlanId.set(plan?.id || null);
    this.legacyPlanForm.reset({
      title: plan?.title || '',
      direction: plan?.direction || 'wait',
      status: plan?.status || 'draft',
      trend: plan?.trend || 'unclear',
      analysis_timeframe: plan?.analysis_timeframe || 'H4',
      entry_timeframe: plan?.entry_timeframe || 'M15',
      market_context: plan?.market_context || '',
      key_levels: plan?.key_levels || '',
      news_notes: plan?.news_notes || '',
      chart_image_url: plan?.chart_image_url || '',
      risk_account_balance: String(plan?.risk?.account_balance ?? ''),
      risk_percent: String(plan?.risk?.risk_percent ?? ''),
      max_daily_loss: String(plan?.risk?.max_daily_loss ?? ''),
      max_trades: String(plan?.risk?.max_trades ?? '0'),
      result_outcome: plan?.result?.outcome || '',
      followed_plan: Boolean(plan?.result?.followed_plan),
      lessons: plan?.result?.lessons || '',
    });
    this.showLegacyPlanDialog.set(true);
  }

  closeLegacyPlan(): void {
    this.showLegacyPlanDialog.set(false);
  }

  saveLegacyPlan(): void {
    if (this.legacyPlanForm.invalid) return;
    const value = this.legacyPlanForm.getRawValue();
    const payload = {
      title: value.title,
      direction: value.direction,
      status: value.status,
      trend: value.trend,
      analysis_timeframe: value.analysis_timeframe,
      entry_timeframe: value.entry_timeframe,
      market_context: value.market_context,
      key_levels: value.key_levels,
      news_notes: value.news_notes,
      chart_image_url: value.chart_image_url,
      risk: {
        account_balance: this.parseNumber(value.risk_account_balance),
        risk_percent: this.parseNumber(value.risk_percent),
        max_daily_loss: this.parseNumber(value.max_daily_loss),
        max_trades: this.parseNumber(value.max_trades),
      },
      result: {
        outcome: value.result_outcome,
        followed_plan: Boolean(value.followed_plan),
        lessons: value.lessons,
      },
      scenarios: [],
      checklist: [],
    };
    const id = this.editingLegacyPlanId();
    const request = id
      ? this.api.put<any>(`/api/plans/${id}`, payload)
      : this.api.post<any>('/api/plans', payload);
    request.subscribe({
      next: () => {
        this.showLegacyPlanDialog.set(false);
        this.reloadLegacyPlans(id ? 'Đã cập nhật plan' : 'Đã thêm plan');
      },
      error: (error) =>
        this.showToast(error.message || 'Không lưu được plan', true),
    });
  }

  duplicateLegacyPlan(plan: any): void {
    this.api.post<any>(`/api/plans/${plan.id}/duplicate`, {}).subscribe({
      next: () => this.reloadLegacyPlans('Đã duplicate plan'),
      error: (error) =>
        this.showToast(error.message || 'Không duplicate được plan', true),
    });
  }

  deleteLegacyPlan(plan: any): void {
    if (!window.confirm('Xóa trading plan này?')) return;
    this.api.delete<any>(`/api/plans/${plan.id}`).subscribe({
      next: () => this.reloadLegacyPlans('Đã xóa plan'),
      error: (error) =>
        this.showToast(error.message || 'Không xóa được plan', true),
    });
  }

  reloadLegacyPlans(message?: string): void {
    this.api.get<{ plans: any[] }>('/api/plans').subscribe({
      next: (result) => {
        this.legacyPlans.set(result.plans || []);
        if (message) this.showToast(message);
      },
      error: (error) =>
        this.showToast(error.message || 'Không tải được trading plan', true),
    });
  }

  summarizeYoutube(): void {
    if (this.youtubeForm.invalid) return;
    this.youtubeBusy.set(true);
    this.api
      .post<any>(
        '/api/market/news/youtube/summary',
        this.youtubeForm.getRawValue(),
      )
      .subscribe({
        next: (result) => {
          this.youtubeSummary.set(result);
          this.youtubeBusy.set(false);
          this.showToast(
            result.cached ? 'Đã đọc tóm tắt từ cache' : 'Đã tóm tắt video',
          );
        },
        error: (error) => {
          this.youtubeBusy.set(false);
          this.showToast(error.message || 'Không tóm tắt được video', true);
        },
      });
  }

  toggleSaved(item: MarketNewsItem): void {
    this.api
      .put<MarketNewsItem>(`/api/market/news/${item.id}/saved`, {
        saved: !item.saved,
      })
      .subscribe({
        next: (updated) =>
          this.marketNews.set(
            this.marketNews().map((news) =>
              news.id === updated.id ? { ...news, ...updated } : news,
            ),
          ),
        error: (error) =>
          this.showToast(error.message || 'Không lưu được tin', true),
      });
  }

  updateNewsFilter(key: string, value: any): void {
    this.newsFilters.set({ ...this.newsFilters(), [key]: value });
  }

  updateCalendarFilter(key: string, value: any): void {
    this.calendarFilters.set({ ...this.calendarFilters(), [key]: value });
  }

  newsTitle(item: MarketNewsItem): string {
    return this.newsLanguage() === 'vi'
      ? item.translations?.['vi']?.title || item.title
      : item.title;
  }

  newsSummary(item: MarketNewsItem): string {
    return this.newsLanguage() === 'vi'
      ? item.translations?.['vi']?.summary || item.summary
      : item.summary;
  }

  reportSummary(): {
    pnl: number;
    wins: number;
    losses: number;
    closed: number;
    winRate: number;
    open: number;
    averageHolding: number;
  } {
    const closed = this.trades().filter((trade) => trade.pnl != null);
    const wins = closed.filter((trade) => Number(trade.pnl) > 0).length;
    const losses = closed.filter((trade) => Number(trade.pnl) < 0).length;
    const holding = closed
      .map((trade) => Number(trade.holding_minutes || 0))
      .filter((value) => value > 0);
    return {
      pnl: closed.reduce((sum, trade) => sum + Number(trade.pnl || 0), 0),
      wins,
      losses,
      closed: closed.length,
      winRate: closed.length
        ? Math.round((wins / closed.length) * 1000) / 10
        : 0,
      open: this.trades().filter((trade) => trade.pnl == null).length,
      averageHolding: holding.length
        ? Math.round(
            holding.reduce((sum, value) => sum + value, 0) / holding.length,
          )
        : 0,
    };
  }

  symbolRanking(): Array<{ symbol: string; pnl: number }> {
    const totals = new Map<string, number>();
    for (const trade of this.trades()) {
      if (trade.pnl == null) continue;
      totals.set(
        trade.symbol,
        (totals.get(trade.symbol) || 0) + Number(trade.pnl),
      );
    }
    return Array.from(totals.entries())
      .map(([symbol, pnl]) => ({ symbol, pnl }))
      .sort((a, b) => b.pnl - a.pnl);
  }

  money(value: unknown): string {
    if (value == null || value === '') return '--';
    const number = Number(value);
    if (!Number.isFinite(number)) return String(value);
    return `${new Intl.NumberFormat('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(number)} $`;
  }

  signedMoney(value: unknown): string {
    const number = Number(value || 0);
    return `${number > 0 ? '+' : ''}${this.money(number)}`;
  }

  formatDateTime(value: string): string {
    return value ? value.replace('T', ' ').slice(0, 16) : '--';
  }

  countdown(event?: CalendarEvent): string {
    if (!event?.timestamp) return '--';
    const minutes = Math.max(
      0,
      Math.round((event.timestamp * 1000 - Date.now()) / 60000),
    );
    if (minutes < 60) return `${minutes} phút`;
    if (minutes < 1440)
      return `${Math.floor(minutes / 60)} giờ ${minutes % 60} phút`;
    return `${Math.floor(minutes / 1440)} ngày`;
  }

  selectedDateLabel(): string {
    return this.formatDateOnly(this.selectedDailyDate());
  }

  nextDateLabel(): string {
    const date = new Date(`${this.selectedDailyDate()}T00:00:00`);
    date.setDate(date.getDate() + 1);
    return this.formatDateOnly(date.toISOString().slice(0, 10));
  }

  hourlyPlanValue(group: FormGroup): any {
    return group.getRawValue();
  }

  dailyMetrics(): {
    startCap: number;
    currentCap: number;
    target: number;
    pnl: number;
    targetRemaining: number;
    wins: number;
    losses: number;
    closed: number;
    maxDrawdown: unknown;
  } {
    const dayTrades = this.tradesForDate(this.selectedDailyDate());
    const closed = dayTrades.filter((trade) => trade.pnl != null);
    const pnl = closed.reduce((sum, trade) => sum + Number(trade.pnl || 0), 0);
    const startCap = Number(this.settings()?.initial_cap ?? 0);
    const currentCap = Number(this.tradeStats()?.current_cap ?? startCap + pnl);
    const target = this.hourlyPlans.controls.reduce(
      (sum, group) => sum + Number(this.hourlyPlanValue(group).target || 0),
      0,
    );
    return {
      startCap,
      currentCap,
      target,
      pnl,
      targetRemaining: target - pnl,
      wins: closed.filter((trade) => Number(trade.pnl) > 0).length,
      losses: closed.filter((trade) => Number(trade.pnl) < 0).length,
      closed: closed.length,
      maxDrawdown: this.dailyForm.controls.max_drawdown.value,
    };
  }

  hourlyMetrics(plan: any): {
    pnl: number;
    wins: number;
    losses: number;
    closed: number;
    open: number;
    maxTrades: number;
    high: number;
    low: number;
  } {
    const trades = this.tradesForDate(this.selectedDailyDate()).filter(
      (trade) =>
        this.timeInRange(
          String(trade.opened_at || '').slice(11, 16),
          plan.start_time,
          plan.end_time,
        ),
    );
    const closed = trades.filter((trade) => trade.pnl != null);
    const pnls = closed.map((trade) => Number(trade.pnl || 0));
    return {
      pnl: pnls.reduce((sum, value) => sum + value, 0),
      wins: pnls.filter((value) => value > 0).length,
      losses: pnls.filter((value) => value < 0).length,
      closed: closed.length,
      open: trades.filter((trade) => trade.pnl == null).length,
      maxTrades: Number(plan.max_trades || 0),
      high: pnls.length ? Math.max(...pnls, 0) : 0,
      low: pnls.length ? Math.min(...pnls, 0) : 0,
    };
  }

  hourlyStatus(plan: any): {
    label: string;
    tone: 'active' | 'missed' | 'waiting' | 'done';
  } {
    const now = new Date();
    const selected = this.selectedDailyDate();
    const currentDate = now.toISOString().slice(0, 10);
    const currentTime = now.toTimeString().slice(0, 5);
    const metrics = this.hourlyMetrics(plan);
    const target = Number(plan.target || 0);
    if (
      selected === currentDate &&
      this.timeInRange(currentTime, plan.start_time, plan.end_time)
    ) {
      return { label: 'Đang thực hiện', tone: 'active' };
    }
    const hasPassed =
      selected < currentDate ||
      (selected === currentDate &&
        !this.timeInRange(currentTime, plan.start_time, plan.end_time) &&
        currentTime >= String(plan.end_time || '23:59'));
    if (hasPassed && target && metrics.pnl < target)
      return { label: 'Chưa đạt Target', tone: 'missed' };
    if (hasPassed) return { label: 'Hoàn thành', tone: 'done' };
    return { label: 'Chờ khung giờ', tone: 'waiting' };
  }

  openUrl(url: string): void {
    if (url) window.open(url, '_blank', 'noopener,noreferrer');
  }

  showToast(message: string, error = false): void {
    this.toast.set({ message, error });
    window.setTimeout(() => this.toast.set(null), 3500);
  }

  loadDailyIntoForm(date: string): void {
    const plan = this.dailyPlans()[date] || this.emptyDailyPlan();
    this.dailyForm.patchValue({
      date,
      max_drawdown: String(plan.max_drawdown ?? ''),
    });
    this.hourlyPlans.clear();
    plan.hourly_plans.forEach((item) => this.addHourlyPlan(item));
  }

  private hourlyPlanGroup(plan?: Partial<HourlyPlan>): FormGroup {
    return this.fb.group({
      id: [plan?.id || this.newId()],
      start_time: [plan?.start_time || ''],
      end_time: [plan?.end_time || ''],
      target: [String(plan?.target ?? '')],
      max_drawdown: [String(plan?.max_drawdown ?? '')],
      max_trades: [String(plan?.max_trades ?? '')],
      max_concurrent_trades: [String(plan?.max_concurrent_trades ?? '')],
      hourly_trade_limit: [String(plan?.hourly_trade_limit ?? '')],
      allow_pyramiding: [Boolean(plan?.allow_pyramiding)],
      strategy: [plan?.strategy || ''],
      XAU: [String(plan?.instruments?.['XAU'] ?? '0.01')],
      NAS100: [String(plan?.instruments?.['NAS100'] ?? '0.1')],
      SP500: [String(plan?.instruments?.['SP500'] ?? '0.1')],
    });
  }

  private phaseGroup() {
    return this.fb.group({
      entry_start: [''],
      entry_end: [''],
      target_expect_from: [''],
      target_expect_to: [''],
      max_drawdown: [''],
      max_position: [''],
      strategy: [''],
      instruments: this.fb.group({
        XAU: this.instrumentGroup('0.01'),
        NAS100: this.instrumentGroup('0.1'),
        SP500: this.instrumentGroup('0.1'),
      }),
    });
  }

  private instrumentGroup(size: string) {
    return this.fb.group({
      size: [size, Validators.required],
      stop_loss_usd: [''],
      take_profit_usd: [''],
    });
  }

  private emptyDailyPlan(): DailyPlan {
    return { max_drawdown: '', hourly_plans: [] };
  }

  private emptyLevel(): LevelConfig {
    return {
      id: this.newId(),
      cap: '',
      target_expect: '',
      max_drawdown: '',
      standard_size: '',
      p1: this.emptyPhase(),
      p2: this.emptyPhase(),
      p3: this.emptyPhase(),
    };
  }

  private emptyPhase(): PhaseConfig {
    return {
      entry_start: '',
      entry_end: '',
      target_expect_from: '',
      target_expect_to: '',
      max_drawdown: '',
      max_position: '',
      strategy: '',
      instruments: {
        XAU: { size: '0.01', stop_loss_usd: '', take_profit_usd: '' },
        NAS100: { size: '0.1', stop_loss_usd: '', take_profit_usd: '' },
        SP500: { size: '0.1', stop_loss_usd: '', take_profit_usd: '' },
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
        XAU: {
          ...fallback.instruments['XAU'],
          ...(phase?.instruments?.['XAU'] || {}),
        },
        NAS100: {
          ...fallback.instruments['NAS100'],
          ...(phase?.instruments?.['NAS100'] || {}),
        },
        SP500: {
          ...fallback.instruments['SP500'],
          ...(phase?.instruments?.['SP500'] || {}),
        },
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
      entry_start: value.entry_start || '',
      entry_end: value.entry_end || '',
      target_expect_from: this.parseNumber(value.target_expect_from),
      target_expect_to: this.parseNumber(value.target_expect_to),
      max_drawdown: this.parseNumber(value.max_drawdown),
      max_position: this.parseNumber(value.max_position),
      strategy: value.strategy || '',
      instruments,
    };
  }

  private parseNumber(value: unknown): number | string | null {
    const text = String(value ?? '').trim();
    if (!text) return null;
    const normalized =
      text.includes(',') && !text.includes('.') ? text.replace(',', '.') : text;
    const number = Number(normalized);
    return Number.isFinite(number) ? number : text;
  }

  private splitDateTime(value?: string): { date: string; time: string } {
    if (!value) return { date: '', time: '' };
    const [date, rawTime = ''] = value.split('T');
    return { date, time: rawTime.slice(0, 5) };
  }

  private tradesForDate(date: string): any[] {
    return this.trades().filter(
      (trade) => String(trade.opened_at || '').slice(0, 10) === date,
    );
  }

  private timeInRange(time: string, start: string, end: string): boolean {
    if (!time || !start || !end) return false;
    if (start === end) return true;
    if (start < end) return time >= start && time < end;
    return time >= start || time < end;
  }

  private formatDateOnly(value: string): string {
    const [year, month, day] = value.split('-');
    return year && month && day ? `${day}/${month}/${year}` : value;
  }

  private newId(): string {
    return globalThis.crypto?.randomUUID
      ? globalThis.crypto.randomUUID()
      : `id-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
  }
}

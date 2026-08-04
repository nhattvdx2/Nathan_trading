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
  TradingStage,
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
  readonly tradingStages = signal<TradingStage[]>([]);
  readonly trades = signal<any[]>([]);
  readonly tradeStats = signal<any | null>(null);
  readonly cashFlows = signal<any[]>([]);
  readonly settings = signal<any | null>(null);
  readonly tradeHistoryPage = signal(1);
  readonly tradeHistoryPageSize = signal(10);
  readonly tradeHistoryPageSizeOptions = [10, 20, 50, 100];
  readonly marketNews = signal<MarketNewsItem[]>([]);
  readonly calendarEvents = signal<CalendarEvent[]>([]);
  readonly youtubeSummary = signal<any | null>(null);
  readonly youtubeBusy = signal(false);
  readonly editingIndex = signal<number | null>(null);
  readonly editingTradeId = signal<string | null>(null);
  readonly editingCashFlowId = signal<string | null>(null);
  readonly showLevelDialog = signal(false);
  readonly showTradeDialog = signal(false);
  readonly showCashDialog = signal(false);
  readonly showHourlyDialog = signal(false);
  readonly showTradingStageDialog = signal(false);
  readonly editingTradingStageIndex = signal<number | null>(null);
  readonly editingHourlyIndex = signal<number | null>(null);
  readonly dailyDatePickerOpen = signal(false);
  readonly tradeDatePickerOpen = signal<'date' | 'close_date' | null>(null);
  readonly tradeCalendarMonth = signal(new Date().toISOString().slice(0, 7));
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
  readonly dailyCalendarMonth = signal(new Date().toISOString().slice(0, 7));
  readonly dailyPlanView = signal<'day' | 'month'>('day');
  readonly monthlyCloneSourceDate = signal('');
  readonly editingDailyMaxDrawdown = signal(false);
  readonly reportRange = signal<7 | 30 | 60 | 90 | 180 | 'custom'>('custom');
  readonly reportMonth = signal(new Date().toISOString().slice(0, 7));
  readonly reportInterval = signal<'1 giờ' | '4 giờ' | '1 ngày'>('1 giờ');
  readonly today = new Date().toISOString().slice(0, 10);
  readonly phaseNames = ['p1', 'p2', 'p3'] as const;
  readonly symbols = ['XAU', 'NAS100', 'SP500'] as const;
  readonly time24Pattern = /^([01]\d|2[0-3]):[0-5]\d$/;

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
  readonly tradingStagesForm = this.fb.array<FormGroup>([]);
  readonly tradingStageDraftForm = this.fb.group({
    name: ['P1', Validators.required],
    cap_from: ['', Validators.required],
    cap_to: ['', Validators.required],
    steps: this.fb.array<FormGroup>([]),
  });
  readonly hourlyForm = this.hourlyPlanGroup({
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

  readonly youtubeForm = this.fb.group({ url: ['', Validators.required] });
  readonly directoryForm = this.fb.group({ path: ['/', Validators.required] });
  readonly csvImportForm = this.fb.group({ csv: ['', Validators.required] });

  readonly tradeForm = this.fb.group({
    date: [this.today, Validators.required],
    open_time: [
      '08:00',
      [Validators.required, Validators.pattern(this.time24Pattern)],
    ],
    symbol: ['XAU', Validators.required],
    direction: ['buy', Validators.required],
    size: ['0.01', Validators.required],
    open_price: ['', Validators.required],
    close_date: [''],
    close_time: ['', Validators.pattern(this.time24Pattern)],
    close_price: [''],
    fee: ['0', Validators.required],
    note: [''],
  });

  readonly cashForm = this.fb.group({
    date: [this.today, Validators.required],
    time: [
      '08:00',
      [Validators.required, Validators.pattern(this.time24Pattern)],
    ],
    direction: ['deposit', Validators.required],
    amount: ['', Validators.required],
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

  tradingStageSteps(stage: FormGroup): FormArray<FormGroup> {
    return stage.get('steps') as FormArray<FormGroup>;
  }

  tradingStageOrders(step: FormGroup): FormArray<FormGroup> {
    return step.get('orders') as FormArray<FormGroup>;
  }

  tradingStageStepTotalTp(step: FormGroup): number {
    return this.tradingStageOrders(step).controls.reduce(
      (sum, order) => sum + Number(order.get('take_profit')?.value || 0), 0,
    );
  }

  tradingStageStepMaxSl(step: FormGroup): number {
    return Math.max(0, ...this.tradingStageOrders(step).controls.map(
      (order) => Number(order.get('stop_loss')?.value || 0),
    ));
  }

  get tradingStageDraftSteps(): FormArray<FormGroup> {
    return this.tradingStageDraftForm.controls.steps;
  }

  openTradingStageDialog(): void {
    const number = this.tradingStagesForm.length + 1;
    this.tradingStageDraftForm.reset({
      name: `P${number}`,
      cap_from: '',
      cap_to: '',
    });
    this.tradingStageDraftSteps.clear();
    this.addTradingStageDraftStep();
    this.editingTradingStageIndex.set(null);
    this.showTradingStageDialog.set(true);
  }

  editTradingStage(index: number): void {
    const stage = this.tradingStagesForm.at(index).getRawValue();
    this.tradingStageDraftForm.reset({
      name: stage.name,
      cap_from: stage.cap_from,
      cap_to: stage.cap_to,
    });
    this.tradingStageDraftSteps.clear();
    stage.steps.forEach((step: any) => this.tradingStageDraftSteps.push(this.tradingStageStepGroup(step)));
    this.editingTradingStageIndex.set(index);
    this.showTradingStageDialog.set(true);
  }

  closeTradingStageDialog(): void {
    this.showTradingStageDialog.set(false);
    this.editingTradingStageIndex.set(null);
  }

  addTradingStageDraftStep(): void {
    const stageName = this.tradingStageDraftForm.controls.name.value || `P${this.tradingStagesForm.length + 1}`;
    this.tradingStageDraftSteps.push(this.tradingStageStepGroup({
      name: `${stageName}.${this.tradingStageDraftSteps.length + 1}`,
    }));
  }

  removeTradingStageDraftStep(index: number): void {
    if (this.tradingStageDraftSteps.length > 1) this.tradingStageDraftSteps.removeAt(index);
  }

  confirmTradingStage(): void {
    if (this.tradingStageDraftForm.invalid) {
      this.tradingStageDraftForm.markAllAsTouched();
      this.showToast('Vui lòng nhập đủ min/max cap và thông tin của 2 lệnh', true);
      return;
    }
    const value = this.tradingStageDraftForm.getRawValue();
    if (Number(value.cap_from) >= Number(value.cap_to)) {
      this.showToast('Vốn kết thúc phải lớn hơn vốn bắt đầu', true);
      return;
    }
    const stage: Partial<TradingStage> = {
      name: value.name || '',
      cap_from: value.cap_from,
      cap_to: value.cap_to,
      steps: value.steps as any,
    };
    const previousStages = structuredClone(this.tradingStagesForm.getRawValue());
    const editingIndex = this.editingTradingStageIndex();
    if (editingIndex == null) {
      this.addTradingStage(stage);
    } else {
      const id = this.tradingStagesForm.at(editingIndex).get('id')?.value;
      this.tradingStagesForm.removeAt(editingIndex);
      this.tradingStagesForm.insert(editingIndex, this.tradingStageGroup({ ...stage, id }));
    }
    this.saveTradingStages(
      () => this.closeTradingStageDialog(),
      () => this.restoreTradingStageForms(previousStages as TradingStage[]),
    );
  }

  addTradingStage(stage?: Partial<TradingStage>): void {
    this.tradingStagesForm.push(this.tradingStageGroup(stage));
  }

  private tradingStageGroup(stage?: Partial<TradingStage>): FormGroup {
    const number = this.tradingStagesForm.length + 1;
    const group = this.fb.group({
      id: [stage?.id || this.newId()],
      name: [stage?.name || `P${number}`, Validators.required],
      cap_from: [String(stage?.cap_from ?? ''), Validators.required],
      cap_to: [String(stage?.cap_to ?? ''), Validators.required],
      steps: this.fb.array<FormGroup>([]),
    });
    const steps = stage?.steps?.length ? stage.steps : [{}];
    steps.forEach((step) => this.addTradingStageStep(group, step));
    return group;
  }

  addTradingStageStep(stage: FormGroup, step: any = {}): void {
    const steps = this.tradingStageSteps(stage);
    const stageName = String(stage.get('name')?.value || `P${this.tradingStagesForm.controls.indexOf(stage) + 1}`);
    steps.push(this.tradingStageStepGroup({
      ...step,
      name: step.name || `${stageName}.${steps.length + 1}`,
    }));
  }

  private tradingStageStepGroup(step: any = {}): FormGroup {
    const group = this.fb.group({
      id: [step.id || this.newId()],
      name: [step.name || '', Validators.required],
      orders: this.fb.array<FormGroup>([]),
    });
    const orders = Array.isArray(step.orders) ? step.orders : [
      { size: step.size, take_profit: step.target ?? step.take_profit, stop_loss: step.stop_loss },
      {},
    ];
    for (let index = 0; index < 2; index += 1) {
      const order = orders[index] || {};
      (group.controls.orders as FormArray<FormGroup>).push(this.fb.group({
        id: [order.id || this.newId()],
        size: [String(order.size ?? ''), Validators.required],
        take_profit: [String(order.take_profit ?? ''), Validators.required],
        stop_loss: [String(order.stop_loss ?? ''), Validators.required],
      }));
    }
    return group;
  }

  removeTradingStage(index: number): void {
    const previousStages = structuredClone(this.tradingStagesForm.getRawValue());
    this.tradingStagesForm.removeAt(index);
    this.saveTradingStages(undefined, () => this.restoreTradingStageForms(previousStages as TradingStage[]));
  }

  removeTradingStageStep(stage: FormGroup, index: number): void {
    const steps = this.tradingStageSteps(stage);
    if (steps.length > 1) steps.removeAt(index);
  }

  saveTradingStages(onSuccess?: () => void, onError?: () => void): void {
    if (this.tradingStagesForm.invalid) {
      this.tradingStagesForm.markAllAsTouched();
      this.showToast('Vui lòng nhập đủ min/max cap và thông tin của 2 lệnh', true);
      return;
    }
    const stages = this.tradingStagesForm.getRawValue().map((stage: any) => ({
      ...stage,
      cap_from: this.parseNumber(stage.cap_from),
      cap_to: this.parseNumber(stage.cap_to),
      steps: stage.steps.map((step: any) => ({
        ...step,
        orders: step.orders.map((order: any) => ({
          ...order,
          size: this.parseNumber(order.size),
          take_profit: this.parseNumber(order.take_profit),
          stop_loss: this.parseNumber(order.stop_loss),
        })),
      })),
    }));
    this.api.put<{ stages: TradingStage[] }>('/api/trading/stages', { stages }).subscribe({
      next: (result) => {
        this.loadTradingStages(result.stages || []);
        this.showToast('Đã lưu các giai đoạn giao dịch');
        onSuccess?.();
      },
      error: (error) => {
        onError?.();
        const message = String(error?.message || '');
        this.showToast(
          message.includes('Giá trị số là bắt buộc')
            ? 'Backend đang dùng cấu trúc giai đoạn cũ. Vui lòng khởi động lại dashboard rồi thử lại.'
            : message || 'Không lưu được giai đoạn',
          true,
        );
      },
    });
  }

  private restoreTradingStageForms(stages: TradingStage[]): void {
    this.tradingStagesForm.clear();
    stages.forEach((stage) => this.addTradingStage(stage));
  }

  private loadTradingStages(stages: TradingStage[]): void {
    this.tradingStages.set(stages);
    this.tradingStagesForm.clear();
    stages.forEach((stage) => this.addTradingStage(stage));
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

  setDailyPlanView(view: 'day' | 'month'): void {
    this.dailyPlanView.set(view);
    this.dailyDatePickerOpen.set(false);
    if (view === 'month') this.syncMonthlyCloneSource();
  }

  loadInitialData(): void {
    forkJoin({
      settings: this.api.get<any>('/api/trading/settings'),
      levels: this.api.get<{ levels: LevelConfig[] }>('/api/trading/levels'),
      dailyPlans: this.api.get<{ daily_plans: Record<string, DailyPlan> }>(
        '/api/trading/daily-plans',
      ),
      tradingStages: this.api.get<{ stages: TradingStage[] }>('/api/trading/stages'),
      trades: this.api.get<any>('/api/trading/trades'),
      cashFlows: this.api.get<{ cash_flows: any[] }>('/api/trading/cash-flows'),
      news: this.api.get<any>('/api/market/news'),
      calendar: this.api.get<any>('/api/market/calendar'),
    }).subscribe({
      next: ({
        settings,
        levels,
        dailyPlans,
        tradingStages,
        trades,
        cashFlows,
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
        this.loadTradingStages(tradingStages.stages || []);
        this.loadDailyIntoForm(this.selectedDailyDate());
        this.trades.set(trades.trades || []);
        this.tradeStats.set(trades);
        this.cashFlows.set(cashFlows.cash_flows || []);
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
    this.dailyCalendarMonth.set(date.slice(0, 7));
    this.loadDailyIntoForm(date);
  }

  toggleDailyDatePicker(): void {
    this.dailyCalendarMonth.set(this.selectedDailyDate().slice(0, 7));
    this.dailyDatePickerOpen.set(!this.dailyDatePickerOpen());
  }

  changeDailyCalendarMonth(offset: number): void {
    const date = new Date(`${this.dailyCalendarMonth()}-01T00:00:00`);
    date.setMonth(date.getMonth() + offset);
    this.dailyCalendarMonth.set(
      `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`,
    );
  }

  pickDailyDate(date: string): void {
    this.selectedDailyDate.set(date);
    this.dailyCalendarMonth.set(date.slice(0, 7));
    this.dailyForm.patchValue({ date });
    this.loadDailyIntoForm(date);
    this.dailyDatePickerOpen.set(false);
    this.syncMonthlyCloneSource();
  }

  dailyCalendarLabel(): string {
    const [year, month] = this.dailyCalendarMonth().split('-').map(Number);
    return `Tháng ${month} ${year}`;
  }

  dailyCalendarDays(): Array<{
    date: string;
    day: number;
    inMonth: boolean;
    isSelected: boolean;
    isToday: boolean;
    hasPlan: boolean;
  }> {
    const [year, month] = this.dailyCalendarMonth().split('-').map(Number);
    const firstDay = new Date(year, month - 1, 1);
    const mondayOffset = (firstDay.getDay() + 6) % 7;
    const start = new Date(year, month - 1, 1 - mondayOffset);
    return Array.from({ length: 42 }, (_, index) => {
      const date = new Date(start);
      date.setDate(start.getDate() + index);
      const value = this.localDateValue(date);
      return {
        date: value,
        day: date.getDate(),
        inMonth: date.getMonth() === month - 1,
        isSelected: value === this.selectedDailyDate(),
        isToday: value === this.today,
        hasPlan: Boolean(this.dailyPlans()[value]),
      };
    });
  }

  monthlyPlanDays(): Array<{
    date: string;
    day: number;
    inMonth: boolean;
    isSelected: boolean;
    target: number;
    hasPlan: boolean;
  }> {
    const [year, month] = this.dailyCalendarMonth().split('-').map(Number);
    const firstDay = new Date(year, month - 1, 1);
    const mondayOffset = (firstDay.getDay() + 6) % 7;
    const lastDay = new Date(year, month, 0).getDate();
    const blanks = Array.from({ length: mondayOffset }, () => ({
      date: '',
      day: 0,
      inMonth: false,
      isSelected: false,
      target: 0,
      hasPlan: false,
    }));
    const days = Array.from({ length: lastDay }, (_, index) => {
      const date = new Date(year, month - 1, index + 1);
      const value = this.localDateValue(date);
      const plan = this.dailyPlans()[value];
      const target = this.monthlyPlanTarget(plan);
      return {
        date: value,
        day: date.getDate(),
        inMonth: date.getMonth() === month - 1,
        isSelected: value === this.selectedDailyDate(),
        target,
        hasPlan: Boolean(plan),
      };
    });
    return [...blanks, ...days];
  }

  monthlySelectedPlan(): DailyPlan {
    return this.dailyPlans()[this.selectedDailyDate()] || this.emptyDailyPlan();
  }

  monthlySelectedHasPlan(): boolean {
    return Boolean(this.dailyPlans()[this.selectedDailyDate()]);
  }

  hasPreviousDailyPlan(): boolean {
    return Object.keys(this.dailyPlans()).some(
      (date) => date < this.selectedDailyDate(),
    );
  }

  cloneableDailyPlanDates(): string[] {
    return Object.keys(this.dailyPlans())
      .filter((date) => date !== this.selectedDailyDate())
      .sort()
      .reverse();
  }

  monthlyPlanTarget(plan: DailyPlan | undefined): number {
    return (plan?.hourly_plans || []).reduce(
      (sum, item) => sum + Number(item.target || 0),
      0,
    );
  }

  monthlyPlanTitle(): string {
    const date = new Date(`${this.selectedDailyDate()}T00:00:00`);
    const weekdays = [
      'Chủ Nhật',
      'Thứ Hai',
      'Thứ Ba',
      'Thứ Tư',
      'Thứ Năm',
      'Thứ Sáu',
      'Thứ Bảy',
    ];
    return `${weekdays[date.getDay()]}, ${this.formatDateOnly(
      this.selectedDailyDate(),
    )}`;
  }

  openMonthlyPlanForEdit(): void {
    this.loadDailyIntoForm(this.selectedDailyDate());
    this.setDailyPlanView('day');
  }

  createMonthlyPlanForSelectedDate(): void {
    this.loadDailyIntoForm(this.selectedDailyDate());
    this.setDailyPlanView('day');
  }

  cloneMonthlyPlanFromSource(): void {
    const sourceDate =
      this.monthlyCloneSourceDate() || this.cloneableDailyPlanDates()[0];
    const source = sourceDate ? this.dailyPlans()[sourceDate] : null;
    if (!source) {
      this.showToast('Chưa chọn ngày có plan để clone', true);
      return;
    }
    const targetDate = this.selectedDailyDate();
    const payload = {
      date: targetDate,
      max_drawdown: source.max_drawdown ?? null,
      hourly_plans: source.hourly_plans.map((plan) => ({
        ...structuredClone(plan),
        id: this.newId(),
        warnings: [],
      })),
    };
    this.persistDailyPlan(payload, `Đã clone kế hoạch từ ${sourceDate}`);
  }

  private syncMonthlyCloneSource(): void {
    const dates = this.cloneableDailyPlanDates();
    if (!dates.includes(this.monthlyCloneSourceDate())) {
      this.monthlyCloneSourceDate.set(dates[0] || '');
    }
  }

  addHourlyPlan(plan?: Partial<HourlyPlan>): void {
    this.hourlyPlans.push(this.hourlyPlanGroup(plan));
  }

  openHourlyPlan(index: number | null = null): void {
    if (index == null) {
      this.hourlyForm.reset(this.nextHourlyPlanDraft());
      this.editingHourlyIndex.set(null);
      this.showHourlyDialog.set(true);
      return;
    }
    this.hourlyForm.reset(this.hourlyPlanValue(this.hourlyPlans.at(index)));
    this.editingHourlyIndex.set(index);
    this.showHourlyDialog.set(true);
  }

  closeHourlyPlan(): void {
    this.showHourlyDialog.set(false);
    this.editingHourlyIndex.set(null);
  }

  saveHourlyPlan(): void {
    const value = this.hourlyForm.getRawValue();
    const index = this.editingHourlyIndex();
    const hourlyPlans = this.hourlyPlans.controls.map((group) =>
      this.hourlyPlanValue(group),
    );
    if (index == null) {
      hourlyPlans.push(value);
    } else {
      hourlyPlans[index] = value;
    }
    this.persistDailyPlan(
      this.dailyPlanPayload(hourlyPlans),
      index == null ? 'Đã thêm plan giờ' : 'Đã cập nhật plan giờ',
    );
  }

  private nextHourlyPlanDraft(): any {
    const previous = this.hourlyPlans.length
      ? this.hourlyPlanValue(this.hourlyPlans.at(this.hourlyPlans.length - 1))
      : null;
    if (!previous) {
      return {
        id: this.newId(),
        start_time: '08:00',
        end_time: '12:00',
        target: '',
        max_drawdown: '',
        max_trades: '4',
        max_concurrent_trades: '1',
        hourly_trade_limit: '4',
        allow_pyramiding: false,
        strategy: '',
        XAU_enabled: true,
        NAS100_enabled: true,
        SP500_enabled: true,
        XAU: '0.01',
        NAS100: '0.1',
        SP500: '0.1',
      };
    }
    return {
      ...previous,
      id: this.newId(),
      start_time: previous.end_time || '',
      end_time: this.addHoursToTime(previous.end_time, 4),
    };
  }

  removeHourlyPlan(index: number): void {
    this.hourlyPlans.removeAt(index);
    if (this.editingHourlyIndex() === index) this.closeHourlyPlan();
  }

  saveDailyPlan(): void {
    this.persistDailyPlan(this.dailyPlanPayload(), 'Đã lưu kế hoạch ngày');
  }

  private dailyPlanPayload(
    hourlyPlans = this.hourlyPlans.controls.map((group) =>
      this.hourlyPlanValue(group),
    ),
  ): any {
    const value = this.dailyForm.getRawValue();
    return {
      date: value.date,
      max_drawdown: this.parseNumber(value.max_drawdown),
      hourly_plans: hourlyPlans.map((plan: any) => ({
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
          ...(plan.XAU_enabled ? { XAU: this.parseNumber(plan.XAU) } : {}),
          ...(plan.NAS100_enabled
            ? { NAS100: this.parseNumber(plan.NAS100) }
            : {}),
          ...(plan.SP500_enabled
            ? { SP500: this.parseNumber(plan.SP500) }
            : {}),
        },
        warnings: this.computeHourlyPlanWarnings(
          plan,
          value.date || this.selectedDailyDate(),
        ),
      })),
    };
  }

  private persistDailyPlan(payload: any, message: string): void {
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
        this.showToast(message);
      },
      error: (error) =>
        this.showToast(error.message || 'Không lưu được kế hoạch ngày', true),
    });
  }

  deleteDailyPlan(): void {
    const date = this.selectedDailyDate();
    if (!window.confirm(`Xóa kế hoạch ngày ${date}?`)) return;
    this.deleteDailyPlanByDate(date);
  }

  deleteSelectedMonthlyPlan(): void {
    this.deleteDailyPlanByDate(this.selectedDailyDate());
  }

  private deleteDailyPlanByDate(date: string): void {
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
    this.tradeDatePickerOpen.set(null);
    this.tradeCalendarMonth.set((opened.date || this.today).slice(0, 7));
    this.showTradeDialog.set(true);
  }

  closeTrade(): void {
    this.tradeDatePickerOpen.set(null);
    this.showTradeDialog.set(false);
  }

  toggleTradeDatePicker(field: 'date' | 'close_date'): void {
    const current = this.tradeDatePickerOpen();
    const selected =
      String(this.tradeForm.get(field)?.value || '') ||
      String(this.tradeForm.controls.date.value || this.today);
    this.tradeCalendarMonth.set(selected.slice(0, 7));
    this.tradeDatePickerOpen.set(current === field ? null : field);
  }

  changeTradeCalendarMonth(offset: number): void {
    const date = new Date(`${this.tradeCalendarMonth()}-01T00:00:00`);
    date.setMonth(date.getMonth() + offset);
    this.tradeCalendarMonth.set(
      `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`,
    );
  }

  pickTradeDate(field: 'date' | 'close_date', date: string): void {
    this.tradeForm.patchValue({ [field]: date });
    this.tradeCalendarMonth.set(date.slice(0, 7));
    this.tradeDatePickerOpen.set(null);
  }

  clearTradeDate(field: 'date' | 'close_date'): void {
    this.tradeForm.patchValue({ [field]: '' });
    this.tradeDatePickerOpen.set(null);
  }

  tradeDateLabel(field: 'date' | 'close_date'): string {
    const value = String(this.tradeForm.get(field)?.value || '');
    return value ? this.formatDateOnly(value) : 'Chọn ngày';
  }

  tradeCalendarLabel(): string {
    const [year, month] = this.tradeCalendarMonth().split('-').map(Number);
    return `Tháng ${month} ${year}`;
  }

  tradeCalendarDays(field: 'date' | 'close_date'): Array<{
    date: string;
    day: number;
    inMonth: boolean;
    isSelected: boolean;
    isToday: boolean;
  }> {
    const selected = String(this.tradeForm.get(field)?.value || '');
    const [year, month] = this.tradeCalendarMonth().split('-').map(Number);
    const firstDay = new Date(year, month - 1, 1);
    const mondayOffset = (firstDay.getDay() + 6) % 7;
    const start = new Date(year, month - 1, 1 - mondayOffset);
    return Array.from({ length: 42 }, (_, index) => {
      const date = new Date(start);
      date.setDate(start.getDate() + index);
      const value = this.localDateValue(date);
      return {
        date: value,
        day: date.getDate(),
        inMonth: date.getMonth() === month - 1,
        isSelected: value === selected,
        isToday: value === this.today,
      };
    });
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
    const trades = this.reportRangeTrades();
    const closed = trades.filter((trade) => trade.pnl != null);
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
      open: trades.filter((trade) => trade.pnl == null).length,
      averageHolding: holding.length
        ? Math.round(
            holding.reduce((sum, value) => sum + value, 0) / holding.length,
          )
        : 0,
    };
  }

  symbolRanking(): Array<{ symbol: string; pnl: number }> {
    return this.reportSymbolRanking();
  }

  pagedTrades(): any[] {
    const page = this.clampedTradeHistoryPage();
    const size = this.tradeHistoryPageSize();
    return this.trades().slice((page - 1) * size, page * size);
  }

  tradeHistoryTotalPages(): number {
    return Math.max(1, Math.ceil(this.trades().length / this.tradeHistoryPageSize()));
  }

  clampedTradeHistoryPage(): number {
    const page = Math.min(
      Math.max(1, this.tradeHistoryPage()),
      this.tradeHistoryTotalPages(),
    );
    if (page !== this.tradeHistoryPage()) this.tradeHistoryPage.set(page);
    return page;
  }

  tradeHistoryRangeLabel(): string {
    const total = this.trades().length;
    if (!total) return '0-0 / 0';
    const page = this.clampedTradeHistoryPage();
    const size = this.tradeHistoryPageSize();
    const start = (page - 1) * size + 1;
    const end = Math.min(page * size, total);
    return `${start}-${end} / ${total}`;
  }

  setTradeHistoryPageSize(value: unknown): void {
    const size = Number(value) || 10;
    this.tradeHistoryPageSize.set(size);
    this.tradeHistoryPage.set(1);
  }

  changeTradeHistoryPage(offset: number): void {
    const next = this.clampedTradeHistoryPage() + offset;
    this.tradeHistoryPage.set(
      Math.min(Math.max(1, next), this.tradeHistoryTotalPages()),
    );
  }

  setReportRange(range: 7 | 30 | 60 | 90 | 180 | 'custom'): void {
    this.reportRange.set(range);
  }

  changeReportMonth(offset: number): void {
    const date = new Date(`${this.reportMonth()}-01T00:00:00`);
    date.setMonth(date.getMonth() + offset);
    this.reportMonth.set(
      `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`,
    );
  }

  reportRangeTrades(): any[] {
    const range = this.reportRange();
    if (range === 'custom') return this.trades();
    const start = new Date();
    start.setDate(start.getDate() - Number(range) + 1);
    start.setHours(0, 0, 0, 0);
    return this.trades().filter((trade) => this.tradeTime(trade) >= start.getTime());
  }

  reportMonthTrades(): any[] {
    const month = this.reportMonth();
    return this.trades().filter((trade) => String(trade.opened_at || '').slice(0, 7) === month);
  }

  reportMonthDays(): Array<{ day: number; pnl: number; inMonth: boolean }> {
    const [year, month] = this.reportMonth().split('-').map(Number);
    const lastDay = new Date(year, month, 0).getDate();
    const pnlByDay = new Map<number, number>();
    for (const trade of this.reportMonthTrades()) {
      const day = Number(String(trade.opened_at || '').slice(8, 10));
      if (!day || trade.pnl == null) continue;
      pnlByDay.set(day, (pnlByDay.get(day) || 0) + Number(trade.pnl || 0));
    }
    return Array.from({ length: lastDay }, (_, index) => {
      const day = index + 1;
      return { day, pnl: pnlByDay.get(day) || 0, inMonth: true };
    });
  }

  reportMonthSummary(): {
    pnl: number;
    roi: number;
    winRate: number;
    total: number;
    currentCap: number;
    open: number;
  } {
    const trades = this.reportMonthTrades();
    const closed = trades.filter((trade) => trade.pnl != null);
    const pnl = closed.reduce((sum, trade) => sum + Number(trade.pnl || 0), 0);
    const wins = closed.filter((trade) => Number(trade.pnl) > 0).length;
    const initialCap = Number(this.settings()?.initial_cap || 0);
    return {
      pnl,
      roi: initialCap ? Math.round((pnl / initialCap) * 10000) / 100 : 0,
      winRate: closed.length ? Math.round((wins / closed.length) * 10000) / 100 : 0,
      total: trades.length,
      currentCap: Number(this.tradeStats()?.current_cap ?? initialCap + pnl),
      open: trades.filter((trade) => trade.pnl == null).length,
    };
  }

  reportDetailMetrics(): Array<{ label: string; value: string; note: string; tone?: 'normal' | 'danger' }> {
    const summary = this.reportSummary();
    const currentCap = Number(this.tradeStats()?.current_cap ?? this.settings()?.initial_cap ?? 0);
    const drawdown = Number(this.tradeStats()?.max_drawdown?.amount || 0);
    const drawdownPercent = Number(this.tradeStats()?.max_drawdown?.percent || 0);
    return [
      { label: 'Vốn còn lại', value: this.money(currentCap), note: 'Cap sau các lệnh đã đóng', tone: currentCap >= 0 ? 'normal' : 'danger' },
      { label: 'Lệnh đang mở', value: String(summary.open), note: `${summary.open} lệnh trong phạm vi` },
      { label: 'Lệnh đã đóng', value: String(summary.closed), note: `${summary.wins} thắng · ${summary.losses} thua` },
      { label: 'Thời gian giữ TB', value: summary.averageHolding ? `${summary.averageHolding}p` : '—', note: 'Trung vị —' },
      { label: 'P&L', value: this.signedMoney(summary.pnl), note: `${summary.wins} thắng · ${summary.losses} thua`, tone: summary.pnl >= 0 ? 'normal' : 'danger' },
      { label: 'Max Drawdown', value: this.money(drawdown), note: `${drawdownPercent.toFixed(2)}%`, tone: drawdown > 0 ? 'danger' : undefined },
    ];
  }

  reportSymbolRanking(): Array<{ symbol: string; pnl: number; width: number }> {
    const totals = new Map<string, number>();
    for (const symbol of this.symbols) totals.set(symbol, 0);
    for (const trade of this.reportRangeTrades()) {
      if (trade.pnl == null) continue;
      totals.set(
        trade.symbol,
        (totals.get(trade.symbol) || 0) + Number(trade.pnl),
      );
    }
    const rows = Array.from(totals.entries()).map(([symbol, pnl]) => ({ symbol, pnl }));
    const max = Math.max(...rows.map((row) => Math.abs(row.pnl)), 1);
    return rows
      .map((row) => ({ ...row, width: Math.max(4, Math.round((Math.abs(row.pnl) / max) * 100)) }))
      .sort((a, b) => b.pnl - a.pnl);
  }

  reportFrequencyBars(): Array<{ label: string; count: number; width: number }> {
    const trades = this.reportRangeTrades();
    const buckets = new Map<string, number>();
    for (const trade of trades) {
      const label = this.reportBucketLabel(trade);
      buckets.set(label, (buckets.get(label) || 0) + 1);
    }
    const rows = Array.from(buckets.entries()).slice(-8).map(([label, count]) => ({ label, count }));
    const max = Math.max(...rows.map((row) => row.count), 1);
    return rows.map((row) => ({ ...row, width: Math.max(8, Math.round((row.count / max) * 100)) }));
  }

  reportVolumeSeries(): {
    labels: string[];
    series: Array<{ symbol: string; values: number[]; color: string }>;
  } {
    const buckets = this.reportSymbolBuckets((trade) => Number(trade.size || 0));
    return this.reportBucketSeries(buckets);
  }

  reportSymbolOrderSeries(): {
    labels: string[];
    series: Array<{ symbol: string; values: number[]; color: string }>;
  } {
    const buckets = this.reportSymbolBuckets(() => 1);
    return this.reportBucketSeries(buckets);
  }

  reportEquityPoints(): Array<{ label: string; value: number; left: number; bottom: number }> {
    const initialCap = Number(this.settings()?.initial_cap || 0);
    let cap = initialCap;
    const startTime = this.reportRangeStartTime();
    const events = [
      ...this.trades()
        .filter((trade) => trade.pnl != null && trade.closed_at)
        .map((trade) => ({
          label: String(trade.closed_at || '').slice(5, 16).replace('T', ' '),
          time: this.tradeCloseTime(trade),
          amount: Number(trade.pnl || 0),
        })),
      ...this.cashFlows().map((item) => ({
        label: String(item.occurred_at || '').slice(5, 16).replace('T', ' '),
        time: new Date(item.occurred_at || 0).getTime() || 0,
        amount:
          item.direction === 'deposit'
            ? Number(item.amount || 0)
            : -Number(item.amount || 0),
      })),
    ].sort((a, b) => a.time - b.time);
    for (const event of events) {
      if (startTime != null && event.time < startTime) {
        cap += event.amount;
      }
    }
    const visibleEvents =
      startTime == null ? events : events.filter((event) => event.time >= startTime);
    const points = [
      { label: 'Vốn đầu', value: cap, left: 0, bottom: 0, index: 0 },
      ...visibleEvents.map((event, index) => {
        cap += event.amount;
        return {
          label: event.label,
          value: cap,
          left: 0,
          bottom: 0,
          index: index + 1,
        };
      }),
    ];
    const values = points.map((point) => point.value);
    const min = Math.max(0, Math.min(...values, initialCap));
    const max = Math.max(...values, initialCap, 1);
    const range = Math.max(max - min, 1);
    return points.map((point, index) => ({
      label: point.label,
      value: point.value,
      left: points.length === 1 ? 50 : Math.round((index / (points.length - 1)) * 100),
      bottom: Math.round(((point.value - min) / range) * 78) + 10,
    }));
  }

  private tradeTime(trade: any): number {
    return new Date(trade.opened_at || trade.closed_at || 0).getTime() || 0;
  }

  private tradeCloseTime(trade: any): number {
    return new Date(trade.closed_at || trade.opened_at || 0).getTime() || 0;
  }

  private reportRangeStartTime(): number | null {
    const range = this.reportRange();
    if (range === 'custom') return null;
    const start = new Date();
    start.setDate(start.getDate() - Number(range) + 1);
    start.setHours(0, 0, 0, 0);
    return start.getTime();
  }

  private reportBucketLabel(trade: any): string {
    const date = new Date(this.tradeTime(trade));
    const day = `${String(date.getMonth() + 1).padStart(2, '0')}-${String(
      date.getDate(),
    ).padStart(2, '0')}`;
    if (this.reportInterval() === '1 ngày') return day;
    const hour =
      this.reportInterval() === '4 giờ'
        ? Math.floor(date.getHours() / 4) * 4
        : date.getHours();
    return `${day} ${String(hour).padStart(2, '0')}:00`;
  }

  private reportSymbolBuckets(
    valueOf: (trade: any) => number,
  ): Map<string, Map<string, number>> {
    const buckets = new Map<string, Map<string, number>>();
    for (const trade of this.reportRangeTrades()) {
      const symbol = this.normalizePlanSymbol(trade.symbol);
      if (!this.symbols.includes(symbol as any)) continue;
      const label = this.reportBucketLabel(trade);
      const values = buckets.get(label) || new Map<string, number>();
      values.set(symbol, (values.get(symbol) || 0) + valueOf(trade));
      buckets.set(label, values);
    }
    return buckets;
  }

  private reportBucketSeries(
    buckets: Map<string, Map<string, number>>,
  ): {
    labels: string[];
    series: Array<{ symbol: string; values: number[]; color: string }>;
  } {
    const labels = Array.from(buckets.keys()).slice(-12);
    return {
      labels,
      series: this.symbols.map((symbol) => ({
        symbol,
        values: labels.map((label) => buckets.get(label)?.get(symbol) || 0),
        color: this.reportSymbolColor(symbol),
      })),
    };
  }

  private reportSymbolColor(symbol: string): string {
    if (symbol === 'NAS100') return '#74b8ff';
    if (symbol === 'SP500') return '#ff8a1f';
    return '#d9ff5b';
  }

  private addHoursToTime(value: unknown, hours: number): string {
    const match = String(value || '').match(/^(\d{1,2}):(\d{2})$/);
    if (!match) return '';
    const totalMinutes =
      (Number(match[1]) * 60 + Number(match[2]) + hours * 60) % 1440;
    const normalized = totalMinutes < 0 ? totalMinutes + 1440 : totalMinutes;
    return `${String(Math.floor(normalized / 60)).padStart(2, '0')}:${String(
      normalized % 60,
    ).padStart(2, '0')}`;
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

  currentHourlyPlan(): any | null {
    const now = new Date();
    if (this.selectedDailyDate() !== this.localDateValue(now)) return null;
    const currentTime = now.toTimeString().slice(0, 5);
    return (
      this.hourlyPlans.controls
        .map((group) => this.hourlyPlanValue(group))
        .find((plan) =>
          this.timeInRange(currentTime, plan.start_time, plan.end_time),
        ) || null
    );
  }

  visiblePlanSizes(plan: any): Array<{ label: string; value: string }> {
    return [
      { label: 'XAU', value: String(plan?.XAU ?? ''), enabled: plan?.XAU_enabled !== false },
      { label: 'NAS100', value: String(plan?.NAS100 ?? ''), enabled: plan?.NAS100_enabled !== false },
      { label: 'S&P 500', value: String(plan?.SP500 ?? ''), enabled: plan?.SP500_enabled !== false },
    ].filter((item) => {
      if (!item.enabled) return false;
      const text = item.value.trim();
      if (!text) return false;
      return Number(text.replace(',', '.')) !== 0;
    });
  }

  hourlyTargetRemaining(plan: any): number {
    return Number(plan?.target || 0) - this.hourlyMetrics(plan).pnl;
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
    maxDrawdownPercent: number | null;
  } {
    const dayTrades = this.tradesForDate(this.selectedDailyDate());
    const closed = dayTrades.filter((trade) => trade.pnl != null);
    const pnl = closed.reduce((sum, trade) => sum + Number(trade.pnl || 0), 0);
    const startCap = Number(this.settings()?.initial_cap ?? 0);
    const currentCap = Number(this.tradeStats()?.current_cap ?? startCap + pnl);
    const drawdownBase = startCap || currentCap;
    const maxDrawdown = this.toFiniteNumber(this.dailyForm.controls.max_drawdown.value);
    const target = this.hourlyPlans.controls.reduce(
      (sum, group) => sum + Number(this.hourlyPlanValue(group).target || 0),
      0,
    );
    return {
      startCap,
      currentCap,
      target,
      pnl,
      targetRemaining: Math.max(0, target - pnl),
      wins: closed.filter((trade) => Number(trade.pnl) > 0).length,
      losses: closed.filter((trade) => Number(trade.pnl) < 0).length,
      closed: closed.length,
      maxDrawdown: this.dailyForm.controls.max_drawdown.value,
      maxDrawdownPercent:
        drawdownBase && maxDrawdown
          ? (maxDrawdown / drawdownBase) * 100
          : null,
    };
  }

  hourlyMetrics(plan: any): {
    pnl: number;
    wins: number;
    losses: number;
    closed: number;
    open: number;
    total: number;
    maxTrades: number;
    high: number;
    low: number;
  } {
    const trades = this.tradesForHourlyPlan(plan);
    return this.hourlyMetricsForTrades(plan, trades);
  }

  private hourlyMetricsForTrades(
    plan: any,
    trades: any[],
  ): {
    pnl: number;
    wins: number;
    losses: number;
    closed: number;
    open: number;
    total: number;
    maxTrades: number;
    high: number;
    low: number;
  } {
    const closed = trades.filter((trade) => trade.pnl != null);
    const pnls = closed.map((trade) => Number(trade.pnl || 0));
    return {
      pnl: pnls.reduce((sum, value) => sum + value, 0),
      wins: pnls.filter((value) => value > 0).length,
      losses: pnls.filter((value) => value < 0).length,
      closed: closed.length,
      open: trades.filter((trade) => trade.pnl == null).length,
      total: trades.length,
      maxTrades: Number(plan.max_trades || 0),
      high: pnls.length ? Math.max(...pnls, 0) : 0,
      low: pnls.length ? Math.min(...pnls, 0) : 0,
    };
  }

  hourlyPlanWarnings(plan: any): Array<{ label: string; detail: string }> {
    const savedWarnings = Array.isArray(plan?.warnings) ? plan.warnings : [];
    return savedWarnings.length
      ? savedWarnings.map((warning: any) => ({
          label: String(warning?.label || ''),
          detail: String(warning?.detail || ''),
        }))
      : this.computeHourlyPlanWarnings(plan, this.selectedDailyDate());
  }

  private computeHourlyPlanWarnings(
    plan: any,
    date: string,
  ): Array<{ label: string; detail: string }> {
    const trades = this.tradesForHourlyPlan(plan, date);
    const metrics = this.hourlyMetricsForTrades(plan, trades);
    const warnings: Array<{ label: string; detail: string }> = [];
    const maxDrawdown = this.toFiniteNumber(plan?.max_drawdown);
    const drawdown = Math.abs(Math.min(metrics.low, 0));
    if (maxDrawdown > 0 && drawdown > maxDrawdown) {
      warnings.push({
        label: 'Vượt Max Drawdown',
        detail: `${this.money(drawdown)} / giới hạn ${this.money(maxDrawdown)}`,
      });
    }

    const maxTrades = this.toFiniteNumber(plan?.max_trades);
    if (maxTrades > 0 && trades.length > maxTrades) {
      warnings.push({
        label: 'Vượt số lệnh',
        detail: `${trades.length} / giới hạn ${maxTrades} lệnh`,
      });
    }

    const sizeWarnings = this.planSizeWarnings(plan, trades);
    if (sizeWarnings.length) {
      warnings.push({
        label: 'Vượt khối lượng giao dịch',
        detail: sizeWarnings.join(' · '),
      });
    }

    const hourlyLimit = this.toFiniteNumber(plan?.hourly_trade_limit);
    if (hourlyLimit > 0) {
      const tradesByHour = trades.reduce<Record<string, number>>((grouped, trade) => {
        const hour = String(trade.opened_at || '').slice(11, 13);
        if (!hour) return grouped;
        grouped[hour] = (grouped[hour] || 0) + 1;
        return grouped;
      }, {});
      const overLimit = Object.entries(tradesByHour)
        .filter(([, count]) => count > hourlyLimit)
        .map(([hour, count]) => `${hour}:00 có ${count}/${hourlyLimit} lệnh`);
      if (overLimit.length) {
        warnings.push({
          label: 'Vượt số lệnh trong 1 giờ',
          detail: overLimit.join(' · '),
        });
      }
    }

    return warnings;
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
    const flatPlan = plan as any;
    const hasInstrument = (symbol: string): boolean =>
      !plan ||
      Object.prototype.hasOwnProperty.call(plan.instruments || {}, symbol) ||
      Object.prototype.hasOwnProperty.call(flatPlan, symbol);
    return this.fb.group({
      id: [plan?.id || this.newId()],
      start_time: [
        plan?.start_time || '',
        [Validators.required, Validators.pattern(this.time24Pattern)],
      ],
      end_time: [
        plan?.end_time || '',
        [Validators.required, Validators.pattern(this.time24Pattern)],
      ],
      target: [String(plan?.target ?? '')],
      max_drawdown: [String(plan?.max_drawdown ?? '')],
      max_trades: [String(plan?.max_trades ?? '')],
      max_concurrent_trades: [String(plan?.max_concurrent_trades ?? '')],
      hourly_trade_limit: [String(plan?.hourly_trade_limit ?? '')],
      allow_pyramiding: [Boolean(plan?.allow_pyramiding)],
      strategy: [plan?.strategy || ''],
      XAU_enabled: [hasInstrument('XAU')],
      NAS100_enabled: [hasInstrument('NAS100')],
      SP500_enabled: [hasInstrument('SP500')],
      XAU: [String(plan?.instruments?.['XAU'] ?? flatPlan?.XAU ?? '0.01')],
      NAS100: [
        String(plan?.instruments?.['NAS100'] ?? flatPlan?.NAS100 ?? '0.1'),
      ],
      SP500: [
        String(plan?.instruments?.['SP500'] ?? flatPlan?.SP500 ?? '0.1'),
      ],
      warnings: [Array.isArray(flatPlan?.warnings) ? flatPlan.warnings : []],
    });
  }

  private phaseGroup() {
    return this.fb.group({
      entry_start: ['', Validators.pattern(this.time24Pattern)],
      entry_end: ['', Validators.pattern(this.time24Pattern)],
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

  private tradesForHourlyPlan(
    plan: any,
    date = this.selectedDailyDate(),
  ): any[] {
    return this.tradesForDate(date).filter((trade) =>
      this.timeInRange(
        String(trade.opened_at || '').slice(11, 16),
        plan?.start_time,
        plan?.end_time,
      ),
    );
  }

  private planSizeWarnings(plan: any, trades: any[]): string[] {
    const maxBySymbol = trades.reduce<Record<string, number>>((sizes, trade) => {
      const symbol = this.normalizePlanSymbol(trade.symbol);
      const size = this.toFiniteNumber(trade.size);
      if (!symbol || size <= 0) return sizes;
      sizes[symbol] = Math.max(sizes[symbol] || 0, size);
      return sizes;
    }, {});
    return Object.entries(maxBySymbol)
      .map(([symbol, actual]) => {
        const allowed = this.toFiniteNumber(plan?.[symbol]);
        if (actual <= allowed) return '';
        return `${this.planSymbolLabel(symbol)} ${this.formatCompactNumber(actual)}/${this.formatCompactNumber(allowed)}`;
      })
      .filter(Boolean);
  }

  private normalizePlanSymbol(symbol: unknown): string {
    const value = String(symbol || '').trim().toUpperCase().replace(/[^A-Z0-9]/g, '');
    if (value === 'SP500' || value === 'SNP500' || value === 'US500') return 'SP500';
    if (value === 'NAS100' || value === 'NASDAQ100' || value === 'USTEC') return 'NAS100';
    if (value === 'XAU' || value === 'XAUUSD' || value === 'GOLD') return 'XAU';
    return value;
  }

  private planSymbolLabel(symbol: string): string {
    return symbol === 'SP500' ? 'S&P 500' : symbol;
  }

  private toFiniteNumber(value: unknown): number {
    const text = String(value ?? '').trim();
    if (!text) return 0;
    const number = Number(text.includes(',') && !text.includes('.') ? text.replace(',', '.') : text);
    return Number.isFinite(number) ? number : 0;
  }

  private formatCompactNumber(value: number): string {
    return new Intl.NumberFormat('vi-VN', {
      maximumFractionDigits: 2,
    }).format(value);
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

  private localDateValue(date: Date): string {
    return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(
      2,
      '0',
    )}-${String(date.getDate()).padStart(2, '0')}`;
  }

  private newId(): string {
    return globalThis.crypto?.randomUUID
      ? globalThis.crypto.randomUUID()
      : `id-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
  }
}

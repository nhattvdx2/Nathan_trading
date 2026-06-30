import { CommonModule } from "@angular/common";
import {
  Component,
  DoCheck,
  ElementRef,
  Input,
  NgZone,
  OnDestroy,
  ViewChild,
} from "@angular/core";
import { ReactiveFormsModule } from "@angular/forms";

@Component({
  selector: "app-trading-workspace",
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  templateUrl: "./trading-workspace.component.html",
  styleUrl: "./trading-workspace.component.css",
})
export class TradingWorkspaceComponent implements DoCheck, OnDestroy {
  @Input({ required: true }) vm!: any;

  @ViewChild("frequencyChart") frequencyChartRef?: ElementRef<HTMLCanvasElement>;
  @ViewChild("equityChart") equityChartRef?: ElementRef<HTMLCanvasElement>;
  @ViewChild("volumeChart") volumeChartRef?: ElementRef<HTMLCanvasElement>;
  @ViewChild("symbolOrdersChart") symbolOrdersChartRef?: ElementRef<HTMLCanvasElement>;

  private chartCtor?: any;
  private frequencyChart?: any;
  private equityChart?: any;
  private volumeChart?: any;
  private symbolOrdersChart?: any;
  private chartSignature = "";
  private renderQueued = false;

  constructor(private readonly zone: NgZone) {}

  ngDoCheck(): void {
    if (!this.vm || this.vm.tradingView?.() !== "report") {
      if (
        this.frequencyChart ||
        this.equityChart ||
        this.volumeChart ||
        this.symbolOrdersChart
      ) this.destroyCharts();
      return;
    }
    const signature = JSON.stringify({
      interval: this.vm.reportInterval?.(),
      range: this.vm.reportRange?.(),
      tradeCount: this.vm.trades?.().length,
      volume: this.vm.reportVolumeSeries?.(),
      symbolOrders: this.vm.reportSymbolOrderSeries?.(),
      statsUpdated: this.vm.tradeStats?.()?.current_cap,
    });
    if (signature === this.chartSignature) return;
    this.chartSignature = signature;
    this.queueRender();
  }

  ngOnDestroy(): void {
    this.destroyCharts();
  }

  private destroyCharts(): void {
    this.frequencyChart?.destroy();
    this.equityChart?.destroy();
    this.volumeChart?.destroy();
    this.symbolOrdersChart?.destroy();
    this.frequencyChart = undefined;
    this.equityChart = undefined;
    this.volumeChart = undefined;
    this.symbolOrdersChart = undefined;
  }

  private queueRender(): void {
    if (this.renderQueued) return;
    this.renderQueued = true;
    window.setTimeout(() => {
      this.renderQueued = false;
      if (!this.vm || this.vm.tradingView?.() !== "report") return;
      const frequency = this.vm.reportFrequencyBars?.() || [];
      const equity = this.vm.reportEquityPoints?.() || [];
      const volume = this.vm.reportVolumeSeries?.() || { labels: [], series: [] };
      const symbolOrders = this.vm.reportSymbolOrderSeries?.() || { labels: [], series: [] };
      void this.renderCharts(frequency, equity, volume, symbolOrders).catch((error) =>
        console.error("Unable to render report charts", error),
      );
    }, 0);
  }

  private renderCharts(
    frequency: Array<{ label: string; count: number }>,
    equity: Array<{ label: string; value: number }>,
    volume: ChartSeries,
    symbolOrders: ChartSeries,
  ): Promise<void> {
    return this.ensureChartJs().then((ChartCtor) => this.zone.runOutsideAngular(() => {
      this.renderFrequencyChart(ChartCtor, frequency);
      this.renderEquityChart(ChartCtor, equity);
      this.renderVolumeChart(ChartCtor, volume);
      this.renderSymbolOrdersChart(ChartCtor, symbolOrders);
    }));
  }

  private async ensureChartJs(): Promise<any> {
    if (this.chartCtor) return this.chartCtor;
    const { Chart, registerables } = await import("chart.js");
    Chart.register(...registerables);
    this.chartCtor = Chart;
    return Chart;
  }

  private renderFrequencyChart(
    ChartCtor: any,
    rows: Array<{ label: string; count: number }>,
  ): void {
    const canvas = this.frequencyChartRef?.nativeElement;
    if (!canvas || !rows.length) {
      this.frequencyChart?.destroy();
      this.frequencyChart = undefined;
      return;
    }
    this.frequencyChart?.destroy();
    const config = {
      type: "bar",
      plugins: this.chartPlugins(),
      data: {
        labels: rows.map((item) => item.label),
        datasets: [
          {
            label: "Số lượng lệnh",
            data: rows.map((item) => item.count),
            backgroundColor: "#d9ff5b",
            borderRadius: 8,
            barThickness: 18,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: this.chartInteraction(),
        plugins: {
          legend: { display: false },
          tooltip: this.tooltipOptions(),
        },
        scales: {
          x: {
            beginAtZero: true,
            ticks: { color: "#8f98a7" },
            grid: { color: "rgba(143, 152, 167, 0.14)" },
            title: { display: true, text: "Thời gian vào lệnh", color: "#8f98a7" },
          },
          y: {
            beginAtZero: true,
            ticks: { color: "#8f98a7", precision: 0 },
            grid: { color: "rgba(143, 152, 167, 0.14)" },
            title: { display: true, text: "Số lượng lệnh", color: "#8f98a7" },
          },
        },
      },
    } as any;
    this.frequencyChart = new ChartCtor(canvas, config);
  }

  private renderEquityChart(
    ChartCtor: any,
    points: Array<{ label: string; value: number }>,
  ): void {
    const canvas = this.equityChartRef?.nativeElement;
    if (!canvas || !points.length) {
      this.equityChart?.destroy();
      this.equityChart = undefined;
      return;
    }
    this.equityChart?.destroy();
    const config = {
      type: "line",
      plugins: this.chartPlugins(),
      data: {
        labels: points.map((item) => item.label),
        datasets: [
          {
            label: "Số vốn",
            data: points.map((item) => item.value),
            borderColor: "#4ed09a",
            backgroundColor: "rgba(78, 208, 154, 0.12)",
            pointBackgroundColor: "#d9ff5b",
            pointBorderColor: "#d9ff5b",
            pointRadius: 4,
            pointHoverRadius: 5,
            tension: 0.28,
            fill: true,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: this.chartInteraction(),
        plugins: {
          legend: { display: false },
          tooltip: this.tooltipOptions(),
        },
        scales: {
          x: {
            ticks: { color: "#8f98a7" },
            grid: { color: "rgba(143, 152, 167, 0.12)" },
            title: { display: true, text: "Thời gian", color: "#8f98a7" },
          },
          y: {
            beginAtZero: true,
            ticks: { color: "#8f98a7" },
            grid: { color: "rgba(143, 152, 167, 0.14)" },
            title: { display: true, text: "Số vốn", color: "#8f98a7" },
          },
        },
      },
    } as any;
    this.equityChart = new ChartCtor(canvas, config);
  }

  private renderVolumeChart(ChartCtor: any, data: ChartSeries): void {
    const canvas = this.volumeChartRef?.nativeElement;
    if (!canvas || !data.labels.length) {
      this.volumeChart?.destroy();
      this.volumeChart = undefined;
      return;
    }
    this.volumeChart?.destroy();
    this.volumeChart = new ChartCtor(canvas, {
      type: "line",
      plugins: this.chartPlugins(),
      data: {
        labels: data.labels,
        datasets: data.series.map((item) => ({
          label: this.symbolLabel(item.symbol),
          data: item.values,
          borderColor: item.color,
          backgroundColor: this.withAlpha(item.color, 0.14),
          pointBackgroundColor: item.color,
          pointBorderColor: item.color,
          pointRadius: 3,
          pointHoverRadius: 5,
          tension: 0.25,
          fill: false,
        })),
      },
      options: this.chartOptions("Thời gian", "Khối lượng vào lệnh"),
    } as any);
  }

  private renderSymbolOrdersChart(ChartCtor: any, data: ChartSeries): void {
    const canvas = this.symbolOrdersChartRef?.nativeElement;
    if (!canvas || !data.labels.length) {
      this.symbolOrdersChart?.destroy();
      this.symbolOrdersChart = undefined;
      return;
    }
    this.symbolOrdersChart?.destroy();
    this.symbolOrdersChart = new ChartCtor(canvas, {
      type: "bar",
      plugins: this.chartPlugins(),
      data: {
        labels: data.labels,
        datasets: data.series.map((item) => ({
          label: this.symbolLabel(item.symbol),
          data: item.values,
          backgroundColor: this.withAlpha(item.color, 0.78),
          borderColor: item.color,
          borderWidth: 1,
          borderRadius: 7,
        })),
      },
      options: this.chartOptions("Thời gian", "Số lệnh vào", true),
    } as any);
  }

  private chartOptions(xTitle: string, yTitle: string, integerTicks = false): any {
    return {
      responsive: true,
      maintainAspectRatio: false,
      interaction: this.chartInteraction(),
      plugins: {
        legend: { labels: { color: "#d9dee5", boxWidth: 10, boxHeight: 10 } },
        tooltip: this.tooltipOptions(),
      },
      scales: {
        x: {
          ticks: { color: "#8f98a7" },
          grid: { color: "rgba(143, 152, 167, 0.12)" },
          title: { display: true, text: xTitle, color: "#8f98a7" },
        },
        y: {
          beginAtZero: true,
          ticks: integerTicks
            ? { color: "#8f98a7", precision: 0 }
            : { color: "#8f98a7" },
          grid: { color: "rgba(143, 152, 167, 0.14)" },
          title: { display: true, text: yTitle, color: "#8f98a7" },
        },
      },
    };
  }

  private chartInteraction(): any {
    return { mode: "index", axis: "x", intersect: false };
  }

  private tooltipOptions(): any {
    return { enabled: true, mode: "index", intersect: false };
  }

  private chartPlugins(): any[] {
    return [this.hoverGuidePlugin()];
  }

  private hoverGuidePlugin(): any {
    return {
      id: "reportHoverGuide",
      afterDatasetsDraw: (chart: any) => {
        const active = chart.tooltip?.getActiveElements?.() || [];
        if (!active.length) return;
        const element = active[0]?.element;
        if (!element) return;
        const { ctx, chartArea } = chart;
        ctx.save();
        ctx.setLineDash([5, 5]);
        ctx.lineWidth = 1;
        ctx.strokeStyle = "rgba(217, 255, 91, 0.65)";
        ctx.beginPath();
        ctx.moveTo(element.x, chartArea.top);
        ctx.lineTo(element.x, chartArea.bottom);
        ctx.stroke();
        ctx.strokeStyle = "rgba(116, 184, 255, 0.45)";
        ctx.beginPath();
        ctx.moveTo(chartArea.left, element.y);
        ctx.lineTo(chartArea.right, element.y);
        ctx.stroke();
        ctx.restore();
      },
    };
  }

  private symbolLabel(symbol: string): string {
    return symbol === "SP500" ? "S&P500" : symbol;
  }

  private withAlpha(color: string, alpha: number): string {
    const hex = color.replace("#", "");
    const value = Number.parseInt(hex, 16);
    const red = (value >> 16) & 255;
    const green = (value >> 8) & 255;
    const blue = value & 255;
    return `rgba(${red}, ${green}, ${blue}, ${alpha})`;
  }
}

type ChartSeries = {
  labels: string[];
  series: Array<{ symbol: string; values: number[]; color: string }>;
};

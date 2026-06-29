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

  private chartCtor?: any;
  private frequencyChart?: any;
  private equityChart?: any;
  private chartSignature = "";
  private renderQueued = false;

  constructor(private readonly zone: NgZone) {}

  ngDoCheck(): void {
    if (!this.vm || this.vm.tradingView?.() !== "report") {
      if (this.frequencyChart || this.equityChart) this.destroyCharts();
      return;
    }
    const signature = JSON.stringify({
      interval: this.vm.reportInterval?.(),
      range: this.vm.reportRange?.(),
      tradeCount: this.vm.trades?.().length,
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
    this.frequencyChart = undefined;
    this.equityChart = undefined;
  }

  private queueRender(): void {
    if (this.renderQueued) return;
    this.renderQueued = true;
    window.setTimeout(() => {
      this.renderQueued = false;
      if (!this.vm || this.vm.tradingView?.() !== "report") return;
      const frequency = this.vm.reportFrequencyBars?.() || [];
      const equity = this.vm.reportEquityPoints?.() || [];
      void this.renderCharts(frequency, equity).catch((error) =>
        console.error("Unable to render report charts", error),
      );
    }, 0);
  }

  private renderCharts(
    frequency: Array<{ label: string; count: number }>,
    equity: Array<{ label: string; value: number }>,
  ): Promise<void> {
    return this.ensureChartJs().then((ChartCtor) => this.zone.runOutsideAngular(() => {
      this.renderFrequencyChart(ChartCtor, frequency);
      this.renderEquityChart(ChartCtor, equity);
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
        plugins: {
          legend: { display: false },
          tooltip: { enabled: true },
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
        plugins: {
          legend: { display: false },
          tooltip: { enabled: true },
        },
        scales: {
          x: {
            ticks: { color: "#8f98a7" },
            grid: { color: "rgba(143, 152, 167, 0.12)" },
            title: { display: true, text: "Thời gian", color: "#8f98a7" },
          },
          y: {
            ticks: { color: "#8f98a7" },
            grid: { color: "rgba(143, 152, 167, 0.14)" },
            title: { display: true, text: "Số vốn", color: "#8f98a7" },
          },
        },
      },
    } as any;
    this.equityChart = new ChartCtor(canvas, config);
  }
}

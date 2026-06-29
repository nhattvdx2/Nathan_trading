import { CommonModule } from "@angular/common";
import { Component, Input } from "@angular/core";
import { ReactiveFormsModule } from "@angular/forms";

@Component({
  selector: "app-market-intelligence",
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  templateUrl: "./market-intelligence.component.html",
})
export class MarketIntelligenceComponent {
  @Input({ required: true }) vm!: any;
}

import { CommonModule } from "@angular/common";
import { Component, Input } from "@angular/core";
import { ReactiveFormsModule } from "@angular/forms";

@Component({
  selector: "app-trading-workspace",
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  templateUrl: "./trading-workspace.component.html",
  styleUrl: "./trading-workspace.component.css",
})
export class TradingWorkspaceComponent {
  @Input({ required: true }) vm!: any;
}

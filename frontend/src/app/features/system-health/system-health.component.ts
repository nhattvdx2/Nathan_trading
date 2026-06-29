import { CommonModule } from "@angular/common";
import { Component, Input } from "@angular/core";
import { ReactiveFormsModule } from "@angular/forms";

@Component({
  selector: "app-system-health",
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  templateUrl: "./system-health.component.html",
})
export class SystemHealthComponent {
  @Input({ required: true }) vm!: any;
}

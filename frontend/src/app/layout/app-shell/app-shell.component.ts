import { CommonModule } from "@angular/common";
import { Component, EventEmitter, Input, Output } from "@angular/core";
import { MainTab } from "../../core/models";

@Component({
  selector: "app-shell",
  standalone: true,
  imports: [CommonModule],
  templateUrl: "./app-shell.component.html",
  styleUrl: "./app-shell.component.css",
})
export class AppShellComponent {
  @Input({ required: true }) activeTab!: MainTab;
  @Input() vm: any;
  @Output() tabChange = new EventEmitter<MainTab>();

  selectTab(tab: MainTab): void {
    this.tabChange.emit(tab);
  }
}

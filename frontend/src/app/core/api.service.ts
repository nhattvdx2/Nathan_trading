import { HttpClient, HttpHeaders } from "@angular/common/http";
import { Injectable, signal } from "@angular/core";
import { Observable, tap } from "rxjs";
import { AppConfig } from "./models";

@Injectable({ providedIn: "root" })
export class ApiService {
  readonly config = signal<AppConfig | null>(null);

  constructor(private readonly http: HttpClient) {}

  loadConfig(): Observable<AppConfig> {
    return this.http.get<AppConfig>("/api/config").pipe(tap((config) => this.config.set(config)));
  }

  get<T>(path: string): Observable<T> {
    return this.http.get<T>(path);
  }

  post<T>(path: string, body: unknown): Observable<T> {
    return this.http.post<T>(path, body, { headers: this.writeHeaders() });
  }

  put<T>(path: string, body: unknown): Observable<T> {
    return this.http.put<T>(path, body, { headers: this.writeHeaders() });
  }

  delete<T>(path: string): Observable<T> {
    return this.http.delete<T>(path, { headers: this.writeHeaders() });
  }

  private writeHeaders(): HttpHeaders {
    const token = this.config()?.csrf_token || "";
    return new HttpHeaders({ "X-Dashboard-Token": token });
  }
}

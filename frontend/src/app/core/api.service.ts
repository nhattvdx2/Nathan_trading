import { HttpClient, HttpErrorResponse, HttpHeaders } from "@angular/common/http";
import { Injectable, signal } from "@angular/core";
import { catchError, Observable, tap, throwError } from "rxjs";
import { AppConfig } from "./models";

@Injectable({ providedIn: "root" })
export class ApiService {
  readonly config = signal<AppConfig | null>(null);

  constructor(private readonly http: HttpClient) {}

  loadConfig(): Observable<AppConfig> {
    return this.http.get<AppConfig>("/api/config").pipe(
      tap((config) => this.config.set(config)),
      catchError((error) => this.normalizeError(error)),
    );
  }

  get<T>(path: string): Observable<T> {
    return this.http.get<T>(path).pipe(catchError((error) => this.normalizeError(error)));
  }

  post<T>(path: string, body: unknown): Observable<T> {
    return this.http
      .post<T>(path, body, { headers: this.writeHeaders() })
      .pipe(catchError((error) => this.normalizeError(error)));
  }

  put<T>(path: string, body: unknown): Observable<T> {
    return this.http
      .put<T>(path, body, { headers: this.writeHeaders() })
      .pipe(catchError((error) => this.normalizeError(error)));
  }

  delete<T>(path: string): Observable<T> {
    return this.http
      .delete<T>(path, { headers: this.writeHeaders() })
      .pipe(catchError((error) => this.normalizeError(error)));
  }

  private writeHeaders(): HttpHeaders {
    const token = this.config()?.csrf_token || "";
    return new HttpHeaders({ "X-Dashboard-Token": token });
  }

  private normalizeError(error: unknown): Observable<never> {
    if (error instanceof HttpErrorResponse) {
      const backendMessage =
        typeof error.error?.error === "string"
          ? error.error.error
          : typeof error.error?.message === "string"
            ? error.error.message
            : "";
      return throwError(() => new Error(backendMessage || error.message));
    }
    return throwError(() => error);
  }
}

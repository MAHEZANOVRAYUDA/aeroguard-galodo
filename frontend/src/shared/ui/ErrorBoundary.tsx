import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertTriangle, RotateCcw } from "lucide-react";

interface ErrorBoundaryProps {
  children: ReactNode;
  fallbackTitle?: string;
}

interface ErrorBoundaryState {
  hasError: boolean;
  errorMessage: string;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  public state: ErrorBoundaryState = {
    hasError: false,
    errorMessage: "",
  };

  public static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      errorMessage: error.message || "Terjadi kesalahan render yang tidak terduga.",
    };
  }

  public componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("AEROGUARD UI ErrorBoundary caught:", error, info);
  }

  private handleReset = (): void => {
    this.setState({ hasError: false, errorMessage: "" });
  };

  public render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          className="flex h-full min-h-[240px] flex-col items-center justify-center gap-3 bg-slate-50 p-6 text-center text-slate-800 dark:bg-posko-bg dark:text-slate-100"
        >
          <AlertTriangle className="h-8 w-8 text-amber-500" aria-hidden="true" />
          <div className="max-w-md space-y-1">
            <h2 className="text-sm font-semibold">
              {this.props.fallbackTitle ?? "Tampilan mengalami gangguan sementara"}
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Data misi di server lokal tetap aman. Muat ulang panel ini untuk melanjutkan.
            </p>
            <details className="pt-1 text-[11px] text-slate-500 dark:text-slate-400">
              <summary className="cursor-pointer">Detail teknis</summary>
              <p className="mt-1 break-words font-mono">{this.state.errorMessage}</p>
            </details>
          </div>
          <button
            type="button"
            onClick={this.handleReset}
            className="inline-flex min-h-[44px] items-center gap-2 rounded-md bg-tealaction px-4 py-2 text-xs font-medium text-white hover:bg-tealaction-hover"
          >
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
            Muat Ulang Panel
          </button>
        </div>
      );
    }

    return this.props.children;
  }
}

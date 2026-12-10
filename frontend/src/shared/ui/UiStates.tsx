import { useState } from "react";
import { AlertTriangle, ChevronDown, ChevronUp, HardDriveUpload, RefreshCw } from "lucide-react";
import type { ProblemDetail } from "../../entities/mission/types";

export function MissionSkeleton({ stageLabel }: { stageLabel?: string }) {
  return (
    <div className="space-y-4 p-4" role="status" aria-label="Memuat data misi">
      {stageLabel ? (
        <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 dark:border-teal-700/40 dark:bg-teal-950/40">
          <div className="mb-2 flex items-center justify-between gap-2 text-xs font-medium text-teal-900 dark:text-teal-300">
            <span>{stageLabel}</span>
            <span className="shrink-0 tabular-nums">Extract → AI → Georef</span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-teal-200/80 dark:bg-slate-800">
            <div className="h-full w-2/3 animate-pulse rounded-full bg-tealaction" />
          </div>
        </div>
      ) : null}

      <div className="grid grid-cols-3 gap-2">
        {[0, 1, 2].map((idx) => (
          <div
            key={idx}
            className="h-16 animate-pulse rounded-lg border border-slate-200 bg-slate-200/70 dark:border-posko-border dark:bg-slate-800/70"
          />
        ))}
      </div>

      <div className="space-y-2">
        {[0, 1, 2, 3].map((idx) => (
          <div
            key={idx}
            className="h-14 animate-pulse rounded-lg border border-slate-200 bg-slate-200/60 dark:border-posko-border dark:bg-slate-800/60"
          />
        ))}
      </div>
    </div>
  );
}

export function EmptyMissionState({
  onSimulate,
  isSimulating,
}: {
  onSimulate: () => void;
  isSimulating: boolean;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 p-6 text-center dark:border-posko-border">
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-lg bg-teal-700/10 text-tealaction dark:bg-teal-500/15 dark:text-teal-300">
        <HardDriveUpload className="h-6 w-6" aria-hidden="true" />
      </div>
      <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
        Belum ada misi survei masuk
      </h2>
      <p className="mt-1.5 max-w-xs text-sm text-slate-600 dark:text-slate-400">
        Colokkan microSD drone DJI ke Card Reader posko atau jalankan video simulasi koridor Lembah
        Anai untuk melihat proyeksi peta bahaya.
      </p>
      <button
        type="button"
        onClick={onSimulate}
        disabled={isSimulating}
        className="mt-4 inline-flex items-center gap-2 rounded-lg bg-tealaction px-4 py-2 text-sm font-medium text-white transition hover:bg-tealaction-hover focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-2 disabled:opacity-60 dark:focus:ring-offset-posko-bg"
      >
        <HardDriveUpload className="h-4 w-4" aria-hidden="true" />
        {isSimulating ? "Memproses Simulasi..." : "Jalankan Simulasi Lembah Anai"}
      </button>
    </div>
  );
}

export function ErrorBannerRfc7807({
  problem,
  onRetry,
}: {
  problem: ProblemDetail;
  onRetry: () => void;
}) {
  const [showTrace, setShowTrace] = useState(false);

  return (
    <div
      role="alert"
      className="rounded-lg border border-red-300 bg-red-50 p-4 text-red-950 dark:border-red-800/80 dark:bg-red-950/40 dark:text-red-100"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-hazard-landslide" aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-semibold">{problem.title}</h3>
          <p className="mt-1 text-sm text-red-900/90 dark:text-red-200/90">{problem.detail}</p>

          <div className="mt-3 flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex items-center gap-1.5 rounded-md bg-hazard-landslide px-3 py-1.5 text-xs font-medium text-white hover:bg-red-700 focus:outline-none focus:ring-2 focus:ring-red-500"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Coba Lagi
            </button>
            <button
              type="button"
              onClick={() => setShowTrace((prev) => !prev)}
              aria-expanded={showTrace}
              className="inline-flex items-center gap-1 rounded-md border border-red-300 px-2.5 py-1.5 text-xs font-medium text-red-900 hover:bg-red-100 dark:border-red-800 dark:text-red-200 dark:hover:bg-red-900/50"
            >
              Detail Teknis RFC 7807
              {showTrace ? (
                <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </button>
          </div>

          {showTrace ? (
            <pre className="mt-3 overflow-x-auto rounded-md bg-slate-900 p-2.5 text-xs text-slate-200">
              {JSON.stringify(problem, null, 2)}
            </pre>
          ) : null}
        </div>
      </div>
    </div>
  );
}

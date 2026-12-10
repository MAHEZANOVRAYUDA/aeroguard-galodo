import { X } from "lucide-react";
import type { ProblemDetail, SystemHealth } from "../../entities/mission/types";
import type { SyncQueueItem } from "../../shared/api/client";
import { ModalDialog } from "../../shared/ui/ModalDialog";
import { ErrorBannerRfc7807 } from "../../shared/ui/UiStates";

interface HealthInspectorModalProps {
  open: boolean;
  health: SystemHealth | null;
  queueItems: SyncQueueItem[];
  isLoading: boolean;
  errorProblem: ProblemDetail | null;
  onRetry: () => void;
  onClose: () => void;
}

export function HealthInspectorModal({
  open,
  health,
  queueItems,
  isLoading,
  errorProblem,
  onRetry,
  onClose,
}: HealthInspectorModalProps) {
  return (
    <ModalDialog
      open={open}
      onClose={onClose}
      ariaLabel="Inspeksi Kesehatan Perangkat dan Antrean Offline"
      maxWidthClass="max-w-lg"
    >
      <div className="flex items-center justify-between border-b border-slate-200 pb-3 dark:border-posko-border">
        <h2 className="text-sm font-semibold">
          Status Perangkat Edge & Antrean Store-and-Forward
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Tutup inspeksi perangkat"
          className="inline-flex min-h-[36px] min-w-[36px] items-center justify-center rounded text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {errorProblem ? (
        <div className="mt-3">
          <ErrorBannerRfc7807 problem={errorProblem} onRetry={onRetry} />
        </div>
      ) : null}

      {isLoading && !health ? (
        <div className="mt-3 grid grid-cols-2 gap-2">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-14 animate-pulse rounded-lg bg-slate-200 dark:bg-slate-800" />
          ))}
        </div>
      ) : health ? (
        <div className="mt-3 space-y-2.5 text-xs">
          {health.is_mvp_stub ? (
            <div className="rounded-lg border border-amber-500/50 bg-amber-50 px-3 py-2 text-amber-950 dark:bg-amber-950/40 dark:text-amber-200">
              <strong>Model AI Masih MVP Stub ({health.model_size_bytes ?? 0} B):</strong> Prediksi
              saat ini hanya untuk verifikasi sistem. Jalankan Notebook Colab 01–04 untuk memasang
              bobot terlatih ilmiah.
            </div>
          ) : null}
          <div className="grid grid-cols-2 gap-2">
            <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-posko-bg">
              <div className="text-slate-500 dark:text-slate-400">Backend & Versi Model</div>
              <div className="truncate font-mono font-semibold" title={health.model_version ?? "-"}>
                {health.inference_backend.toUpperCase()} · {health.model_version ?? "unknown"}
              </div>
            </div>
            <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-posko-bg">
              <div className="text-slate-500 dark:text-slate-400">Kalibrasi ECE & Kamera</div>
              <div className="font-mono font-semibold tabular-nums">
                T={(health.temperature ?? 1.0).toFixed(2)} ·{" "}
                {health.camera_calibrated ? "Kamera Terkalibrasi" : "Kamera Nominal"}
              </div>
            </div>
            <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-posko-bg">
              <div className="text-slate-500 dark:text-slate-400">RAM Proses / SSD Bebas</div>
              <div className="font-mono font-semibold tabular-nums">
                {health.telemetry.ram_used_mb.toFixed(1)} MB ·{" "}
                {health.telemetry.ssd_free_gb.toFixed(1)} GB
              </div>
            </div>
            <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-posko-bg">
              <div className="text-slate-500 dark:text-slate-400">Suhu CPU / Antrean Sync</div>
              <div className="font-mono font-semibold tabular-nums">
                {health.telemetry.cpu_temp_c !== null ? `${health.telemetry.cpu_temp_c}°C` : "Laptop"}{" "}
                · {health.sync_queue.pending} tunggu / {health.sync_queue.sent} kirim
              </div>
            </div>
          </div>
        </div>
      ) : null}

      <div className="mt-3">
        <h3 className="mb-1.5 text-xs font-semibold text-slate-600 dark:text-slate-400">
          Paket Ringkas SQLite (&lt; 50 KB / Insiden)
        </h3>
        {isLoading ? (
          <div className="space-y-1.5">
            {[0, 1].map((i) => (
              <div key={i} className="h-8 animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
            ))}
          </div>
        ) : queueItems.length === 0 ? (
          <p className="text-xs text-slate-600 dark:text-slate-400">Antrean sinkronisasi kosong.</p>
        ) : (
          <ul className="max-h-44 space-y-1 overflow-y-auto text-[11px]">
            {queueItems.map((q) => (
              <li
                key={q.id}
                className="flex items-center justify-between rounded border border-slate-200 px-2.5 py-1.5 dark:border-posko-border"
              >
                <span className="font-mono">
                  #{q.id} · {q.topic} ({q.payload_size_bytes} B)
                </span>
                <span className="rounded bg-amber-500/15 px-1.5 py-0.5 font-medium text-amber-700 dark:text-amber-300">
                  {q.status}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </ModalDialog>
  );
}

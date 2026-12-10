import { useState, type FormEvent } from "react";
import { Upload, X } from "lucide-react";
import type { ProblemDetail } from "../../entities/mission/types";
import { ModalDialog } from "../../shared/ui/ModalDialog";
import { ErrorBannerRfc7807 } from "../../shared/ui/UiStates";

interface UploadMissionModalProps {
  open: boolean;
  isUploading: boolean;
  uploadProgressPct: number | null;
  errorProblem: ProblemDetail | null;
  onClose: () => void;
  onClearError: () => void;
  onSubmit: (videoFile: File, srtFile: File, locationName: string) => Promise<boolean>;
}

export function UploadMissionModal({
  open,
  isUploading,
  uploadProgressPct,
  errorProblem,
  onClose,
  onClearError,
  onSubmit,
}: UploadMissionModalProps) {
  const [videoFile, setVideoFile] = useState<File | null>(null);
  const [srtFile, setSrtFile] = useState<File | null>(null);
  const [locationName, setLocationName] = useState("Koridor Lembah Anai, Sumatera Barat");

  const handleClose = () => {
    if (isUploading) return;
    onClearError();
    onClose();
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const cleanedLoc = locationName.trim();
    if (!videoFile || !srtFile || cleanedLoc.length < 3) return;
    const ok = await onSubmit(videoFile, srtFile, cleanedLoc);
    if (ok) {
      setVideoFile(null);
      setSrtFile(null);
    }
  };

  return (
    <ModalDialog
      open={open}
      onClose={handleClose}
      ariaLabel="Unggah Rekaman Video Drone dan Telemetri SRT"
      maxWidthClass="max-w-md"
    >
      <form noValidate onSubmit={(e) => void handleSubmit(e)}>
        <div className="flex items-center justify-between border-b border-slate-200 pb-3 dark:border-posko-border">
          <h2 className="text-sm font-semibold">Unggah Video Drone DJI + Telemetri (.SRT)</h2>
          <button
            type="button"
            onClick={handleClose}
            disabled={isUploading}
            aria-label="Tutup modal unggah"
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded text-slate-600 hover:bg-slate-100 disabled:opacity-50 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 space-y-3 text-xs">
          {errorProblem ? (
            <ErrorBannerRfc7807 problem={errorProblem} onRetry={onClearError} />
          ) : null}

          <div>
            <label htmlFor="upload-location" className="mb-1 block font-medium">
              Nama Lokasi / Koridor Survei
            </label>
            <input
              id="upload-location"
              type="text"
              required
              minLength={3}
              maxLength={160}
              disabled={isUploading}
              value={locationName}
              onChange={(e) => setLocationName(e.target.value)}
              className="min-h-[44px] w-full rounded-md border border-slate-300 bg-slate-50 px-3 py-2 text-xs dark:border-posko-border dark:bg-posko-bg"
            />
            {locationName.trim().length > 0 && locationName.trim().length < 3 && (
              <p className="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
                Nama lokasi minimal 3 karakter.
              </p>
            )}
          </div>

          <div>
            <label htmlFor="upload-video" className="mb-1 block font-medium">
              File Video Drone (.MP4 / .MOV / .AVI, maks 500 MB)
            </label>
            <input
              id="upload-video"
              type="file"
              required
              disabled={isUploading}
              accept=".mp4,.mov,.avi,video/*"
              onChange={(e) => {
                onClearError();
                setVideoFile(e.target.files?.[0] ?? null);
              }}
              className="w-full rounded-md border border-slate-300 bg-slate-50 p-2 text-xs dark:border-posko-border dark:bg-posko-bg"
            />
          </div>

          <div>
            <label htmlFor="upload-srt" className="mb-1 block font-medium">
              File Telemetri GPS Pendamping (.SRT, maks 10 MB)
            </label>
            <input
              id="upload-srt"
              type="file"
              required
              disabled={isUploading}
              accept=".srt,text/plain"
              onChange={(e) => {
                onClearError();
                setSrtFile(e.target.files?.[0] ?? null);
              }}
              className="w-full rounded-md border border-slate-300 bg-slate-50 p-2 text-xs dark:border-posko-border dark:bg-posko-bg"
            />
          </div>

          {isUploading ? (
            <div className="space-y-1.5 rounded-md border border-teal-700/40 bg-teal-950/10 p-2.5 dark:bg-teal-950/30">
              <div className="flex items-center justify-between text-[11px] font-medium text-teal-800 dark:text-teal-300">
                <span>
                  {uploadProgressPct !== null && uploadProgressPct < 100
                    ? "Mengunggah rekaman ke posko..."
                    : "Menjalankan AI & proyeksi geospasial UTM 47S..."}
                </span>
                <span className="tabular-nums">
                  {uploadProgressPct !== null ? `${uploadProgressPct}%` : "..."}
                </span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                <div
                  className="h-full rounded-full bg-tealaction transition-all"
                  style={{ width: `${uploadProgressPct ?? 35}%` }}
                />
              </div>
            </div>
          ) : null}

          <p className="rounded bg-slate-100 p-2 text-[11px] text-slate-600 dark:bg-posko-bg dark:text-slate-400">
            Pastikan fitur <strong>Video Captions (.SRT)</strong> aktif pada aplikasi DJI Fly agar
            koordinat GPS & ketinggian per detik terbaca otomatis.
          </p>
        </div>

        <div className="mt-4 flex justify-end gap-2">
          <button
            type="button"
            onClick={handleClose}
            disabled={isUploading}
            className="min-h-[40px] rounded-md border border-slate-300 px-3 py-2 text-xs font-medium disabled:opacity-50 dark:border-posko-border"
          >
            Batal
          </button>
          <button
            type="submit"
            disabled={!videoFile || !srtFile || locationName.trim().length < 3 || isUploading}
            className="inline-flex min-h-[40px] items-center gap-1.5 rounded-md bg-tealaction px-4 py-2 text-xs font-medium text-white hover:bg-tealaction-hover disabled:opacity-60"
          >
            <Upload className="h-3.5 w-3.5" aria-hidden="true" />
            {isUploading ? "Memproses..." : "Proses ke Peta"}
          </button>
        </div>
      </form>
    </ModalDialog>
  );
}

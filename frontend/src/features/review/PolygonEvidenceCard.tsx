import { useEffect, useState } from "react";
import { CheckCircle2, Eye, Layers, MapPin, Maximize2, Pencil, X, XCircle } from "lucide-react";
import {
  HAZARD_CLASSES,
  HAZARD_COLOR_MAP,
  type GeoJsonFeature,
  type KeyframeItem,
  type ReviewStatus,
} from "../../entities/mission/types";
import { formatArea, SHORT_LABEL_BY_CLASS as LABEL_BY_CLASS } from "../../shared/lib/formatters";
import { ModalDialog } from "../../shared/ui/ModalDialog";

interface PolygonEvidenceCardProps {
  feature: GeoJsonFeature;
  keyframe: KeyframeItem | null;
  reviewStatus: ReviewStatus;
  isEditingGeometry?: boolean;
  onToggleEditGeometry?: () => void;
  onSubmitReview: (
    polyId: string,
    verdict: "confirmed" | "rejected",
    options?: {
      correctedClass?: string | null;
      operatorNote?: string | null;
      relatedPolyIds?: string[];
    }
  ) => Promise<void>;
}

export function PolygonEvidenceCard({
  feature,
  keyframe,
  reviewStatus,
  isEditingGeometry = false,
  onToggleEditGeometry,
  onSubmitReview,
}: PolygonEvidenceCardProps) {
  const [correctedClass, setCorrectedClass] = useState<string>("");
  const [operatorNote, setOperatorNote] = useState<string>("");
  const [imageMode, setImageMode] = useState<"overlay" | "raw">("overlay");
  const [isLightboxOpen, setIsLightboxOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    setCorrectedClass("");
    setOperatorNote("");
    setImageMode("overlay");
    setIsLightboxOpen(false);
  }, [feature.id]);

  const activeImgUrl = keyframe
    ? imageMode === "raw"
      ? keyframe.raw_img_url
      : keyframe.overlay_img_url
    : null;

  const sourceCount = feature.properties.source_count ?? 1;
  const relatedPolyIds = feature.properties.member_poly_ids ?? [];

  const handleAction = async (verdict: "confirmed" | "rejected") => {
    if (isSubmitting) return;
    setIsSubmitting(true);
    try {
      await onSubmitReview(feature.id, verdict, {
        correctedClass: correctedClass || null,
        operatorNote: operatorNote.trim() || null,
        relatedPolyIds,
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="rounded-lg border border-slate-300 bg-slate-50 p-3 dark:border-posko-border dark:bg-posko-bg">
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5">
          <span
            className="h-2.5 w-2.5 shrink-0 rounded-sm"
            style={{
              backgroundColor: HAZARD_COLOR_MAP[feature.properties.hazard_class] ?? "#64748B",
            }}
          />
          <span className="truncate text-xs font-semibold">
            {LABEL_BY_CLASS[feature.properties.hazard_class] ?? feature.properties.hazard_class}
          </span>
          {sourceCount > 1 ? (
            <span
              title={`Zona terkonsolidasi dari ${sourceCount} frame drone yang saling tumpang tindih`}
              className="rounded bg-slate-200 px-1.5 py-0.5 text-[10px] font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-300"
            >
              {sourceCount} frame
            </span>
          ) : null}
        </div>
        <span
          data-testid="selected-review-badge"
          className={`shrink-0 rounded px-2 py-0.5 text-[11px] font-semibold ${
            reviewStatus === "confirmed"
              ? "bg-green-700/20 text-green-700 dark:text-green-300"
              : reviewStatus === "rejected"
                ? "bg-red-700/20 text-red-700 dark:text-red-300"
                : "bg-amber-600/20 text-amber-800 dark:text-amber-300"
          }`}
        >
          {reviewStatus === "confirmed"
            ? "Terkonfirmasi"
            : reviewStatus === "rejected"
              ? "Ditolak"
              : "Menunggu Verifikasi"}
        </span>
      </div>

      <div className="mt-2 grid grid-cols-2 gap-2 text-xs tabular-nums">
        <div>
          <span className="text-slate-500 dark:text-slate-400">Estimasi Luas: </span>
          <span className="font-semibold">{formatArea(feature.properties.area_m2)}</span>
        </div>
        <div>
          <span className="text-slate-500 dark:text-slate-400">Confidence: </span>
          <span className="font-semibold">
            {(feature.properties.confidence_cal * 100).toFixed(0)}%
          </span>
        </div>
      </div>

      {onToggleEditGeometry && feature.geometry.type === "Polygon" ? (
        <div className="mt-2">
          <button
            type="button"
            onClick={onToggleEditGeometry}
            aria-pressed={isEditingGeometry}
            className={`inline-flex min-h-[36px] items-center gap-1.5 rounded border px-2.5 py-1 text-xs font-medium transition ${
              isEditingGeometry
                ? "border-sky-500 bg-sky-500/15 text-sky-800 dark:text-sky-200"
                : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100 dark:border-posko-border dark:bg-posko-surface dark:text-slate-200 dark:hover:bg-slate-800"
            }`}
          >
            <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{isEditingGeometry ? "Sedang Edit Batas di Peta..." : "Edit Batas Poligon"}</span>
          </button>
        </div>
      ) : null}

      {feature.properties.intersects_road && feature.properties.road_name ? (
        <div
          title={feature.properties.road_name}
          className="mt-2 flex items-center gap-1.5 rounded bg-purple-700/15 px-2 py-1 text-xs text-purple-900 dark:text-purple-200"
        >
          <MapPin className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span className="truncate">Akses Terdampak: {feature.properties.road_name}</span>
        </div>
      ) : null}

      {keyframe && activeImgUrl ? (
        <figure className="mt-2.5 overflow-hidden rounded-md border border-slate-300 dark:border-posko-border">
          <div className="flex items-center justify-between border-b border-slate-300 bg-slate-200/70 px-2 py-1 text-xs dark:border-posko-border dark:bg-posko-surface">
            <div role="group" aria-label="Mode Foto Bukti" className="inline-flex gap-1">
              <button
                type="button"
                onClick={() => setImageMode("overlay")}
                className={`inline-flex min-h-[38px] items-center gap-1 rounded px-2.5 py-1 font-medium transition ${
                  imageMode === "overlay"
                    ? "bg-tealaction text-white"
                    : "text-slate-700 hover:bg-slate-300/60 dark:text-slate-300 dark:hover:bg-slate-800"
                }`}
              >
                <Layers className="h-3.5 w-3.5" aria-hidden="true" />
                Overlay AI
              </button>
              <button
                type="button"
                onClick={() => setImageMode("raw")}
                className={`inline-flex min-h-[38px] items-center gap-1 rounded px-2.5 py-1 font-medium transition ${
                  imageMode === "raw"
                    ? "bg-tealaction text-white"
                    : "text-slate-700 hover:bg-slate-300/60 dark:text-slate-300 dark:hover:bg-slate-800"
                }`}
              >
                <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                Foto Asli
              </button>
            </div>
            <button
              type="button"
              onClick={() => setIsLightboxOpen(true)}
              aria-label="Perbesar foto bukti udara"
              className="inline-flex min-h-[38px] items-center gap-1 rounded px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-300/60 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <Maximize2 className="h-3.5 w-3.5" aria-hidden="true" />
              Perbesar
            </button>
          </div>
          <img
            src={activeImgUrl}
            alt={
              imageMode === "overlay"
                ? `Bukti udara overlay ${feature.id}`
                : `Foto udara asli ${feature.id}`
            }
            width={640}
            height={360}
            decoding="async"
            onClick={() => setIsLightboxOpen(true)}
            className="h-40 w-full cursor-zoom-in object-cover"
          />
          <figcaption className="bg-slate-200/80 px-2 py-1 text-[11px] tabular-nums text-slate-700 dark:bg-posko-surface dark:text-slate-400">
            {keyframe.lat.toFixed(5)}, {keyframe.lon.toFixed(5)} · AGL{" "}
            {keyframe.alt_agl.toFixed(1)} m
          </figcaption>
        </figure>
      ) : null}

      {/* Optional HITL class correction & operator field note */}
      <div className="mt-2.5 grid grid-cols-1 gap-1.5">
        <label htmlFor="hitl-class-correction" className="sr-only">
          Koreksi Kelas Bahaya (Opsional)
        </label>
        <select
          id="hitl-class-correction"
          value={correctedClass}
          onChange={(e) => setCorrectedClass(e.target.value)}
          disabled={isSubmitting}
          className="w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-800 focus:border-tealaction focus:outline-none disabled:opacity-60 dark:border-posko-border dark:bg-posko-surface dark:text-slate-200"
        >
          <option value="">Pertahankan kelas prediksi AI</option>
          {HAZARD_CLASSES.filter((cls) => cls.key !== feature.properties.hazard_class).map((cls) => (
            <option key={cls.key} value={cls.key}>
              Koreksi ke: {cls.shortLabel}
            </option>
          ))}
        </select>
        <input
          type="text"
          value={operatorNote}
          onChange={(e) => setOperatorNote(e.target.value)}
          disabled={isSubmitting}
          placeholder="Catatan lapangan operator (opsional)..."
          maxLength={500}
          aria-label="Catatan lapangan operator"
          className="w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-800 placeholder:text-slate-400 focus:border-tealaction focus:outline-none disabled:opacity-60 dark:border-posko-border dark:bg-posko-surface dark:text-slate-200"
        />
      </div>

      <div className="mt-2.5 flex items-center gap-2">
        <button
          type="button"
          disabled={isSubmitting}
          onClick={() => void handleAction("confirmed")}
          className="inline-flex min-h-[44px] flex-1 items-center justify-center gap-1.5 rounded-md bg-hazard-verified px-3 py-2 text-xs font-medium text-white hover:bg-green-800 disabled:opacity-60"
        >
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          {isSubmitting ? "Menyimpan..." : "Konfirmasi Temuan"}
        </button>
        <button
          type="button"
          disabled={isSubmitting}
          onClick={() => void handleAction("rejected")}
          className="inline-flex min-h-[44px] items-center justify-center gap-1 rounded-md border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-200 disabled:opacity-60 dark:border-posko-border dark:text-slate-200 dark:hover:bg-slate-800"
        >
          <XCircle className="h-4 w-4" aria-hidden="true" />
          Tolak
        </button>
      </div>
      <p className="mt-1.5 hidden items-center justify-between text-[11px] text-slate-500 dark:text-slate-400 lg:flex">
        <span>Pintasan cepat:</span>
        <span className="font-mono">↑/↓ Pilih · C Konfirmasi · R Tolak</span>
      </p>

      {/* High-resolution aerial image Lightbox (WCAG 2.1 AA accessible) */}
      {keyframe && activeImgUrl ? (
        <ModalDialog
          open={isLightboxOpen}
          onClose={() => setIsLightboxOpen(false)}
          ariaLabel="Pratinjau Foto Bukti Udara"
          maxWidthClass="max-w-4xl"
          backdropClassName="bg-slate-950/85"
          contentClassName="overflow-hidden rounded-xl border border-slate-700 bg-slate-900"
        >
          <div className="flex items-center justify-between border-b border-slate-700 px-4 py-2.5 text-xs text-slate-200">
            <div className="flex items-center gap-3">
              <span className="font-semibold">
                {LABEL_BY_CLASS[feature.properties.hazard_class] ?? feature.properties.hazard_class}
              </span>
              <div className="inline-flex rounded border border-slate-700 bg-slate-950 p-0.5">
                <button
                  type="button"
                  onClick={() => setImageMode("overlay")}
                  className={`min-h-[32px] rounded px-2.5 py-1 ${
                    imageMode === "overlay" ? "bg-tealaction text-white" : "text-slate-300"
                  }`}
                >
                  Overlay AI
                </button>
                <button
                  type="button"
                  onClick={() => setImageMode("raw")}
                  className={`min-h-[32px] rounded px-2.5 py-1 ${
                    imageMode === "raw" ? "bg-tealaction text-white" : "text-slate-300"
                  }`}
                >
                  Foto Asli
                </button>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setIsLightboxOpen(false)}
              aria-label="Tutup pratinjau foto"
              className="inline-flex min-h-[36px] min-w-[36px] items-center justify-center rounded text-slate-300 hover:bg-slate-800 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <img
            src={activeImgUrl}
            alt="Pratinjau resolusi penuh bukti udara"
            className="max-h-[75vh] w-full bg-black object-contain"
          />
          <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 text-xs tabular-nums text-slate-300">
            <span>
              Koordinat: {keyframe.lat.toFixed(5)}, {keyframe.lon.toFixed(5)} · Ketinggian AGL:{" "}
              {keyframe.alt_agl.toFixed(1)} m
            </span>
            <span>
              Luas: {formatArea(feature.properties.area_m2)} · Confidence:{" "}
              {(feature.properties.confidence_cal * 100).toFixed(0)}%
            </span>
          </div>
        </ModalDialog>
      ) : null}
    </div>
  );
}

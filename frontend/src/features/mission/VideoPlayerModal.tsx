import { useEffect, useState } from "react";
import { AlertTriangle, Download, X } from "lucide-react";
import type { MissionSummary } from "../../entities/mission/types";
import { ApiProblemClientError, apiClient } from "../../shared/api/client";
import { ModalDialog } from "../../shared/ui/ModalDialog";

interface VideoPlayerModalProps {
  open: boolean;
  mission: MissionSummary | null;
  onClose: () => void;
}

export function VideoPlayerModal({ open, mission, onClose }: VideoPlayerModalProps) {
  const [videoError, setVideoError] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  useEffect(() => {
    setVideoError(false);
    setDownloadError(null);
  }, [open, mission?.mission_id]);

  if (!mission) return null;

  const videoUrl = apiClient.getMissionVideoUrl(mission.mission_id);

  const handleDownloadVideo = async () => {
    setDownloadError(null);
    try {
      await apiClient.downloadBinaryFile(videoUrl, `drone_${mission.mission_id}.mp4`);
    } catch (err) {
      setDownloadError(
        err instanceof ApiProblemClientError
          ? err.problem.detail
          : "Gagal mengunduh video dari server lokal."
      );
    }
  };

  return (
    <ModalDialog
      open={open}
      onClose={onClose}
      ariaLabel="Pemutar Video Drone Misi"
      maxWidthClass="max-w-3xl"
      backdropClassName="bg-slate-950/85"
      contentClassName="overflow-hidden rounded-xl border border-slate-700 bg-slate-900"
    >
      <div className="flex items-center justify-between border-b border-slate-700 px-4 py-2.5 text-xs text-slate-200">
        <span className="truncate font-semibold">
          Rekaman Udara: {mission.name} ({mission.location_name})
        </span>
        <button
          type="button"
          onClick={onClose}
          aria-label="Tutup pemutar video"
          className="inline-flex min-h-[40px] min-w-[40px] items-center justify-center rounded text-slate-300 hover:bg-slate-800 hover:text-white"
        >
          <X className="h-4 w-4" />
        </button>
      </div>
      {videoError ? (
        <div className="flex flex-col items-center justify-center gap-3 p-8 text-center text-slate-200">
          <AlertTriangle className="h-8 w-8 text-amber-400" aria-hidden="true" />
          <div className="max-w-md space-y-1">
            <p className="text-sm font-semibold">Video tidak dapat diputar langsung di browser</p>
            <p className="text-xs text-slate-400">
              Codec video (mis. H.265/HEVC atau .AVI) mungkin tidak didukung browser ini, atau berkas
              sumber sudah dipindahkan dari penyimpanan lokal.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void handleDownloadVideo()}
            className="inline-flex min-h-[44px] items-center gap-2 rounded-md bg-tealaction px-4 py-2 text-xs font-medium text-white hover:bg-tealaction-hover"
          >
            <Download className="h-4 w-4" aria-hidden="true" />
            Unduh Berkas Video Asli
          </button>
          {downloadError && (
            <p role="alert" className="text-xs text-rose-400">
              {downloadError}
            </p>
          )}
        </div>
      ) : (
        <video
          controls
          playsInline
          preload="metadata"
          src={videoUrl}
          onError={() => setVideoError(true)}
          className="max-h-[75vh] w-full bg-black"
        />
      )}
    </ModalDialog>
  );
}

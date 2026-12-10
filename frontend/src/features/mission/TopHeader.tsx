import { useEffect, useRef, useState } from "react";
import {
  Activity,
  Database,
  Lock,
  Menu,
  Moon,
  Play,
  Radio,
  Sun,
  Unlock,
  Upload,
  X,
} from "lucide-react";
import type { SystemHealth } from "../../entities/mission/types";
import type { AuthStatus } from "../../shared/api/client";

interface TopHeaderProps {
  activeTab: "map" | "before_after";
  onChangeTab: (tab: "map" | "before_after") => void;
  isDark: boolean;
  onToggleTheme: () => void;
  health: SystemHealth | null;
  authStatus: AuthStatus | null;
  isFieldMode: boolean;
  isUploading: boolean;
  isSimulating: boolean;
  onOpenHealth: () => void;
  onOpenUpload: () => void;
  onSimulate: () => void;
  onOpenAuth: () => void;
  onLogout: () => void;
}

export function TopHeader({
  activeTab,
  onChangeTab,
  isDark,
  onToggleTheme,
  health,
  authStatus,
  isFieldMode,
  isUploading,
  isSimulating,
  onOpenHealth,
  onOpenUpload,
  onSimulate,
  onOpenAuth,
  onLogout,
}: TopHeaderProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!mobileMenuOpen) return;
    const handleClickOutside = (ev: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(ev.target as Node)) {
        setMobileMenuOpen(false);
      }
    };
    const handleEsc = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") setMobileMenuOpen(false);
    };
    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleEsc);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleEsc);
    };
  }, [mobileMenuOpen]);

  return (
    <header className="relative z-20 flex items-center justify-between gap-2 border-b border-slate-300 bg-white px-3 py-2 dark:border-posko-border dark:bg-posko-surface sm:px-4 sm:py-2.5">
      {/* Brand */}
      <div className="flex min-w-0 items-center gap-2.5">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-tealaction text-white">
          <Radio className="h-4 w-4" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <h1 className="truncate text-sm font-semibold tracking-tight sm:text-base">
            AEROGUARD-GALODO
          </h1>
          <p className="hidden truncate text-xs text-slate-600 dark:text-slate-400 sm:block">
            Offline Edge-AI Web-GIS Kebencanaan Sumatera Barat
          </p>
        </div>
      </div>

      {/* Primary Tabs + Desktop Controls + Mobile Overflow Trigger */}
      <div className="flex items-center gap-1.5 sm:gap-2">
        {/* View Tab Switcher (always visible) */}
        <div
          role="tablist"
          aria-label="Mode Tampilan Web-GIS"
          className="inline-flex rounded-md border border-slate-300 bg-slate-100 p-0.5 text-xs dark:border-posko-border dark:bg-posko-bg"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "map"}
            onClick={() => onChangeTab("map")}
            className={`min-h-[40px] rounded px-2.5 py-1 font-medium transition sm:px-3 lg:min-h-[36px] ${
              activeTab === "map"
                ? "bg-tealaction text-white"
                : "text-slate-700 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white"
            }`}
          >
            Peta Bahaya
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "before_after"}
            onClick={() => onChangeTab("before_after")}
            className={`min-h-[40px] rounded px-2.5 py-1 font-medium transition sm:px-3 lg:min-h-[36px] ${
              activeTab === "before_after"
                ? "bg-tealaction text-white"
                : "text-slate-700 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white"
            }`}
          >
            Before–After
          </button>
        </div>

        {/* Desktop & Tablet Action Strip */}
        <div className="hidden items-center gap-2 md:flex">
          <button
            type="button"
            onClick={onOpenHealth}
            aria-label="Status Sistem Edge"
            title="Klik untuk inspeksi kesehatan perangkat & antrean Store-and-Forward"
            className="inline-flex min-h-[36px] items-center gap-1.5 rounded-md border border-slate-300 bg-slate-100 px-2.5 py-1 text-xs font-medium hover:bg-slate-200 dark:border-posko-border dark:bg-posko-bg dark:hover:bg-slate-800"
          >
            <Activity
              className={`h-3.5 w-3.5 ${
                health?.status === "ONLINE"
                  ? "text-hazard-verified"
                  : health?.status === "DEGRADED"
                    ? "text-hazard-structure"
                    : "text-slate-400"
              }`}
              aria-hidden="true"
            />
            <span>{health?.status ?? "OFFLINE"}</span>
            {health ? (
              <span className="hidden tabular-nums text-slate-600 dark:text-slate-400 xl:inline">
                · {health.inference_backend.toUpperCase()} · {health.telemetry.ram_used_mb.toFixed(0)} MB
              </span>
            ) : null}
          </button>

          {health ? (
            <button
              type="button"
              onClick={onOpenHealth}
              title="Antrean Store-and-Forward Offline SQLite"
              className="hidden min-h-[36px] items-center gap-1 rounded-md border border-slate-300 bg-slate-100 px-2.5 py-1 text-xs tabular-nums hover:bg-slate-200 dark:border-posko-border dark:bg-posko-bg dark:hover:bg-slate-800 xl:inline-flex"
            >
              <Database className="h-3.5 w-3.5 text-tealaction dark:text-teal-400" aria-hidden="true" />
              <span>Antrean: {health.sync_queue.pending}</span>
            </button>
          ) : null}

          <button
            type="button"
            onClick={onOpenUpload}
            disabled={isUploading || isSimulating}
            className="inline-flex min-h-[36px] items-center gap-1.5 rounded-md border border-tealaction bg-tealaction/10 px-3 py-1.5 text-xs font-medium text-tealaction transition hover:bg-tealaction hover:text-white disabled:opacity-60 dark:text-teal-300"
          >
            <Upload className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Unggah Video</span>
          </button>

          {!isFieldMode ? (
            <button
              type="button"
              onClick={onSimulate}
              disabled={isSimulating || isUploading}
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-md bg-tealaction px-3 py-1.5 text-xs font-medium text-white transition hover:bg-tealaction-hover disabled:opacity-60"
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{isSimulating ? "Memproses..." : "Simulasi Lembah Anai"}</span>
            </button>
          ) : null}

          {authStatus?.auth_required ? (
            <button
              type="button"
              onClick={authStatus.authenticated ? onLogout : onOpenAuth}
              title={
                authStatus.authenticated
                  ? "Operator terautentikasi — klik untuk mengunci sesi"
                  : "Masuk sebagai Operator Posko"
              }
              className={`inline-flex min-h-[36px] items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium ${
                authStatus.authenticated
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                  : "border-amber-500/50 bg-amber-500/10 text-amber-800 dark:text-amber-300"
              }`}
            >
              {authStatus.authenticated ? (
                <>
                  <Unlock className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Operator</span>
                </>
              ) : (
                <>
                  <Lock className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Masuk PIN</span>
                </>
              )}
            </button>
          ) : null}

          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={isDark ? "Ubah ke Mode Sunlight" : "Ubah ke Mode Posko Gelap"}
            className="inline-flex min-h-[36px] items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-posko-border dark:bg-posko-bg dark:text-slate-200 dark:hover:bg-slate-800"
          >
            {isDark ? (
              <>
                <Sun className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
                <span className="hidden lg:inline">Sunlight</span>
              </>
            ) : (
              <>
                <Moon className="h-3.5 w-3.5 text-slate-700" aria-hidden="true" />
                <span className="hidden lg:inline">Posko</span>
              </>
            )}
          </button>
        </div>

        {/* Mobile Overflow Menu Trigger (< md) */}
        <div ref={menuRef} className="relative md:hidden">
          <button
            type="button"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            aria-expanded={mobileMenuOpen}
            aria-label="Menu aksi posko"
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-300 bg-slate-100 text-slate-700 hover:bg-slate-200 dark:border-posko-border dark:bg-posko-bg dark:text-slate-200 dark:hover:bg-slate-800"
          >
            {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>

          {mobileMenuOpen ? (
            <div className="modal-panel-enter panel-elevation absolute right-0 top-12 z-30 w-64 space-y-1.5 rounded-xl border border-slate-300 bg-white p-2.5 text-xs dark:border-posko-border dark:bg-posko-surface">
              <button
                type="button"
                onClick={() => {
                  setMobileMenuOpen(false);
                  onOpenUpload();
                }}
                disabled={isUploading || isSimulating}
                className="flex min-h-[44px] w-full items-center gap-2 rounded-md border border-tealaction bg-tealaction/10 px-3 py-2 font-medium text-tealaction dark:text-teal-300"
              >
                <Upload className="h-4 w-4" aria-hidden="true" />
                <span>Unggah Video Drone</span>
              </button>

              {!isFieldMode ? (
                <button
                  type="button"
                  onClick={() => {
                    setMobileMenuOpen(false);
                    onSimulate();
                  }}
                  disabled={isSimulating || isUploading}
                  className="flex min-h-[44px] w-full items-center gap-2 rounded-md bg-tealaction px-3 py-2 font-medium text-white"
                >
                  <Play className="h-4 w-4" aria-hidden="true" />
                  <span>{isSimulating ? "Memproses..." : "Simulasi Lembah Anai"}</span>
                </button>
              ) : null}

              <button
                type="button"
                onClick={() => {
                  setMobileMenuOpen(false);
                  onOpenHealth();
                }}
                className="flex min-h-[44px] w-full items-center justify-between rounded-md border border-slate-200 bg-slate-50 px-3 py-2 font-medium dark:border-posko-border dark:bg-posko-bg"
              >
                <span className="inline-flex items-center gap-2">
                  <Activity
                    className={`h-4 w-4 ${
                      health?.status === "ONLINE"
                        ? "text-hazard-verified"
                        : health?.status === "DEGRADED"
                          ? "text-hazard-structure"
                          : "text-slate-400"
                    }`}
                    aria-hidden="true"
                  />
                  <span>Status: {health?.status ?? "OFFLINE"}</span>
                </span>
                {health ? (
                  <span className="tabular-nums text-slate-600 dark:text-slate-400">
                    Antrean {health.sync_queue.pending}
                  </span>
                ) : null}
              </button>

              {authStatus?.auth_required ? (
                <button
                  type="button"
                  onClick={() => {
                    setMobileMenuOpen(false);
                    if (authStatus.authenticated) onLogout();
                    else onOpenAuth();
                  }}
                  className="flex min-h-[44px] w-full items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 font-medium dark:border-posko-border dark:bg-posko-bg"
                >
                  {authStatus.authenticated ? (
                    <>
                      <Unlock className="h-4 w-4 text-emerald-500" aria-hidden="true" />
                      <span>Kunci Sesi Operator</span>
                    </>
                  ) : (
                    <>
                      <Lock className="h-4 w-4 text-amber-500" aria-hidden="true" />
                      <span>Masuk PIN Operator</span>
                    </>
                  )}
                </button>
              ) : null}

              <button
                type="button"
                onClick={() => {
                  setMobileMenuOpen(false);
                  onToggleTheme();
                }}
                className="flex min-h-[44px] w-full items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 font-medium dark:border-posko-border dark:bg-posko-bg"
              >
                {isDark ? (
                  <>
                    <Sun className="h-4 w-4 text-amber-400" aria-hidden="true" />
                    <span>Ubah ke Mode Sunlight</span>
                  </>
                ) : (
                  <>
                    <Moon className="h-4 w-4 text-slate-700" aria-hidden="true" />
                    <span>Ubah ke Mode Posko Gelap</span>
                  </>
                )}
              </button>
            </div>
          ) : null}
        </div>
      </div>
    </header>
  );
}

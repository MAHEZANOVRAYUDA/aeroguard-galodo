import { useState, type FormEvent } from "react";
import { KeyRound, X } from "lucide-react";
import type { ProblemDetail } from "../../entities/mission/types";
import { ModalDialog } from "../../shared/ui/ModalDialog";
import { ErrorBannerRfc7807 } from "../../shared/ui/UiStates";

interface OperatorAuthModalProps {
  open: boolean;
  isSubmitting: boolean;
  errorProblem: ProblemDetail | null;
  onClose: () => void;
  onClearError: () => void;
  onSubmitPin: (pin: string) => Promise<boolean>;
}

export function OperatorAuthModal({
  open,
  isSubmitting,
  errorProblem,
  onClose,
  onClearError,
  onSubmitPin,
}: OperatorAuthModalProps) {
  const [pin, setPin] = useState("");

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!pin.trim() || isSubmitting) return;
    const ok = await onSubmitPin(pin.trim());
    if (ok) setPin("");
  };

  return (
    <ModalDialog
      open={open}
      onClose={onClose}
      ariaLabel="Masuk Operator Posko"
      maxWidthClass="max-w-sm"
    >
      <form onSubmit={(e) => void handleSubmit(e)}>
        <div className="flex items-center justify-between border-b border-slate-200 pb-3 dark:border-posko-border">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <KeyRound className="h-4 w-4 text-tealaction dark:text-teal-400" aria-hidden="true" />
            Autentikasi Operator Posko
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Tutup modal autentikasi"
            className="inline-flex min-h-[36px] min-w-[36px] items-center justify-center rounded text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 space-y-3 text-xs">
          {errorProblem ? (
            <ErrorBannerRfc7807 problem={errorProblem} onRetry={onClearError} />
          ) : null}

          <p className="text-slate-600 dark:text-slate-400">
            Masukkan PIN Operator Posko untuk membuka akses unggah video, verifikasi HITL, dan hapus
            misi. Sesi disimpan aman melalui cookie <code>HttpOnly</code>.
          </p>

          <div>
            <label htmlFor="operator-pin-input" className="mb-1 block font-medium">
              PIN Operator
            </label>
            <input
              id="operator-pin-input"
              type="password"
              autoComplete="current-password"
              required
              disabled={isSubmitting}
              value={pin}
              onChange={(e) => {
                onClearError();
                setPin(e.target.value);
              }}
              placeholder="Masukkan PIN..."
              className="min-h-[44px] w-full rounded-md border border-slate-300 bg-slate-50 px-3 py-2 text-sm dark:border-posko-border dark:bg-posko-bg"
            />
          </div>
        </div>

        <div className="mt-4 flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            className="min-h-[44px] rounded-md border border-slate-300 px-3 py-2 text-xs font-medium disabled:opacity-50 dark:border-posko-border lg:min-h-[38px]"
          >
            Batal
          </button>
          <button
            type="submit"
            disabled={!pin.trim() || isSubmitting}
            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-md bg-tealaction px-4 py-2 text-xs font-medium text-white hover:bg-tealaction-hover disabled:opacity-60 lg:min-h-[38px]"
          >
            {isSubmitting ? "Memeriksa..." : "Buka Akses Operator"}
          </button>
        </div>
      </form>
    </ModalDialog>
  );
}

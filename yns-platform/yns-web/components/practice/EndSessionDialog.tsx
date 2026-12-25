import { Loader2 } from 'lucide-react';

type EndSessionDialogProps = {
  isCompletingSession: boolean;
  isVoiceActive: boolean;
  onCancel: () => void;
  onConfirm: () => void;
};

export function EndSessionDialog({ isCompletingSession, isVoiceActive, onCancel, onConfirm }: EndSessionDialogProps) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/35 px-4">
      <section className="w-full max-w-sm rounded-[18px] border border-[#e8ded4] bg-white p-6 shadow-xl">
        <h2 className="text-xl font-extrabold text-[#271f1b]">End interview session?</h2>
        <p className="mt-2 text-sm font-semibold leading-6 text-[#8a7c75]">Your current progress will be saved for this session.</p>
        <div className="mt-6 flex justify-end gap-3">
          <button
            type="button"
            onClick={onCancel}
            className="inline-flex h-10 items-center justify-center rounded-lg border border-[#e8ded4] bg-white px-4 text-sm font-bold text-[#71645e] transition hover:bg-[#faf7f2]"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={isCompletingSession || isVoiceActive}
            className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-[#ad2d1f] px-4 text-sm font-bold text-white transition hover:bg-[#992719] disabled:cursor-not-allowed disabled:bg-indigo-300"
          >
            {isCompletingSession ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
            {isCompletingSession ? 'Generating...' : 'End Session'}
          </button>
        </div>
      </section>
    </div>
  );
}

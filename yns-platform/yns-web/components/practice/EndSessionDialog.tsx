import { useEffect, useRef } from 'react';
import { Loader2 } from 'lucide-react';

import type { Interview } from '@/hooks/use-interview-session';

export function EndSessionDialog({ interview }: { interview: Interview }) {
  const { reason, error, isCompleting, isBlocked, hasOpenFollowUp, unsavedQuestions, close, confirm, goBack } = interview.finish;
  const isFinishing = reason === 'finish';
  const confirmLabel = isFinishing ? 'Finish interview' : 'End Session';
  const unsavedNumbers = unsavedQuestions.map((index) => index + 1).join(', ');
  const dialogRef = useRef<HTMLDialogElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);

  // showModal makes the page behind inert and keeps focus inside.
  useEffect(() => {
    const dialog = dialogRef.current;
    const opener = document.activeElement as HTMLElement | null;
    dialog?.showModal();
    cancelRef.current?.focus();

    return () => {
      dialog?.close();
      opener?.focus();
    };
  }, []);

  const dismiss = () => {
    if (!isCompleting) close();
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="end-session-title"
      onKeyDown={(event) => {
        if (event.key !== 'Escape') return;
        event.preventDefault();
        dismiss();
      }}
      onCancel={(event) => {
        event.preventDefault();
        dismiss();
      }}
      onClose={() => {
        // Some browsers close on a second Escape whatever the page says.
        if (dialogRef.current?.open) return;
        if (isCompleting) dialogRef.current?.showModal();
        else close();
      }}
      className="m-auto w-[calc(100%-2rem)] max-w-sm rounded-[18px] border border-[#e8ded4] bg-white p-6 shadow-xl backdrop:bg-slate-950/35"
    >
        <h2 id="end-session-title" className="text-xl font-extrabold text-[#271f1b]">{isFinishing ? 'Finish interview?' : 'End interview session?'}</h2>
        <p className="mt-2 text-sm font-semibold leading-6 text-[#8a7c75]">You can&apos;t edit your answers after this.</p>
        {hasOpenFollowUp ? (
          <p className="mt-2 text-sm font-semibold leading-6 text-[#8a7c75]">Any open follow-up will be skipped, and any unsent reply will be lost.</p>
        ) : null}
        {unsavedQuestions.length > 0 ? (
          <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm font-bold leading-6 text-amber-900">
            <p>
              {unsavedQuestions.length === 1 ? 'Question' : 'Questions'} {unsavedNumbers} {unsavedQuestions.length === 1 ? 'has' : 'have'} unsaved changes, here or in another tab, which will be lost.
            </p>
            <button
              type="button"
              disabled={isCompleting}
              onClick={() => goBack(unsavedQuestions[0])}
              className="mt-1 underline disabled:opacity-50"
            >
              Go back to question {unsavedQuestions[0] + 1}
            </button>
          </div>
        ) : null}
        {error ? <p role="alert" className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm font-bold leading-6 text-rose-700">{error}</p> : null}
        <div className="mt-6 flex justify-end gap-3">
          <button
            ref={cancelRef}
            type="button"
            onClick={close}
            disabled={isCompleting}
            className="inline-flex h-10 items-center justify-center rounded-lg border border-[#e8ded4] bg-white px-4 text-sm font-bold text-[#71645e] transition hover:bg-[#faf7f2] disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={confirm}
            disabled={isCompleting || isBlocked}
            className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-[#ad2d1f] px-4 text-sm font-bold text-white transition hover:bg-[#992719] disabled:cursor-not-allowed disabled:bg-indigo-300"
          >
            {isCompleting ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
            {isCompleting ? 'Finishing...' : confirmLabel}
          </button>
        </div>
    </dialog>
  );
}

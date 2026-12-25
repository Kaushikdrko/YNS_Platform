'use client';

import { useState } from 'react';
import Link from 'next/link';

import { useUnfinishedInterview } from '@/hooks/use-unfinished-interview';
import { modeForSessionType, modeLabels, sessionPath } from '@/lib/practice-session';

export function UnfinishedInterview() {
  const { session, isDiscarding, error, discard } = useUnfinishedInterview();
  const [confirmingId, setConfirmingId] = useState<string | null>(null);

  if (!session) return null;

  const mode = modeForSessionType(session.session_type);
  const isConfirming = confirmingId === session.session_id;
  const startedOn = new Intl.DateTimeFormat('en', { month: 'short', day: 'numeric' }).format(new Date(session.created_at));
  const secondary = 'inline-flex h-10 items-center justify-center rounded-full border border-[#e8ded4] bg-white px-4 text-sm font-bold text-[#71645e] transition hover:bg-[#faf7f2] disabled:cursor-not-allowed disabled:opacity-50';
  const primary = 'inline-flex h-10 items-center justify-center rounded-full bg-[#ad2d1f] px-5 text-sm font-extrabold text-white transition hover:bg-[#992719] disabled:cursor-not-allowed disabled:opacity-50';

  return (
    <section aria-label="Unfinished interview" className="mx-auto w-full max-w-2xl rounded-xl border border-[#ead8cc] bg-[#fff1e9]/60 p-4 sm:p-5">
      <h2 className="text-base font-extrabold text-[#271f1b]">You have an unfinished interview</h2>
      <p className="mt-1 text-sm font-semibold text-[#71645e]">
        {modeLabels[mode]}, started {startedOn}
      </p>
      {isConfirming ? (
        <p className="mt-3 text-sm font-bold text-[#271f1b]" role="alert">Discard this interview? You can&apos;t continue it afterwards.</p>
      ) : null}
      {error ? <p className="mt-3 text-sm font-bold text-rose-700" role="alert">{error}</p> : null}
      <div className="mt-4 flex flex-wrap gap-3">
        {isConfirming ? (
          <>
            <button type="button" className={primary} disabled={isDiscarding} onClick={discard}>
              {isDiscarding ? 'Discarding...' : 'Yes, discard'}
            </button>
            <button type="button" className={secondary} disabled={isDiscarding} onClick={() => setConfirmingId(null)}>
              Keep it
            </button>
          </>
        ) : (
          <>
            <Link href={sessionPath(mode, session.session_id)} className={primary}>Continue</Link>
            <button type="button" className={secondary} onClick={() => setConfirmingId(session.session_id)}>
              Discard
            </button>
          </>
        )}
      </div>
    </section>
  );
}

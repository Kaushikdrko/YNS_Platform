'use client';

import { Loader2 } from 'lucide-react';

import { Textarea } from '@/components/ui/textarea';
import { usePurpose } from '@/hooks/use-purpose';

const secondaryButton =
  'inline-flex h-9 items-center rounded-lg border border-[#e8ded4] bg-white px-4 text-sm font-bold text-[#71645e] shadow-sm transition hover:bg-[#faf7f2] disabled:cursor-not-allowed disabled:opacity-70';
const primaryButton =
  'inline-flex h-9 items-center rounded-lg bg-[#ad2d1f] px-4 text-sm font-bold text-white shadow-sm transition hover:bg-[#992719] disabled:cursor-not-allowed disabled:opacity-70';

export function PurposeCard() {
  const { purpose, isLoading, loadFailed, draft, setDraft, isSaving, saveError, edit, cancel, save } = usePurpose();

  return (
    <section className="rounded-[10px] border border-[#e8ded4] bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between gap-3">
        <h2 id="purpose-question" className="text-base font-bold text-[#271f1b]">
          What problem do you want to solve?
        </h2>
        {isLoading ? <Loader2 className="h-4 w-4 animate-spin text-[#a3958b]" aria-hidden="true" /> : null}
      </div>
      <p className="mt-1 text-xs font-semibold text-[#8a7c75]">New interviews and feedback use your answer.</p>

      {isLoading ? (
        <p className="mt-4 text-xs font-bold text-[#a3958b]">Loading your answer...</p>
      ) : loadFailed ? (
        <p role="alert" className="mt-4 text-xs font-semibold leading-5 text-rose-600">
          We couldn&apos;t load your answer. Please refresh the page to try again.
        </p>
      ) : draft === null ? (
        <div className="mt-4 space-y-3">
          {purpose ? (
            <p className="whitespace-pre-wrap break-words rounded-lg border border-[#e8ded4] bg-[#faf7f2]/60 p-3 text-sm font-semibold leading-6 text-[#271f1b]">
              {purpose}
            </p>
          ) : (
            <p className="text-sm font-semibold leading-6 text-[#71645e]">
              Add a sentence about what you care about. It&apos;s fine if you&apos;re still working it out.
            </p>
          )}
          <button type="button" onClick={edit} className={secondaryButton}>
            Edit
          </button>
        </div>
      ) : (
        <form
          className="mt-4 space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
        >
          <Textarea
            aria-labelledby="purpose-question"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            disabled={isSaving}
            className="border border-[#e8ded4] text-[#271f1b] focus-visible:border-[#ad2d1f] focus-visible:ring-[#fff1e9]"
          />
          {saveError ? (
            <p role="alert" className="text-xs font-semibold leading-5 text-rose-600">
              {saveError}
            </p>
          ) : null}
          <div className="flex gap-2">
            <button type="submit" disabled={isSaving} className={primaryButton}>
              {isSaving ? 'Saving...' : 'Save'}
            </button>
            <button type="button" onClick={cancel} disabled={isSaving} className={secondaryButton}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </section>
  );
}

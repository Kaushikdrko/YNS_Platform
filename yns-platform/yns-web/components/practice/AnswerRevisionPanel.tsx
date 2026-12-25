import { useEffect, useId, useRef, useState, type FormEvent } from 'react';

import { AnswerRevisionComparison } from '@/components/practice/AnswerRevisionComparison';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { ANSWER_LIMIT, answerLength } from '@/lib/interview-answers';
import type { InterviewFeedbackItem } from '@/lib/services/interview-assistant';
import type { Attempt } from '@/lib/services/interview-attempts';

type Props = {
  item: InterviewFeedbackItem;
  attempt?: Attempt;
  busy?: 'save' | 'score';
  error?: string;
  isWaiting: boolean;
  save: (text: string) => Promise<void>;
  score: () => Promise<void>;
};

function savedStatus(attempt: Attempt, isWaiting: boolean, busy: Props['busy']) {
  if (attempt.evaluation_status === 'scored') return 'Revision feedback is ready.';
  if (busy === 'score' || isWaiting) return 'Revision saved. Scoring in progress…';
  if (attempt.evaluation_status === 'failed') return 'Revision saved. Scoring was unsuccessful.';
  return 'Revision saved. Scoring is taking longer than expected.';
}

export function AnswerRevisionPanel({ item, attempt, busy, error, isWaiting, save, score }: Props) {
  const [isEditing, setIsEditing] = useState(false);
  const [draft, setDraft] = useState('');
  const fieldId = useId();
  const editor = useRef<HTMLTextAreaElement>(null);
  const openButton = useRef<HTMLButtonElement>(null);
  const comparisonHeading = useRef<HTMLHeadingElement>(null);
  const movedFocus = useRef(false);
  const hasAttempt = Boolean(attempt);
  const length = answerLength(draft);
  const tooLong = length > ANSWER_LIMIT;

  useEffect(() => {
    if (!movedFocus.current) return;
    if (hasAttempt) comparisonHeading.current?.focus();
    else if (isEditing) editor.current?.focus();
    else openButton.current?.focus();
  }, [hasAttempt, isEditing]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!busy && length > 0 && !tooLong) void save(draft.trim());
  }

  if (!attempt && !isEditing) {
    return (
      <Button
        ref={openButton}
        type="button"
        size="sm"
        variant="outline"
        className="rounded-lg border-[#e8ded4] font-bold text-[#71382b] focus-visible:ring-[#ad2d1f]"
        onClick={() => {
          movedFocus.current = true;
          setIsEditing(true);
        }}
      >
        Try this answer again
      </Button>
    );
  }

  if (!attempt) {
    return (
      <form onSubmit={submit} className="space-y-3 rounded-xl border border-[#ead8cc] p-4">
        <label htmlFor={fieldId} className="block text-sm font-extrabold text-[#271f1b]">Your revised answer</label>
        <p id={`${fieldId}-hint`} className="text-sm leading-6 text-[#71645e]">
          Answer the main question again. Try adding a specific example or explaining what changed because of your work.
          You can save one revision for this question.
        </p>
        <Textarea
          ref={editor}
          id={fieldId}
          aria-describedby={`${fieldId}-hint${tooLong ? ` ${fieldId}-limit` : ''}`}
          aria-invalid={tooLong}
          className="min-h-32 focus-visible:border-[#ad2d1f] focus-visible:ring-[#ad2d1f]/20"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          readOnly={Boolean(busy)}
        />
        {tooLong ? (
          <p id={`${fieldId}-limit`} role="alert" className="text-sm font-semibold text-[#992719]">
            Use {ANSWER_LIMIT.toLocaleString('en')} characters or fewer.
          </p>
        ) : null}
        {error ? <p role="alert" className="text-sm font-semibold text-[#992719]">{error}</p> : null}
        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" size="sm" disabled={Boolean(busy) || length === 0 || tooLong}>
            Save revision
          </Button>
          <Button type="button" size="sm" variant="ghost" disabled={Boolean(busy)} onClick={() => setIsEditing(false)}>
            Cancel
          </Button>
          {busy === 'save' ? <span role="status" className="text-sm text-[#71645e]">Saving revision…</span> : null}
        </div>
      </form>
    );
  }

  const unsavedDraft = draft.trim() && draft.trim() !== attempt.answer_text;
  const canRetryScore = !isWaiting && attempt.evaluation_status !== 'scored';

  return (
    <section aria-labelledby={`${fieldId}-comparison`} className="space-y-4 rounded-xl border border-[#ead8cc] p-4">
      <div>
        <h3 ref={comparisonHeading} id={`${fieldId}-comparison`} tabIndex={-1} className="text-base font-extrabold text-[#271f1b]">
          Compare your answers
        </h3>
        <p role="status" className="mt-1 text-sm font-semibold text-[#71645e]">{savedStatus(attempt, isWaiting, busy)}</p>
        {error && (canRetryScore || unsavedDraft) ? (
          <p role="alert" className="mt-2 text-sm font-semibold text-[#992719]">{error}</p>
        ) : null}
        {canRetryScore ? (
          <Button type="button" size="sm" variant="outline" className="mt-2" disabled={Boolean(busy)} onClick={() => void score()}>
            Try scoring again
          </Button>
        ) : null}
      </div>
      <AnswerRevisionComparison item={item} attempt={attempt} />
      {unsavedDraft ? (
        <div className="space-y-2">
          <label htmlFor={fieldId} className="text-sm font-bold text-[#271f1b]">Your unsaved draft</label>
          <Textarea id={fieldId} readOnly value={draft} />
        </div>
      ) : null}
    </section>
  );
}

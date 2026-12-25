import { useEffect, useRef } from 'react';
import { AlertCircle, Bot, Loader2, SkipForward } from 'lucide-react';

import { AnswerConflict } from '@/components/practice/AnswerConflict';
import { FollowUpExchange } from '@/components/practice/FollowUpExchange';
import { FollowUpReplyPanel } from '@/components/practice/FollowUpReplyPanel';
import { VoicePanel } from '@/components/practice/VoicePanel';
import type { Interview } from '@/hooks/use-interview-session';
import { ANSWER_COUNTER_FROM, ANSWER_LIMIT, type AnswerStatus } from '@/lib/interview-answers';
import { countWords } from '@/lib/practice-session';

const statusLabels: Record<AnswerStatus, string> = {
  conflict: 'Not saved. Choose which answer to keep.',
  saving: 'Saving...',
  failed: 'Not saved.',
  unsaved: 'Unsaved changes',
  saved: 'Saved',
  skipped: 'Skipped. You can still answer it.',
  empty: '',
};

export function QuestionAnswerPanel({ interview }: { interview: Interview }) {
  const { isPreparingInterview, isCompleting: isCompletingSession, ended } = interview.session;
  const { text: questionText, transition, focusAnswer, number: questionNumber, total: totalQuestions, isLast: isLastQuestion } = interview.question;
  const { value: answer, lockedDraft, length, status, error, canSubmit, canMoveOn, canSkip, change: changeAnswer, takeSaved } = interview.answer;
  const answerRef = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    if (focusAnswer) answerRef.current?.focus();
  }, [focusAnswer, questionNumber]);
  const { isActive: isVoiceActive } = interview.voice;
  const { followUp, open, activity, isBusy: isExchangeBusy, notice } = interview.exchange;
  const isThinking = activity === 'thinking';
  const words = countWords(answer);
  const isSaving = status === 'saving';
  const isOverLimit = length > ANSWER_LIMIT;
  const statusText =
    status === 'failed'
      ? `Not saved. ${error} Your text is still here.${ended ? '' : ' Submit to try again.'}`
      : status === 'saved' && !answer.trim()
        ? 'Your saved answer is unchanged. An empty answer can\'t replace it.'
        : statusLabels[status];

  return (
    <section className="flex min-w-0 flex-col gap-4 self-stretch">
      <article className="rounded-[18px] border border-[#e8ded4] bg-white p-5 shadow-sm sm:p-6">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#fff1e9] text-[#ad2d1f]">
            <Bot className="h-5 w-5" aria-hidden="true" />
          </span>
          <div>
            <h2 className="text-sm font-bold text-[#271f1b]">AI Interviewer</h2>
            <p className="mt-0.5 text-xs font-medium text-[#8a7c75]">
              Question {questionNumber} of {totalQuestions}
            </p>
          </div>
        </div>

        <div className="mt-4" aria-live="polite">
          {transition ? <p className="mb-2 break-words text-sm leading-6 text-[#71645e]">{transition}</p> : null}
          <p className="break-words text-lg font-semibold leading-7 text-[#271f1b]">{questionText}</p>
        </div>
      </article>

      <div role="status" className="sr-only">{open ? `Follow-up question. ${open.question}` : ''}</div>

      <article className="flex flex-1 flex-col rounded-[18px] border border-[#e8ded4] bg-white p-5 shadow-sm sm:p-6">
        {followUp || isThinking ? (
          <>
            <p className="text-base font-extrabold text-[#271f1b]">{followUp ? 'Your saved answer' : 'Your answer'}</p>
            <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-6 text-[#443730]">{answer}</p>
            {lockedDraft ? (
              <div className="mt-4 space-y-2 rounded-xl border border-[#e8ded4] bg-[#faf7f2] p-3 text-sm text-[#71645e]">
                <p className="font-extrabold text-[#271f1b]">Your unsent answer</p>
                <p>The saved answer is locked. You can copy this text into your reply.</p>
                <p className="whitespace-pre-wrap break-words">{lockedDraft}</p>
                <button type="button" onClick={takeSaved} className="font-bold underline">Dismiss unsent answer</button>
              </div>
            ) : null}
            {isThinking ? (
              <p role="status" className="mt-4 flex items-center gap-2 text-sm font-bold text-[#71645e]">
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Your interviewer is thinking…
              </p>
            ) : open ? (
              <FollowUpReplyPanel interview={interview} />
            ) : followUp ? (
              <FollowUpExchange followUp={followUp} />
            ) : null}
            {!open && notice ? (
              <div role="status" className="mt-3 space-y-2 text-sm text-[#71645e]">
                <p>{notice.text}</p>
                {notice.unsent?.trim() ? (
                  <p className="whitespace-pre-wrap break-words">Your unsent reply: {notice.unsent}</p>
                ) : null}
              </div>
            ) : null}
          </>
        ) : (
          <>
            <div className="flex items-center justify-between gap-3">
              <label htmlFor="interview-answer" className="text-base font-extrabold text-[#271f1b]">Your answer</label>
              <span className="rounded-full bg-[#faf7f2] px-3 py-1 text-xs font-semibold text-[#71645e]">{words} {words === 1 ? 'word' : 'words'}</span>
            </div>
            <p id="answer-hint" className="mt-1 text-sm leading-6 text-[#8a7c75]">Write your response or use the microphone to talk it through.</p>
            <textarea
              ref={answerRef}
              id="interview-answer"
              aria-describedby="answer-hint answer-status"
              aria-invalid={isOverLimit}
              value={answer}
              readOnly={isExchangeBusy}
              onChange={(event) => changeAnswer(event.target.value)}
              placeholder="Type your answer or record it below..."
              className="mt-3 min-h-[240px] w-full flex-1 resize-y rounded-xl border border-[#e8ded4] bg-[#fdfbf8] p-4 text-sm font-normal leading-6 text-[#443730] outline-none transition placeholder:text-[#a3958b] focus:border-indigo-300 focus:ring-2 focus:ring-indigo-100"
            />

            {length >= ANSWER_COUNTER_FROM ? (
              <p className={`mt-2 text-right text-xs font-bold ${isOverLimit ? 'text-rose-700' : 'text-[#8a7c75]'}`}>
                {length.toLocaleString('en-US')} / {ANSWER_LIMIT.toLocaleString('en-US')} characters
              </p>
            ) : null}
            <p
              id="answer-status"
              role="status"
              className={`mt-2 min-h-6 text-sm font-bold leading-6 ${status === 'saved' && answer.trim() ? 'text-emerald-600' : status === 'failed' || status === 'conflict' || isOverLimit ? 'text-rose-700' : 'text-[#8a7c75]'}`}
            >
              {isOverLimit ? `Too long to submit. Shorten your answer to ${ANSWER_LIMIT.toLocaleString('en-US')} characters.` : statusText}
            </p>
            <AnswerConflict interview={interview} />

            <VoicePanel interview={interview} disabled={isExchangeBusy} />
          </>
        )}
      </article>

      {!open && !isThinking ? (
        <div className="flex flex-col-reverse gap-3 px-0 sm:flex-row sm:items-center sm:justify-between sm:px-3">
          {canSkip ? (
            <button
              type="button"
              onClick={interview.skip}
              disabled={isCompletingSession || isSaving || isPreparingInterview || isVoiceActive || isExchangeBusy || ended !== null}
              className="inline-flex h-10 w-full items-center justify-center gap-2 text-sm font-extrabold text-[#8a7c75] rounded-full px-3 transition hover:bg-[#f5efe8] hover:text-[#271f1b] disabled:cursor-not-allowed disabled:opacity-50 sm:w-auto"
            >
              <SkipForward className="h-4 w-4" aria-hidden="true" />
              Skip Question
            </button>
          ) : (
            <span />
          )}

          <button
            type="button"
            onClick={interview.submit}
            disabled={!canSubmit}
            className="inline-flex h-11 w-full items-center justify-center gap-2 rounded-full bg-[#ad2d1f] px-7 text-sm font-extrabold text-white shadow-[0_8px_16px_rgba(173,45,31,0.20)] transition hover:bg-[#ad2d1f] disabled:cursor-not-allowed disabled:bg-indigo-300 sm:w-auto"
          >
            {isSaving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
            {isSaving ? 'Saving...' : canMoveOn ? (isLastQuestion ? 'Finish interview' : 'Next Question') : 'Submit Answer'}
          </button>
        </div>
      ) : null}
    </section>
  );
}

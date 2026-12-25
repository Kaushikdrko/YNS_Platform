import { AlertCircle, Bot, Loader2, SkipForward } from 'lucide-react';

import { VoicePanel } from '@/components/practice/VoicePanel';
import type { Interview } from '@/hooks/use-interview-session';
import { countWords } from '@/lib/practice-session';

export function QuestionAnswerPanel({ interview }: { interview: Interview }) {
  const { completionError, isPreparingAssistant, isSubmittingAnswer, isCompleting: isCompletingSession } = interview.session;
  const { text: questionText, number: questionNumber, total: totalQuestions, isLast: isLastQuestion } = interview.question;
  const { value: answer, isSubmitted, canSubmit, change: changeAnswer } = interview.answer;
  const { isActive: isVoiceActive } = interview.voice;
  const words = countWords(answer);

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
          <p className="break-words text-lg font-semibold leading-7 text-[#271f1b]">{questionText}</p>
        </div>
      </article>

      <article className="flex flex-1 flex-col rounded-[18px] border border-[#e8ded4] bg-white p-5 shadow-sm sm:p-6">
        <div className="flex items-center justify-between gap-3">
          <label htmlFor="interview-answer" className="text-base font-extrabold text-[#271f1b]">Your answer</label>
          <span className="rounded-full bg-[#faf7f2] px-3 py-1 text-xs font-semibold text-[#71645e]">{words} {words === 1 ? 'word' : 'words'}</span>
        </div>
        <p id="answer-hint" className="mt-1 text-sm leading-6 text-[#8a7c75]">Write your response or use the microphone to talk it through.</p>
        <textarea
          id="interview-answer"
          aria-describedby="answer-hint"
          value={answer}
          onChange={(event) => changeAnswer(event.target.value)}
          placeholder="Type your answer or record it below..."
          className="mt-3 min-h-[240px] w-full flex-1 resize-y rounded-xl border border-[#e8ded4] bg-[#fdfbf8] p-4 text-sm font-normal leading-6 text-[#443730] outline-none transition placeholder:text-[#a3958b] focus:border-indigo-300 focus:ring-2 focus:ring-indigo-100"
        />

        <VoicePanel interview={interview} />
      </article>

      {completionError ? (
        <div className="flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-bold text-rose-700">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <p>{completionError}</p>
        </div>
      ) : null}

      <div className="flex flex-col-reverse gap-3 px-0 sm:flex-row sm:items-center sm:justify-between sm:px-3">
        <button
          type="button"
          onClick={interview.skip}
          disabled={isCompletingSession || isSubmittingAnswer || isPreparingAssistant || isVoiceActive}
          className="inline-flex h-10 w-full items-center justify-center gap-2 text-sm font-extrabold text-[#8a7c75] rounded-full px-3 transition hover:bg-[#f5efe8] hover:text-[#271f1b] disabled:cursor-not-allowed disabled:opacity-50 sm:w-auto"
        >
          <SkipForward className="h-4 w-4" aria-hidden="true" />
          Skip Question
        </button>

        <button
          type="button"
          onClick={interview.submit}
          disabled={!canSubmit}
          className="inline-flex h-11 w-full items-center justify-center gap-2 rounded-full bg-[#ad2d1f] px-7 text-sm font-extrabold text-white shadow-[0_8px_16px_rgba(173,45,31,0.20)] transition hover:bg-[#ad2d1f] disabled:cursor-not-allowed disabled:bg-indigo-300 sm:w-auto"
        >
          {isCompletingSession || isSubmittingAnswer || isPreparingAssistant ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
          {isPreparingAssistant
            ? 'Preparing AI'
            : isSubmittingAnswer
              ? 'Evaluating Answer'
              : isCompletingSession
                ? 'Generating Feedback'
                : isSubmitted
                  ? isLastQuestion
                    ? 'Finish Session'
                    : 'Next Question'
                  : 'Submit Answer'}
        </button>
      </div>
    </section>
  );
}

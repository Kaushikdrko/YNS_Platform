import { Clock3, Lightbulb, Mic } from 'lucide-react';

import { Progress } from '@/components/ui/progress';
import type { Interview } from '@/hooks/use-interview-session';
import { formatTime } from '@/lib/practice-session';
import { cn } from '@/lib/utils';

export function SessionSidebar({ interview }: { interview: Interview }) {
  const { timeSeconds: sessionTimeSeconds } = interview.session;
  const { number: questionNumber, total: totalQuestions } = interview.question;
  const {
    phase: transcriptionPhase,
    elapsedSeconds: recordingElapsedSeconds,
    isRecording,
    isBusy: isTranscriptionBusy,
    isActive: isVoiceActive,
  } = interview.voice;
  const progressValue = (questionNumber / totalQuestions) * 100;
  const voiceSummaryLabel = isRecording
    ? formatTime(recordingElapsedSeconds)
    : isTranscriptionBusy
      ? 'Processing'
      : transcriptionPhase === 'completed'
        ? 'Ready'
        : transcriptionPhase === 'error'
          ? 'Error'
          : 'Idle';

  return (
    <aside className="space-y-4 xl:sticky xl:top-6">
      <section className="rounded-[18px] border border-[#e8ded4] bg-white p-5 shadow-sm">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-extrabold text-[#271f1b]">Session progress</h2>
          <span className="text-sm font-extrabold text-[#271f1b]">
            {questionNumber}/{totalQuestions}
          </span>
        </div>
        <Progress value={progressValue} aria-label="Interview question progress" className="mt-4 h-2 bg-[#f1e5d9] [&>div]:bg-none [&>div]:bg-[#ad2d1f]" />

        <nav aria-label="Questions" className="mt-4 flex flex-wrap gap-2">
          {Array.from({ length: totalQuestions }, (_, index) => {
            const status = interview.question.statusOf(index);
            const isCurrent = index + 1 === questionNumber;
            const label = status === 'empty' ? 'not answered' : status === 'conflict' || status === 'failed' ? 'not saved' : status;

            return (
              <button
                key={index}
                type="button"
                onClick={() => interview.question.goTo(index)}
                disabled={!interview.question.canOpen(index) || isVoiceActive || interview.session.isCompleting}
                aria-current={isCurrent ? 'step' : undefined}
                aria-label={`Question ${index + 1}, ${label}`}
                title={`Question ${index + 1}, ${label}`}
                className={cn(
                  'h-9 w-9 rounded-lg border text-sm font-extrabold transition disabled:cursor-not-allowed disabled:opacity-40',
                  status === 'saved' ? 'border-emerald-200 bg-emerald-50 text-emerald-700' : status === 'unsaved' || status === 'failed' || status === 'conflict' ? 'border-amber-300 bg-amber-50 text-amber-800' : 'border-[#e8ded4] bg-white text-[#71645e]',
                  isCurrent && 'ring-2 ring-[#ad2d1f]',
                )}
              >
                {index + 1}
              </button>
            );
          })}
        </nav>

        <div className="mt-5 space-y-3">
          <div className="flex items-center gap-3 text-[#8a7c75]">
            <Clock3 className="h-5 w-5" aria-hidden="true" />
            <span className="flex-1 text-sm font-extrabold">Session Time</span>
            <span className="text-sm font-extrabold text-[#271f1b]">{formatTime(sessionTimeSeconds)}</span>
          </div>
          <div className="flex items-center gap-3 text-[#8a7c75]">
            <Mic className="h-5 w-5" aria-hidden="true" />
            <span className="flex-1 text-sm font-extrabold">Voice Input</span>
            <span
              className={cn(
                'text-sm font-extrabold',
                isRecording && 'text-rose-700',
                isTranscriptionBusy && 'text-[#992719]',
                transcriptionPhase === 'completed' && 'text-emerald-700',
                !isVoiceActive && transcriptionPhase !== 'completed' && 'text-[#8a7c75]',
              )}
            >
              {voiceSummaryLabel}
            </span>
          </div>
        </div>
      </section>

      <section className="rounded-[18px] border border-[#e8ded4] bg-[#fff8e8] p-5 shadow-sm">
        <div className="flex items-center gap-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#ffedb8] text-[#a76c19]">
            <Lightbulb className="h-5 w-5" aria-hidden="true" />
          </span>
          <h2 className="text-base font-extrabold text-[#271f1b]">A little guidance</h2>
        </div>

        <ul className="mt-4 space-y-3 text-sm font-medium leading-6 text-[#71645e]">
          <li className="flex gap-3">
            <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#ad2d1f]" />
            <span>Use the STAR method: Situation, Task, Action, Result.</span>
          </li>
          <li className="flex gap-3">
            <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#ad2d1f]" />
            <span>Take a breath before answering — clarity beats speed.</span>
          </li>
          <li className="flex gap-3">
            <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#ad2d1f]" />
            <span>Give specific examples rather than general statements.</span>
          </li>
        </ul>
      </section>
    </aside>
  );
}

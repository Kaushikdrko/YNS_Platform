'use client';

import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { AlertCircle, ChevronRight, Clock3, X } from 'lucide-react';

import { Sidebar } from '@/components/dashboard/Sidebar';
import { EndSessionDialog } from '@/components/practice/EndSessionDialog';
import { JobPostingSetup } from '@/components/practice/JobPostingSetup';
import { PreparingInterview } from '@/components/practice/PreparingInterview';
import { QuestionAnswerPanel } from '@/components/practice/QuestionAnswerPanel';
import { ResumeNotReady } from '@/components/practice/ResumeNotReady';
import { SessionSidebar } from '@/components/practice/SessionSidebar';
import { Alert } from '@/components/ui/alert';
import { useInterviewSession } from '@/hooks/use-interview-session';
import { useJobPosting, useSavedJobPostingLoad } from '@/hooks/use-job-posting';
import { formatTime, getPracticeMode, modeLabels } from '@/lib/practice-session';

export function PracticeSession() {
  const searchParams = useSearchParams();
  const selectedMode = getPracticeMode(searchParams.get('mode'));
  const title = modeLabels[selectedMode];
  const jobPosting = useJobPosting(selectedMode);
  const interview = useInterviewSession(selectedMode, jobPosting);
  useSavedJobPostingLoad(selectedMode, jobPosting);
  const { session } = interview;

  if ((selectedMode === 'job_posting' || selectedMode === 'behavioral') && !session.hasStarted) {
    return (
      <main className="min-h-screen bg-[#faf7f2] text-[#271f1b]">
        <Sidebar />

        <JobPostingSetup selectedMode={selectedMode} jobPosting={jobPosting} onStart={interview.start} />
      </main>
    );
  }

  if (session.isResumeBlocked) {
    return (
      <main className="min-h-screen bg-[#faf7f2] text-[#271f1b]">
        <Sidebar />

        <ResumeNotReady title={title} error={session.error} onRetry={interview.reset} />
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-[#faf7f2] text-[#271f1b]">
      <Sidebar />

      <div className="min-h-[calc(100svh-4rem)] px-4 py-6 sm:px-6 lg:min-h-screen lg:pl-[220px]">
        <div className="app-page-container flex min-h-[calc(100svh-7rem)] flex-col gap-5 lg:min-h-[calc(100svh-3rem)] lg:px-6">
          <header className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
            <div className="min-w-0 space-y-2">
              <div className="flex flex-wrap items-center gap-2 text-sm font-bold text-[#8a7c75]">
                <Link href="/practice" className="text-[#ad2d1f] transition hover:text-[#992719]">
                  Interview Practice
                </Link>
                <ChevronRight className="h-4 w-4 text-[#a3958b]" aria-hidden="true" />
                <span className="text-[#271f1b]">{title}</span>
              </div>
              <h1 className="break-words text-2xl font-extrabold leading-tight tracking-tight text-[#271f1b] sm:text-[28px]">{title}</h1>
            </div>

            <div className="flex shrink-0 flex-wrap items-center gap-2">
              <span className="inline-flex h-10 items-center gap-2 rounded-full border border-[#e8ded4] bg-white px-4 text-sm font-extrabold text-[#271f1b] shadow-sm">
                <Clock3 className="h-4 w-4 text-[#ad2d1f]" aria-hidden="true" />
                {formatTime(session.timeSeconds)}
              </span>
              <button
                type="button"
                onClick={interview.endDialog.open}
                disabled={session.isCompleting || interview.voice.isActive}
                className="inline-flex h-10 items-center gap-2 rounded-full border border-[#e8ded4] bg-white px-5 text-sm font-extrabold text-[#71645e] shadow-sm transition hover:bg-[#faf7f2] disabled:cursor-not-allowed disabled:opacity-50"
              >
                <X className="h-4 w-4" aria-hidden="true" />
                End Session
              </button>
            </div>
          </header>

          {session.error ? (
            <Alert className="flex gap-3 border-amber-200 bg-amber-50 text-amber-900">
              <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-amber-100 text-amber-700">
                <AlertCircle className="h-4 w-4" aria-hidden="true" />
              </span>
              <p className="text-sm font-bold leading-6">{session.error}</p>
            </Alert>
          ) : null}

          {session.isPreparingInterview ? (
            <PreparingInterview />
          ) : (
            <div className="grid items-start gap-5 xl:flex-1 xl:grid-cols-[minmax(0,1fr)_minmax(280px,0.38fr)]">
              <QuestionAnswerPanel interview={interview} />

              <SessionSidebar interview={interview} />
            </div>
          )}
        </div>
      </div>

      {interview.endDialog.isOpen ? (
        <EndSessionDialog
          isCompletingSession={session.isCompleting}
          isVoiceActive={interview.voice.isActive}
          onCancel={interview.endDialog.close}
          onConfirm={interview.endDialog.confirm}
        />
      ) : null}
    </main>
  );
}

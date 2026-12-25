'use client';

import Link from 'next/link';
import { useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { ChevronRight, Clock3, X } from 'lucide-react';

import { Sidebar } from '@/components/dashboard/Sidebar';
import { EndSessionDialog } from '@/components/practice/EndSessionDialog';
import { InterviewNotice } from '@/components/practice/InterviewNotice';
import { JobPostingSetup } from '@/components/practice/JobPostingSetup';
import { PreparingInterview } from '@/components/practice/PreparingInterview';
import { QuestionAnswerPanel } from '@/components/practice/QuestionAnswerPanel';
import { ResumeNotReady } from '@/components/practice/ResumeNotReady';
import { SessionSidebar } from '@/components/practice/SessionSidebar';
import { Alert } from '@/components/ui/alert';
import { useInterviewSession } from '@/hooks/use-interview-session';
import { useJobPosting, useSavedJobPostingLoad } from '@/hooks/use-job-posting';
import { feedbackPath, formatTime, getPracticeMode, modeLabels, sessionPath, type PracticeMode } from '@/lib/practice-session';

export function PracticeSession() {
  const searchParams = useSearchParams();
  const mode = getPracticeMode(searchParams.get('mode'));
  const sessionId = searchParams.get('session') || null;
  const [createdId, setCreatedId] = useState<string | null>(null);
  const [view, setView] = useState({ key: 0, mode, sessionId });

  // A different mode or session starts the page over. Adding the ID of the interview
  // just created here to the URL does not.
  if (view.mode !== mode || view.sessionId !== sessionId) {
    const isOwnUpdate = view.mode === mode && sessionId !== null && sessionId === createdId;
    setView({ key: isOwnUpdate ? view.key : view.key + 1, mode, sessionId });
    if (!isOwnUpdate) setCreatedId(null);
    return null;
  }

  return <PracticeInterview key={view.key} selectedMode={mode} urlSessionId={sessionId} onCreated={setCreatedId} />;
}

type PracticeInterviewProps = {
  selectedMode: PracticeMode;
  urlSessionId: string | null;
  onCreated: (sessionId: string) => void;
};

function PracticeInterview({ selectedMode, urlSessionId, onCreated }: PracticeInterviewProps) {
  const title = modeLabels[selectedMode];
  const jobPosting = useJobPosting(selectedMode);
  const interview = useInterviewSession({ mode: selectedMode, urlSessionId, jobPosting, onCreated });
  useSavedJobPostingLoad(selectedMode, jobPosting);
  const { session } = interview;

  if (session.dailyLimitMessage) {
    return (
      <main className="min-h-screen bg-[#faf7f2] text-[#271f1b]">
        <Sidebar />

        <InterviewNotice
          title="That's all for today"
          description={session.dailyLimitMessage}
          linkPath="/history"
          linkLabel="Review Past Interviews"
        />
      </main>
    );
  }

  if (session.isAbandoned || (session.isResuming && !session.id && session.error)) {
    return (
      <main className="min-h-screen bg-[#faf7f2] text-[#271f1b]">
        <Sidebar />

        <InterviewNotice
          title={session.isAbandoned ? 'This interview was discarded' : 'Your interview could not load'}
          description={session.isAbandoned ? "It can't be continued. You can start a new one." : session.error}
          linkPath={sessionPath(selectedMode)}
          onRetry={session.isAbandoned ? undefined : interview.retry}
        />
      </main>
    );
  }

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

        <ResumeNotReady title={title} error={session.error} onRetry={interview.retry} />
      </main>
    );
  }

  // Planning failed in a mode without its own screen for it.
  if (!session.id && session.error) {
    return (
      <main className="min-h-screen bg-[#faf7f2] text-[#271f1b]">
        <Sidebar />

        <InterviewNotice
          title="Your interview could not be prepared"
          description={session.error}
          linkPath="/practice"
          linkLabel="Back to Practice"
          onRetry={interview.retry}
        />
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
                onClick={() => interview.finish.open('end')}
                disabled={session.isCompleting || session.isPreparingInterview || session.ended !== null || interview.voice.isActive || interview.exchange.isBusy}
                className="inline-flex h-10 items-center gap-2 rounded-full border border-[#e8ded4] bg-white px-5 text-sm font-extrabold text-[#71645e] shadow-sm transition hover:bg-[#faf7f2] disabled:cursor-not-allowed disabled:opacity-50"
              >
                <X className="h-4 w-4" aria-hidden="true" />
                End Session
              </button>
            </div>
          </header>

          {session.ended ? (
            <Alert className="border-amber-200 bg-amber-50 text-sm font-bold leading-6 text-amber-900">
              This interview was {session.ended === 'completed' ? 'finished' : 'discarded'} somewhere else, so changes here can&apos;t be saved. Copy anything you want to keep, then{' '}
              {session.ended === 'completed' && session.id ? (
                <Link href={feedbackPath(session.id)} className="underline">see your feedback</Link>
              ) : (
                <Link href="/practice" className="underline">start a new interview</Link>
              )}
              .
            </Alert>
          ) : null}

          {session.isPreparingInterview ? (
            <PreparingInterview isResuming={session.isResuming} />
          ) : (
            <div className="grid items-start gap-5 xl:flex-1 xl:grid-cols-[minmax(0,1fr)_minmax(280px,0.38fr)]">
              <QuestionAnswerPanel interview={interview} />

              <SessionSidebar interview={interview} />
            </div>
          )}
        </div>
      </div>

      {interview.finish.reason ? <EndSessionDialog interview={interview} /> : null}
    </main>
  );
}

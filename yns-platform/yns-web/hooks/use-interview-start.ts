import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';

import type { JobPosting } from '@/hooks/use-job-posting';
import { clearSessionDrafts } from '@/lib/answer-drafts';
import { claimCreationKey, dropCreationKey } from '@/lib/creation-key';
import {
  feedbackPath,
  fingerprint,
  mapPlannedQuestion,
  modeForSessionType,
  sessionPath,
  type InterviewQuestion,
  type PracticeMode,
} from '@/lib/practice-session';
import {
  AssistantError,
  createAssistantSession,
  getAssistantSessionType,
  getSessionDetail,
  type AssistantSessionType,
  type Turn,
} from '@/lib/services/interview-assistant';

export type LoadedInterview = { id: string; questions: InterviewQuestion[]; turns: Turn[] };

type Options = {
  mode: PracticeMode;
  /** The session ID in the URL when the page opened. */
  urlSessionId: string | null;
  jobPosting: JobPosting;
  /** Called before the new session's ID is put in the URL. */
  onCreated: (sessionId: string) => void;
};

type CreateOptions = { use_job_posting: boolean; job_posting_id?: string };

/** Creates the interview, or reopens the one an interrupted attempt already made. */
async function createInterview(
  sessionType: AssistantSessionType,
  mode: PracticeMode,
  options: CreateOptions,
  request: string,
): Promise<LoadedInterview> {
  const { key, isReused } = claimCreationKey(request);
  const created = await createAssistantSession(sessionType, options, key);
  let plan = created.session_plan;
  let turns: Turn[] = [];

  if (isReused) {
    const detail = await getSessionDetail(created.session_id);
    if (detail.status !== 'in_progress') {
      dropCreationKey();
      return createInterview(sessionType, mode, options, request);
    }
    plan = detail.session_plan;
    turns = detail.turns;
  }

  const questions = plan.questions.map((question) => mapPlannedQuestion(question, mode));
  if (questions.length === 0) {
    // The key now belongs to an empty session, so the next try needs a new one.
    dropCreationKey();
    throw new Error('AI did not return any questions. Please try starting the interview again.');
  }

  return { id: created.session_id, questions, turns };
}

const needsSetup = (mode: PracticeMode) => mode === 'job_posting' || mode === 'behavioral';

/** Gets the interview for the page: resumes the one in the URL, or creates a new one. */
export function useInterviewStart({ mode, urlSessionId, jobPosting, onCreated }: Options) {
  const router = useRouter();
  const { behavioralStyle, selectedPostingId, setJobPostingError, savePosting } = jobPosting;
  // Fixed for the life of the page, which is remounted when the URL changes under it.
  const [resumeId] = useState(urlSessionId);
  const [hasStarted, setHasStarted] = useState(Boolean(resumeId) || !needsSetup(mode));
  const [interview, setInterview] = useState<LoadedInterview | null>(null);
  const [error, setError] = useState('');
  const [isAbandoned, setIsAbandoned] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [dailyLimitMessage, setDailyLimitMessage] = useState('');
  const requestRef = useRef<{ attempt: number; promise: Promise<LoadedInterview> } | null>(null);

  useEffect(() => {
    if (!resumeId) return;

    const sessionId = resumeId;
    let isMounted = true;

    async function resume() {
      try {
        setError('');
        const detail = await getSessionDetail(sessionId);
        if (!isMounted) return;

        if (detail.status !== 'in_progress') {
          clearSessionDrafts(sessionId);
          if (detail.status === 'completed') router.replace(feedbackPath(sessionId));
          else setIsAbandoned(true);
          return;
        }

        const savedMode = modeForSessionType(detail.session_type);
        if (savedMode !== mode) {
          router.replace(sessionPath(savedMode, sessionId));
          return;
        }

        setInterview({
          id: sessionId,
          questions: detail.session_plan.questions.map((question) => mapPlannedQuestion(question, savedMode)),
          turns: detail.turns,
        });
      } catch (loadError) {
        if (isMounted) setError(loadError instanceof Error ? loadError.message : 'Unable to load your interview.');
      }
    }

    void resume();

    return () => {
      isMounted = false;
    };
  }, [resumeId, mode, attempt, router]);

  useEffect(() => {
    const sessionType = getAssistantSessionType(mode);
    if (resumeId || !hasStarted || !sessionType) return;

    let isMounted = true;

    async function create() {
      try {
        setError('');
        // React can run this effect twice; both runs share the one request.
        if (requestRef.current?.attempt !== attempt) {
          const options = {
            use_job_posting: mode !== 'behavioral' || behavioralStyle === 'job',
            job_posting_id: selectedPostingId,
          };
          // A posting keeps its ID when edited, so its text is part of what was asked for.
          const { jobCompany, jobTitle, jobDescription, jobPostingUrl } = jobPosting;
          const posting = selectedPostingId ? [jobCompany, jobTitle, jobDescription, jobPostingUrl] : null;
          requestRef.current = {
            attempt,
            promise: createInterview(sessionType!, mode, options, fingerprint(JSON.stringify([mode, options, posting]))),
          };
        }

        const created = await requestRef.current.promise;
        // If the student left, the key stays and the next start reopens this interview.
        if (!isMounted) return;

        dropCreationKey();
        setInterview(created);
        onCreated(created.id);
        router.replace(sessionPath(mode, created.id), { scroll: false });
      } catch (createError) {
        if (!isMounted) return;

        // Trying again won't help today, in any mode.
        if (createError instanceof AssistantError && createError.code === 'daily_limit_reached') {
          setDailyLimitMessage(createError.message);
          return;
        }

        const message = createError instanceof Error ? createError.message : 'Unable to prepare your interview. Please try again.';
        setError(message);
        if (needsSetup(mode)) {
          setJobPostingError(message);
          setHasStarted(false);
          setAttempt((value) => value + 1);
        }
      }
    }

    void create();

    return () => {
      isMounted = false;
    };
    // The posting choices are read when the interview starts and can't change after it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resumeId, mode, hasStarted, attempt]);

  const start = async () => {
    setError('');
    if (mode === 'behavioral' && behavioralStyle === 'general') {
      setJobPostingError('');
      setHasStarted(true);
      return;
    }

    await savePosting(() => setHasStarted(true));
  };

  return {
    interview,
    error,
    hasStarted,
    isResuming: Boolean(resumeId),
    isAbandoned,
    dailyLimitMessage,
    start,
    retry: () => setAttempt((value) => value + 1),
  };
}

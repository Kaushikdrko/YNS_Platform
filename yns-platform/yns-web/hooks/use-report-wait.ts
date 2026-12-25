import { useCallback, useEffect, useState } from 'react';

import {
  AssistantError,
  generateAssistantReport,
  getAssistantReport,
  getReportStatus,
  getSessionDetail,
  type GenerateReportResponse,
  type SessionDetailResponse,
} from '@/lib/services/interview-assistant';

/**
 * `scoring` is while the server scores the last answers and writes the report,
 * `slow` is when we have stopped checking, `failed` is when the server gave up on
 * the report, `error` is when we could not ask for it, and `signed_out` is when
 * the sign-in has expired.
 */
export type ReportStatus =
  | 'idle' | 'loading' | 'scoring' | 'slow' | 'ready' | 'failed' | 'error' | 'signed_out';

type ReportState = {
  sessionId: string;
  status: ReportStatus;
  report: GenerateReportResponse | null;
  message: string;
  isScoring: boolean;
  /** False while the server has asked us to wait. */
  canAskAgain: boolean;
};

// While a direct request writes the report, how often the answers are read again.
const REFRESH_MS = 4_000;
// Checks on a background job start close together and spread out.
const FIRST_CHECK_MS = 1_500;
const SLOWEST_CHECK_MS = 10_000;
const GIVE_UP_MS = 5 * 60_000;

const FAILURE_MESSAGES: Record<string, string> = {
  scoring_failed: "We couldn't score your answers this time. They are saved, so please try again.",
  report_failed: "We couldn't write your report this time. Your answers are saved, so please try again.",
};
const GENERAL_FAILURE = 'Something went wrong while preparing your report. Your answers are saved, so please try again.';

function initialState(sessionId: string, status: ReportStatus): ReportState {
  return { sessionId, status, report: null, message: '', isScoring: status !== 'idle', canAskAgain: true };
}

/**
 * The report of a finished interview: ask for it, check until it is written or has
 * failed, then read it. Asking again is safe, so a student can leave and come back.
 * `onSession` receives the interview as more of its answers are scored.
 */
export function useReportWait(
  sessionId: string,
  session: SessionDetailResponse | null,
  onSession: (session: SessionDetailResponse) => void,
) {
  const needsReport =
    session?.session_id === sessionId &&
    session.status === 'completed' &&
    session.turns.some((turn) => turn.answer_text.trim() !== '');

  const [state, setState] = useState<ReportState>(() => initialState(sessionId, 'idle'));
  const [request, setRequest] = useState<{ count: number; retryId: string | null }>({ count: 0, retryId: null });
  // For each interview, the time until which the server has asked us to wait.
  const [holds] = useState(() => new Map<string, number>());

  // A retry belongs to the interview it was asked for.
  if (request.retryId !== null && request.retryId !== sessionId) {
    setRequest({ ...request, retryId: null });
  }

  useEffect(() => {
    let isCurrent = true;
    let isOver = false;
    let refreshTimer: ReturnType<typeof setInterval> | undefined;
    let checkTimer: ReturnType<typeof setTimeout> | undefined;
    let waitTimer: ReturnType<typeof setTimeout> | undefined;
    let deadline: number | undefined;
    let hasPosted = false;
    let sentReads = 0;
    let shownRead = 0;
    let isRefreshing = false;

    // True once a late reply should be ignored.
    const stopped = () => !isCurrent || isOver;

    const update = (changes: Partial<ReportState>) => {
      if (isCurrent) setState((current) => ({ ...current, ...changes }));
    };

    const holdLeft = () => Math.max(0, (holds.get(sessionId) ?? 0) - Date.now());

    function noteHold(error: unknown) {
      if (!(error instanceof AssistantError) || !error.retryAfter) return;
      const until = Date.now() + error.retryAfter * 1000;
      holds.set(sessionId, Math.max(until, holds.get(sessionId) ?? 0));
    }

    const isSignInError = (error: unknown) => error instanceof AssistantError && error.status === 401;

    // A late reply never replaces a newer one.
    async function readSession() {
      const read = ++sentReads;
      let latest: SessionDetailResponse;
      try {
        latest = await getSessionDetail(sessionId);
      } catch (error) {
        if (!stopped() && isSignInError(error)) void signOut();
        return;
      }
      if (!isCurrent || read < shownRead) return;
      shownRead = read;
      onSession(latest);
    }

    function refresh() {
      if (isRefreshing) return;
      isRefreshing = true;
      void readSession().finally(() => {
        isRefreshing = false;
      });
    }

    function stopTimers() {
      clearInterval(refreshTimer);
      clearTimeout(checkTimer);
    }

    // The buttons stay off for as long as the server asked.
    function holdButtons() {
      const left = holdLeft();
      update({ canAskAgain: left === 0 });
      if (left > 0) waitTimer = setTimeout(() => update({ canAskAgain: true }), left);
    }

    async function end(changes: Partial<ReportState> & { status: ReportStatus }) {
      isOver = true;
      stopTimers();
      update(changes);
      holdButtons();
      if (changes.status !== 'signed_out') {
        // Writing the report scores answers that were still waiting, so read them again.
        await readSession();
        // After giving up on the wait, they may still be being scored.
        if (changes.status === 'slow') return;
      }
      update({ isScoring: false });
    }

    function signOut() {
      return end({ status: 'signed_out' });
    }

    function fail(errorCode: string | null) {
      return end({ status: 'failed', message: FAILURE_MESSAGES[errorCode ?? ''] ?? GENERAL_FAILURE });
    }

    /** The saved report, or null when there is none to read. Throws only for an expired sign-in. */
    async function readReport() {
      try {
        return await getAssistantReport(sessionId);
      } catch (error) {
        if (isSignInError(error)) throw error;
        noteHold(error);
        return null;
      }
    }

    /** Schedules the next check, unless we have waited long enough. */
    function keepWaiting(previous?: number) {
      const now = Date.now();
      if (deadline === undefined) {
        deadline = now + GIVE_UP_MS;
        clearInterval(refreshTimer);
        update({ status: 'scoring' });
      } else if (now >= deadline || now + holdLeft() > deadline) {
        return void end({ status: 'slow' });
      }
      const delay = previous ? Math.min(previous * 1.5, SLOWEST_CHECK_MS) : FIRST_CHECK_MS;
      const pause = Math.max(Math.min(delay, deadline - now), holdLeft());
      checkTimer = setTimeout(() => {
        refresh();
        void check(delay);
      }, pause);
    }

    // One failed check isn't a failed report, so keep checking.
    async function check(delay?: number) {
      try {
        const job = await getReportStatus(sessionId);
        if (stopped()) return;
        if (job.status === 'failed') return fail(job.error_code);
        if (job.status === 'none' && !hasPosted) return post();
        if (job.status === 'ready') {
          const report = await readReport();
          if (stopped()) return;
          if (report) return end({ status: 'ready', report });
        }
      } catch (error) {
        if (stopped()) return;
        if (isSignInError(error)) return signOut();
        // An older API has no status to read.
        if (error instanceof AssistantError && error.status === 404 && !hasPosted) return post();
        noteHold(error);
      }
      keepWaiting(delay);
    }

    async function post() {
      hasPosted = true;
      update({ status: 'scoring' });
      // In direct mode this request lasts until the report is written.
      refreshTimer = setInterval(refresh, REFRESH_MS);
      try {
        const reply = await generateAssistantReport(sessionId);
        if (stopped()) return;
        if ('report' in reply) return end({ status: 'ready', report: reply });
        keepWaiting();
      } catch (error) {
        if (stopped()) return;
        if (isSignInError(error)) return signOut();
        noteHold(error);
        await confirm(error);
      }
    }

    // An error reply doesn't say what became of the report, so look before deciding.
    async function confirm(error: unknown) {
      try {
        const report = await readReport();
        if (stopped()) return;
        if (report) return end({ status: 'ready', report });
        const job = await getReportStatus(sessionId);
        if (stopped()) return;
        if (job.status === 'failed') return fail(job.error_code);
        if (job.status === 'pending' || job.status === 'ready') return keepWaiting();
      } catch (readError) {
        if (stopped()) return;
        if (isSignInError(readError)) return signOut();
        noteHold(readError);
      }

      if (!(error instanceof AssistantError)) return end({ status: 'error', message: GENERAL_FAILURE });
      // Direct mode has no job, and says with a code that the report was not written.
      if (error.code && error.code in FAILURE_MESSAGES) return fail(error.code);
      // Other server errors can quote status numbers. The busy reply is already worded for students.
      const isUnworded = error.status >= 500 && !(error.status === 503 && error.code);
      return end({ status: 'error', message: isUnworded ? GENERAL_FAILURE : error.message });
    }

    async function load() {
      setState(initialState(sessionId, needsReport ? 'loading' : 'idle'));
      if (!needsReport) return;

      let saved: GenerateReportResponse | null;
      try {
        saved = await readReport();
      } catch {
        if (!stopped()) await signOut();
        return;
      }
      if (stopped()) return;
      if (saved) return end({ status: 'ready', report: saved });
      // A retry asks again. Otherwise the job's status says what to do.
      return request.retryId === sessionId ? post() : check();
    }

    void load();

    return () => {
      isCurrent = false;
      stopTimers();
      clearTimeout(waitTimer);
    };
  }, [sessionId, needsReport, request, onSession, holds]);

  /** After a failed job: asks the server to write the report again. */
  const retryReport = useCallback(
    () => setRequest((current) => ({ count: current.count + 1, retryId: sessionId })), [sessionId]);
  /** Looks again, without restarting a job that has failed meanwhile. */
  const checkReportAgain = useCallback(
    () => setRequest((current) => ({ count: current.count + 1, retryId: null })), []);

  // Nothing from the previous interview is shown while this one starts.
  const current = state.sessionId === sessionId ? state : initialState(sessionId, 'idle');

  return {
    report: current.report,
    reportStatus: current.status,
    reportMessage: current.message,
    isScoring: current.isScoring,
    canAskAgain: current.canAskAgain,
    retryReport,
    checkReportAgain,
  };
}

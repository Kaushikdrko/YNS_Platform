import { useCallback, useEffect, useState } from 'react';

import {
  AssistantError,
  generateAssistantReport,
  getAssistantReport,
  getSessionDetail,
  type GenerateReportResponse,
  type SessionDetailResponse,
} from '@/lib/services/interview-assistant';

type PageStatus = 'loading' | 'ready' | 'empty' | 'error' | 'unauthorized';
/** `scoring` is while the server scores the last answers and writes the report. */
type ReportStatus = 'idle' | 'loading' | 'scoring' | 'ready' | 'error';

// How often the answers are read again while they are being scored.
const REFRESH_MS = 4_000;

/**
 * A finished interview and its report.
 *
 * Opening the page again asks the same questions of the server, so a student who
 * reloads or comes back later picks up wherever the scoring has got to.
 */
export function useInterviewFeedback(sessionId: string) {
  const [status, setStatus] = useState<PageStatus>('loading');
  const [message, setMessage] = useState('');
  const [session, setSession] = useState<SessionDetailResponse | null>(null);
  const [report, setReport] = useState<GenerateReportResponse | null>(null);
  const [reportStatus, setReportStatus] = useState<ReportStatus>('idle');
  const [reportMessage, setReportMessage] = useState('');
  // Until the report request settles and the scores are read again.
  const [isScoring, setIsScoring] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let isCurrent = true;

    async function loadSession() {
      setStatus('loading');
      setMessage('');
      setSession(null);

      try {
        const loaded = await getSessionDetail(sessionId);
        if (!isCurrent) return;
        setSession(loaded);
        setStatus(loaded.turns.length > 0 ? 'ready' : 'empty');
      } catch (error) {
        if (!isCurrent) return;
        setStatus(error instanceof AssistantError && error.status === 401 ? 'unauthorized' : 'error');
        setMessage(error instanceof Error ? error.message : 'Unable to load interview feedback.');
      }
    }

    void loadSession();

    return () => {
      isCurrent = false;
    };
  }, [sessionId]);

  const needsReport =
    session?.session_id === sessionId &&
    session.status === 'completed' &&
    session.turns.some((turn) => turn.answer_text.trim() !== '');

  useEffect(() => {
    let isCurrent = true;
    let refreshTimer: ReturnType<typeof setInterval> | undefined;
    let isRefreshing = false;

    async function loadReport() {
      setReport(null);
      setReportMessage('');
      setReportStatus(needsReport ? 'loading' : 'idle');
      setIsScoring(needsReport);
      if (!needsReport) return;

      try {
        let loaded = await getAssistantReport(sessionId).catch(() => null);
        if (!isCurrent) return;

        if (!loaded) {
          setReportStatus('scoring');
          // Shows each score as it arrives. The request below ends the wait: it
          // returns the report, or fails by its own time limit.
          refreshTimer = setInterval(() => {
            // One at a time, so an older reply can't replace a newer one.
            if (isRefreshing) return;
            isRefreshing = true;
            const timer = refreshTimer;
            getSessionDetail(sessionId)
              .then(
                (latest) => {
                  // A reply that comes after the wait has ended may be out of date.
                  if (isCurrent && timer === refreshTimer) setSession(latest);
                },
                () => {},
              )
              .finally(() => {
                isRefreshing = false;
              });
          }, REFRESH_MS);
          loaded = await generateAssistantReport(sessionId);
          if (!isCurrent) return;
        }

        setReport(loaded);
        setReportStatus('ready');
      } catch (error) {
        if (!isCurrent) return;
        setReportStatus('error');
        setReportMessage(error instanceof Error ? error.message : 'Unable to generate the full AI report.');
      } finally {
        clearInterval(refreshTimer);
        refreshTimer = undefined;
      }

      // Writing the report scores answers that were still waiting, so read them again.
      const scored = await getSessionDetail(sessionId).catch(() => null);
      if (!isCurrent) return;
      if (scored) setSession(scored);
      setIsScoring(false);
    }

    void loadReport();

    return () => {
      isCurrent = false;
      clearInterval(refreshTimer);
    };
  }, [sessionId, needsReport, attempt]);

  /** Asks for the report again. The server returns it if it was finished meanwhile. */
  const retryReport = useCallback(() => setAttempt((current) => current + 1), []);

  return { status, message, session, report, reportStatus, reportMessage, isScoring, retryReport };
}

import { useEffect, useState } from 'react';

import { useReportWait } from '@/hooks/use-report-wait';
import {
  AssistantError,
  getSessionDetail,
  type SessionDetailResponse,
} from '@/lib/services/interview-assistant';

type PageStatus = 'loading' | 'ready' | 'empty' | 'error' | 'unauthorized';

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

  const { retryReport, checkReportAgain, ...wait } = useReportWait(sessionId, session, setSession);

  return { status, message, session, ...wait, retryReport, checkReportAgain };
}

import { useCallback, useEffect, useState } from 'react';

import { clearSessionDrafts } from '@/lib/answer-drafts';
import { abandonSession, AssistantError, getUnfinishedSession, type SessionSummary } from '@/lib/services/interview-assistant';

/** The student's newest interview in progress. A failed lookup shows nothing. */
export function useUnfinishedInterview() {
  const [session, setSession] = useState<SessionSummary | null>(null);
  const [isDiscarding, setIsDiscarding] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      setSession((await getUnfinishedSession()).session);
    } catch {
      setSession(null);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const discard = async () => {
    if (!session || isDiscarding) return;

    try {
      setIsDiscarding(true);
      setError('');
      await abandonSession(session.session_id);
      clearSessionDrafts(session.session_id);
      // There may be an older one underneath.
      await load();
    } catch (discardError) {
      // It was finished elsewhere, so it is no longer unfinished.
      if (discardError instanceof AssistantError && discardError.code === 'session_not_in_progress') await load();
      setError(discardError instanceof Error ? discardError.message : 'Unable to discard this interview.');
    } finally {
      setIsDiscarding(false);
    }
  };

  return { session, isDiscarding, error, discard };
}

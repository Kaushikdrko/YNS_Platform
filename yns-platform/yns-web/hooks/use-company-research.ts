import { useEffect, useRef, useState } from 'react';

import {
  getCompanyResearch,
  isCompanyResearchAvailable,
  startCompanyResearch,
  type CompanyResearch,
} from '@/lib/services/company-research';

const POLL_MS = 2_000;
const WAIT_MS = 60_000;

type Action = 'load' | 'start' | 'poll' | 'refresh';

export function useCompanyResearchAvailability(check: boolean) {
  const [available, setAvailable] = useState<boolean | null>(null);
  useEffect(() => {
    if (!check || available !== null) return;

    let disposed = false;
    void isCompanyResearchAvailable().then(
      (result) => { if (!disposed) setAvailable(result); },
      () => { if (!disposed) setAvailable(false); },
    );
    return () => { disposed = true; };
  }, [check, available]);
  return check && available === true;
}

/** Observes one saved target. The only write is the student's explicit request. */
export function useCompanyResearch(postingId: string) {
  const [brief, setBrief] = useState<CompanyResearch | null>(null);
  const [isRequesting, setIsRequesting] = useState(false);
  const [pollingPaused, setPollingPaused] = useState(false);
  const [error, setError] = useState('');
  const activeRequest = useRef<((action: Action) => Promise<void>) | null>(null);

  useEffect(() => {
    let disposed = false;
    let inFlight = false;
    let latest: CompanyResearch | null = null;
    let deadline: number | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;

    function schedulePoll() {
      if (latest?.status !== 'pending' || deadline === null) return;
      const remaining = deadline - Date.now();
      if (remaining <= 0) {
        setPollingPaused(true);
        return;
      }
      timer = setTimeout(() => {
        if (disposed) return;
        if (deadline !== null && Date.now() < deadline) void request('poll');
        else setPollingPaused(true);
      }, Math.min(POLL_MS, remaining));
    }

    async function request(action: Action) {
      if (disposed || inFlight || (action === 'start' && latest?.status !== 'idle')) return;
      inFlight = true;
      clearTimeout(timer);
      if (action === 'start' || action === 'refresh') {
        setIsRequesting(true);
        deadline = null;
      }
      try {
        const result = action === 'start'
          ? await startCompanyResearch(postingId)
          : await getCompanyResearch(postingId);
        if (disposed) return;
        latest = result;
        deadline = result.status === 'pending' ? deadline ?? Date.now() + WAIT_MS : null;
        setBrief(result);
        setError('');
        setPollingPaused(false);
      } catch {
        // Status reads can recover on the next poll within the original wait.
        if (!disposed && (action !== 'poll' || deadline === null || Date.now() >= deadline)) {
          setError('Could not check the company brief. You can still start your interview.');
        }
      } finally {
        inFlight = false;
        if (!disposed) {
          setIsRequesting(false);
          schedulePoll();
        }
      }
    }

    activeRequest.current = request;
    void request('load');
    return () => {
      disposed = true;
      clearTimeout(timer);
      activeRequest.current = null;
    };
  }, [postingId]);

  return {
    brief,
    isRequesting,
    pollingPaused,
    error,
    start: () => activeRequest.current?.('start'),
    refresh: () => activeRequest.current?.('refresh'),
  };
}

import { useCallback, useEffect, useRef, useState } from 'react';

import { AssistantError } from '@/lib/services/interview-assistant';
import { getAttempts, saveAttempt, scoreAttempt, type Attempt } from '@/lib/services/interview-attempts';

const REFRESH_MS = 3_000;
const WAIT_MS = 45_000;

type SavedAttempt = {
  attempt: Attempt;
  requestOrder: number;
  waitUntil: number;
};

type Action = 'save' | 'score';
type ActionState = { busy?: Action; error?: string };
type Write = { kind: 'save'; text: string } | { kind: 'score' };

/** The caller keys the feedback list by session ID, so drafts and saved rows are session-scoped. */
export function useInterviewAttempts(sessionId: string, enabled: boolean) {
  const [saved, setSaved] = useState<Partial<Record<number, SavedAttempt>>>({});
  const [actions, setActions] = useState<Partial<Record<number, ActionState>>>({});
  const [loadStatus, setLoadStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [lastPoll, setLastPoll] = useState(Date.now);
  const scope = useRef<AbortController | null>(null);
  const sequence = useRef(0);
  const writes = useRef(new Set<number>());
  const polling = useRef(false);

  const apply = useCallback((attempts: Attempt[], requestOrder: number, restartWait = false) => {
    const now = Date.now();
    setSaved((previous) => {
      const next = { ...previous };
      for (const attempt of attempts) {
        const current = next[attempt.turn_index];
        if (current && (
          current.requestOrder > requestOrder ||
          (current.attempt.evaluation_status === 'scored' && attempt.evaluation_status !== 'scored')
        )) continue;

        const keepWait = !restartWait && current?.attempt.evaluation_status === 'pending';
        next[attempt.turn_index] = {
          attempt,
          requestOrder,
          waitUntil: attempt.evaluation_status === 'pending'
            ? (keepWait ? current.waitUntil : now + WAIT_MS)
            : 0,
        };
      }
      return next;
    });
  }, []);

  const read = useCallback(async (signal: AbortSignal) => {
    const started = ++sequence.current;
    const attempts = await getAttempts(sessionId);
    if (!signal.aborted) apply(attempts, started);
  }, [sessionId, apply]);

  const load = useCallback(async () => {
    const signal = scope.current?.signal;
    if (!signal) return;

    setLoadStatus('loading');
    try {
      await read(signal);
      if (!signal.aborted) setLoadStatus('ready');
    } catch {
      if (!signal.aborted) setLoadStatus('error');
    }
  }, [read]);

  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    scope.current = controller;
    void load();
    return () => {
      controller.abort();
      scope.current = null;
    };
  }, [enabled, load]);

  const nextDeadline = Math.min(...Object.values(saved).flatMap((entry) =>
    entry && entry.waitUntil > lastPoll ? [entry.waitUntil] : [],
  ));

  useEffect(() => {
    const signal = scope.current?.signal;
    if (!signal || !Number.isFinite(nextDeadline)) return;

    const timer = setTimeout(async () => {
      // There can be a read in flight when another revision starts or finishes.
      if (polling.current) return;
      polling.current = true;
      try {
        if (Date.now() < nextDeadline) await read(signal);
      } catch {
        // A transient read error can be retried within the same wait window.
      } finally {
        polling.current = false;
        if (!signal.aborted) setLastPoll(Date.now());
      }
    }, Math.min(REFRESH_MS, Math.max(0, nextDeadline - Date.now())));

    return () => clearTimeout(timer);
  }, [enabled, lastPoll, nextDeadline, read]);

  async function write(turnIndex: number, action: Write) {
    const signal = scope.current?.signal;
    if (!signal || writes.current.has(turnIndex)) return;
    writes.current.add(turnIndex);
    setActions((previous) => ({ ...previous, [turnIndex]: { busy: action.kind } }));

    let error: string | undefined;
    try {
      const attempt = action.kind === 'save'
        ? await saveAttempt(sessionId, turnIndex, action.text)
        : await scoreAttempt(sessionId, turnIndex);
      if (!signal.aborted) apply([attempt], ++sequence.current, true);
    } catch (caught) {
      if (signal.aborted) return;
      if (action.kind === 'save' && caught instanceof AssistantError && caught.status === 409) {
        error = 'This revision could not be saved. Your draft is still here to copy.';
        await read(signal).catch(() => {});
      } else {
        error = action.kind === 'save'
          ? 'Could not confirm the save. Your draft is still here. Try saving again.'
          : 'Could not request scoring. Your revision is saved. Try scoring again.';
      }
    } finally {
      writes.current.delete(turnIndex);
      if (!signal.aborted) setActions((previous) => ({ ...previous, [turnIndex]: { error } }));
    }
  }

  return {
    loadStatus,
    reload: load,
    forTurn: (turnIndex: number) => ({
      attempt: saved[turnIndex]?.attempt,
      isWaiting: (saved[turnIndex]?.waitUntil ?? 0) > lastPoll,
      ...actions[turnIndex],
      save: (text: string) => write(turnIndex, { kind: 'save', text }),
      score: () => write(turnIndex, { kind: 'score' }),
    }),
  };
}

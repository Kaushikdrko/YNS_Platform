import { useCallback, useRef, useState } from 'react';

import type { LoadedInterview } from '@/hooks/use-interview-start';
import { readDraft, replaceDraft, writeDraft, type Draft } from '@/lib/answer-drafts';
import {
  ANSWER_LIMIT,
  answerLength,
  applyConflict,
  applySaved,
  isUnsaved,
  lockedDraftText,
  restoreAnswer,
  takeSavedAnswer,
  type Answer,
} from '@/lib/interview-answers';
import { AssistantError, getSessionDetail, saveAnswer, type Turn } from '@/lib/services/interview-assistant';

type Ended = 'completed' | 'abandoned';

/** The text, saved version and save state of every question. */
export function useInterviewAnswers(interview: LoadedInterview | null) {
  const sessionId = interview?.id ?? null;
  const questionCount = interview?.questions.length ?? 0;
  // A ref holds the answers so that a save finishing late still sees the newest text.
  const storeRef = useRef<{ sessionId: string | null; answers: Answer[] }>({ sessionId: null, answers: [] });
  const [, setRevision] = useState(0);
  const [ended, setEnded] = useState<Ended | null>(null);
  // The draft this tab last wrote or restored for each question.
  const ownedRef = useRef<(Draft | undefined)[]>([]);
  const draftsOffRef = useRef(false);
  const lockedRef = useRef(false);

  // Filled while rendering, so the first render of a resumed interview already has them.
  if (storeRef.current.sessionId !== sessionId || storeRef.current.answers.length !== questionCount) {
    ownedRef.current = [];
    storeRef.current = {
      sessionId,
      answers: (interview?.questions ?? []).map((_, index) => {
        const draft = readDraft(interview!.id, index);
        ownedRef.current[index] = draft ?? undefined;
        return restoreAnswer(interview!.turns.find((turn) => turn.turn_index === index) ?? null, draft);
      }),
    };
  }

  const answers = storeRef.current.answers;

  const update = useCallback((index: number, change: (answer: Answer) => Answer) => {
    const store = storeRef.current;
    store.answers = store.answers.map((answer, position) => (position === index ? change(answer) : answer));
    setRevision((revision) => revision + 1);
  }, []);

  const changeText = useCallback(
    (index: number, text: string) => {
      // Finishing has read the text, so a late transcript must not change it.
      if (lockedRef.current || storeRef.current.answers[index]?.saved?.follow_up) return;

      update(index, (answer) => ({ ...answer, text, error: '' }));

      const { sessionId: id, answers: latest } = storeRef.current;
      if (!id || draftsOffRef.current) return;
      // During a save the saved answer is about to change, so any text is worth keeping.
      const keep = isUnsaved(latest[index]) || (latest[index].isSaving && text.trim() !== '');
      if (keep) {
        const draft = { text, baseVersion: latest[index].baseVersion };
        writeDraft(id, index, draft);
        ownedRef.current[index] = draft;
      } else {
        ownedRef.current[index] = replaceDraft(id, index, ownedRef.current[index], null);
      }
    },
    [update],
  );

  const appendText = useCallback(
    (index: number, addition: string) => {
      const current = storeRef.current.answers[index]?.text ?? '';
      changeText(index, `${current}${current.trim() ? ' ' : ''}${addition}`.trimStart());
    },
    [changeText],
  );

  // Keeps this tab's stored draft in step with a finished save or a cross-tab change.
  const syncDraft = (index: number) => {
    const { sessionId: id, answers: latest } = storeRef.current;
    const answer = latest[index];
    if (!id || draftsOffRef.current) return;

    const lockedDraft = lockedDraftText(answer);
    const next = isUnsaved(answer) || lockedDraft ? { text: answer.text, baseVersion: answer.baseVersion } : null;
    if (next && (lockedDraft || answer.conflict) && !readDraft(id, index)) {
      writeDraft(id, index, next);
      ownedRef.current[index] = next;
    } else {
      ownedRef.current[index] = replaceDraft(id, index, ownedRef.current[index], next);
    }
  };

  const storedDrafts = () =>
    storeRef.current.answers.map((_, index) => (sessionId ? readDraft(sessionId, index) : null));

  /** Puts a stored draft in the box, unless this tab has unsaved text there. */
  const restoreDraft = (index: number) => {
    const draft = sessionId ? readDraft(sessionId, index) : null;
    if (!draft || isUnsaved(storeRef.current.answers[index])) return;

    ownedRef.current[index] = draft;
    update(index, (answer) => restoreAnswer(answer.saved, draft));
  };

  const conflictWith = (index: number, turn: Turn | null) => {
    update(index, (answer) => applyConflict(answer, turn));
    syncDraft(index);
  };

  /** Records a refused save. Returns true if it was a conflict or the interview has ended. */
  const handleRefusal = (index: number, error: unknown) => {
    if (error instanceof AssistantError && error.code === 'answer_conflict') {
      conflictWith(index, (error.details.current as Turn | null) ?? null);
      return true;
    }

    if (error instanceof AssistantError && error.code === 'session_not_in_progress') {
      setEnded(error.details.status === 'abandoned' ? 'abandoned' : 'completed');
      update(index, (answer) => ({ ...answer, isSaving: false, error: 'This interview has already ended.' }));
      return true;
    }

    return false;
  };

  const acceptTurn = (index: number, turn: Turn) => {
    update(index, (current) => applySaved(current, turn));
    syncDraft(index);
  };

  const refreshTurn = async (index: number) => {
    if (!sessionId) return null;
    const detail = await getSessionDetail(sessionId).catch(() => null);
    if (!detail || storeRef.current.sessionId !== sessionId) return null;
    if (detail.status !== 'in_progress') setEnded(detail.status);
    const turn = detail.turns.find((saved) => saved.turn_index === index) ?? null;
    if (turn) acceptTurn(index, turn);
    return turn;
  };

  /** Saves the given text, or a skip when it is blank. Scoring starts after the exchange. */
  const save = async (index: number, text: string) => {
    const answer = storeRef.current.answers[index];
    if (!sessionId || !answer || answer.isSaving || answer.saved?.follow_up || answerLength(text) > ANSWER_LIMIT) return null;

    update(index, (current) => ({ ...current, isSaving: true, error: '', conflict: null }));

    try {
      const turn = await saveAnswer(sessionId, {
        turn_index: index,
        answer_text: text.trim(),
        base_version: answer.baseVersion,
      });
      if (storeRef.current.sessionId !== sessionId) return null;
      acceptTurn(index, turn);
      return turn;
    } catch (error) {
      if (storeRef.current.sessionId !== sessionId) return null;
      if (error instanceof AssistantError && error.code === 'answer_locked' && await refreshTurn(index)) return null;
      if (!handleRefusal(index, error)) {
        const message = error instanceof Error ? error.message : 'Unable to save your answer.';
        update(index, (current) => ({ ...current, isSaving: false, error: message }));
      }
      return null;
    }
  };

  const keepMine = async (index: number) => {
    const answer = storeRef.current.answers[index];
    if (!answer.conflict) return null;

    const baseVersion = answer.conflict.current?.answer_version ?? 0;
    update(index, (current) => ({ ...current, baseVersion, conflict: null }));
    syncDraft(index);
    return save(index, answer.text);
  };

  const takeSaved = (index: number) => {
    update(index, takeSavedAnswer);
    syncDraft(index);
  };

  return {
    all: answers,
    latest: () => storeRef.current.answers,
    ended,
    changeText,
    appendText,
    save,
    acceptTurn,
    conflictWith,
    refreshTurn,
    keepMine,
    takeSaved,
    handleRefusal,
    storedDrafts,
    restoreDraft,
    stopDrafts: () => {
      draftsOffRef.current = true;
    },
    setLocked: (locked: boolean) => {
      lockedRef.current = locked;
    },
  };
}

export type InterviewAnswers = ReturnType<typeof useInterviewAnswers>;

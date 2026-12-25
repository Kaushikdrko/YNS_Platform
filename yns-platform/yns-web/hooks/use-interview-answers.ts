import { useCallback, useRef, useState } from 'react';

import type { LoadedInterview } from '@/hooks/use-interview-start';
import { readDraft, replaceDraft, writeDraft, type Draft } from '@/lib/answer-drafts';
import {
  ANSWER_LIMIT,
  answerLength,
  applyConflict,
  applySaved,
  emptyAnswer,
  isUnsaved,
  needsEvaluation,
  restoreAnswer,
  takeSavedAnswer,
  type Answer,
} from '@/lib/interview-answers';
import { AssistantError, evaluateTurn, saveAnswer, type Turn } from '@/lib/services/interview-assistant';

type Ended = 'completed' | 'abandoned';

/** The text, saved version and save state of every question. */
export function useInterviewAnswers(interview: LoadedInterview | null, questionCount: number) {
  const sessionId = interview?.id ?? null;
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
      answers: Array.from({ length: questionCount }, (_, index) => {
        if (!interview) return emptyAnswer;

        const draft = readDraft(interview.id, index);
        ownedRef.current[index] = draft ?? undefined;
        return restoreAnswer(interview.turns.find((turn) => turn.turn_index === index) ?? null, draft);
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
      if (lockedRef.current) return;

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

  // Keeps this tab's stored draft in step with a finished save. No draft is created here,
  // so a save that lands after sign-out leaves nothing behind.
  const syncDraft = (index: number) => {
    const { sessionId: id, answers: latest } = storeRef.current;
    const answer = latest[index];
    if (!id || draftsOffRef.current) return;

    const next = isUnsaved(answer) ? { text: answer.text, baseVersion: answer.baseVersion } : null;
    ownedRef.current[index] = replaceDraft(id, index, ownedRef.current[index], next);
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

  /** Records a refused save. Returns true if it was a conflict or the interview has ended. */
  const handleRefusal = (index: number, error: unknown) => {
    if (error instanceof AssistantError && error.code === 'answer_conflict') {
      update(index, (answer) => applyConflict(answer, (error.details.current as Turn | null) ?? null));
      syncDraft(index);
      return true;
    }

    if (error instanceof AssistantError && error.code === 'session_not_in_progress') {
      setEnded(error.details.status === 'abandoned' ? 'abandoned' : 'completed');
      update(index, (answer) => ({ ...answer, isSaving: false, error: 'This interview has already ended.' }));
      return true;
    }

    return false;
  };

  /** Saves the given text, or a skip when it is blank. Resolves to true once saved. */
  const save = async (index: number, text: string) => {
    const answer = storeRef.current.answers[index];
    if (!sessionId || !answer || answer.isSaving || answerLength(text) > ANSWER_LIMIT) return false;

    update(index, (current) => ({ ...current, isSaving: true, error: '', conflict: null }));

    try {
      const turn = await saveAnswer(sessionId, {
        turn_index: index,
        answer_text: text.trim(),
        base_version: answer.baseVersion,
      });
      update(index, (current) => applySaved(current, turn));
      syncDraft(index);
      // Not awaited and errors ignored: writing the report scores anything still waiting.
      if (needsEvaluation(turn)) void evaluateTurn(sessionId, index).catch(() => {});
      return true;
    } catch (error) {
      if (!handleRefusal(index, error)) {
        const message = error instanceof Error ? error.message : 'Unable to save your answer.';
        update(index, (current) => ({ ...current, isSaving: false, error: message }));
      }
      return false;
    }
  };

  const keepMine = (index: number) => {
    const answer = storeRef.current.answers[index];
    if (!answer.conflict) return;

    const baseVersion = answer.conflict.current?.answer_version ?? 0;
    update(index, (current) => ({ ...current, baseVersion, conflict: null }));
    syncDraft(index);
    void save(index, answer.text);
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

import type { Draft } from '@/lib/answer-drafts';
import type { Turn } from '@/lib/services/interview-assistant';

export const ANSWER_LIMIT = 10_000;
export const ANSWER_COUNTER_FROM = 9_000;

export type Answer = {
  text: string;
  /** The saved version the text was written against; 0 if nothing was saved. */
  baseVersion: number;
  /** The server's answer as last seen. A skip is saved with blank text. */
  saved: Turn | null;
  isSaving: boolean;
  error: string;
  /** Set when the server holds a different answer and the student has to choose. */
  conflict: { current: Turn | null } | null;
};

export const emptyAnswer: Answer = { text: '', baseVersion: 0, saved: null, isSaving: false, error: '', conflict: null };

export type AnswerStatus = 'conflict' | 'saving' | 'failed' | 'unsaved' | 'saved' | 'skipped' | 'empty';

/** Characters as the API counts them: code points, after trimming. */
export function answerLength(text: string) {
  return Array.from(text.trim()).length;
}

/** Blank text never counts: it must not replace a saved answer. */
export function isUnsaved(answer: Answer) {
  const text = answer.text.trim();
  return !answer.saved?.follow_up && text !== '' && text !== answer.saved?.answer_text;
}

/** Text recoverable into a reply once another tab has locked the main answer. */
export function lockedDraftText(answer: Answer) {
  const text = answer.text.trim();
  return text && text !== answer.saved?.answer_text && openFollowUp(answer.saved) ? answer.text : '';
}

export function getAnswerStatus(answer: Answer): AnswerStatus {
  if (answer.conflict) return 'conflict';
  if (answer.isSaving) return 'saving';
  if (answer.error) return 'failed';
  if (isUnsaved(answer)) return 'unsaved';
  if (!answer.saved) return 'empty';
  return answer.saved.answer_text ? 'saved' : 'skipped';
}

export function restoreAnswer(saved: Turn | null, draft: Draft | null): Answer {
  const savedAnswer = {
    ...emptyAnswer,
    saved,
    text: saved?.answer_text ?? '',
    baseVersion: saved?.answer_version ?? 0,
  };

  if (!draft) return savedAnswer;
  const restored = { ...savedAnswer, text: draft.text, baseVersion: draft.baseVersion };
  return isUnsaved(restored) || lockedDraftText(restored) ? restored : savedAnswer;
}

/** A save worked. Text typed while it was in flight stays, now based on the new version. */
export function applySaved(answer: Answer, turn: Turn): Answer {
  if (turn.follow_up) return restoreAnswer(turn, { text: answer.text, baseVersion: answer.baseVersion });
  if (answer.saved?.follow_up) return restoreAnswer(turn, null);
  return { ...answer, saved: turn, baseVersion: turn.answer_version, isSaving: false, error: '', conflict: null };
}

/**
 * The server holds a different answer. With text of their own the student chooses, and the
 * old base version stays so nothing is overwritten first. With none, show the server's.
 */
export function applyConflict(answer: Answer, current: Turn | null): Answer {
  if (current?.follow_up) return applySaved(answer, current);
  const next = { ...answer, saved: current, isSaving: false, error: '' };
  if (isUnsaved(next)) return { ...next, conflict: { current } };
  return takeSavedAnswer(next);
}

export function takeSavedAnswer(answer: Answer): Answer {
  return restoreAnswer(answer.saved, null);
}

export function needsEvaluation(turn: Turn) {
  return !openFollowUp(turn) && (turn.evaluation_status === 'pending' || turn.evaluation_status === 'failed');
}

export function openFollowUp(turn: Turn | null) {
  return turn?.follow_up?.reply_text === null ? turn.follow_up : null;
}

/** Resume the first question with a missing main answer or an open follow-up. */
export function firstOpenQuestion(answers: Answer[]) {
  const index = answers.findIndex((answer) => !answer.saved || openFollowUp(answer.saved));
  return index === -1 ? Math.max(answers.length - 1, 0) : index;
}

/** The API refuses to skip ahead, so only saved questions and the next one can open. */
export function canOpenQuestion(answers: Answer[], index: number) {
  const firstUnanswered = answers.findIndex((answer) => !answer.saved);
  return index >= 0 && index < answers.length && (Boolean(answers[index].saved) || index === firstUnanswered);
}

export type UnsavedText = { index: number; text: string };

/**
 * Text that finishing would lose: unsaved boxes other than the current one (which is sent
 * with the request), and stored drafts that differ from the box, such as another tab's.
 */
export function unsavedAtFinish(answers: Answer[], drafts: (Draft | null)[], currentIndex: number): UnsavedText[] {
  return answers.flatMap((answer, index) => {
    const found: UnsavedText[] = [];
    if (index !== currentIndex && isUnsaved(answer)) found.push({ index, text: answer.text.trim() });

    const draft = drafts[index];
    if (draft && isUnsaved({ ...answer, text: draft.text }) && draft.text.trim() !== answer.text.trim()) {
      found.push({ index, text: draft.text.trim() });
    }

    return found;
  });
}

export function hasUnshown(shown: UnsavedText[], found: UnsavedText[]) {
  return found.some((item) => !shown.some((seen) => seen.index === item.index && seen.text === item.text));
}

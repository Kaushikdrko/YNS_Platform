import { useRef, useState } from 'react';

import type { InterviewAnswers } from '@/hooks/use-interview-answers';
import { readDraft, replaceDraft, writeDraft, type Draft } from '@/lib/answer-drafts';
import { ANSWER_LIMIT, answerLength, needsEvaluation, openFollowUp } from '@/lib/interview-answers';
import {
  AssistantError,
  decideFollowUp,
  evaluateTurn,
  saveFollowUpReply,
  type Turn,
} from '@/lib/services/interview-assistant';

type Activity = 'saving' | 'thinking' | 'replying';
type Options = {
  sessionId: string | null;
  index: number;
  answers: InterviewAnswers;
  advance: (transition: string | null) => void;
};

/** Decides and closes a single exchange after the main answer has been saved. */
export function useInterviewFollowUp({ sessionId, index, answers, advance }: Options) {
  const [activity, setActivity] = useState<Activity | null>(null);
  const busyRef = useRef(false);
  const stoppedRef = useRef(false);
  const [local, setLocal] = useState<{ sessionId: string; index: number; draft: Draft } | null>(null);
  const [notice, setNotice] = useState<{ index: number; text: string; unsent?: string } | null>(null);
  const turn = answers.all[index]?.saved ?? null;
  const followUp = turn?.follow_up ?? null;
  const open = openFollowUp(turn);
  const draft = local?.sessionId === sessionId && local?.index === index
    ? local.draft
    : sessionId && open ? readDraft(sessionId, index, 'reply') : null;

  const change = (text: string) => {
    if (!sessionId || !turn || !open || busyRef.current || stoppedRef.current) return;
    const next = { text, baseVersion: draft?.baseVersion ?? turn.answer_version };
    setLocal({ sessionId, index, draft: next });
    setNotice(null);
    if (text.trim()) writeDraft(sessionId, index, next, 'reply');
    else replaceDraft(sessionId, index, draft ?? undefined, null, 'reply');
  };

  const run = async (phase: Activity, action: (id: string) => Promise<void>) => {
    if (!sessionId || busyRef.current || stoppedRef.current) return;
    busyRef.current = true;
    setActivity(phase);
    setNotice(null);
    try {
      await action(sessionId);
    } finally {
      busyRef.current = false;
      setActivity(null);
    }
  };

  const moveOn = (id: string, saved: Turn, transition: string | null) => {
    if (stoppedRef.current) return;
    // In queue mode this endpoint just reads the turn. Scoring never holds up the student.
    if (needsEvaluation(saved)) void evaluateTurn(id, index).catch(() => {});
    advance(transition);
  };

  const submitMain = (save: () => Promise<Turn | null>) => run('saving', async (id) => {
    const saved = await save();
    if (!saved || stoppedRef.current) return;

    if (saved.answer_text.trim() && !saved.follow_up) setActivity('thinking');
    // Edited answers also go through the server's decision, which starts queue scoring.
    const decision = await decideFollowUp(id, index, saved.answer_version);
    if (stoppedRef.current) return;
    const decided = decision?.turn ?? saved;
    if (!decided.follow_up && decided.answer_version > saved.answer_version && decided.answer_text !== saved.answer_text) {
      answers.conflictWith(index, decided);
      return;
    }
    if (decision?.turn) answers.acceptTurn(index, decided);
    if (!openFollowUp(decided)) moveOn(id, decided, decision?.transition ?? null);
  });

  const reply = (skip: boolean) => {
    const text = skip ? '' : draft?.text.trim() ?? '';
    if (!turn || !open || (!skip && (!text || answerLength(text) > ANSWER_LIMIT))) return;

    return run('replying', async (id) => {
      try {
        const saved = await saveFollowUpReply(id, index, text, draft?.baseVersion ?? turn.answer_version);
        if (stoppedRef.current) return;
        answers.acceptTurn(index, saved);
        replaceDraft(id, index, draft ?? undefined, null, 'reply');
        setLocal(null);
        moveOn(id, saved, null);
      } catch (error) {
        if (stoppedRef.current) return;
        if (error instanceof AssistantError && error.code === 'follow_up_not_found') {
          const closed = { ...turn, follow_up: null };
          answers.acceptTurn(index, closed);
          replaceDraft(id, index, draft ?? undefined, null, 'reply');
          setLocal(null);
          moveOn(id, closed, null);
        } else if (error instanceof AssistantError && (error.code === 'follow_up_answered' || error.code === 'answer_conflict')) {
          const conflictTurn = error.details.current as Turn | undefined;
          if (conflictTurn) answers.acceptTurn(index, conflictTurn);
          const current = conflictTurn ?? await answers.refreshTurn(index);
          if (stoppedRef.current) return;
          if (current) {
            if (current.follow_up && !openFollowUp(current)) {
              setNotice({ index, text: 'This follow-up was already completed in another tab.', unsent: draft?.text });
              return;
            }
            if (draft) {
              const next = { ...draft, baseVersion: current.answer_version };
              replaceDraft(id, index, draft, next, 'reply');
              setLocal({ sessionId: id, index, draft: next });
            }
          }
          setNotice({ index, text: 'The saved answer changed. Your reply is still here. Try again.' });
        } else if (error instanceof AssistantError && error.code === 'session_not_in_progress') {
          answers.handleRefusal(index, error);
        } else {
          setNotice({
            index,
            text: error instanceof AssistantError && error.code === 'answer_too_long'
              ? `Shorten your reply to ${ANSWER_LIMIT.toLocaleString('en-US')} characters.`
              : 'Your reply could not be saved. Please try again.',
          });
        }
      }
    });
  };

  return {
    followUp,
    open,
    activity,
    isBusy: activity !== null,
    value: draft?.text ?? '',
    notice: notice?.index === index ? notice : null,
    change,
    submitMain,
    reply,
    stop: () => { stoppedRef.current = true; },
  };
}

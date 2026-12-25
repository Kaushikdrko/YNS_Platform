import { useRef, useState } from 'react';
import { useRouter } from 'next/navigation';

import type { InterviewAnswers } from '@/hooks/use-interview-answers';
import { clearSessionDrafts } from '@/lib/answer-drafts';
import {
  ANSWER_LIMIT,
  answerLength,
  hasUnshown,
  isUnsaved,
  unsavedAtFinish,
  type UnsavedText,
} from '@/lib/interview-answers';
import { feedbackPath } from '@/lib/practice-session';
import { finishSession } from '@/lib/services/interview-assistant';

type Options = {
  sessionId: string | null;
  answers: InterviewAnswers;
  currentIndex: number;
  cancelTranscription: () => Promise<void>;
  isVoiceActive: boolean;
};

/** The dialog behind "Finish interview" and "End Session". */
export function useInterviewFinish({ sessionId, answers, currentIndex, cancelTranscription, isVoiceActive }: Options) {
  const router = useRouter();
  const [reason, setReason] = useState<'finish' | 'end' | null>(null);
  const [error, setError] = useState('');
  const [isCompleting, setIsCompleting] = useState(false);
  const inFlightRef = useRef(false);
  const isSaving = answers.all.some((answer) => answer.isSaving);

  // The unsaved text the dialog has warned about.
  const [warnings, setWarnings] = useState<UnsavedText[]>([]);
  const findUnsaved = () => unsavedAtFinish(answers.latest(), answers.storedDrafts(), currentIndex);

  const open = (nextReason: 'finish' | 'end') => {
    setError('');
    setWarnings(findUnsaved());
    setReason(nextReason);
  };

  const close = () => setReason(null);

  const confirm = async () => {
    if (inFlightRef.current || isSaving || isVoiceActive) return;

    // Another tab may have written a draft since the dialog opened.
    const found = findUnsaved();
    setWarnings(found);
    if (hasUnshown(warnings, found)) return;

    const current = answers.latest()[currentIndex];
    const unsaved = current && isUnsaved(current);

    if (!sessionId) {
      setError('These answers are not being saved, so there is no feedback for this interview.');
      return;
    }

    if (unsaved && answerLength(current.text) > ANSWER_LIMIT) {
      setError(`This answer is over ${ANSWER_LIMIT.toLocaleString('en-US')} characters. Go back and shorten it.`);
      return;
    }

    try {
      inFlightRef.current = true;
      setIsCompleting(true);
      answers.setLocked(true);
      setError('');
      await cancelTranscription();
      await finishSession(
        sessionId,
        unsaved
          ? { turn_index: currentIndex, answer_text: current.text.trim(), base_version: current.baseVersion }
          : null,
      );
      clearSessionDrafts(sessionId);
      router.push(feedbackPath(sessionId));
    } catch (finishError) {
      inFlightRef.current = false;
      setIsCompleting(false);
      answers.setLocked(false);
      // A conflict is settled on the question itself, so the dialog gets out of the way.
      if (answers.handleRefusal(currentIndex, finishError) && answers.latest()[currentIndex].conflict) {
        close();
        return;
      }
      setError(finishError instanceof Error ? finishError.message : 'Unable to finish your interview. Please try again.');
    }
  };

  return {
    reason,
    error,
    isCompleting,
    isBlocked: isSaving || isVoiceActive,
    unsavedQuestions: Array.from(new Set(warnings.map((warning) => warning.index))),
    open,
    close,
    confirm,
  };
}

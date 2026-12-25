import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { useInterviewAnswers } from '@/hooks/use-interview-answers';
import { useInterviewFinish } from '@/hooks/use-interview-finish';
import { useInterviewStart } from '@/hooks/use-interview-start';
import type { JobPosting } from '@/hooks/use-job-posting';
import { usePushToTalkTranscription } from '@/hooks/use-push-to-talk-transcription';
import { useSignOutDrafts } from '@/hooks/use-sign-out-drafts';
import {
  ANSWER_LIMIT,
  answerLength,
  canOpenQuestion,
  emptyAnswer,
  firstOpenQuestion,
  getAnswerStatus,
} from '@/lib/interview-answers';
import { questionsByMode } from '@/lib/practice-backup-questions';
import { getAssistantSessionType } from '@/lib/services/interview-assistant';
import type { PracticeMode } from '@/lib/practice-session';

type Options = {
  mode: PracticeMode;
  urlSessionId: string | null;
  jobPosting: JobPosting;
  onCreated: (sessionId: string) => void;
};

export function useInterviewSession(options: Options) {
  const { mode } = options;
  const start = useInterviewStart(options);
  const { interview, hasStarted, isResuming } = start;
  const sessionId = interview?.id ?? null;
  const fallbackQuestions = useMemo(() => questionsByMode[mode], [mode]);
  const questions = interview?.questions ?? fallbackQuestions;
  const answers = useInterviewAnswers(interview, questions.length);

  // null until the student moves, so a resumed interview opens at the first open question.
  const [chosenIndex, setChosenIndex] = useState<number | null>(null);
  const [openedSessionId, setOpenedSessionId] = useState<string | null>(null);
  if (openedSessionId !== sessionId) {
    setOpenedSessionId(sessionId);
    setChosenIndex(sessionId ? firstOpenQuestion(answers.all) : 0);
  }
  const index = Math.min(chosenIndex ?? 0, questions.length - 1);
  const indexRef = useRef(index);
  indexRef.current = index;

  const { appendText } = answers;
  const appendTranscript = useCallback(
    (transcript: string) => appendText(indexRef.current, transcript),
    [appendText],
  );
  const voice = usePushToTalkTranscription({ sessionId, onTranscript: appendTranscript });
  const isVoiceActive = voice.isRecording || voice.isBusy;

  useSignOutDrafts(() => {
    answers.stopDrafts();
    void voice.cancel();
  });

  const finish = useInterviewFinish({
    sessionId,
    answers,
    currentIndex: index,
    cancelTranscription: voice.cancel,
    isVoiceActive,
  });

  const isPreparing =
    getAssistantSessionType(mode) !== null && !interview && (isResuming || !start.error);
  const [timeSeconds, setTimeSeconds] = useState(0);

  useEffect(() => {
    if (!hasStarted || isPreparing) return;

    const intervalId = window.setInterval(() => setTimeSeconds((seconds) => seconds + 1), 1000);

    return () => window.clearInterval(intervalId);
  }, [hasStarted, isPreparing]);

  const answer = answers.all[index] ?? emptyAnswer;
  const status = getAnswerStatus(answer);
  const length = answerLength(answer.text);
  const isLast = index === questions.length - 1;
  const isBusy = finish.isCompleting || isPreparing || isVoiceActive || answers.ended !== null;
  // Nothing left to send, so the main button moves on. Backup questions are never saved.
  const canMoveOn = sessionId ? status === 'saved' || status === 'skipped' : !isLast;
  const canSubmit =
    !isBusy &&
    !answer.isSaving &&
    !answer.conflict &&
    (canMoveOn || (Boolean(sessionId) && answer.text.trim() !== '' && length <= ANSWER_LIMIT));

  const goTo = (target: number) => {
    if (finish.isCompleting || isVoiceActive) return;
    if (sessionId && !canOpenQuestion(answers.latest(), target)) return;

    setChosenIndex(Math.max(0, Math.min(target, questions.length - 1)));
    void voice.cancel();
  };

  // From the finish dialog. It opens even a question only another tab had reached.
  const goBack = (target: number) => {
    finish.close();
    answers.restoreDraft(target);
    setChosenIndex(target);
    void voice.cancel();
  };

  // Stops a double click on Submit from also pressing the button that replaces it.
  const justActedRef = useRef(false);
  const holdClicks = () => {
    justActedRef.current = true;
    window.setTimeout(() => {
      justActedRef.current = false;
    }, 250);
  };

  const submit = async () => {
    if (justActedRef.current || !canSubmit) return;

    holdClicks();
    if (canMoveOn) {
      if (isLast) finish.open('finish');
      else goTo(index + 1);
      return;
    }

    if (await answers.save(index, answer.text)) holdClicks();
  };

  const skip = async () => {
    if (justActedRef.current || isBusy || answer.isSaving || answer.saved) return;

    holdClicks();
    if (sessionId && !(await answers.save(index, ''))) return;
    // The student may have gone elsewhere while the skip was saving.
    if (indexRef.current === index && !isLast) {
      setChosenIndex(index + 1);
      void voice.cancel();
    }
  };

  const toggleRecording = () => {
    if (voice.isRecording) void voice.stopRecording();
    else if (voice.isBusy) void voice.cancel();
    else void voice.startRecording();
  };

  return {
    session: {
      id: sessionId,
      error: start.error,
      ended: answers.ended,
      timeSeconds,
      hasStarted,
      isResuming,
      isAbandoned: start.isAbandoned,
      isPreparingInterview: isPreparing,
      isCompleting: finish.isCompleting,
      isResumeBlocked: mode === 'resume' && !isResuming && Boolean(start.error) && !interview,
    },
    question: {
      text: questions[index].question,
      number: index + 1,
      total: questions.length,
      isLast,
      canOpen: (target: number) => !sessionId || canOpenQuestion(answers.all, target),
      statusOf: (target: number) => getAnswerStatus(answers.all[target] ?? emptyAnswer),
      goTo,
    },
    answer: {
      value: answer.text,
      length,
      status,
      error: answer.error,
      conflict: answer.conflict,
      canSubmit,
      canMoveOn,
      canSkip: !answer.saved,
      change: (value: string) => answers.changeText(index, value),
      keepMine: () => answers.keepMine(index),
      takeSaved: () => answers.takeSaved(index),
    },
    voice: {
      phase: voice.phase,
      elapsedSeconds: voice.elapsedSeconds,
      maxRecordingSeconds: voice.maxRecordingSeconds,
      error: voice.error,
      isRecording: voice.isRecording,
      isBusy: voice.isBusy,
      isActive: isVoiceActive,
      toggle: toggleRecording,
    },
    finish: { ...finish, goBack },
    start: start.start,
    submit,
    skip,
    retry: start.retry,
  };
}

export type Interview = ReturnType<typeof useInterviewSession>;

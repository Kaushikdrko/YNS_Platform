import { useCallback, useEffect, useRef, useState } from 'react';

import { useInterviewAnswers } from '@/hooks/use-interview-answers';
import { useInterviewFinish } from '@/hooks/use-interview-finish';
import { useInterviewFollowUp } from '@/hooks/use-interview-follow-up';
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
  lockedDraftText,
} from '@/lib/interview-answers';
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
  // Empty until the interview exists, so no question that isn't saved is ever shown.
  const questions = interview?.questions ?? [];
  const answers = useInterviewAnswers(interview);

  // null until the student moves, so a resumed interview opens at the first open question.
  const [chosenIndex, setChosenIndex] = useState<number | null>(null);
  const [openedSessionId, setOpenedSessionId] = useState<string | null>(null);
  if (openedSessionId !== sessionId) {
    setOpenedSessionId(sessionId);
    setChosenIndex(sessionId ? firstOpenQuestion(answers.all) : 0);
  }
  const index = Math.max(0, Math.min(chosenIndex ?? 0, questions.length - 1));
  const [transition, setTransition] = useState<string | null>(null);
  const [focusAnswerIndex, setFocusAnswerIndex] = useState<number | null>(null);
  const isLast = index === questions.length - 1;
  const transcriptTarget = useRef<(transcript: string) => void>(() => {});
  const appendTranscript = useCallback((transcript: string) => transcriptTarget.current(transcript), []);
  const voice = usePushToTalkTranscription({ sessionId, onTranscript: appendTranscript });
  const isVoiceActive = voice.isRecording || voice.isBusy;

  function advance(link: string | null): void {
    setTransition(isLast ? null : link);
    setFocusAnswerIndex(isLast ? null : index + 1);
    if (isLast) finish.open('finish');
    else setChosenIndex(index + 1);
    void voice.cancel();
  }

  const followUp = useInterviewFollowUp({ sessionId, index, answers, advance });
  transcriptTarget.current = (transcript) => {
    if (followUp.open) {
      followUp.change(`${followUp.value.trimEnd()}${followUp.value.trim() ? ' ' : ''}${transcript}`);
    } else {
      answers.appendText(index, transcript);
    }
  };

  useSignOutDrafts(() => {
    answers.stopDrafts();
    followUp.stop();
    void voice.cancel();
  });

  const finish = useInterviewFinish({
    sessionId,
    answers,
    currentIndex: index,
    cancelTranscription: voice.cancel,
    isVoiceActive,
    isExchangeBusy: followUp.isBusy,
  });

  const isPreparing = !interview && (isResuming || !start.error);
  const [timeSeconds, setTimeSeconds] = useState(0);

  useEffect(() => {
    if (!interview) return;

    const intervalId = window.setInterval(() => setTimeSeconds((seconds) => seconds + 1), 1000);

    return () => window.clearInterval(intervalId);
  }, [interview]);

  const answer = answers.all[index] ?? emptyAnswer;
  const status = getAnswerStatus(answer);
  const length = answerLength(answer.text);
  const isBusy = finish.isCompleting || isPreparing || isVoiceActive || answers.ended !== null || followUp.isBusy;
  // Nothing left to send, so the main button moves on.
  const canMoveOn = !followUp.open && (status === 'saved' || status === 'skipped');
  const canSubmit =
    !isBusy && !followUp.open &&
    !answer.isSaving &&
    !answer.conflict &&
    (canMoveOn || (answer.text.trim() !== '' && length <= ANSWER_LIMIT));

  const goTo = (target: number) => {
    if (finish.isCompleting || isVoiceActive || followUp.isBusy) return;
    if (!canOpenQuestion(answers.latest(), target)) return;

    setChosenIndex(Math.max(0, Math.min(target, questions.length - 1)));
    setTransition(null);
    setFocusAnswerIndex(null);
    void voice.cancel();
  };

  // From the finish dialog. It opens even a question only another tab had reached.
  const goBack = (target: number) => {
    finish.close();
    answers.restoreDraft(target);
    setChosenIndex(target);
    setTransition(null);
    setFocusAnswerIndex(null);
    void voice.cancel();
  };

  // Stops a double click on Submit from also pressing the button that replaces it.
  const clickTimer = useRef<number | null>(null);
  const holdClicks = () => {
    if (clickTimer.current !== null) window.clearTimeout(clickTimer.current);
    clickTimer.current = window.setTimeout(() => {
      clickTimer.current = null;
    }, 250);
  };

  const submit = async () => {
    if (clickTimer.current !== null || !canSubmit) return;

    holdClicks();
    if (canMoveOn) {
      if (isLast) finish.open('finish');
      else goTo(index + 1);
      return;
    }

    void voice.cancel();
    await followUp.submitMain(() => answers.save(index, answer.text));
    holdClicks();
  };

  const skip = async () => {
    if (clickTimer.current !== null || isBusy || answer.isSaving || answer.saved) return;

    holdClicks();
    await followUp.submitMain(() => answers.save(index, ''));
    holdClicks();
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
      dailyLimitMessage: start.dailyLimitMessage,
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
      text: questions[index]?.question ?? '',
      transition,
      focusAnswer: focusAnswerIndex === index,
      number: index + 1,
      total: questions.length,
      isLast,
      canOpen: (target: number) => !followUp.isBusy && canOpenQuestion(answers.all, target),
      statusOf: (target: number) => getAnswerStatus(answers.all[target] ?? emptyAnswer),
      goTo,
    },
    answer: {
      value: answer.saved?.follow_up ? answer.saved.answer_text : answer.text,
      lockedDraft: lockedDraftText(answer),
      length,
      status,
      error: answer.error,
      conflict: answer.conflict,
      canSubmit,
      canMoveOn,
      canSkip: !answer.saved,
      change: (value: string) => answers.changeText(index, value),
      keepMine: () => {
        if (isBusy) return;
        void voice.cancel();
        void followUp.submitMain(() => answers.keepMine(index));
      },
      takeSaved: () => answers.takeSaved(index),
    },
    exchange: {
      followUp: followUp.followUp,
      open: followUp.open,
      activity: followUp.activity,
      isBusy: followUp.isBusy,
      value: followUp.value,
      notice: followUp.notice,
      change: followUp.change,
      canReply: !isBusy && Boolean(followUp.value.trim()) && answerLength(followUp.value) <= ANSWER_LIMIT,
      canSkipReply: !isBusy,
      sendReply: async (skipReply: boolean) => {
        if (clickTimer.current !== null || isBusy) return;
        holdClicks();
        await followUp.reply(skipReply);
        holdClicks();
      },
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

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';

import type { JobPosting } from '@/hooks/use-job-posting';
import { usePushToTalkTranscription } from '@/hooks/use-push-to-talk-transcription';
import { questionsByMode } from '@/lib/practice-backup-questions';
import {
  getEvaluationFeedback,
  mapPlannedQuestion,
  upsertSubmittedAnswer,
  type AnswerFeedback,
  type InterviewQuestion,
  type PracticeMode,
  type SubmittedAnswer,
} from '@/lib/practice-session';
import {
  createAssistantSession,
  getAssistantSessionType,
  submitAssistantTurn,
  updateAssistantSessionStatus,
} from '@/lib/services/interview-assistant';

export function useInterviewSession(selectedMode: PracticeMode, jobPosting: JobPosting) {
  const router = useRouter();
  const { behavioralStyle, selectedPostingId, setJobPostingError, savePosting } = jobPosting;
  const assistantSessionType = getAssistantSessionType(selectedMode);
  const isAssistantMode = assistantSessionType !== null;
  const fallbackQuestions = useMemo(() => questionsByMode[selectedMode], [selectedMode]);

  const [assistantSessionId, setAssistantSessionId] = useState<string | null>(null);
  const [assistantQuestions, setAssistantQuestions] = useState<InterviewQuestion[]>([]);
  const [assistantError, setAssistantError] = useState('');
  const [assistantRestartKey, setAssistantRestartKey] = useState(0);
  const [isPreparingAssistant, setIsPreparingAssistant] = useState(false);
  const [isSubmittingAnswer, setIsSubmittingAnswer] = useState(false);
  const [currentQuestionIndex, setCurrentQuestionIndex] = useState(0);
  const [answer, setAnswer] = useState('');
  const [submittedAnswers, setSubmittedAnswers] = useState<SubmittedAnswer[]>([]);
  const [isSubmitted, setIsSubmitted] = useState(false);
  const [sessionTimeSeconds, setSessionTimeSeconds] = useState(0);
  const [questionTimeSeconds, setQuestionTimeSeconds] = useState(0);
  const [isCompletingSession, setIsCompletingSession] = useState(false);
  const [completionError, setCompletionError] = useState('');
  const [showEndSessionModal, setShowEndSessionModal] = useState(false);
  const [startedSessionMode, setStartedSessionMode] = useState<PracticeMode | null>(selectedMode !== 'job_posting' && selectedMode !== 'behavioral' ? selectedMode : null);
  const hasStartedSession = startedSessionMode === selectedMode;

  const answerActionInFlightRef = useRef(false);
  const completionInFlightRef = useRef(false);

  const appendTranscript = useCallback((transcript: string) => {
    setAnswer((currentAnswer) =>
      `${currentAnswer}${currentAnswer.trim() ? ' ' : ''}${transcript}`.trimStart(),
    );
    setIsSubmitted(false);
  }, []);

  const {
    phase: transcriptionPhase,
    elapsedSeconds: recordingElapsedSeconds,
    maxRecordingSeconds,
    error: transcriptionError,
    isRecording,
    isBusy: isTranscriptionBusy,
    startRecording,
    stopRecording,
    cancel: cancelTranscription,
  } = usePushToTalkTranscription({
    sessionId: assistantSessionId,
    onTranscript: appendTranscript,
  });

  const isPreparingInterview = isAssistantMode && assistantQuestions.length === 0 && !assistantError;
  const questions = assistantQuestions.length > 0 ? assistantQuestions : fallbackQuestions;
  const currentQuestion = questions[currentQuestionIndex];
  const isResumeSessionBlocked = selectedMode === 'resume' && Boolean(assistantError) && assistantQuestions.length === 0 && !isPreparingInterview;
  const questionNumber = currentQuestionIndex + 1;
  const isLastQuestion = currentQuestionIndex === questions.length - 1;
  const isVoiceActive = isRecording || isTranscriptionBusy;
  const canSubmit =
    !isCompletingSession &&
    !isSubmittingAnswer &&
    !isPreparingInterview &&
    !isVoiceActive &&
    (answer.trim().length > 0 || isSubmitted);

  useEffect(() => {
    if (!hasStartedSession || isPreparingInterview) return;

    const intervalId = window.setInterval(() => {
      setSessionTimeSeconds((seconds) => seconds + 1);
      setQuestionTimeSeconds((seconds) => seconds + 1);
    }, 1000);

    return () => window.clearInterval(intervalId);
  }, [hasStartedSession, isPreparingInterview]);

  useEffect(() => {
    setCurrentQuestionIndex(0);
    setAnswer('');
    setSubmittedAnswers([]);
    setIsSubmitted(false);
    setSessionTimeSeconds(0);
    setQuestionTimeSeconds(0);
    setAssistantSessionId(null);
    setAssistantQuestions([]);
    setAssistantError('');
    setIsPreparingAssistant(false);
    setIsSubmittingAnswer(false);
    setStartedSessionMode(selectedMode !== 'job_posting' && selectedMode !== 'behavioral' ? selectedMode : null);
    setShowEndSessionModal(false);
  }, [selectedMode, assistantRestartKey]);

  useEffect(() => {
    if (!assistantSessionType || !hasStartedSession) {
      return;
    }

    const sessionType = assistantSessionType;
    let isMounted = true;

    async function prepareAssistantSession() {
      try {
        setIsPreparingAssistant(true);
        setAssistantError('');

        const assistantSession = await createAssistantSession(sessionType, {
          use_job_posting: selectedMode !== 'behavioral' || behavioralStyle === 'job',
          job_posting_id: selectedPostingId,
        });

        if (!isMounted) return;

        const plannedQuestions = assistantSession.session_plan.questions.map((question) => mapPlannedQuestion(question, selectedMode));

        if (plannedQuestions.length === 0) {
          throw new Error('AI did not return any questions. Please try starting the interview again.');
        }

        setAssistantSessionId(assistantSession.session_id);
        setAssistantQuestions(plannedQuestions);
        setCurrentQuestionIndex(0);
        setSessionTimeSeconds(0);
        setQuestionTimeSeconds(0);
      } catch (error) {
        if (isMounted) {
          setAssistantSessionId(null);
          setAssistantQuestions([]);
          const message = error instanceof Error ? error.message : 'Unable to prepare your interview. Please try again.';
          setAssistantError(message);
          if (selectedMode === 'behavioral' || selectedMode === 'job_posting') {
            setJobPostingError(message);
            setStartedSessionMode(null);
          }
        }
      } finally {
        if (isMounted) {
          setIsPreparingAssistant(false);
        }
      }
    }

    prepareAssistantSession();

    return () => {
      isMounted = false;
    };
  }, [assistantSessionType, selectedMode, hasStartedSession, behavioralStyle, selectedPostingId, assistantRestartKey, setJobPostingError]);

  const createSubmittedAnswer = (value: string, feedback?: AnswerFeedback): SubmittedAnswer => ({
      questionId: currentQuestion.id,
      questionNumber,
      question: currentQuestion.question,
      answer: value.trim(),
      timeSpentSeconds: questionTimeSeconds,
      submittedAt: new Date().toISOString(),
      ...feedback,
  });

  const saveCurrentAnswer = (value: string, feedback?: AnswerFeedback) => {
    const submittedAnswer = createSubmittedAnswer(value, feedback);

    setSubmittedAnswers((answers) => upsertSubmittedAnswer(answers, submittedAnswer));

    return submittedAnswer;
  };

  const completeSession = async () => {
    if (completionInFlightRef.current) return;

    try {
      completionInFlightRef.current = true;
      setIsCompletingSession(true);
      setCompletionError('');
      await cancelTranscription();

      if (!assistantSessionId) {
        throw new Error('Backend feedback is not available for this interview mode yet.');
      }

      await updateAssistantSessionStatus(assistantSessionId, 'completed');
      router.push(`/practice/session/${assistantSessionId}/feedback`);
    } catch (error) {
      completionInFlightRef.current = false;
      answerActionInFlightRef.current = false;
      setCompletionError(error instanceof Error ? error.message : 'Unable to generate interview feedback.');
      setIsCompletingSession(false);
    }
  };

  const goToNextQuestion = () => {
    if (isLastQuestion) {
      void completeSession();
      return;
    }

    setCurrentQuestionIndex((index) => index + 1);
    setAnswer('');
    setIsSubmitted(false);
    setQuestionTimeSeconds(0);
    void cancelTranscription();
  };

  const handleSubmitAnswer = async () => {
    if (answerActionInFlightRef.current || isCompletingSession || isPreparingInterview || isVoiceActive) return;

    if (!isSubmitted) {
      if (!answer.trim()) return;

      answerActionInFlightRef.current = true;
      let didSaveAnswer = false;
      try {
        setIsSubmittingAnswer(true);
        setAssistantError('');

        let feedback: AnswerFeedback | undefined;

        if (assistantSessionId) {
          const turn = await submitAssistantTurn(assistantSessionId, currentQuestionIndex, answer.trim());
          if (turn.evaluation) {
            feedback = getEvaluationFeedback(turn.evaluation);
          }
        }

        saveCurrentAnswer(answer, feedback);
        setIsSubmitted(true);
        didSaveAnswer = true;
      } catch (error) {
        setAssistantError(error instanceof Error ? error.message : 'Unable to save your answer. Please try submitting again.');
      } finally {
        if (didSaveAnswer) {
          window.setTimeout(() => {
            answerActionInFlightRef.current = false;
          }, 250);
        } else {
          answerActionInFlightRef.current = false;
        }
        setIsSubmittingAnswer(false);
      }
      return;
    }

    answerActionInFlightRef.current = true;
    goToNextQuestion();
    window.setTimeout(() => {
      answerActionInFlightRef.current = false;
    }, 250);
  };

  const handleSkipQuestion = async () => {
    if (answerActionInFlightRef.current || isCompletingSession || isPreparingInterview || isVoiceActive) return;

    answerActionInFlightRef.current = true;
    if (!isSubmitted) {
      if (assistantSessionId) {
        try {
          setIsSubmittingAnswer(true);
          setAssistantError('');
          await submitAssistantTurn(assistantSessionId, currentQuestionIndex, '');
        } catch (error) {
          answerActionInFlightRef.current = false;
          setIsSubmittingAnswer(false);
          setAssistantError(error instanceof Error ? error.message : 'Unable to save this skipped question. Please try again.');
          return;
        } finally {
          setIsSubmittingAnswer(false);
        }
      }

      saveCurrentAnswer('');
    }

    if (isLastQuestion) {
      void completeSession();
      return;
    }

    goToNextQuestion();
    window.setTimeout(() => {
      answerActionInFlightRef.current = false;
    }, 250);
  };

  const handleRecordingAction = () => {
    if (isRecording) {
      void stopRecording();
      return;
    }

    if (isTranscriptionBusy) {
      void cancelTranscription();
      return;
    }

    void startRecording();
  };

  const handleConfirmEndSession = async () => {
    if (completionInFlightRef.current || answerActionInFlightRef.current || isVoiceActive) return;

    if (!isSubmitted && answer.trim()) {
      answerActionInFlightRef.current = true;
      try {
        setIsSubmittingAnswer(true);
        setAssistantError('');
        let feedback: AnswerFeedback | undefined;

        if (assistantSessionId) {
          const turn = await submitAssistantTurn(assistantSessionId, currentQuestionIndex, answer.trim());
          if (turn.evaluation) {
            feedback = getEvaluationFeedback(turn.evaluation);
          }
        }

        saveCurrentAnswer(answer, feedback);
      } catch (error) {
        setAssistantError(error instanceof Error ? error.message : 'Unable to save your answer. Please try again.');
        return;
      } finally {
        answerActionInFlightRef.current = false;
        setIsSubmittingAnswer(false);
      }
    }

    setShowEndSessionModal(false);
    void completeSession();
  };

  const resetPractice = () => {
    void cancelTranscription();
    setCurrentQuestionIndex(0);
    setAnswer('');
    setSubmittedAnswers([]);
    setIsSubmitted(false);
    setSessionTimeSeconds(0);
    setQuestionTimeSeconds(0);
    setIsCompletingSession(false);
    setCompletionError('');
    setAssistantSessionId(null);
    setAssistantQuestions([]);
    setAssistantError('');
    setIsPreparingAssistant(false);
    setIsSubmittingAnswer(false);
    setAssistantRestartKey((key) => key + 1);
    setStartedSessionMode(selectedMode !== 'job_posting' && selectedMode !== 'behavioral' ? selectedMode : null);
  };

  const startInterview = async () => {
    if (selectedMode === 'behavioral' && behavioralStyle === 'general') {
      setJobPostingError('');
      setAssistantError('');
      setStartedSessionMode(selectedMode);
      return;
    }

    await savePosting(() => {
      setCurrentQuestionIndex(0);
      setAnswer('');
      setSubmittedAnswers([]);
      setIsSubmitted(false);
      setSessionTimeSeconds(0);
      setQuestionTimeSeconds(0);
      setStartedSessionMode(selectedMode);
    });
  };

  const changeAnswer = (value: string) => {
    setAnswer(value);
    if (isSubmitted) {
      setIsSubmitted(false);
    }
  };

  return {
    session: {
      id: assistantSessionId,
      error: assistantError,
      completionError,
      timeSeconds: sessionTimeSeconds,
      hasStarted: hasStartedSession,
      isPreparingAssistant,
      isPreparingInterview,
      isSubmittingAnswer,
      isCompleting: isCompletingSession,
      isResumeBlocked: isResumeSessionBlocked,
    },
    question: {
      text: currentQuestion.question,
      number: questionNumber,
      total: questions.length,
      isLast: isLastQuestion,
    },
    answer: { value: answer, isSubmitted, canSubmit, change: changeAnswer },
    voice: {
      phase: transcriptionPhase,
      elapsedSeconds: recordingElapsedSeconds,
      maxRecordingSeconds,
      error: transcriptionError,
      isRecording,
      isBusy: isTranscriptionBusy,
      isActive: isVoiceActive,
      toggle: handleRecordingAction,
    },
    endDialog: {
      isOpen: showEndSessionModal,
      open: () => setShowEndSessionModal(true),
      close: () => setShowEndSessionModal(false),
      confirm: handleConfirmEndSession,
    },
    start: startInterview,
    submit: handleSubmitAnswer,
    skip: handleSkipQuestion,
    reset: resetPractice,
  };
}

export type Interview = ReturnType<typeof useInterviewSession>;

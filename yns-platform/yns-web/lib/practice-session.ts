import type { PlannedQuestion, TurnEvaluation } from '@/lib/services/interview-assistant';

export type PracticeMode = 'behavioral' | 'technical' | 'resume' | 'job_posting' | 'general';

export type InterviewQuestion = {
  id: string;
  mode: PracticeMode;
  question: string;
  intent?: string;
  rubricFocus?: string[];
};

export type SubmittedAnswer = {
  questionId: string;
  questionNumber: number;
  question: string;
  answer: string;
  timeSpentSeconds: number;
  submittedAt: string;
  aiFeedback?: string;
  score?: number;
  strengths?: string[];
  improvements?: string[];
};

export type AnswerFeedback = Pick<SubmittedAnswer, 'aiFeedback' | 'score' | 'strengths' | 'improvements'>;

export const modeLabels: Record<PracticeMode, string> = {
  behavioral: 'Behavioral Interview',
  technical: 'Technical Interview',
  resume: 'Resume-Based Questions',
  job_posting: 'Job Posting Interview',
  general: 'General Mock Interview',
};

export function getPracticeMode(value: string | null): PracticeMode {
  if (value === 'technical' || value === 'resume' || value === 'job_posting' || value === 'general') {
    return value;
  }

  return 'behavioral';
}

export function formatTime(totalSeconds: number) {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;

  return `${minutes}:${seconds.toString().padStart(2, '0')}`;
}

export function countWords(value: string) {
  return value.trim().split(/\s+/).filter(Boolean).length;
}

export function upsertSubmittedAnswer(answers: SubmittedAnswer[], submittedAnswer: SubmittedAnswer) {
  const existingIndex = answers.findIndex((item) => item.questionId === submittedAnswer.questionId);

  if (existingIndex === -1) {
    return [...answers, submittedAnswer];
  }

  return answers.map((item, index) => (index === existingIndex ? submittedAnswer : item));
}

export function mapPlannedQuestion(question: PlannedQuestion, mode: PracticeMode): InterviewQuestion {
  return {
    id: question.id,
    mode,
    question: question.text,
    intent: question.intent,
    rubricFocus: question.rubric_focus,
  };
}

export function getEvaluationFeedback(evaluation: TurnEvaluation): AnswerFeedback {
  const dimensionFeedback = evaluation.dimensions.map((dimension) => `${dimension.name}: ${dimension.rationale}`);

  return {
    aiFeedback: [`Overall score: ${evaluation.overall}/5.`, ...dimensionFeedback].join(' '),
    score: Math.round((evaluation.overall / 5) * 100),
    strengths: evaluation.notable_strengths,
    improvements: evaluation.notable_gaps,
  };
}

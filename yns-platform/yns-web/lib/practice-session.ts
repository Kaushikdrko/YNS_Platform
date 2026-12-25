import type { PlannedQuestion } from '@/lib/services/interview-assistant';

export type PracticeMode = 'behavioral' | 'technical' | 'resume' | 'job_posting' | 'general';

export type InterviewQuestion = {
  id: string;
  mode: PracticeMode;
  question: string;
  intent?: string;
  rubricFocus?: string[];
};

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

// A general interview is saved as "mixed".
export function modeForSessionType(sessionType: string): PracticeMode {
  return sessionType === 'mixed' ? 'general' : getPracticeMode(sessionType);
}

export function sessionPath(mode: PracticeMode, sessionId?: string) {
  return `/practice/session?mode=${mode}${sessionId ? `&session=${encodeURIComponent(sessionId)}` : ''}`;
}

export function feedbackPath(sessionId: string) {
  return `/practice/session/${sessionId}/feedback`;
}

// A short stand-in for long text, so the text itself isn't kept in storage.
export function fingerprint(value: string) {
  let hash = 0;
  for (let index = 0; index < value.length; index += 1) {
    hash = (Math.imul(hash, 31) + value.charCodeAt(index)) | 0;
  }
  return `${value.length}:${hash >>> 0}`;
}

export function formatTime(totalSeconds: number) {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;

  return `${minutes}:${seconds.toString().padStart(2, '0')}`;
}

const MAX_PRACTICE_SECONDS = 4 * 60 * 60;

/** Start to finish, or null past 4 hours: it was resumed, so the span isn't practice time. */
export function practiceSeconds(startedAt: string, endedAt: string) {
  const seconds = Math.round((new Date(endedAt).getTime() - new Date(startedAt).getTime()) / 1000);
  if (!Number.isFinite(seconds) || seconds <= 0) return 0;

  return seconds > MAX_PRACTICE_SECONDS ? null : seconds;
}

/** The plan's question count. Only saved questions have turns, so turns alone undercount. */
export function questionCount(plan: { questions: unknown[] }, savedTurns: number) {
  return plan.questions.length || savedTurns;
}

export function countWords(value: string) {
  return value.trim().split(/\s+/).filter(Boolean).length;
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

import { getFirebaseIdToken } from '@/lib/firebase/client';
import { API_BASE_URL } from '@/lib/utils/api-client';

export type AssistantSessionType = 'behavioral' | 'technical' | 'mixed' | 'resume' | 'job_posting';

export type PlannedQuestion = {
  id: string;
  category: 'behavioral' | 'technical' | 'values';
  difficulty: 'warmup' | 'core' | 'stretch';
  text: string;
  intent: string;
  rubric_focus: string[];
};

export type SessionPlan = {
  session_type: AssistantSessionType;
  questions: PlannedQuestion[];
  target_minutes: number;
};

export type EvaluationDimension = {
  name: string;
  score: number;
  rationale: string;
  quote?: string | null;
};

export type TurnEvaluation = {
  dimensions: EvaluationDimension[];
  overall: number;
  notable_strengths: string[];
  notable_gaps: string[];
};

export type CreateAssistantSessionResponse = {
  session_id: string;
  session_plan: SessionPlan;
};

export type EvaluationStatus = 'not_needed' | 'pending' | 'scored' | 'failed';

export type Turn = {
  turn_index: number;
  question: PlannedQuestion;
  answer_text: string;
  answer_version: number;
  evaluation_status: EvaluationStatus;
  evaluation: TurnEvaluation | null;
};

export type AnswerSubmission = {
  turn_index: number;
  answer_text: string;
  base_version: number;
};

export type CategoryScore = {
  category: 'behavioral' | 'technical' | 'values';
  score: number;
  notes: string;
};

export type SessionReport = {
  overall: number;
  category_breakdown: CategoryScore[];
  strengths: string[];
  growth_areas: string[];
  recommended_next_steps: string[];
};

export type GenerateReportResponse = {
  report: SessionReport;
  unscored_turns: number[];
};

export type SessionSummary = {
  session_id: string;
  session_type: string;
  status: string;
  created_at: string;
  completed_at: string | null;
  question_count: number;
  answered_count: number;
  average_rating: number | null;
  duration_minutes: number | null;
};

export type SessionListResponse = {
  sessions: SessionSummary[];
};

export type DashboardStatsResponse = {
  interviews_completed: number;
  questions_answered: number;
  average_feedback_score: number | null;
  practice_streak_days: number;
};

export type WeeklyProgressItem = {
  day: 'Mon' | 'Tue' | 'Wed' | 'Thu' | 'Fri' | 'Sat' | 'Sun';
  questions: number;
};

export type WeeklyProgressResponse = {
  items: WeeklyProgressItem[];
};

export type WeeklyGoalResponse = {
  target_sessions: number;
  completed_sessions: number;
  percent_complete: number;
  week_start: string;
  week_end: string;
};

export type FocusAreaResponse = {
  focus_area: string | null;
  detail: string;
  supporting_category: string | null;
  average_recent_score: number | null;
  report_count: number;
};

export type SessionDetailResponse = {
  session_id: string;
  session_type: AssistantSessionType;
  status: 'in_progress' | 'completed' | 'abandoned';
  started_at: string;
  created_at: string;
  completed_at: string | null;
  session_plan: SessionPlan;
  turns: Turn[];
};

export type InterviewFeedbackItem = {
  questionId: string;
  questionNumber: number;
  questionText: string;
  userAnswer: string;
  aiFeedback: string;
  score?: number;
  strengths: string[];
  improvements: string[];
};

export type InterviewFeedbackSession = {
  sessionId: string;
  mode: string;
  title: string;
  completedAt: string;
  totalQuestions: number;
  answeredQuestions: number;
  totalTimeSeconds: number | null;
  averageScore?: number;
  strongestArea?: string;
  mainImprovementArea?: string;
  items: InterviewFeedbackItem[];
};

const INVALID_REQUEST_MESSAGE = 'Something in that request was not accepted. Reload the page and try again.';
const UNREACHABLE_MESSAGE = 'Could not reach the server. Check your connection and try again.';

const TIMEOUT_MESSAGE = 'The server took too long to respond. Please try again.';
const TIMEOUT_MS = 30_000;
// Planning an interview and writing a report wait on the AI.
const AI_TIMEOUT_MS = 180_000;

/** A failed API call. `details` holds any extra fields sent with the error code. */
export class AssistantError extends Error {
  readonly status: number;
  readonly code?: string;
  readonly details: Record<string, unknown>;

  constructor(status: number, message: string, code?: string, details: Record<string, unknown> = {}) {
    super(message);
    this.name = 'AssistantError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

// `detail` is a string, or an object with a code for errors the page can act on.
function toAssistantError(status: number, body: unknown) {
  const { detail, error } = (body ?? {}) as { detail?: unknown; error?: unknown };

  if (detail && typeof detail === 'object' && 'code' in detail) {
    const { code, message, ...details } = detail as { code: string; message?: string };
    return new AssistantError(status, message || `Assistant request failed: ${status}`, code, details);
  }

  // A 422 without a code describes a malformed request, which means nothing to a student.
  if (status === 422) {
    return new AssistantError(status, INVALID_REQUEST_MESSAGE);
  }

  const message = [detail, error].find((value): value is string => typeof value === 'string' && value !== '');
  return new AssistantError(status, message ?? `Assistant request failed: ${status}`);
}

async function getAccessToken() {
  const token = await getFirebaseIdToken();

  if (!token) {
    throw new AssistantError(401, 'You must be signed in to use the AI interview assistant.');
  }

  return token;
}

async function assistantFetch<T>(path: string, init?: RequestInit, timeoutMs = TIMEOUT_MS): Promise<T> {
  const token = await getAccessToken();
  const signal = AbortSignal.timeout(timeoutMs);
  let response: Response;

  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      signal,
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
        ...init?.headers,
      },
    });
  } catch {
    throw new AssistantError(0, signal.aborted ? TIMEOUT_MESSAGE : UNREACHABLE_MESSAGE);
  }

  if (!response.ok) {
    throw toAssistantError(response.status, await response.json().catch(() => null));
  }

  try {
    return (await response.json()) as T;
  } catch (error) {
    // The limit also covers reading the body.
    if (signal.aborted) throw new AssistantError(0, TIMEOUT_MESSAGE);
    throw error;
  }
}

export function getAssistantSessionType(mode: string): AssistantSessionType | null {
  if (mode === 'behavioral' || mode === 'technical' || mode === 'resume' || mode === 'job_posting') {
    return mode;
  }

  if (mode === 'general') {
    return 'mixed';
  }

  return null;
}

export function createAssistantSession(
  sessionType: AssistantSessionType,
  options: { use_job_posting: boolean; job_posting_id?: string },
  idempotencyKey: string,
) {
  return assistantFetch<CreateAssistantSessionResponse>('/api/sessions/', {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify({ session_type: sessionType, ...options }),
  }, AI_TIMEOUT_MS);
}

export function getUnfinishedSession() {
  return assistantFetch<{ session: SessionSummary | null }>('/api/sessions/unfinished');
}

export function saveAnswer(sessionId: string, answer: AnswerSubmission) {
  return assistantFetch<Turn>(`/api/sessions/${sessionId}/turns`, {
    method: 'POST',
    body: JSON.stringify(answer),
  });
}

export function evaluateTurn(sessionId: string, turnIndex: number) {
  return assistantFetch<Turn>(`/api/sessions/${sessionId}/turns/${turnIndex}/evaluate`, {
    method: 'POST',
  });
}

export function finishSession(sessionId: string, answer: AnswerSubmission | null) {
  return assistantFetch<{ session_id: string; status: 'completed'; completed_at: string }>(
    `/api/sessions/${sessionId}/finish`,
    { method: 'POST', body: JSON.stringify({ answer }) },
  );
}

export function abandonSession(sessionId: string) {
  return assistantFetch<{ success: boolean }>(`/api/sessions/${sessionId}`, {
    method: 'PATCH',
    body: JSON.stringify({ status: 'abandoned' }),
  });
}

export function generateAssistantReport(sessionId: string) {
  return assistantFetch<GenerateReportResponse>(`/api/reports/${sessionId}`, {
    method: 'POST',
  }, AI_TIMEOUT_MS);
}

export function getAssistantReport(sessionId: string) {
  return assistantFetch<GenerateReportResponse>(`/api/reports/${sessionId}`, undefined, AI_TIMEOUT_MS);
}

export function getSessionHistory(query?: string) {
  const params = new URLSearchParams();
  if (query?.trim()) {
    params.set('q', query.trim());
  }

  return assistantFetch<SessionListResponse>(`/api/sessions/${params.size > 0 ? `?${params.toString()}` : ''}`);
}

export function getDashboardStats() {
  return assistantFetch<DashboardStatsResponse>('/api/sessions/stats');
}

export function getWeeklyProgress() {
  return assistantFetch<WeeklyProgressResponse>('/api/sessions/weekly-progress');
}

export function getWeeklyGoal() {
  return assistantFetch<WeeklyGoalResponse>('/api/sessions/weekly-goal');
}

export function updateWeeklyGoal(targetSessions: number) {
  return assistantFetch<WeeklyGoalResponse>('/api/sessions/weekly-goal', {
    method: 'PUT',
    body: JSON.stringify({ target_sessions: targetSessions }),
  });
}

export function getFocusArea() {
  return assistantFetch<FocusAreaResponse>('/api/sessions/focus-area');
}

export function getSessionDetail(sessionId: string) {
  return assistantFetch<SessionDetailResponse>(`/api/sessions/${sessionId}`);
}

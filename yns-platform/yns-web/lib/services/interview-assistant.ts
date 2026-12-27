import { getFirebaseIdToken } from '@/lib/firebase/client';
import { limitMessage, retryAfterSeconds } from '@/lib/services/limit-messages';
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

export type FollowUp = {
  kind: 'probe' | 'redirect';
  question: string;
  /** Null while open, empty when skipped. */
  reply_text: string | null;
};

export type Turn = {
  turn_index: number;
  question: PlannedQuestion;
  answer_text: string;
  answer_version: number;
  evaluation_status: EvaluationStatus;
  evaluation: TurnEvaluation | null;
  follow_up?: FollowUp | null;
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

export type ReportPoint = {
  text: string;
  /** Exact words from the answer to question `question_id`, checked by the API. */
  quote: string | null;
  question_id: number | null;
};

export type SessionReport = {
  overall: number;
  category_breakdown: CategoryScore[];
  strengths: ReportPoint[];
  growth_areas: ReportPoint[];
  recommended_next_steps: string[];
};

export type GenerateReportResponse = {
  report: SessionReport;
  unscored_turns: number[];
};

/** Where the job that writes a report has got to. `error_code` is set only when it failed. */
export type ReportJob = {
  status: 'none' | 'pending' | 'ready' | 'failed';
  error_code: string | null;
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
  /** Send as `cursor` for the next page. Null on the last one. */
  next_cursor: string | null;
};

export type SessionHistoryOptions = {
  query?: string;
  type?: AssistantSessionType | 'all';
  /** 20 when left out. */
  limit?: number;
  cursor?: string;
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
  followUp?: FollowUp | null;
  dimensions: EvaluationDimension[];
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

const SKILL_NAMES: Record<string, string> = {
  specificity: 'Specificity',
  self_awareness: 'Self-awareness',
  technical_depth: 'Technical depth',
  ownership: 'Ownership',
  alignment_to_passion: 'Alignment to your purpose',
  communication_clarity: 'Communication clarity',
  problem_solving: 'Problem solving',
};

/** A skill as a student reads it. Old evaluations may use other names. */
export function skillName(name: string) {
  const readable = name.replace(/_/g, ' ');
  return SKILL_NAMES[name] ?? readable.charAt(0).toUpperCase() + readable.slice(1);
}

// Below this average, no skill is called a strength.
const ADEQUATE_SCORE = 3;

/** The current skill with the highest average score, with that average. */
export function strongestSkill(evaluations: (TurnEvaluation | null)[]) {
  const dimensions = evaluations.flatMap((evaluation) => evaluation?.dimensions ?? []);
  let best: { name: string; average: number } | undefined;

  for (const name of Object.keys(SKILL_NAMES)) {
    const scores = dimensions.filter((dimension) => dimension.name === name).map((dimension) => dimension.score);
    if (scores.length === 0) continue;
    const average = scores.reduce((total, score) => total + score, 0) / scores.length;
    if (!best || average > best.average) best = { name, average };
  }

  if (!best) return undefined;
  if (best.average < ADEQUATE_SCORE) return 'Still building';
  // Rounded down, so an average is never shown higher than it is.
  return `${skillName(best.name)} (${Math.floor(best.average * 10) / 10}/5)`;
}

/**
 * What to work on next: a gap from the lowest-scored answer. An answer with full
 * marks is left out, because its notes read as praise.
 */
export function improvementTip(evaluations: (TurnEvaluation | null)[]) {
  return evaluations
    .filter((evaluation): evaluation is TurnEvaluation =>
      evaluation !== null && evaluation.overall < 5 && evaluation.notable_gaps.length > 0)
    .sort((a, b) => a.overall - b.overall)[0]?.notable_gaps[0];
}

/** Sent so that days and weeks on the dashboard are the student's own. */
function timeZoneQuery() {
  return `?time_zone=${encodeURIComponent(Intl.DateTimeFormat().resolvedOptions().timeZone ?? '')}`;
}

const INVALID_REQUEST_MESSAGE = 'Something in that request was not accepted. Reload the page and try again.';
const UNREACHABLE_MESSAGE = 'Could not reach the server. Check your connection and try again.';

const TIMEOUT_MESSAGE = 'The server took too long to respond. Please try again.';
const TIMEOUT_MS = 30_000;
// Planning an interview and writing a report wait on the AI.
export const AI_TIMEOUT_MS = 180_000;

/** A failed API call. `details` holds any extra fields sent with the error code. */
export class AssistantError extends Error {
  readonly status: number;
  readonly code?: string;
  readonly details: Record<string, unknown>;
  /** Seconds the server asked us to wait, from `Retry-After`. */
  readonly retryAfter?: number;

  constructor(
    status: number,
    message: string,
    code?: string,
    details: Record<string, unknown> = {},
    retryAfter?: number,
  ) {
    super(message);
    this.name = 'AssistantError';
    this.status = status;
    this.code = code;
    this.details = details;
    this.retryAfter = retryAfter;
  }
}

// `detail` is a string, or an object with a code for errors the page can act on.
function toAssistantError(status: number, body: unknown, retryAfter?: number) {
  const { detail, error, code: bodyCode } = (body ?? {}) as { detail?: unknown; error?: unknown; code?: unknown };

  const detailCode = detail && typeof detail === 'object' && 'code' in detail ? detail.code : bodyCode;
  const limitCode = typeof detailCode === 'string' ? detailCode : undefined;
  const limit = limitMessage(status, limitCode, retryAfter);
  if (limit) return new AssistantError(status, limit, limitCode, {}, retryAfter);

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

export async function assistantFetch<T>(path: string, init?: Omit<RequestInit, 'signal'>, timeoutMs = TIMEOUT_MS): Promise<T> {
  const controller = new AbortController();
  const { signal } = controller;
  const request = async () => {
    const token = await getAccessToken();
    signal.throwIfAborted();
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
      throw new AssistantError(0, UNREACHABLE_MESSAGE);
    }
    signal.throwIfAborted();
    if (!response.ok) {
      const retryAfter = retryAfterSeconds(response.headers?.get('Retry-After'));
      throw toAssistantError(response.status, await response.json().catch(() => null), retryAfter);
    }
    return (await response.json()) as T;
  };

  let timer: ReturnType<typeof setTimeout> | undefined;
  // Race authentication, fetch and body reading against the same deadline.
  const deadline = new Promise<never>((_, reject) => {
    timer = setTimeout(() => {
      reject(new AssistantError(0, TIMEOUT_MESSAGE));
      controller.abort();
    }, timeoutMs);
  });

  try {
    return await Promise.race([deadline, request()]);
  } finally {
    clearTimeout(timer);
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

type FollowUpDecision = { turn: Turn };

/** A missing decision means move on. */
export function decideFollowUp(sessionId: string, turnIndex: number, answerVersion: number) {
  return assistantFetch<FollowUpDecision>(`/api/sessions/${sessionId}/turns/${turnIndex}/follow-up`, {
    method: 'POST',
    body: JSON.stringify({ answer_version: answerVersion }),
  }, 10_000).catch(() => null);
}

export function saveFollowUpReply(sessionId: string, turnIndex: number, text: string, baseVersion: number) {
  return assistantFetch<Turn>(`/api/sessions/${sessionId}/turns/${turnIndex}/follow-up/reply`, {
    method: 'POST',
    body: JSON.stringify({ reply_text: text, base_version: baseVersion }),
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
  // A 202 reply, with no report yet, means a background job is writing it.
  return assistantFetch<GenerateReportResponse | ReportJob>(`/api/reports/${sessionId}`, {
    method: 'POST',
  }, AI_TIMEOUT_MS);
}

export function getAssistantReport(sessionId: string) {
  return assistantFetch<GenerateReportResponse>(`/api/reports/${sessionId}`, undefined, AI_TIMEOUT_MS);
}

export function getReportStatus(sessionId: string) {
  return assistantFetch<ReportJob>(`/api/reports/${sessionId}/status`);
}

export function getSessionHistory({ query, type, limit, cursor }: SessionHistoryOptions = {}) {
  const params = new URLSearchParams();
  if (query?.trim()) params.set('q', query.trim());
  if (type && type !== 'all') params.set('type', type);
  if (limit) params.set('limit', String(limit));
  if (cursor) params.set('cursor', cursor);

  return assistantFetch<SessionListResponse>(`/api/sessions/${params.size > 0 ? `?${params.toString()}` : ''}`);
}

export function getDashboardStats() {
  return assistantFetch<DashboardStatsResponse>(`/api/sessions/stats${timeZoneQuery()}`);
}

export function getWeeklyProgress() {
  return assistantFetch<WeeklyProgressResponse>(`/api/sessions/weekly-progress${timeZoneQuery()}`);
}

export function getWeeklyGoal() {
  return assistantFetch<WeeklyGoalResponse>(`/api/sessions/weekly-goal${timeZoneQuery()}`);
}

export function updateWeeklyGoal(targetSessions: number) {
  return assistantFetch<WeeklyGoalResponse>(`/api/sessions/weekly-goal${timeZoneQuery()}`, {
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

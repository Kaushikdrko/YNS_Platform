import { assistantFetch, type TurnEvaluation } from '@/lib/services/interview-assistant';

export type Attempt = {
  id: string;
  turn_index: number;
  answer_text: string;
  evaluation_status: 'pending' | 'scored' | 'failed';
  evaluation: TurnEvaluation | null;
  skill_changes: Record<string, number>;
};

const READ_TIMEOUT_MS = 8_000;
// Direct mode can spend 30 seconds scoring after the answer has been saved.
const WRITE_TIMEOUT_MS = 45_000;

function sessionPath(sessionId: string) {
  return `/api/sessions/${encodeURIComponent(sessionId)}`;
}

function attemptPath(sessionId: string, turnIndex: number) {
  return `${sessionPath(sessionId)}/turns/${turnIndex}/attempts`;
}

export async function getAttempts(sessionId: string) {
  const result = await assistantFetch<{ attempts: Attempt[] }>(
    `${sessionPath(sessionId)}/attempts`, undefined, READ_TIMEOUT_MS,
  );
  return result.attempts;
}

export function saveAttempt(sessionId: string, turnIndex: number, answerText: string) {
  return assistantFetch<Attempt>(attemptPath(sessionId, turnIndex), {
    method: 'POST',
    body: JSON.stringify({ answer_text: answerText }),
  }, WRITE_TIMEOUT_MS);
}

export function scoreAttempt(sessionId: string, turnIndex: number) {
  return assistantFetch<Attempt>(`${attemptPath(sessionId, turnIndex)}/score`, {
    method: 'POST',
  }, WRITE_TIMEOUT_MS);
}

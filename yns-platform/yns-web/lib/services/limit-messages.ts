// Friendly text for the API's "too many requests" (429) and "the AI is busy" (503) replies.

/** `Retry-After` in seconds. The header holds seconds or a date. */
export function retryAfterSeconds(header: string | null | undefined) {
  if (!header) return undefined;
  const seconds = Number(header);
  if (Number.isFinite(seconds)) return Math.max(0, Math.ceil(seconds));
  const date = Date.parse(header);
  return Number.isNaN(date) ? undefined : Math.max(0, Math.ceil((date - Date.now()) / 1000));
}

function waitText(seconds: number | undefined) {
  if (seconds === undefined) return 'in a little while';
  if (seconds < 60) return 'in under a minute';
  const minutes = Math.ceil(seconds / 60);
  if (minutes < 60) return `in about ${minutes} minute${minutes === 1 ? '' : 's'}`;
  const hours = Math.ceil(minutes / 60);
  return `in about ${hours} hour${hours === 1 ? '' : 's'}`;
}

/** Undefined when the reply is not one of these, so its own message stands. */
export function limitMessage(status: number, code: string | undefined, retryAfter: number | undefined) {
  // The daily interview limit comes with its own, more exact message.
  if (status === 429 && code !== 'daily_limit_reached') {
    return `You've done that several times in a short while. Please try again ${waitText(retryAfter)}.`;
  }
  // A 503 without a code is some other outage.
  if (status === 503 && code) {
    return `Our AI mentor is busy right now. Please try again ${waitText(retryAfter)}.`;
  }
  return undefined;
}

// Unsent answers, kept in local storage by session and question. Each remembers the
// saved version it was written against, so an old draft meets a conflict instead of
// overwriting a newer answer. Storage can be blocked or full, so nothing here throws.

export type Draft = { text: string; baseVersion: number };

const PREFIX = 'yns-draft:';

const draftKey = (sessionId: string, turnIndex: number) => `${PREFIX}${sessionId}:${turnIndex}`;

function quietly<T>(action: (storage: Storage) => T, fallback: T): T {
  try {
    return action(window.localStorage);
  } catch {
    return fallback;
  }
}

export function readDraft(sessionId: string, turnIndex: number): Draft | null {
  return quietly((storage) => {
    const draft = JSON.parse(storage.getItem(draftKey(sessionId, turnIndex)) ?? 'null') as Draft | null;
    return typeof draft?.text === 'string' && typeof draft.baseVersion === 'number' ? draft : null;
  }, null);
}

export function writeDraft(sessionId: string, turnIndex: number, draft: Draft) {
  quietly((storage) => storage.setItem(draftKey(sessionId, turnIndex), JSON.stringify(draft)), undefined);
}

export function clearDraft(sessionId: string, turnIndex: number) {
  quietly((storage) => storage.removeItem(draftKey(sessionId, turnIndex)), undefined);
}

/**
 * Changes a stored draft after a save, but only if it is still the one this tab wrote or
 * restored (`mine`). Another tab may share the key. Returns what this tab now owns.
 */
export function replaceDraft(
  sessionId: string,
  turnIndex: number,
  mine: Draft | undefined,
  next: Draft | null,
): Draft | undefined {
  const stored = readDraft(sessionId, turnIndex);
  if (!mine || !stored || stored.text !== mine.text || stored.baseVersion !== mine.baseVersion) return mine;

  if (next) {
    writeDraft(sessionId, turnIndex, next);
    return next;
  }

  clearDraft(sessionId, turnIndex);
  return undefined;
}

/** An auth listener that calls back only when a signed-in user becomes signed out. */
export function watchForSignOut(onSignOut: () => void) {
  let wasSignedIn = false;

  return (user: unknown) => {
    if (wasSignedIn && !user) onSignOut();
    wasSignedIn = Boolean(user);
  };
}

function clearWithPrefix(prefix: string) {
  quietly((storage) => {
    const keys = Array.from({ length: storage.length }, (_, index) => storage.key(index));
    for (const key of keys) {
      if (key?.startsWith(prefix)) storage.removeItem(key);
    }
  }, undefined);
}

export function clearSessionDrafts(sessionId: string) {
  clearWithPrefix(`${PREFIX}${sessionId}:`);
}

export function clearAllDrafts() {
  clearWithPrefix(PREFIX);
}

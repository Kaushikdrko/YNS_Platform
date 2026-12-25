// The key for an interview that is being created, kept until its ID is known so that an
// interrupted start doesn't make a second one. It is only reused for the same request.

type Pending = { key: string; request: string };

const STORAGE_KEY = 'yns-creating';

// Used when session storage is blocked or full.
let fallback: Pending | null = null;

function readStored(): Pending | null {
  try {
    return JSON.parse(window.sessionStorage.getItem(STORAGE_KEY) ?? 'null') as Pending | null;
  } catch {
    return null;
  }
}

/** `request` describes the mode and options. `isReused` means an earlier attempt made the key. */
export function claimCreationKey(request: string): { key: string; isReused: boolean } {
  const kept = [readStored(), fallback].find((pending) => pending?.request === request);
  if (kept) return { key: kept.key, isReused: true };

  fallback = { key: crypto.randomUUID(), request };
  try {
    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(fallback));
  } catch {
    // The copy in memory still covers retries on this page.
  }
  return { key: fallback.key, isReused: false };
}

export function dropCreationKey() {
  fallback = null;
  try {
    window.sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // Nothing was stored.
  }
}

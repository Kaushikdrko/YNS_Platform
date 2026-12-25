import { useEffect, useRef } from 'react';
import { onAuthStateChanged } from 'firebase/auth';

import { clearAllDrafts, watchForSignOut } from '@/lib/answer-drafts';
import { getFirebaseAuth } from '@/lib/firebase/client';

/** Signing out here or in another tab stops this page's drafts and clears them all. */
export function useSignOutDrafts(stop: () => void) {
  const stopRef = useRef(stop);
  stopRef.current = stop;

  useEffect(
    () =>
      onAuthStateChanged(
        getFirebaseAuth(),
        watchForSignOut(() => {
          stopRef.current();
          clearAllDrafts();
        }),
      ),
    [],
  );
}

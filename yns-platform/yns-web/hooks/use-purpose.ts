'use client';

import { useEffect, useState } from 'react';

import { getPurpose, savePurpose } from '@/lib/services/purpose';
import { ApiError } from '@/lib/utils/api-client';
import { purposeError } from '@/lib/validations/onboarding';

export function usePurpose() {
  const [purpose, setPurpose] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  // Null while not editing.
  const [draft, setDraft] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  useEffect(() => {
    getPurpose()
      .then((reply) => setPurpose(reply.problem_to_solve))
      .catch(() => setLoadFailed(true))
      .finally(() => setIsLoading(false));
  }, []);

  function edit() {
    setSaveError(null);
    setDraft(purpose ?? '');
  }

  function cancel() {
    setSaveError(null);
    setDraft(null);
  }

  async function save() {
    if (draft === null) return;
    const tooLong = purposeError(draft);
    setSaveError(tooLong);
    if (tooLong) return;

    setIsSaving(true);
    try {
      const reply = await savePurpose(draft);
      setPurpose(reply.problem_to_solve);
      setDraft(null);
    } catch (error) {
      // A 404 says to finish onboarding. Other failures aren't worded for students.
      setSaveError(
        error instanceof ApiError && error.status === 404
          ? error.message
          : "We couldn't save your answer. Please try again.",
      );
    } finally {
      setIsSaving(false);
    }
  }

  return { purpose, isLoading, loadFailed, draft, setDraft, isSaving, saveError, edit, cancel, save };
}

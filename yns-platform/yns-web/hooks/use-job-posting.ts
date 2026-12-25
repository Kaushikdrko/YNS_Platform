import { useCallback, useEffect, useState } from 'react';

import type { PracticeMode } from '@/lib/practice-session';
import { getCurrentJobPosting, saveCurrentJobPosting, importJobPosting, type JobPostingDraft } from '@/lib/services/job-postings';

export function useJobPosting(selectedMode: PracticeMode) {
  const [behavioralStyle, setBehavioralStyle] = useState<'general' | 'job'>('general');
  const [isImportingPosting, setIsImportingPosting] = useState(false);
  const [savedPosting, setSavedPosting] = useState<Pick<JobPostingDraft, 'id' | 'company' | 'job_title'> | null>(null);
  const [jobCompany, setJobCompany] = useState('');
  const [jobTitle, setJobTitle] = useState('');
  const [jobDescription, setJobDescription] = useState('');
  const [jobPostingUrl, setJobPostingUrl] = useState('');
  const [isLoadingJobPosting, setIsLoadingJobPosting] = useState(false);
  const [isSavingJobPosting, setIsSavingJobPosting] = useState(false);
  const [jobPostingMessage, setJobPostingMessage] = useState('');
  const [jobPostingError, setJobPostingError] = useState('');
  const jobPostingId = savedPosting?.id;
  const selectedPostingId = selectedMode === 'job_posting' || (selectedMode === 'behavioral' && behavioralStyle === 'job') ? jobPostingId : undefined;

  const applySavedPosting = useCallback((posting: JobPostingDraft) => {
    setSavedPosting({ id: posting.id, company: posting.company, job_title: posting.job_title });
    setJobCompany(posting.company);
    setJobTitle(posting.job_title);
    setJobDescription(posting.job_description);
    setJobPostingUrl(posting.posting_url);
  }, []);

  const handleImportPosting = async () => {
    try {
      setIsImportingPosting(true);
      setJobPostingError('');
      const posting = await importJobPosting(jobPostingUrl);
      setJobCompany(posting.company);
      setJobTitle(posting.job_title);
      setJobDescription(posting.job_description);
      setJobPostingMessage('Posting imported. Review the details before starting.');
    } catch (error) {
      setJobPostingError(error instanceof Error ? error.message : 'Unable to read this link. Paste the description below.');
    } finally {
      setIsImportingPosting(false);
    }
  };

  // onSaved runs in the same tick as the saved fields, so React renders them together.
  const savePosting = async (onSaved: () => void) => {
    if (!jobDescription.trim()) {
      setJobPostingError('Add a job description before starting this interview.');
      return;
    }

    try {
      setIsSavingJobPosting(true);
      setJobPostingError('');

      const posting = await saveCurrentJobPosting({
        id: jobPostingId,
        company: jobCompany,
        job_title: jobTitle,
        job_description: jobDescription,
        posting_url: jobPostingUrl,
      });

      applySavedPosting(posting);
      onSaved();
    } catch (error) {
      setJobPostingError(error instanceof Error ? error.message : 'Unable to save your job posting.');
    } finally {
      setIsSavingJobPosting(false);
    }
  };

  return {
    behavioralStyle,
    setBehavioralStyle,
    isImportingPosting,
    jobPostingId,
    savedPosting,
    applySavedPosting,
    jobCompany,
    setJobCompany,
    jobTitle,
    setJobTitle,
    jobDescription,
    setJobDescription,
    jobPostingUrl,
    setJobPostingUrl,
    isLoadingJobPosting,
    setIsLoadingJobPosting,
    isSavingJobPosting,
    jobPostingMessage,
    setJobPostingMessage,
    jobPostingError,
    setJobPostingError,
    selectedPostingId,
    handleImportPosting,
    savePosting,
  };
}

export type JobPosting = ReturnType<typeof useJobPosting>;

// Separate from useJobPosting so this effect is registered after the interview's effects.
export function useSavedJobPostingLoad(selectedMode: PracticeMode, jobPosting: JobPosting) {
  const {
    applySavedPosting,
    setIsLoadingJobPosting,
    setJobPostingError,
    setJobPostingMessage,
  } = jobPosting;

  useEffect(() => {
    if (selectedMode !== 'job_posting' && selectedMode !== 'behavioral') return;

    let isMounted = true;

    async function loadJobPosting() {
      try {
        setIsLoadingJobPosting(true);
        setJobPostingError('');
        setJobPostingMessage('');

        const posting = await getCurrentJobPosting();

        if (!isMounted) return;

        if (posting) {
          applySavedPosting(posting);
          setJobPostingMessage('Loaded your onboarding job posting. You can edit it before starting.');
        } else {
          setJobPostingMessage('No job posting found from onboarding yet. Add one below before starting.');
        }
      } catch (error) {
        if (isMounted) {
          setJobPostingError(error instanceof Error ? error.message : 'Unable to load your job posting.');
        }
      } finally {
        if (isMounted) {
          setIsLoadingJobPosting(false);
        }
      }
    }

    loadJobPosting();

    return () => {
      isMounted = false;
    };
    // The other values used here are stable callbacks and state setters.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedMode, applySavedPosting]);
}

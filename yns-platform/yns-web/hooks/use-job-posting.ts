import { useEffect, useState } from 'react';

import type { PracticeMode } from '@/lib/practice-session';
import { getCurrentJobPosting, saveCurrentJobPosting, importJobPosting } from '@/lib/services/job-postings';

export function useJobPosting(selectedMode: PracticeMode) {
  const [behavioralStyle, setBehavioralStyle] = useState<'general' | 'job'>('general');
  const [isImportingPosting, setIsImportingPosting] = useState(false);
  const [jobPostingId, setJobPostingId] = useState<string | undefined>();
  const [jobCompany, setJobCompany] = useState('');
  const [jobTitle, setJobTitle] = useState('');
  const [jobDescription, setJobDescription] = useState('');
  const [jobPostingUrl, setJobPostingUrl] = useState('');
  const [isLoadingJobPosting, setIsLoadingJobPosting] = useState(false);
  const [isSavingJobPosting, setIsSavingJobPosting] = useState(false);
  const [jobPostingMessage, setJobPostingMessage] = useState('');
  const [jobPostingError, setJobPostingError] = useState('');
  const selectedPostingId = selectedMode === 'job_posting' || (selectedMode === 'behavioral' && behavioralStyle === 'job') ? jobPostingId : undefined;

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

      const savedPosting = await saveCurrentJobPosting({
        id: jobPostingId,
        company: jobCompany,
        job_title: jobTitle,
        job_description: jobDescription,
        posting_url: jobPostingUrl,
      });

      setJobPostingId(savedPosting.id);
      setJobCompany(savedPosting.company);
      setJobTitle(savedPosting.job_title);
      setJobDescription(savedPosting.job_description);
      setJobPostingUrl(savedPosting.posting_url);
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
    setJobPostingId,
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
    setJobPostingId,
    setJobCompany,
    setJobTitle,
    setJobDescription,
    setJobPostingUrl,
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
          setJobPostingId(posting.id);
          setJobCompany(posting.company);
          setJobTitle(posting.job_title);
          setJobDescription(posting.job_description);
          setJobPostingUrl(posting.posting_url);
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
    // The only other values used here are state setters, which never change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedMode]);
}

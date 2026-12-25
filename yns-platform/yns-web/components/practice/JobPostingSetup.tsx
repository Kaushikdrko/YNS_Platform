import Link from 'next/link';
import { AlertCircle, BriefcaseBusiness, Building2, CheckCircle2, Clock3, FileText, Lightbulb, LinkIcon, Loader2, Send, ShieldCheck, Sparkles } from 'lucide-react';

import { CompanyResearchPanel } from '@/components/practice/CompanyResearchPanel';
import { Alert } from '@/components/ui/alert';
import { Button, buttonVariants } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Separator } from '@/components/ui/separator';
import { Textarea } from '@/components/ui/textarea';
import { useCompanyResearchAvailability } from '@/hooks/use-company-research';
import type { JobPosting } from '@/hooks/use-job-posting';
import type { PracticeMode } from '@/lib/practice-session';
import { cn } from '@/lib/utils';

type JobPostingSetupProps = {
  selectedMode: PracticeMode;
  jobPosting: JobPosting;
  onStart: () => void;
};

export function JobPostingSetup({ selectedMode, jobPosting, onStart }: JobPostingSetupProps) {
  const {
    behavioralStyle,
    setBehavioralStyle,
    isImportingPosting,
    jobPostingId,
    savedPosting,
    jobCompany,
    setJobCompany,
    jobTitle,
    setJobTitle,
    jobDescription,
    setJobDescription,
    jobPostingUrl,
    setJobPostingUrl,
    isLoadingJobPosting,
    isSavingJobPosting,
    jobPostingMessage,
    setJobPostingMessage,
    jobPostingError,
    handleImportPosting,
    savePosting,
  } = jobPosting;
  const researchTarget = selectedMode === 'job_posting' && !isLoadingJobPosting && savedPosting?.id &&
    savedPosting.company.trim() && savedPosting.job_title.trim() ? savedPosting : null;
  const matchesResearchTarget = Boolean(researchTarget &&
    jobCompany.trim() === researchTarget.company.trim() && jobTitle.trim() === researchTarget.job_title.trim());
  const checkResearchAvailability = selectedMode === 'job_posting' && !isLoadingJobPosting &&
    Boolean(jobCompany.trim() && jobTitle.trim()) && !matchesResearchTarget;
  const canSaveForResearch = useCompanyResearchAvailability(checkResearchAvailability);

  return (
    <div className="min-h-[calc(100svh-4rem)] bg-[linear-gradient(180deg,#fbfaf7_0%,#fff4ef_100%)] px-4 py-5 sm:px-6 lg:min-h-screen lg:pl-[220px]">
      <div className="app-page-container lg:px-6">
        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
          <Card className="rounded-[18px] border-[#e8ded4]/80 shadow-lg shadow-slate-200/70">
            <CardHeader className="p-5 pb-0 sm:p-6 sm:pb-0">
              <div className="flex items-start justify-between gap-4">
                <div className="flex min-w-0 items-start gap-4">
                  <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-[18px] bg-[#ad2d1f] text-white shadow-md shadow-indigo-100">
                    <BriefcaseBusiness className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <div className="min-w-0">
                    <CardTitle className="text-xl font-extrabold text-[#271f1b]">{selectedMode === 'behavioral' ? 'Behavioral interview' : 'Job posting details'}</CardTitle>
                    <p className="mt-1 text-sm font-semibold leading-6 text-[#8a7c75]">Choose your practice focus and review anything you want the interview to use.</p>
                  </div>
                </div>
                {isLoadingJobPosting ? <Loader2 className="mt-1 h-5 w-5 shrink-0 animate-spin text-[#a3958b]" aria-hidden="true" /> : null}
              </div>
            </CardHeader>

            <CardContent className="p-5 sm:p-6">
              {jobPostingError && selectedMode === 'behavioral' && behavioralStyle === 'general' ? <Alert className="mb-6 border-rose-200 bg-rose-50 text-rose-800">{jobPostingError}</Alert> : null}
              {selectedMode === 'behavioral' ? (
                <fieldset className="mb-6 grid gap-3 sm:grid-cols-2">
                  <legend className="mb-3 text-sm font-extrabold text-[#271f1b]">How would you like to practice?</legend>
                  {([
                    ['general', 'General behavioral interview', 'Practice with questions based on your background.'],
                    ['job', 'Tailor to a job', 'Use a job description or import a posting link.'],
                  ] as const).map(([value, label, description]) => (
                    <label key={value} className={cn('cursor-pointer rounded-xl border p-4', behavioralStyle === value ? 'border-[#ad2d1f] bg-[#fff1e9]' : 'border-[#e8ded4] bg-[#faf7f2]')}>
                      <input type="radio" name="behavioral-style" value={value} checked={behavioralStyle === value} onChange={() => setBehavioralStyle(value)} className="mr-2 accent-[#ad2d1f]" />
                      <span className="text-sm font-extrabold">{label}</span>
                      <p className="mt-2 text-sm text-[#8a7c75]">{description}</p>
                    </label>
                  ))}
                </fieldset>
              ) : null}
              {selectedMode !== 'behavioral' || behavioralStyle === 'job' ? <>
              {jobPostingMessage ? (
                <Alert className={cn('mb-6 flex gap-3 border-[#ead8cc] bg-[#fff1e9] text-indigo-900', !jobPostingId && 'border-amber-200 bg-amber-50 text-amber-900')}>
                  <span
                    className={cn(
                      'mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-100 text-[#992719]',
                      !jobPostingId && 'bg-amber-100 text-amber-700',
                    )}
                  >
                    {jobPostingId ? <CheckCircle2 className="h-4 w-4" aria-hidden="true" /> : <AlertCircle className="h-4 w-4" aria-hidden="true" />}
                  </span>
                  <div>
                    <p className="font-extrabold">{jobPostingId ? 'Saved job posting' : 'Job posting details'}</p>
                    <p className="mt-1 font-semibold leading-6">
                      {jobPostingMessage}
                    </p>
                  </div>
                </Alert>
              ) : null}
              {jobPostingError ? (
                <Alert className="mb-6 flex gap-3 border-rose-200 bg-rose-50 text-rose-800">
                  <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-rose-100 text-rose-700">
                    <AlertCircle className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <div>
                    <p className="font-extrabold">Job posting needs attention</p>
                    <p className="mt-1 font-semibold leading-6">{jobPostingError}</p>
                  </div>
                </Alert>
              ) : null}

              <div className="grid gap-5 md:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="job-company" className="flex items-center gap-2 font-extrabold text-[#271f1b]">
                    <Building2 className="h-4 w-4 text-[#ad2d1f]" aria-hidden="true" />
                    Company
                  </Label>
                  <Input
                    id="job-company"
                    value={jobCompany}
                    onChange={(event) => setJobCompany(event.target.value)}
                    placeholder="e.g. Stripe"
                    className="h-12 rounded-xl border-[#e8ded4] bg-[#faf7f2]/60 px-4 font-semibold focus-visible:bg-white"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="job-title" className="flex items-center gap-2 font-extrabold text-[#271f1b]">
                    <ShieldCheck className="h-4 w-4 text-[#ad2d1f]" aria-hidden="true" />
                    Role title
                  </Label>
                  <Input
                    id="job-title"
                    value={jobTitle}
                    onChange={(event) => setJobTitle(event.target.value)}
                    placeholder="e.g. Software Engineer Intern"
                    className="h-12 rounded-xl border-[#e8ded4] bg-[#faf7f2]/60 px-4 font-semibold focus-visible:bg-white"
                  />
                </div>
              </div>

              <div className="mt-5 space-y-2">
                <Label htmlFor="job-url" className="flex items-center gap-2 font-extrabold text-[#271f1b]">
                  <LinkIcon className="h-4 w-4 text-[#ad2d1f]" aria-hidden="true" />
                  Posting URL
                </Label>
                <Input
                  id="job-url"
                  value={jobPostingUrl}
                  onChange={(event) => setJobPostingUrl(event.target.value)}
                  placeholder="https://company.com/careers/software-engineer-intern"
                  className="h-12 rounded-xl border-[#e8ded4] bg-[#faf7f2]/60 px-4 font-semibold focus-visible:bg-white"
                />
              </div>

              <Button type="button" variant="outline" className="mt-3 rounded-xl" onClick={handleImportPosting} disabled={!jobPostingUrl.trim() || isImportingPosting || isSavingJobPosting}>
                {isImportingPosting ? 'Importing posting...' : 'Import from link'}
              </Button>
              <p className="mt-2 text-sm text-[#8a7c75]">If the link cannot be read, paste the description below.</p>
              <div className="mt-5 space-y-2">
                <Label htmlFor="job-description" className="flex items-center gap-2 font-extrabold text-[#271f1b]">
                  <FileText className="h-4 w-4 text-[#ad2d1f]" aria-hidden="true" />
                  Job description
                </Label>
                <Textarea
                  id="job-description"
                  value={jobDescription}
                  onChange={(event) => setJobDescription(event.target.value)}
                  placeholder="Paste the responsibilities, qualifications, preferred skills, and any notes from the posting..."
                  className="min-h-[260px] resize-none rounded-xl border-[#e8ded4] bg-[#faf7f2]/60 p-4 font-semibold leading-6 shadow-inner shadow-slate-100 focus-visible:bg-white"
                />
                <p className="text-sm font-semibold leading-6 text-[#8a7c75]">Paste the full job description so the AI can generate more accurate questions.</p>
              </div>
              {canSaveForResearch ? (
                <Button
                  type="button"
                  variant="outline"
                  className="mt-3 rounded-xl"
                  onClick={() => void savePosting(() => setJobPostingMessage('Your job posting is ready for practice.'))}
                  disabled={!jobDescription.trim() || isSavingJobPosting || isImportingPosting}
                >
                  {isSavingJobPosting ? 'Saving posting…' : 'Save job posting'}
                </Button>
              ) : null}
              {researchTarget?.id ? (
                <CompanyResearchPanel
                  key={JSON.stringify([researchTarget.id, researchTarget.company, researchTarget.job_title])}
                  postingId={researchTarget.id}
                  matchesDraft={matchesResearchTarget}
                />
              ) : null}

              </> : null}
              <Separator className="my-6" />

              <div className="flex flex-col-reverse gap-3 sm:flex-row sm:items-center sm:justify-between">
                <Link href="/practice" className={buttonVariants({ variant: 'outline', className: 'h-12 w-full rounded-xl px-5 font-extrabold sm:w-auto' })}>
                  Back to practice modes
                </Link>
                <Button
                  type="button"
                  onClick={onStart}
                  disabled={isSavingJobPosting || isImportingPosting || (isLoadingJobPosting && (selectedMode !== 'behavioral' || behavioralStyle === 'job'))}
                  className="h-12 w-full gap-2 rounded-xl bg-[#ad2d1f] px-7 font-extrabold text-white shadow-lg shadow-indigo-200 transition hover:bg-[#992719] disabled:cursor-not-allowed disabled:bg-indigo-300 sm:w-auto"
                >
                  {isSavingJobPosting ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Send className="h-4 w-4" aria-hidden="true" />}
                  {isSavingJobPosting ? 'Saving...' : selectedMode === 'behavioral' && behavioralStyle === 'general' ? 'Start General Interview' : 'Save and Start Interview'}
                </Button>
              </div>
            </CardContent>
          </Card>

          <aside className="space-y-5 xl:sticky xl:top-8">
            <Card className="rounded-[18px] border-[#e8ded4]/80 shadow-lg shadow-slate-200/60">
              <CardContent className="p-5 sm:p-6">
                <span className="flex h-11 w-11 items-center justify-center rounded-[18px] bg-slate-950 text-white">
                  <Sparkles className="h-5 w-5" aria-hidden="true" />
                </span>
                <h2 className="mt-4 text-lg font-extrabold text-[#271f1b]">How this interview will be personalized</h2>
                <div className="mt-5 space-y-4">
                  {[
                    { icon: Building2, text: selectedMode === 'behavioral' && behavioralStyle === 'general' ? 'Behavioral questions based on your background' : 'Questions based on the company and role' },
                    { icon: FileText, text: 'Feedback on your experiences, decisions, and contributions' },
                    { icon: Clock3, text: 'Timer starts after you save and begin' },
                  ].map((item) => (
                    <div key={item.text} className="flex gap-3 rounded-xl border border-[#e8ded4] bg-[#faf7f2] p-3">
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-white text-[#ad2d1f] shadow-sm">
                        <item.icon className="h-4 w-4" aria-hidden="true" />
                      </span>
                      <p className="text-sm font-bold leading-5 text-slate-600">{item.text}</p>
                    </div>
                  ))}
                </div>

                <div className="mt-5 rounded-xl border border-amber-200 bg-amber-50 p-4">
                  <div className="flex gap-3">
                    <Lightbulb className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" aria-hidden="true" />
                    <p className="text-sm font-bold leading-6 text-amber-900">Tip: Longer job descriptions create better AI questions.</p>
                  </div>
                </div>
              </CardContent>
            </Card>
          </aside>
        </div>
      </div>
    </div>
  );
}

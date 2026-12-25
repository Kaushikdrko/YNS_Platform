import Link from 'next/link';
import { AlertCircle, ChevronRight } from 'lucide-react';

import { Button, buttonVariants } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';

type ResumeNotReadyProps = {
  title: string;
  error: string;
  onRetry: () => void;
};

export function ResumeNotReady({ title, error, onRetry }: ResumeNotReadyProps) {
  return (
    <div className="min-h-[calc(100svh-4rem)] px-4 py-7 sm:px-6 sm:py-9 lg:min-h-screen lg:pl-[220px]">
      <div className="mx-auto w-full max-w-3xl space-y-6 lg:px-6">
        <header className="space-y-2">
          <div className="flex items-center gap-2 text-sm font-bold text-[#8a7c75]">
            <Link href="/practice" className="text-[#ad2d1f] transition hover:text-[#992719]">
              Interview Practice
            </Link>
            <ChevronRight className="h-4 w-4 text-[#a3958b]" aria-hidden="true" />
            <span className="text-[#271f1b]">{title}</span>
          </div>
          <h1 className="text-3xl font-extrabold tracking-tight text-[#271f1b]">{title}</h1>
        </header>

        <Card className="rounded-[18px] border-amber-200 bg-amber-50 shadow-sm">
          <CardContent className="p-6 sm:p-7">
            <div className="flex gap-4">
              <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-[18px] bg-amber-100 text-amber-700">
                <AlertCircle className="h-6 w-6" aria-hidden="true" />
              </span>
              <div className="min-w-0">
                <h2 className="text-xl font-extrabold text-amber-950">Resume questions are not ready yet</h2>
                <p className="mt-2 text-sm font-bold leading-6 text-amber-900">{error}</p>
                <p className="mt-3 text-sm font-semibold leading-6 text-amber-800">
                  Upload a PDF resume or try again after the resume finishes processing. The app will generate fresh resume-specific questions once the parsed resume is available.
                </p>
              </div>
            </div>

            <div className="mt-6 flex flex-col gap-3 sm:flex-row">
              <Button
                type="button"
                onClick={onRetry}
                className="h-11 rounded-xl bg-[#ad2d1f] px-5 font-extrabold text-white hover:bg-[#992719]"
              >
                Try Again
              </Button>
              <Link href="/profile#resume" className={buttonVariants({ variant: 'outline', className: 'h-11 rounded-xl px-5 font-extrabold' })}>
                Upload Resume
              </Link>
              <Link href="/practice" className={buttonVariants({ variant: 'ghost', className: 'h-11 rounded-xl px-5 font-extrabold' })}>
                Back to Practice
              </Link>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

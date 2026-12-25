import Link from 'next/link';
import { AlertCircle } from 'lucide-react';

import { Button, buttonVariants } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';

type InterviewNoticeProps = {
  title: string;
  description: string;
  linkPath: string;
  linkLabel?: string;
  onRetry?: () => void;
};

/** Shown when there is no interview to practice: it couldn't be planned, loaded or continued. */
export function InterviewNotice({ title, description, linkPath, linkLabel = 'Start New Interview', onRetry }: InterviewNoticeProps) {
  return (
    <div className="flex min-h-[calc(100svh-4rem)] items-center px-4 py-8 sm:px-6 lg:min-h-screen lg:pl-[220px]">
      <Card className="mx-auto w-full max-w-md rounded-xl border-[#e8ded4]">
        <CardContent className="p-7 text-center">
          <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-[#f5efe8] text-[#71645e]">
            <AlertCircle className="h-6 w-6" aria-hidden="true" />
          </span>
          <h1 className="mt-5 text-2xl font-extrabold text-[#271f1b]">{title}</h1>
          <p className="mt-2 text-sm font-semibold leading-6 text-[#8a7c75]">{description}</p>
          <div className="mt-6 flex flex-col gap-3">
            {onRetry ? (
              <Button type="button" onClick={onRetry} className="w-full rounded-lg bg-[#ad2d1f] font-bold text-white hover:bg-[#992719]">
                Try Again
              </Button>
            ) : null}
            <Link href={linkPath} className={buttonVariants({ variant: 'outline', className: 'w-full rounded-lg font-bold' })}>
              {linkLabel}
            </Link>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

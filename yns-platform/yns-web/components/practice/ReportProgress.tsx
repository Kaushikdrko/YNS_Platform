import Link from 'next/link';
import { AlertCircle, Loader2 } from 'lucide-react';

import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import type { ReportStatus } from '@/hooks/use-report-wait';

type ReportProgressProps = {
  reportStatus: ReportStatus;
  reportMessage: string;
  canAskAgain: boolean;
  retryReport: () => void;
  checkReportAgain: () => void;
};

const SLOW_MESSAGE =
  'Your report is taking longer than usual. Your answers are saved, so you can check again now or come back later.';

/** Where the report has got to, until it can be shown. */
export function ReportProgress({
  reportStatus,
  reportMessage,
  canAskAgain,
  retryReport,
  checkReportAgain,
}: ReportProgressProps) {
  const isWaiting = reportStatus === 'loading' || reportStatus === 'scoring';
  const isStopped = reportStatus === 'slow' || reportStatus === 'failed' || reportStatus === 'error';

  // The live region stays on the page, so each change inside it is announced.
  return (
    <div role="status">
      {isWaiting ? (
        <Card className="rounded-xl border-[#ead8cc] bg-[#fff1e9]/60 shadow-sm">
          <CardContent className="flex items-center gap-3 p-5 text-sm font-bold leading-6 text-[#71382b]">
            <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
            {reportStatus === 'scoring'
              ? 'Scoring in progress. Your full report will appear here when it is ready. You can leave this page and come back.'
              : 'Loading full AI report...'}
          </CardContent>
        </Card>
      ) : null}

      {isStopped ? (
        <Card className="rounded-xl border-amber-200 bg-amber-50 shadow-sm">
          <CardContent className="flex items-start gap-3 p-5 text-sm font-bold leading-6 text-amber-900">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p>{reportStatus === 'slow' ? SLOW_MESSAGE : reportMessage}</p>
              <Button
                variant="outline"
                size="sm"
                disabled={!canAskAgain}
                onClick={reportStatus === 'failed' ? retryReport : checkReportAgain}
                className="mt-3 rounded-lg border-amber-200 font-bold text-amber-900 hover:bg-amber-100 focus-visible:ring-[#ad2d1f]"
              >
                {reportStatus === 'failed' ? 'Try Again' : 'Check Again'}
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {reportStatus === 'signed_out' ? (
        <Card className="rounded-xl border-amber-200 bg-amber-50 shadow-sm">
          <CardContent className="p-5 text-sm font-bold leading-6 text-amber-900">
            Your sign-in has expired. Your answers are saved.{' '}
            <Link href="/sign-in" className="underline">Sign in again</Link> to see your report.
          </CardContent>
        </Card>
      ) : null}

      {reportStatus === 'ready' ? <span className="sr-only">Your report is ready.</span> : null}
    </div>
  );
}

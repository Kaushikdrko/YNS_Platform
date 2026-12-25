import { ExternalLink, Loader2 } from 'lucide-react';

import { Button } from '@/components/ui/button';
import { useCompanyResearch } from '@/hooks/use-company-research';

function safeSource(raw: string) {
  try {
    const url = new URL(raw);
    return (url.protocol === 'https:' || url.protocol === 'http:') && !url.username && !url.password ? url : null;
  } catch {
    return null;
  }
}

export function CompanyResearchPanel({ postingId, matchesDraft }: { postingId: string; matchesDraft: boolean }) {
  const { brief, isRequesting, pollingPaused, error, start, refresh } = useCompanyResearch(postingId);
  if (!matchesDraft || !brief || brief.status === 'disabled') return null;

  const waiting = brief.status === 'pending' && !pollingPaused && !error;
  const claims = brief.status === 'ready' ? brief.claims.flatMap((claim) => {
    const source = safeSource(claim.source_url);
    return source && claim.text.trim() ? [{ text: claim.text, source }] : [];
  }) : [];

  return (
    <section className="mt-5 space-y-3 rounded-xl border border-[#e8ded4] bg-[#faf7f2] p-4">
      <h2 className="text-base font-extrabold text-[#271f1b]">Company brief</h2>
      <div aria-live="polite" className="space-y-2 text-sm leading-6 text-[#71645e]">
        {waiting ? (
          <p className="flex items-center gap-2">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            Looking up the company. You can start your interview while this runs.
          </p>
        ) : null}
        {pollingPaused && !error ? <p>The brief is taking longer than expected. You can still start your interview.</p> : null}
        {error ? <p>{error}</p> : null}
        {brief.status === 'insufficient_evidence' ? (
          <p>{brief.message || 'Not enough information found.'}</p>
        ) : null}
        {brief.status === 'ready' && !claims.length ? <p>No sources are available for this brief.</p> : null}
        {claims.length ? (
          <ul className="space-y-2">
            {claims.map(({ text, source }, index) => (
              <li key={index}>
                <p className="break-words text-[#271f1b]">{text}</p>
                <a href={source.href} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 break-all font-semibold text-[#992719] underline">
                  Source at {source.hostname} <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
                </a>
              </li>
            ))}
          </ul>
        ) : null}
      </div>
      {error || pollingPaused ? (
        <Button type="button" variant="outline" size="sm" disabled={isRequesting} onClick={() => void refresh()}>
          {isRequesting ? 'Checking…' : 'Check brief status'}
        </Button>
      ) : brief.status === 'idle' ? (
        <Button type="button" variant="outline" size="sm" disabled={isRequesting} onClick={() => void start()}>
          {isRequesting ? 'Requesting…' : 'Research this company'}
        </Button>
      ) : null}
    </section>
  );
}

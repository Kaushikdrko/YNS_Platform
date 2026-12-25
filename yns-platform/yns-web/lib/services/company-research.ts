import { assistantFetch } from '@/lib/services/interview-assistant';

const STATUSES = ['disabled', 'idle', 'pending', 'ready', 'insufficient_evidence'] as const;
type Status = typeof STATUSES[number];

type Claim = { text: string; source_url: string; excerpt: string };

export type CompanyResearch = {
  status: Status;
  claims: Claim[];
  message: string | null;
};

const TIMEOUT_MS = 8_000;

export async function isCompanyResearchAvailable() {
  const result = await assistantFetch<{ enabled?: unknown } | null>(
    '/api/job-postings/research-availability', undefined, TIMEOUT_MS,
  );
  return result?.enabled === true;
}

function isClaim(claim: unknown): claim is Claim {
  return typeof claim === 'object' && claim !== null &&
    'text' in claim && typeof claim.text === 'string' &&
    'source_url' in claim && typeof claim.source_url === 'string' &&
    'excerpt' in claim && typeof claim.excerpt === 'string';
}

async function requestResearch(postingId: string, method: 'GET' | 'POST') {
  const result = await assistantFetch<Partial<CompanyResearch> | null>(
    `/api/job-postings/${encodeURIComponent(postingId)}/research`,
    method === 'POST' ? { method } : undefined,
    TIMEOUT_MS,
  );
  if (!result?.status || !STATUSES.includes(result.status) || !Array.isArray(result.claims) ||
      !result.claims.every(isClaim) || (result.message !== null && typeof result.message !== 'string')) {
    throw new Error('Invalid company brief response.');
  }
  return { status: result.status, claims: result.claims, message: result.message };
}

export function getCompanyResearch(postingId: string) {
  return requestResearch(postingId, 'GET');
}

export function startCompanyResearch(postingId: string) {
  return requestResearch(postingId, 'POST');
}

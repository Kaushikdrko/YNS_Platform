import { apiFetch } from '@/lib/utils/api-client';

type PurposeResponse = {
  problem_to_solve: string | null;
};

const PATH = '/api/profile/purpose';

export function getPurpose() {
  return apiFetch<PurposeResponse>(PATH);
}

export function savePurpose(problemToSolve: string) {
  return apiFetch<PurposeResponse>(PATH, {
    method: 'PUT',
    body: JSON.stringify({ problem_to_solve: problemToSolve }),
  });
}

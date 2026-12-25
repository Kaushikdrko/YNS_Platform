import type { Interview } from '@/hooks/use-interview-session';
import { ANSWER_LIMIT } from '@/lib/interview-answers';

export function AnswerConflict({ interview }: { interview: Interview }) {
  const { conflict, length, keepMine, takeSaved } = interview.answer;

  if (!conflict) return null;

  return (
    <div role="alert" className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-900">
      <p className="text-sm font-extrabold">A different answer is saved for this question</p>
      <p className="mt-1 text-sm font-semibold">It may come from another tab or device. Your text is still in the box above.</p>
      <p className="mt-3 text-xs font-bold uppercase">Saved answer</p>
      <p className="mt-1 max-h-48 overflow-y-auto whitespace-pre-wrap break-words rounded-lg bg-white p-3 text-sm leading-6 text-[#443730]">
        {conflict.current ? conflict.current.answer_text || 'Skipped, with no answer.' : 'Nothing is saved.'}
      </p>
      <div className="mt-3 flex flex-wrap gap-3">
        <button
          type="button"
          onClick={keepMine}
          disabled={length === 0 || length > ANSWER_LIMIT}
          className="inline-flex h-10 items-center rounded-full bg-[#ad2d1f] px-4 text-sm font-bold text-white hover:bg-[#992719] disabled:cursor-not-allowed disabled:opacity-50"
        >
          Keep mine
        </button>
        <button
          type="button"
          onClick={takeSaved}
          className="inline-flex h-10 items-center rounded-full border border-[#e8ded4] bg-white px-4 text-sm font-bold text-[#71645e] hover:bg-[#faf7f2]"
        >
          Use the saved one
        </button>
      </div>
    </div>
  );
}

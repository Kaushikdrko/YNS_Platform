import { Loader2 } from 'lucide-react';

type HistoryLoadMoreProps = {
  isLoading: boolean;
  /** Why the last try failed, or empty. */
  error: string;
  onLoadMore: () => void;
};

export function HistoryLoadMore({ isLoading, error, onLoadMore }: HistoryLoadMoreProps) {
  return (
    <div className="flex flex-col items-center gap-3">
      {error ? (
        <p role="alert" className="text-sm font-semibold text-rose-700">{error}</p>
      ) : null}
      <button
        type="button"
        onClick={onLoadMore}
        disabled={isLoading}
        className="inline-flex h-10 items-center justify-center gap-2 rounded-full border border-[#e8ded4] bg-white px-5 text-sm font-extrabold text-[#ad2d1f] shadow-sm transition hover:border-[#d9c8bb] hover:bg-[#f5eee8] disabled:opacity-60"
      >
        {isLoading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
        {isLoading ? 'Loading...' : error ? 'Try again' : 'Load more'}
      </button>
    </div>
  );
}

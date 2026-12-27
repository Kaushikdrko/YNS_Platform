'use client';

import { useEffect, useState } from 'react';

import { useDebouncedValue } from '@/hooks/use-debounced-value';
import {
  getSessionHistory,
  type AssistantSessionType,
  type SessionHistoryOptions,
  type SessionListResponse,
  type SessionSummary,
} from '@/lib/services/interview-assistant';

export type HistoryFilter = 'all' | AssistantSessionType;

type HistoryRequest = { type: HistoryFilter; query: string };

type HistoryState = {
  /** What the list below was asked for. Null before the first request. */
  loaded: HistoryRequest | null;
  sessions: SessionSummary[];
  nextCursor: string | null;
  isLoading: boolean;
  error: string;
  isLoadingMore: boolean;
  loadMoreError: string;
};

const INITIAL_STATE: HistoryState = {
  loaded: null,
  sessions: [],
  nextCursor: null,
  isLoading: true,
  error: '',
  isLoadingMore: false,
  loadMoreError: '',
};

const SEARCH_DELAY_MS = 250;

const messageFor = (error: unknown) =>
  error instanceof Error ? error.message : 'Unable to load interview history.';

/**
 * Loads the history a page at a time. A reply that arrives after a newer search or
 * filter has started is dropped, so it never replaces or adds to those results.
 */
export function createHistoryLoader(
  fetchPage: (options: SessionHistoryOptions) => Promise<SessionListResponse>,
  onChange: (state: HistoryState) => void,
) {
  let state = INITIAL_STATE;
  let latest = 0;

  function update(changes: Partial<HistoryState>) {
    state = { ...state, ...changes };
    onChange(state);
  }

  return {
    /** Starts again from the first page. */
    async start(request: HistoryRequest) {
      const mine = ++latest;
      update({ ...INITIAL_STATE, loaded: request });
      try {
        const page = await fetchPage({ ...request });
        if (mine !== latest) return;
        update({ sessions: page.sessions, nextCursor: page.next_cursor, isLoading: false });
      } catch (error) {
        if (mine !== latest) return;
        update({ error: messageFor(error), isLoading: false });
      }
    },

    /** Adds the next page. After a failure the list stays, and this tries again. */
    async loadMore() {
      const { loaded, nextCursor, isLoadingMore } = state;
      if (!loaded || !nextCursor || isLoadingMore) return;
      const mine = latest;
      update({ isLoadingMore: true, loadMoreError: '' });
      try {
        const page = await fetchPage({ ...loaded, cursor: nextCursor });
        if (mine !== latest) return;
        const listed = new Set(state.sessions.map((session) => session.session_id));
        update({
          sessions: [...state.sessions, ...page.sessions.filter((session) => !listed.has(session.session_id))],
          nextCursor: page.next_cursor,
          isLoadingMore: false,
        });
      } catch (error) {
        if (mine !== latest) return;
        update({ loadMoreError: messageFor(error), isLoadingMore: false });
      }
    },

    /** Ignores every reply still on its way. */
    cancel() {
      latest += 1;
    },
  };
}

/** The history page's filter, search and list of completed interviews. */
export function useInterviewHistory() {
  const [activeFilter, setActiveFilter] = useState<HistoryFilter>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const query = useDebouncedValue(searchQuery, SEARCH_DELAY_MS).trim();
  const [state, setState] = useState(INITIAL_STATE);
  const [loader] = useState(() => createHistoryLoader(getSessionHistory, setState));

  useEffect(() => {
    void loader.start({ type: activeFilter, query });
    return () => loader.cancel();
  }, [loader, activeFilter, query]);

  // True from the moment the filter changes, before the request for it has started.
  const isLoading = state.isLoading || state.loaded?.type !== activeFilter || state.loaded.query !== query;

  return {
    activeFilter,
    setActiveFilter,
    searchQuery,
    setSearchQuery,
    sessions: state.sessions,
    loaded: state.loaded,
    isLoading,
    error: isLoading ? '' : state.error,
    hasMore: !isLoading && state.nextCursor !== null,
    isLoadingMore: state.isLoadingMore,
    loadMoreError: state.loadMoreError,
    loadMore: loader.loadMore,
  };
}

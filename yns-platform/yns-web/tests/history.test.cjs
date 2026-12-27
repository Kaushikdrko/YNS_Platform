const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');
const ts = require('typescript');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');

function load(file, imports, globals = {}) {
  const { outputText } = ts.transpileModule(fs.readFileSync(path.join(__dirname, '..', file), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
  });
  const exports = {};
  vm.runInNewContext(outputText, {
    exports, require: (name) => imports[name] ?? require(name), URLSearchParams, ...globals,
  });
  return exports;
}

const { createHistoryLoader } = load('hooks/use-interview-history.ts', {
  '@/hooks/use-debounced-value': {},
  '@/lib/services/interview-assistant': {},
}, { Error }); // The host's, so `instanceof` works on the errors sent here.

const page = (ids, cursor = null) => ({
  sessions: ids.map((id) => ({ session_id: id })), next_cursor: cursor,
});
const all = { type: 'all', query: '' };

// A server whose replies the test sends, in any order.
function setup() {
  const requests = [];
  let state;
  const loader = createHistoryLoader(
    (options) => new Promise((resolve, reject) => requests.push({ options, resolve, reject })),
    (next) => { state = next; },
  );
  return {
    loader,
    requests,
    state: () => state,
    ids: () => Array.from(state.sessions, (session) => session.session_id),
    async reply(index, value) {
      if (value instanceof Error) requests[index].reject(value);
      else requests[index].resolve(value);
      await new Promise((resolve) => setImmediate(resolve));
    },
  };
}

const sent = (request) => ({ ...request.options });

test('pages are added in order, and the last one ends the list', async () => {
  const history = setup();
  history.loader.start(all);
  assert.equal(history.state().isLoading, true);
  await history.reply(0, page(['a', 'b'], 'next'));

  history.loader.loadMore();
  history.loader.loadMore(); // A second click while the page is on its way.
  assert.equal(history.requests.length, 2);
  assert.deepEqual(sent(history.requests[1]), { type: 'all', query: '', cursor: 'next' });
  // An interview that is already listed is not listed twice.
  await history.reply(1, page(['b', 'c']));

  assert.deepEqual(history.ids(), ['a', 'b', 'c']);
  assert.equal(history.state().nextCursor, null);
  history.loader.loadMore();
  assert.equal(history.requests.length, 2);
});

test('a late reply for an old search never replaces a newer one', async () => {
  const history = setup();
  history.loader.start({ type: 'all', query: 'old' });
  history.loader.start({ type: 'technical', query: 'new' });
  await history.reply(1, page(['new']));
  await history.reply(0, page(['old'], 'old cursor'));

  assert.deepEqual(history.ids(), ['new']);
  assert.equal(history.state().nextCursor, null);

  history.loader.start({ type: 'all', query: 'older' });
  history.loader.start(all);
  await history.reply(3, page(['latest']));
  await history.reply(2, new Error('late failure'));
  assert.deepEqual(history.ids(), ['latest']);
  assert.equal(history.state().error, '');
});

test('a new search during "Load more" starts again, and drops the late page', async () => {
  for (const late of [page(['b'], 'stale'), new Error('late failure')]) {
    const history = setup();
    history.loader.start(all);
    await history.reply(0, page(['a'], 'next'));
    history.loader.loadMore();

    history.loader.start({ type: 'all', query: 'bake' });
    assert.deepEqual(history.ids(), []);
    assert.equal(history.state().isLoadingMore, false);
    assert.deepEqual(sent(history.requests[2]), { type: 'all', query: 'bake' });
    await history.reply(2, page(['found'], 'more'));
    await history.reply(1, late);

    assert.deepEqual(history.ids(), ['found']);
    assert.equal(history.state().nextCursor, 'more');
    assert.equal(history.state().loadMoreError, '');
  }
});

test('a failed "Load more" keeps the list and can be tried again', async () => {
  const history = setup();
  history.loader.start(all);
  await history.reply(0, page(['a'], 'next'));
  history.loader.loadMore();
  await history.reply(1, new Error('Offline.'));

  assert.deepEqual(history.ids(), ['a']);
  assert.equal(history.state().loadMoreError, 'Offline.');
  assert.equal(history.state().error, '');

  history.loader.loadMore();
  assert.equal(history.state().loadMoreError, '');
  assert.equal(history.requests[2].options.cursor, 'next');
  await history.reply(2, page(['b']));
  assert.deepEqual(history.ids(), ['a', 'b']);
});

test('nothing changes after the page is left', async () => {
  const history = setup();
  history.loader.start(all);
  history.loader.cancel();
  await history.reply(0, page(['a']));

  assert.deepEqual(history.ids(), []);
});

test('the request names only the parameters in use', async () => {
  const urls = [];
  const { getSessionHistory } = load('lib/services/interview-assistant.ts', {
    '@/lib/firebase/client': { getFirebaseIdToken: async () => 't' },
    '@/lib/services/limit-messages': {},
    '@/lib/utils/api-client': { API_BASE_URL: 'http://api' },
  }, {
    fetch: async (url) => {
      urls.push(String(url).replace('http://api', ''));
      return { ok: true, status: 200, json: async () => page([]) };
    },
    AbortController, setTimeout, clearTimeout, Error,
  });

  await getSessionHistory();
  await getSessionHistory({ type: 'all', query: '  ' });
  await getSessionHistory({ limit: 4 });
  await getSessionHistory({ type: 'job_posting', query: ' a&b ', cursor: 'c=' });

  assert.deepEqual(urls, [
    '/api/sessions/', '/api/sessions/', '/api/sessions/?limit=4',
    '/api/sessions/?q=a%26b&type=job_posting&cursor=c%3D',
  ]);
});

function render(history) {
  const element = (tag) => function Stub({ children, ...props }) {
    return React.createElement(tag, props, children);
  };
  const { default: HistoryPage } = load('app/history/page.tsx', {
    'next/link': { default: element('a') },
    '@/components/dashboard/Sidebar': { Sidebar: () => null },
    '@/components/ui/input': { Input: element('input') },
    '@/components/history/HistoryLoadMore': load('components/history/HistoryLoadMore.tsx', {
      'lucide-react': { Loader2: () => null },
    }),
    '@/lib/utils': { cn: (...names) => names.filter(Boolean).join(' ') },
    '@/hooks/use-interview-history': {
      useInterviewHistory: () => ({
        activeFilter: 'all', searchQuery: '', sessions: [], loaded: all, isLoading: false,
        error: '', hasMore: false, isLoadingMore: false, loadMoreError: '',
        setActiveFilter() {}, setSearchQuery() {}, loadMore() {}, ...history,
      }),
    },
  });
  return renderToStaticMarkup(React.createElement(HistoryPage));
}

test('an empty list says why it is empty', () => {
  assert.match(render({}), /No completed sessions yet/);
  const resume = (query) => ({ activeFilter: 'resume', loaded: { type: 'resume', query } });
  assert.match(render(resume('')), /No resume-based sessions yet/);
  assert.match(render(resume('x')), /No matching sessions/);
  // Text still being typed changes nothing until its results arrive.
  assert.match(render({ searchQuery: 'x' }), /No completed sessions yet/);
  assert.doesNotMatch(render({ isLoading: true }), /sessions yet|No matching/);
  assert.doesNotMatch(render({ error: 'Offline.' }), /sessions yet|No matching/);
});

test('"Load more" shows only when there is more, and offers a retry after a failure', () => {
  const sessions = [{
    session_id: 'a', session_type: 'mixed', completed_at: null, question_count: 3,
    answered_count: 1, average_rating: null, duration_minutes: null,
  }];

  assert.doesNotMatch(render({ sessions }), /Load more/);
  assert.match(render({ sessions, hasMore: true }), /Load more/);
  const failed = render({ sessions, hasMore: true, loadMoreError: 'Offline.' });
  assert.match(failed, /Offline\./);
  assert.match(failed, /Try again/);
  assert.match(failed, /General Interview/);
});

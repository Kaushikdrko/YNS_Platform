const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

function load(file, modules = {}, globals = {}) {
  const { outputText } = ts.transpileModule(fs.readFileSync(path.join(__dirname, '..', file), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, jsx: ts.JsxEmit.ReactJSX },
  });
  const exports = {};
  vm.runInNewContext(outputText, { exports, require: (name) => modules[name], ...globals });
  return exports;
}

const rules = load('lib/interview-answers.ts');
const mainAnswer = 'I made the sign.';
const followUp = { kind: 'probe', question: 'What did the sign say?', reply_text: null };
const savedTurn = (extra = {}) => ({
  turn_index: 0,
  answer_text: mainAnswer,
  answer_version: 1,
  evaluation_status: 'pending',
  evaluation: null,
  follow_up: null,
  ...extra,
});

function fakeServer({ decision = 'follow-up', turns = [] } = {}) {
  const calls = [];
  const server = {
    calls,
    detail: { session_id: 's1', status: 'in_progress', turns: [...turns] },
    async fetch(url, { method, body, signal }) {
      const endpoint = new URL(url).pathname.replace('/api/sessions/s1', '');
      const data = body ? JSON.parse(body) : null;
      calls.push({ endpoint, data });
      const response = (json, status = 200) => ({ ok: status === 200, status, json: async () => json });

      if (endpoint === '/turns' && method === 'POST') {
        const previous = server.detail.turns[data.turn_index];
        if (previous?.follow_up && previous.answer_text !== data.answer_text) {
          return response({ detail: { code: 'answer_locked' } }, 409);
        }
        const turn = savedTurn({
          turn_index: data.turn_index,
          answer_text: data.answer_text,
          answer_version: (previous?.answer_version ?? 0) + 1,
          evaluation_status: data.answer_text ? 'pending' : 'not_needed',
        });
        server.detail.turns[data.turn_index] = turn;
        return response(turn);
      }
      if (endpoint.endsWith('/follow-up')) {
        const turn = server.detail.turns[0];
        if (decision === 'newer' || decision === 'newer locked') {
          const turn = savedTurn({
            answer_text: 'Another tab updated the answer.',
            answer_version: 2,
            follow_up: decision === 'newer locked' ? followUp : null,
          });
          server.detail.turns[0] = turn;
          return response({ turn, transition: null });
        }
        if (!turn.answer_text || turn.answer_version > 1) return response({ turn, transition: null });
        if (decision === 'failure') return response({ detail: 'Unavailable' }, 503);
        if (decision === 'timeout') return new Promise((_, reject) => {
          signal.addEventListener('abort', () => { server.aborted = true; reject(new Error('aborted')); }, { once: true });
        });
        if (decision === 'follow-up') {
          server.detail.turns[0] = { ...turn, follow_up: followUp };
          return response({ turn: server.detail.turns[0], transition: null });
        }
        return response({ turn, transition: 'Let’s move to a different project.' });
      }
      if (endpoint.endsWith('/follow-up/reply')) {
        const turn = server.detail.turns[0];
        if (!turn.follow_up) return response({ detail: { code: 'follow_up_not_found' } }, 404);
        if (turn.follow_up.reply_text !== null) {
          return response({ detail: { code: 'follow_up_answered' } }, 409);
        }
        const saved = {
          ...turn,
          answer_version: turn.answer_version + Number(Boolean(data.reply_text)),
          follow_up: { ...turn.follow_up, reply_text: data.reply_text },
        };
        server.detail.turns[0] = saved;
        return response(saved);
      }
      if (endpoint.endsWith('/evaluate')) return response(server.detail.turns[0]);
      if (endpoint === '/finish') {
        const current = data.answer ? server.detail.turns[data.answer.turn_index] : null;
        if (current?.follow_up && current.answer_text !== data.answer.answer_text) {
          return response({ detail: { code: 'answer_locked' } }, 409);
        }
        if (current && current.answer_version !== data.answer.base_version) {
          return response({ detail: { code: 'answer_conflict', current } }, 409);
        }
        return response({ session_id: 's1', status: 'completed' });
      }
      if (endpoint === '') return response(server.detail);
      throw new Error('Unexpected test endpoint');
    },
  };
  return server;
}

function memoryStorage() {
  const items = new Map();
  return {
    get length() { return items.size; },
    key: (index) => [...items.keys()][index] ?? null,
    getItem: (key) => items.get(key) ?? null,
    setItem: (key, value) => items.set(key, value),
    removeItem: (key) => items.delete(key),
  };
}

function openPage(server, { localStorage = memoryStorage(), total = 6, auth = async () => 'test-token' } = {}) {
  const cells = [];
  let cursor = 0;
  let dirty = false;
  let result;
  const react = {
    useState(initial) {
      const at = cursor++;
      if (!(at in cells)) cells[at] = initial;
      return [cells[at], (next) => {
        const value = typeof next === 'function' ? next(cells[at]) : next;
        dirty ||= value !== cells[at];
        cells[at] = value;
      }];
    },
    useRef(initial) {
      const at = cursor++;
      return cells[at] ??= { current: initial };
    },
    useEffect() {},
    useCallback: (callback) => callback,
  };
  const timers = new Map();
  const setTimeout = (run, ms) => { const id = {}; timers.set(id, { run, ms }); return id; };
  const clearTimeout = (id) => timers.delete(id);
  const window = { localStorage, setTimeout, clearTimeout };
  const assistant = load('lib/services/interview-assistant.ts', {
    '@/lib/firebase/client': { getFirebaseIdToken: auth },
    '@/lib/utils/api-client': { API_BASE_URL: 'http://api.test' },
  }, { AbortController, AbortSignal, setTimeout, clearTimeout, fetch: server.fetch });
  const drafts = load('lib/answer-drafts.ts', {}, { window });
  const modules = {
    react,
    '@/lib/answer-drafts': drafts,
    '@/lib/interview-answers': rules,
    '@/lib/services/interview-assistant': assistant,
    '@/lib/practice-session': load('lib/practice-session.ts'),
  };
  const notices = {};
  const interview = {
    id: 's1',
    questions: Array.from({ length: total }, (_, index) => ({ question: 'Question ' + (index + 1) })),
    turns: [...server.detail.turns],
  };
  const navigations = [];
  modules['@/hooks/use-interview-answers'] = load('hooks/use-interview-answers.ts', modules);
  modules['@/hooks/use-interview-follow-up'] = load('hooks/use-interview-follow-up.ts', modules);
  modules['@/hooks/use-interview-finish'] = load('hooks/use-interview-finish.ts', {
    ...modules,
    'next/navigation': { useRouter: () => ({ push: (url) => navigations.push(url) }) },
  });
  const { useInterviewSession: runHook } = load('hooks/use-interview-session.ts', {
    ...modules,
    '@/hooks/use-interview-start': { useInterviewStart: () => ({ interview, hasStarted: true }) },
    '@/hooks/use-push-to-talk-transcription': {
      usePushToTalkTranscription: ({ onTranscript }) => {
        notices.transcript = onTranscript;
        return { cancel: async () => {} };
      },
    },
    '@/hooks/use-sign-out-drafts': { useSignOutDrafts: (stop) => {
      notices.signOut = () => { stop(); drafts.clearAllDrafts(); };
    } },
  }, { window });

  const render = () => {
    do {
      cursor = 0;
      dirty = false;
      result = runHook({ mode: 'general' });
    } while (dirty);
  };
  render();
  return {
    get current() { return result; },
    drafts,
    localStorage,
    navigations,
    render,
    transcript: (text) => notices.transcript(text),
    signOut: () => notices.signOut(),
    tick(ms) {
      for (const [id, timer] of [...timers]) {
        if (timer.ms !== ms) continue;
        timers.delete(id);
        timer.run();
      }
      render();
    },
    async settle() {
      await new Promise((resolve) => setImmediate(resolve));
      render();
    },
  };
}

function submitMain(page) {
  page.current.answer.change(mainAnswer);
  page.render();
  return page.current.submit();
}

const endpoints = (server) => server.calls.map((call) => call.endpoint);

test('submit saves once on a double click, then waits for a reply before scoring', async () => {
  const server = fakeServer();
  const page = openPage(server);
  const submit = submitMain(page);
  await page.current.submit();
  await submit;
  page.render();
  assert.deepEqual(endpoints(server), ['/turns', '/turns/0/follow-up']);
  assert.deepEqual(server.calls[1].data, { answer_version: 1 });
  assert.equal(page.current.question.number, 1);
  assert.equal(page.current.exchange.open.question, followUp.question);
  page.current.answer.change('A late edit');
  page.render();
  assert.equal(page.current.answer.value, mainAnswer);

  page.current.exchange.change('Opening hours.');
  page.render();
  page.transcript('And the room number.');
  page.render();
  page.tick(250);
  await page.current.exchange.sendReply(false);
  page.render();
  assert.deepEqual(server.calls[2].data, { reply_text: 'Opening hours. And the room number.', base_version: 1 });
  assert.deepEqual(endpoints(server), ['/turns', '/turns/0/follow-up', '/turns/0/follow-up/reply', '/turns/0/evaluate']);
  assert.equal(page.current.question.number, 2);
  assert.equal(page.drafts.readDraft('s1', 0, 'reply'), null);
});

for (const [decision, link] of [['move on', 'Let’s move to a different project.'], ['failure', null]]) {
  test('a decision of ' + decision + ' advances and scores without another click', async () => {
    const server = fakeServer({ decision });
    const page = openPage(server);
    await submitMain(page);
    page.render();
    assert.equal(page.current.question.number, 2);
    assert.equal(page.current.question.transition, link);
    assert.equal(page.current.answer.error, '');
    assert.deepEqual(endpoints(server), ['/turns', '/turns/0/follow-up', '/turns/0/evaluate']);
  });
}

test('a stalled interviewer is thinking for up to ten seconds, then advances silently', async () => {
  const server = fakeServer({ decision: 'timeout' });
  const page = openPage(server);
  const submit = submitMain(page);
  await page.settle();
  assert.equal(page.current.exchange.activity, 'thinking');
  assert.equal(page.current.question.number, 1);
  await page.current.submit();
  assert.deepEqual(endpoints(server), ['/turns', '/turns/0/follow-up']);

  page.tick(10_000);
  await submit;
  page.render();
  assert.equal(server.aborted, true);
  assert.equal(page.current.question.number, 2);
  assert.equal(page.current.question.transition, null);
  assert.equal(page.current.answer.error, '');
  assert.equal(endpoints(server).at(-1), '/turns/0/evaluate');
});

test('the follow-up deadline includes a stalled auth lookup', async () => {
  const server = fakeServer();
  let tokens = 0;
  const page = openPage(server, {
    auth: () => ++tokens === 2 ? new Promise(() => {}) : Promise.resolve('test-token'),
  });
  const submit = submitMain(page);
  await page.settle();
  assert.equal(page.current.exchange.activity, 'thinking');
  page.tick(10_000);
  await submit;
  page.render();
  assert.equal(page.current.question.number, 2);
  assert.deepEqual(endpoints(server), ['/turns', '/turns/0/evaluate']);
});

test('refresh restores an open follow-up and its draft, and sign-out clears the draft', () => {
  const server = fakeServer({ turns: [savedTurn({ follow_up: followUp })] });
  const first = openPage(server);
  first.current.exchange.change('A draft reply.');
  first.drafts.writeDraft('s1', 0, { text: 'An old main draft.', baseVersion: 0 });
  const resumed = openPage(server, { localStorage: first.localStorage, total: 8 });
  assert.equal(resumed.current.question.number, 1);
  assert.equal(resumed.current.question.total, 8);
  assert.equal(resumed.current.question.canOpen(1), true);
  assert.equal(resumed.current.answer.value, mainAnswer);
  assert.equal(resumed.current.exchange.value, 'A draft reply.');
  assert.deepEqual(endpoints(server), []);
  resumed.signOut();
  assert.equal(resumed.drafts.readDraft('s1', 0, 'reply'), null);
  assert.equal(resumed.drafts.readDraft('s1', 0), null);
});

test('a final reply saved elsewhere is shown without discarding the local text', async () => {
  const server = fakeServer({ turns: [savedTurn({ follow_up: followUp })] });
  const page = openPage(server);
  page.current.exchange.change('My unsent reply.');
  page.render();
  server.detail.turns[0] = savedTurn({ answer_version: 2, follow_up: { ...followUp, reply_text: 'The saved reply.' } });

  await page.current.exchange.sendReply(false);
  page.render();
  assert.deepEqual(endpoints(server), ['/turns/0/follow-up/reply', '']);
  assert.equal(page.current.exchange.open, null);
  assert.equal(page.current.exchange.followUp.reply_text, 'The saved reply.');
  assert.equal(page.current.exchange.notice.unsent, 'My unsent reply.');
  assert.equal(page.current.answer.canMoveOn, true);
});

test('skipping a follow-up saves blank text and then scores', async () => {
  const server = fakeServer({ turns: [savedTurn({ follow_up: followUp })] });
  const page = openPage(server);
  await page.current.exchange.sendReply(true);
  page.render();
  assert.deepEqual(server.calls[0].data, { reply_text: '', base_version: 1 });
  assert.equal(server.detail.turns[0].answer_version, 1);
  assert.deepEqual(endpoints(server), ['/turns/0/follow-up/reply', '/turns/0/evaluate']);
  assert.equal(page.current.question.number, 2);
});

test('an edited answer still requests the next step to start queue scoring', async () => {
  const server = fakeServer({ turns: [savedTurn()] });
  const page = openPage(server);
  page.current.question.goTo(0);
  page.render();
  page.current.answer.change('I made the entrance sign.');
  page.render();
  await page.current.submit();
  page.render();
  assert.equal(page.current.question.number, 2);
  assert.equal(page.current.question.transition, null);
  assert.deepEqual(endpoints(server), ['/turns', '/turns/0/follow-up', '/turns/0/evaluate']);
  assert.deepEqual(server.calls[1].data, { answer_version: 2 });
});

test('a reply to a follow-up that no longer exists moves on', async () => {
  const server = fakeServer({ turns: [savedTurn({ follow_up: followUp })] });
  const page = openPage(server);
  page.current.exchange.change('My reply.');
  page.render();
  server.detail.turns[0] = savedTurn();
  await page.current.exchange.sendReply(false);
  page.render();
  assert.equal(page.current.question.number, 2);
  assert.equal(page.current.exchange.notice, null);
  assert.deepEqual(endpoints(server), ['/turns/0/follow-up/reply', '/turns/0/evaluate']);
});

test('the last question opens the finish step automatically', async () => {
  const server = fakeServer({ decision: 'move on' });
  const page = openPage(server, { total: 1 });
  await submitMain(page);
  page.render();
  assert.equal(page.current.finish.reason, 'finish');
  assert.equal(page.current.question.number, 1);
});

test('ending early can finish with an open follow-up and no unsaved main answer', async () => {
  const server = fakeServer({ turns: [savedTurn({ follow_up: followUp })] });
  const page = openPage(server);
  page.current.exchange.change('My unfinished reply.');
  page.render();
  page.current.finish.open('end');
  page.render();
  assert.equal(page.current.finish.hasOpenFollowUp, true);
  assert.equal(page.current.finish.unsavedQuestions.length, 0);
  await page.current.finish.confirm();
  assert.deepEqual(server.calls, [{ endpoint: '/finish', data: { answer: null } }]);
  assert.equal(page.drafts.readDraft('s1', 0, 'reply'), null);
  assert.deepEqual(page.navigations, ['/practice/session/s1/feedback']);
});

test('a newer answer returned by the interviewer stays a conflict on the old base version', async () => {
  const server = fakeServer({ decision: 'newer' });
  const page = openPage(server);
  await submitMain(page);
  page.render();

  assert.equal(page.current.question.number, 1);
  assert.equal(page.current.answer.conflict.current.answer_version, 2);
  assert.equal(page.current.answer.value, mainAnswer);
  assert.deepEqual(endpoints(server), ['/turns', '/turns/0/follow-up']);
  page.current.finish.open('end');
  page.render();
  await page.current.finish.confirm();
  assert.equal(server.calls[2].data.answer.base_version, 1);
  assert.equal(server.detail.turns[0].answer_text, 'Another tab updated the answer.');
});

for (const action of ['save', 'finish', 'decision']) {
  test('a locked answer keeps the unsent text after ' + action + ' and refresh', async () => {
    const server = fakeServer({
      decision: action === 'decision' ? 'newer locked' : 'follow-up',
      turns: action === 'decision' ? [] : [savedTurn()],
    });
    const page = openPage(server);
    if (action !== 'decision') {
      page.current.question.goTo(0);
      page.render();
    }
    page.current.answer.change(mainAnswer + ' An unsent edit.');
    page.render();
    assert.equal(page.drafts.readDraft('s1', 0)?.text, mainAnswer + ' An unsent edit.');
    if (action !== 'decision') {
      server.detail.turns[0] = savedTurn({
        answer_text: 'Another tab updated the answer.', answer_version: 2, follow_up: followUp,
      });
    }
    if (action === 'finish') {
      page.current.finish.open('end');
      page.render();
      await page.current.finish.confirm();
      assert.deepEqual(endpoints(server), ['/finish', '']);
    } else {
      await page.current.submit();
    }
    page.render();
    assert.equal(page.current.finish.reason, null);
    assert.equal(page.current.answer.value, 'Another tab updated the answer.');
    assert.equal(page.current.answer.lockedDraft, mainAnswer + ' An unsent edit.');
    assert.equal(page.current.exchange.open.question, followUp.question);
    assert.equal(page.drafts.readDraft('s1', 0)?.text, mainAnswer + ' An unsent edit.');

    const resumed = openPage(server, { localStorage: page.localStorage });
    assert.equal(resumed.current.answer.lockedDraft, mainAnswer + ' An unsent edit.');
    assert.match(renderQuestion(resumed).html, /Your unsent answer.*copy this text into your reply/);
    resumed.current.finish.open('end');
    resumed.render();
    assert.equal(resumed.current.finish.unsavedQuestions.length, 0);

    if (action === 'finish') {
      await resumed.current.finish.confirm();
      assert.deepEqual(server.calls.at(-1).data, { answer: null });
      assert.equal(resumed.drafts.readDraft('s1', 0), null);
    } else if (action === 'save') {
      resumed.current.answer.takeSaved();
      resumed.render();
      assert.equal(resumed.current.answer.lockedDraft, '');
      assert.equal(resumed.drafts.readDraft('s1', 0), null);
    } else {
      resumed.current.finish.close();
      resumed.render();
      await resumed.current.exchange.sendReply(true);
      assert.equal(resumed.drafts.readDraft('s1', 0), null);
    }
  });
}

function renderQuestion(page) {
  const React = require('react');
  const { renderToStaticMarkup } = require('react-dom/server');
  const effects = [];
  const focused = [];
  const box = () => null;
  const fakeReact = (field) => ({
    useRef: () => ({ current: { focus: () => focused.push(field) } }),
    useEffect: (effect) => effects.push(effect),
  });
  const modules = {
    react: fakeReact('answer'),
    'react/jsx-runtime': require('react/jsx-runtime'),
    'lucide-react': new Proxy({}, { get: () => box }),
    '@/components/practice/AnswerConflict': { AnswerConflict: box },
    '@/components/practice/VoicePanel': { VoicePanel: box },
    '@/lib/interview-answers': rules,
    '@/lib/practice-session': load('lib/practice-session.ts'),
  };
  modules['@/components/practice/FollowUpReplyPanel'] = load('components/practice/FollowUpReplyPanel.tsx', {
    ...modules,
    react: fakeReact('reply'),
  });
  const { QuestionAnswerPanel } = load('components/practice/QuestionAnswerPanel.tsx', modules);
  const html = renderToStaticMarkup(React.createElement(QuestionAnswerPanel, { interview: page.current }));
  effects.forEach((effect) => effect());
  return { html, focused };
}

test('the open follow-up announces the question and focuses the reply field', () => {
  const page = openPage(fakeServer({ turns: [savedTurn({ follow_up: followUp })] }));
  const { html, focused } = renderQuestion(page);
  assert.match(html, /role="status"[^>]*>Follow-up question\. What did the sign say\?/);
  assert.match(html, /id="follow-up-reply" aria-describedby="follow-up-question"/);
  assert.match(html, /I made the sign\./);
  assert.doesNotMatch(html, /id="interview-answer"|Next Question/);
  assert.deepEqual(focused, ['reply']);
});

test('automatic advance focuses the next answer but leaves initial and finish focus alone', async () => {
  const page = openPage(fakeServer({ decision: 'move on' }), { total: 2 });
  assert.deepEqual(renderQuestion(page).focused, []);
  await submitMain(page);
  page.render();
  assert.deepEqual(renderQuestion(page).focused, ['answer']);

  const final = openPage(fakeServer({ decision: 'move on' }), { total: 1 });
  await submitMain(final);
  final.render();
  assert.equal(final.current.finish.reason, 'finish');
  assert.deepEqual(renderQuestion(final).focused, []);
});

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');

function load(file, modules = {}, globals = {}) {
  const source = ts.transpileModule(fs.readFileSync(path.join(__dirname, '..', file), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, jsx: ts.JsxEmit.ReactJSX },
  }).outputText;
  const exports = {};
  const require_ = (name) => {
    assert.ok(name in modules, `${file} needs a mock for ${name}`);
    return modules[name];
  };
  // The host Error, so `instanceof Error` works on errors thrown by the mocks.
  vm.runInNewContext(source, { exports, require: require_, Error, ...globals });
  return exports;
}

const helpers = load('lib/practice-session.ts');

// Enough of React to run one hook: state, refs, and effects that rerun when their inputs change.
function renderHook(hook) {
  const cells = [];
  let cursor = 0;
  let effects = [];
  let dirty = false;
  const react = {
    useState(initial) {
      const at = cursor++;
      if (!(at in cells)) cells[at] = typeof initial === 'function' ? initial() : initial;
      return [cells[at], (next) => {
        const value = typeof next === 'function' ? next(cells[at]) : next;
        dirty ||= value !== cells[at];
        cells[at] = value;
      }];
    },
    useRef(initial) {
      const at = cursor++;
      cells[at] ??= { current: initial };
      return cells[at];
    },
    useEffect(run, inputs) {
      const at = cursor++;
      const before = cells[at];
      if (before && inputs.every((input, index) => input === before.inputs[index])) return;
      effects.push(() => {
        before?.cleanup?.();
        cells[at] = { inputs, cleanup: run() };
      });
    },
  };
  let result;
  const run = hook(react);
  const render = () => {
    do {
      dirty = false;
      cursor = 0;
      effects = [];
      result = run();
      effects.forEach((effect) => effect());
    } while (dirty);
  };
  render();
  return {
    get current() { return result; },
    async settle() {
      await new Promise((resolve) => setImmediate(resolve));
      render();
    },
    render,
  };
}

// The real creation-key rules, with the server faked: one session per key, as item 3 built it.
class AssistantError extends Error {}

function startInterview(mode, failures, refusal) {
  const items = new Map();
  let ids = 0;
  const creationKey = load('lib/creation-key.ts', {}, {
    window: { sessionStorage: { getItem: (k) => items.get(k) ?? null, setItem: (k, v) => items.set(k, v), removeItem: (k) => items.delete(k) } },
    crypto: { randomUUID: () => `key-${(ids += 1)}` },
  });
  const sent = [];
  const sessions = new Map();
  const plan = { questions: [{ id: 'q', text: 'What problem do you want to solve?' }] };
  const service = {
    AssistantError,
    getAssistantSessionType: (value) => (value === 'general' ? 'mixed' : value),
    async createAssistantSession(_type, _options, key) {
      sent.push(key);
      if (refusal) throw refusal;
      if (!sessions.has(key)) sessions.set(key, `session-${sessions.size + 1}`);
      // The server saved it, then the reply was lost.
      if (failures-- > 0) throw new Error('The AI service took too long to answer.');
      return { session_id: sessions.get(key), session_plan: plan };
    },
    async getSessionDetail() {
      return { status: 'in_progress', session_plan: plan, turns: [] };
    },
  };
  const jobPosting = {
    behavioralStyle: 'general',
    setJobPostingError() {},
    savePosting: async (onSaved) => onSaved(),
  };
  const router = { replace() {} };
  const page = renderHook((react) => {
    const { useInterviewStart } = load('hooks/use-interview-start.ts', {
      react,
      'next/navigation': { useRouter: () => router },
      '@/lib/answer-drafts': { clearSessionDrafts() {} },
      '@/lib/creation-key': creationKey,
      '@/lib/practice-session': helpers,
      '@/lib/services/interview-assistant': service,
    });
    return () => useInterviewStart({ mode, urlSessionId: null, jobPosting, onCreated() {} });
  });
  return { page, sent, sessions };
}

for (const mode of ['technical', 'resume', 'general']) {
  test(`retrying a failed ${mode} interview reuses its key and makes one session`, async () => {
    const { page, sent, sessions } = startInterview(mode, 2);
    await page.settle();
    for (let attempt = 0; attempt < 2; attempt += 1) {
      assert.equal(page.current.interview, null);
      assert.equal(page.current.error, 'The AI service took too long to answer.');
      const { buttons } = screen(mode, { error: page.current.error, isResumeBlocked: mode === 'resume' }, page.current.retry);
      buttons['Try Again']();
      page.render();
      assert.equal(page.current.error, '');
      await page.settle();
    }
    assert.equal(page.current.interview.id, 'session-1');
    assert.deepEqual(sent, ['key-1', 'key-1', 'key-1']);
    assert.equal(sessions.size, 1);
  });
}

for (const mode of ['behavioral', 'job_posting']) {
  test(`a failed ${mode} interview goes back to setup and reuses its key`, async () => {
    const { page, sent, sessions } = startInterview(mode, 1);
    await page.current.start();
    page.render();
    await page.settle();
    assert.equal(page.current.hasStarted, false);
    assert.equal(page.current.interview, null);
    await page.current.start();
    page.render();
    await page.settle();
    assert.equal(page.current.interview.id, 'session-1');
    assert.deepEqual(sent, ['key-1', 'key-1']);
    assert.equal(sessions.size, 1);
  });
}

for (const mode of ['technical', 'resume', 'general', 'behavioral', 'job_posting']) {
  test(`the daily limit has its own screen in ${mode} mode, with no retry`, async () => {
    const refusal = Object.assign(new AssistantError('Come back tomorrow.'), { code: 'daily_limit_reached' });
    const { page } = startInterview(mode, 0, refusal);
    if (!page.current.hasStarted) await page.current.start();
    page.render();
    await page.settle();
    assert.equal(page.current.dailyLimitMessage, 'Come back tomorrow.');
    assert.equal(page.current.error, '');

    const { html, buttons } = screen(mode, { dailyLimitMessage: page.current.dailyLimitMessage });
    assert.match(html, /That.*s all for today.*Come back tomorrow\..*href="\/history"/);
    assert.equal(buttons['Try Again'], undefined);
  });
}

// Which screen the page shows, with every piece of it replaced by its name.
function screen(mode, session, retry) {
  const buttons = {};
  const box = ({ children }) => React.createElement('div', null, children);
  const link = { default: ({ children, href }) => React.createElement('a', { href }, children) };
  const ui = {
    react: React,
    'react/jsx-runtime': require('react/jsx-runtime'),
    'next/link': link,
    'lucide-react': { AlertCircle: () => null, ChevronRight: () => null },
    '@/components/ui/card': { Card: box, CardContent: box },
    '@/components/ui/button': {
      Button: ({ children, onClick }) => {
        buttons[children] = onClick;
        return React.createElement('button', null, children);
      },
      buttonVariants: () => '',
    },
  };
  const stub = (name) => ({ [name]: (props) => React.createElement('p', null, name, ' ', props.title, ' ', props.description, ' ', props.error, ' ', props.linkPath) });
  const { PracticeSession } = load('components/practice/PracticeSession.tsx', {
    react: React,
    'react/jsx-runtime': require('react/jsx-runtime'),
    'next/link': link,
    'next/navigation': { useSearchParams: () => new URLSearchParams({ mode }) },
    'lucide-react': { ChevronRight: () => null, Clock3: () => null, X: () => null },
    '@/components/dashboard/Sidebar': { Sidebar: () => null },
    ...Object.fromEntries(
      ['EndSessionDialog', 'JobPostingSetup', 'PreparingInterview', 'QuestionAnswerPanel', 'SessionSidebar']
        .map((name) => [`@/components/practice/${name}`, stub(name)]),
    ),
    '@/components/practice/InterviewNotice': load('components/practice/InterviewNotice.tsx', ui),
    '@/components/practice/ResumeNotReady': load('components/practice/ResumeNotReady.tsx', ui),
    '@/components/ui/alert': { Alert: ({ children }) => children },
    '@/hooks/use-interview-session': {
      useInterviewSession: () => ({ session: { id: null, error: '', ended: null, timeSeconds: 0, hasStarted: true, ...session }, finish: {}, voice: {}, exchange: { isBusy: false }, retry }),
    },
    '@/hooks/use-job-posting': { useJobPosting: () => ({}), useSavedJobPostingLoad() {} },
    '@/lib/practice-session': helpers,
  }, { URLSearchParams });
  return { html: renderToStaticMarkup(React.createElement(PracticeSession)), buttons };
}

test('a failed plan shows the reason and a way back, never a question', () => {
  for (const mode of ['technical', 'general', 'behavioral', 'job_posting']) {
    const { html } = screen(mode, { error: 'Too slow.' }, () => {});
    assert.match(html, /Your interview could not be prepared.*Too slow\..*Try Again.*href="\/practice"/);
    assert.doesNotMatch(html, /QuestionAnswerPanel/);
  }
});

test('resume and setup keep their own screens', () => {
  assert.match(screen('resume', { error: 'No resume.', isResumeBlocked: true }).html, /Resume questions are not ready yet/);
  for (const mode of ['behavioral', 'job_posting']) {
    assert.match(screen(mode, { error: 'Too slow.', hasStarted: false }).html, /JobPostingSetup/);
  }
});

test('questions appear only once there is a saved interview', () => {
  assert.doesNotMatch(screen('technical', { isPreparingInterview: true }).html, /QuestionAnswerPanel/);
  assert.match(screen('technical', { id: 'session-1' }).html, /QuestionAnswerPanel/);
});

test('the request deadline includes a stalled token lookup and ignores a late token', async () => {
  const limits = [];
  const lateTokens = [];
  let fetches = 0;
  const service = load('lib/services/interview-assistant.ts', {
    '@/lib/firebase/client': { getFirebaseIdToken: () => new Promise((resolve) => lateTokens.push(resolve)) },
    '@/lib/utils/api-client': { API_BASE_URL: 'http://api.test' },
    '@/lib/services/limit-messages': load('lib/services/limit-messages.ts'),
  }, {
    process: { env: {} },
    AbortController,
    setTimeout: (run, ms) => { limits.push(ms); queueMicrotask(run); },
    clearTimeout() {},
    fetch: async () => { fetches += 1; },
  });
  const calls = [
    () => service.getSessionDetail('s'),
    () => service.createAssistantSession('technical', {}, 'key'),
    () => service.generateAssistantReport('s'),
    () => service.getAssistantReport('s'),
  ];
  for (const call of calls) await assert.rejects(call(), /took too long/);
  assert.deepEqual(limits, [30000, 180000, 180000, 180000]);
  for (const resolve of lateTokens) resolve('late token');
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(fetches, 0);
});

test('the request still times out when a response body stalls after fetch', async () => {
  let expire;
  let finishBody;
  let startedReading;
  const reading = new Promise((resolve) => { startedReading = resolve; });
  const service = load('lib/services/interview-assistant.ts', {
    '@/lib/firebase/client': { getFirebaseIdToken: async () => 'token' },
    '@/lib/utils/api-client': { API_BASE_URL: 'http://api.test' },
    '@/lib/services/limit-messages': load('lib/services/limit-messages.ts'),
  }, {
    AbortController,
    setTimeout: (run) => { expire = run; },
    clearTimeout() {},
    fetch: async () => ({
      ok: true,
      json: () => new Promise((resolve) => {
        finishBody = resolve;
        startedReading();
      }),
    }),
  });

  const request = service.getSessionDetail('s');
  await reading;
  expire();
  await assert.rejects(request, /took too long/);
  finishBody({ session_id: 'late' });
});

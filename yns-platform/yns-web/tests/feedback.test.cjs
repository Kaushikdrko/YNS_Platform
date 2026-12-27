const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

// The host Error, so `instanceof Error` works on errors thrown by the fakes.
function loadModule(file, modules, globals = {}) {
  const { outputText } = ts.transpileModule(fs.readFileSync(path.join(__dirname, '..', file), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, jsx: ts.JsxEmit.ReactJSX },
  });
  const exports = {};
  vm.runInNewContext(outputText, { exports, require: (name) => modules[name] ?? modules.other, Error, ...globals });
  return exports;
}

const limits = loadModule('lib/services/limit-messages.ts', {});
const assistant = loadModule('lib/services/interview-assistant.ts', {
  '@/lib/services/limit-messages': limits,
  other: {},
});
const { AssistantError } = assistant;

const evaluation = (...scores) => ({
  dimensions: scores.map(([name, score]) => ({ name, score })),
});

test('the strongest area goes by average, not by the single highest score', () => {
  const evaluations = [
    evaluation(['specificity', 4], ['ownership', 5], ['leadership', 5]),
    null,
    evaluation(['specificity', 4], ['ownership', 1]),
  ];

  assert.equal(assistant.strongestSkill(evaluations), 'Specificity (4/5)');
});

test('an average below 3 is not called a strength', () => {
  assert.equal(assistant.strongestSkill([evaluation(['specificity', 1])]), 'Still building');
  assert.equal(
    assistant.strongestSkill([evaluation(['specificity', 3]), evaluation(['specificity', 2])]),
    'Still building',
  );
  assert.equal(assistant.strongestSkill([evaluation(['specificity', 3])]), 'Specificity (3/5)');
});

test('old skill names alone give no strongest area', () => {
  assert.equal(assistant.strongestSkill([evaluation(['leadership', 5]), null]), undefined);
});

test('skill names are readable, old ones too', () => {
  assert.equal(assistant.skillName('alignment_to_passion'), 'Alignment to your purpose');
  assert.equal(assistant.skillName('team_work'), 'Team work');
});

function renderReportCard(report) {
  const React = require('react');
  const { renderToStaticMarkup } = require('react-dom/server');
  const card = ts.transpileModule(
    fs.readFileSync(path.join(__dirname, '..', 'components/practice/AssistantReportCard.tsx'), 'utf8'),
    {
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        target: ts.ScriptTarget.ES2020,
        jsx: ts.JsxEmit.ReactJSX,
      },
    },
  ).outputText;
  // Icons and UI wrappers only pass their children through here.
  const stubs = new Proxy({}, { get: () => ({ children }) => children ?? null });
  const exports = {};
  vm.runInNewContext(card, {
    exports,
    require: (name) => (name === 'react/jsx-runtime' ? require(name) : stubs),
  });
  return renderToStaticMarkup(React.createElement(exports.AssistantReportCard, { report }));
}

// What the API returns for a report saved as plain text.
const point = (text, quote = null, questionId = null) => ({ text, quote, question_id: questionId });
const report = (strengths, growthAreas) => ({
  overall: 2,
  category_breakdown: [],
  strengths,
  growth_areas: growthAreas,
  recommended_next_steps: ['Old next step'],
});

test('the report card shows the text of an old report', () => {
  const html = renderReportCard(report([point('Old strength')], [point('Old growth area')]));

  for (const text of ['Old strength', 'Old growth area', 'Old next step']) assert.ok(html.includes(text));
  assert.ok(!html.includes('<blockquote'));
});

test('the report card says so when there are no strengths, and shows a growth quote', () => {
  const html = renderReportCard(report([], [point('Add a result.', 'and then we stopped', 1)]));

  assert.ok(html.includes('No clear strength stood out this time.'));
  assert.ok(html.includes('and then we stopped'));
  assert.ok(html.includes('Question 1'));
});

// The feedback page's hook, with the server and the clock faked.

const turn = (index, score) => ({
  turn_index: index,
  question: { id: `q${index}`, text: `Question ${index}?` },
  answer_text: 'An answer',
  evaluation: score ? { ...evaluation(['ownership', score]), overall: score, notable_strengths: [], notable_gaps: [] } : null,
});
const interview = (...scores) => ({
  session_id: 's1',
  session_type: 'mixed',
  status: 'completed',
  created_at: '2026-01-01T10:00:00Z',
  started_at: '2026-01-01T10:00:00Z',
  completed_at: '2026-01-01T10:05:00Z',
  session_plan: { questions: scores.map(() => ({})) },
  turns: scores.map((score, index) => turn(index, score)),
});

function fakeClock() {
  const timers = new Map();
  let now = 0;
  let nextId = 0;
  const add = (every) => (run, delay) => {
    nextId += 1;
    timers.set(nextId, { run, at: now + delay, every: every ? delay : null });
    return nextId;
  };
  const clear = (id) => timers.delete(id);
  return {
    globals: {
      setTimeout: add(false), setInterval: add(true), clearTimeout: clear, clearInterval: clear,
      Date: { now: () => now },
    },
    /** Time passes with the tab asleep, then every overdue timer fires before any reply arrives. */
    wake(duration) {
      now += duration;
      for (const [id, timer] of [...timers].filter(([, item]) => item.at <= now).sort((a, b) => a[1].at - b[1].at)) {
        if (!timers.has(id)) continue;
        if (timer.every) timer.at = now + timer.every;
        else timers.delete(id);
        timer.run();
      }
    },
    get pending() { return timers.size; },
    async advance(duration, afterEach) {
      const end = now + duration;
      for (;;) {
        const [id, timer] = [...timers].filter(([, item]) => item.at <= end).sort((a, b) => a[1].at - b[1].at)[0] ?? [];
        if (!timer) break;
        now = timer.at;
        if (timer.every) timer.at += timer.every;
        else timers.delete(id);
        timer.run();
        await afterEach();
      }
      now = end;
    },
  };
}

function openPage(server, sessionId = 's1') {
  const cells = [];
  let cursor = 0;
  let effects = [];
  let result;
  let dirty = false;
  let firstRender;
  let id = sessionId;
  const react = {
    useState(initial) {
      const at = cursor++;
      if (!(at in cells)) {
        const cell = { value: typeof initial === 'function' ? initial() : initial };
        // The same setter on every render, as in React.
        cell.set = (next) => {
          const value = typeof next === 'function' ? next(cell.value) : next;
          dirty ||= value !== cell.value;
          cell.value = value;
        };
        cells[at] = cell;
      }
      return [cells[at].value, cells[at].set];
    },
    useCallback: (callback) => callback,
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
  const clock = fakeClock();
  const service = {
    AssistantError,
    // Looked up on each call, so a test can change them.
    getSessionDetail: (...args) => server.getSessionDetail(...args),
    getAssistantReport: (...args) => server.getAssistantReport(...args),
    generateAssistantReport: (...args) => server.generateAssistantReport(...args),
    getReportStatus: (...args) => server.getReportStatus(...args),
  };
  const modules = { react, '@/lib/services/interview-assistant': service };
  modules['@/hooks/use-report-wait'] = loadModule('hooks/use-report-wait.ts', modules, clock.globals);
  const { useInterviewFeedback: runHook } = loadModule('hooks/use-interview-feedback.ts', modules);
  const render = () => {
    do {
      dirty = false;
      cursor = 0;
      effects = [];
      result = runHook(id);
      firstRender ??= result;
      // As in React, a render that sets state is thrown away before its effects run.
      if (dirty) continue;
      effects.forEach((effect) => effect());
    } while (dirty);
  };
  const settle = async () => {
    for (let round = 0; round < 5; round += 1) {
      await new Promise((resolve) => setImmediate(resolve));
      render();
    }
  };
  render();
  return {
    get current() { return result; },
    get isRefreshing() { return clock.pending > 0; },
    advance: (duration) => clock.advance(duration, settle),
    tick: () => clock.advance(4_000, async () => {}),
    close() { for (const cell of cells) cell?.cleanup?.(); },
    async show(next) { id = next; firstRender = undefined; await settle(); return firstRender; },
    async wake(duration) { clock.wake(duration); await settle(); },
    settle,
  };
}

const notFound = () => new AssistantError(404, 'Not Found');

/** Today's API: no status route, and a POST that lasts until the report is written. */
function fakeServer(session) {
  const server = { session, saved: null, writes: [] };
  return Object.assign(server, {
    getSessionDetail: async () => server.session,
    async getAssistantReport() {
      if (!server.saved) throw notFound();
      return server.saved;
    },
    generateAssistantReport: () => new Promise((resolve, reject) => { server.writes.push({ resolve, reject }); }),
    getReportStatus: async () => { throw notFound(); },
  });
}

/** The new API in queue mode. `job` is what the status route answers. */
function queueServer(session, job = { status: 'none', error_code: null }) {
  const server = fakeServer(session);
  return Object.assign(server, {
    job,
    posts: 0,
    checks: 0,
    async generateAssistantReport() {
      server.posts += 1;
      server.job = { status: 'pending', error_code: null };
      return server.job;
    },
    async getReportStatus() {
      server.checks += 1;
      return server.job;
    },
  });
}

const written = { report: { overall: 3 }, unscored_turns: [] };

test('scoring is in progress until the report is written, and scores appear as they arrive', async () => {
  const server = fakeServer(interview(null, null));
  const page = openPage(server);
  await page.settle();
  assert.deepEqual([page.current.reportStatus, page.current.isScoring], ['scoring', true]);

  server.session = interview(4, null);
  page.tick();
  await page.settle();
  assert.equal(page.current.session.turns[0].evaluation.overall, 4);
  assert.equal(page.current.reportStatus, 'scoring');
  assert.equal(server.writes.length, 1);

  server.session = interview(4, 3);
  server.writes[0].resolve(written);
  await page.settle();
  assert.deepEqual([page.current.reportStatus, page.current.isScoring], ['ready', false]);
  assert.equal(page.current.report, written);
  assert.equal(page.current.session.turns[1].evaluation.overall, 3);
  assert.equal(page.isRefreshing, false);
});

test('scores never disappear when replies arrive out of order', async () => {
  const server = fakeServer(interview(null, null));
  const page = openPage(server);
  await page.settle();

  const reads = [];
  server.getSessionDetail = () => new Promise((resolve, reject) => { reads.push({ resolve, reject }); });
  const scores = () => page.current.session.turns.map((item) => item.evaluation?.overall ?? null);

  // While one read is slow, no other is sent that could overtake it.
  page.tick();
  page.tick();
  assert.equal(reads.length, 1);
  reads[0].resolve(interview(4, null));
  await page.settle();
  assert.deepEqual(scores(), [4, null]);

  // A failed read doesn't stop the next one.
  page.tick();
  reads[1].reject(new Error('Too slow'));
  await page.settle();
  page.tick();
  assert.equal(reads.length, 3);

  // The report ends the wait. The last read is answered before the slow refresh.
  server.writes[0].resolve(written);
  await page.settle();
  assert.equal(reads.length, 4);
  reads[3].resolve(interview(4, 3));
  await page.settle();
  reads[2].resolve(interview(4, null));
  await page.settle();
  assert.deepEqual(scores(), [4, 3]);
});

test('a page opened again while scoring waits again, and later shows the saved report', async () => {
  const server = fakeServer(interview(null));
  const first = openPage(server);
  await first.settle();
  first.close();
  assert.equal(first.isRefreshing, false);

  const reloaded = openPage(server);
  await reloaded.settle();
  assert.equal(reloaded.current.reportStatus, 'scoring');

  server.saved = written;
  const later = openPage(server);
  await later.settle();
  assert.equal(later.current.reportStatus, 'ready');
  assert.equal(server.writes.length, 2);
});

test('a wait that fails stops refreshing, and checking again finds a report finished meanwhile', async () => {
  const server = fakeServer(interview(null));
  const page = openPage(server);
  await page.settle();
  server.writes[0].reject(new AssistantError(0, 'The server took too long to respond.'));
  await page.settle();
  assert.equal(page.current.reportStatus, 'error');
  assert.equal(page.current.reportMessage, 'The server took too long to respond.');
  assert.deepEqual([page.isRefreshing, page.current.isScoring], [false, false]);

  server.saved = written;
  page.current.checkReportAgain();
  await page.settle();
  assert.equal(page.current.reportStatus, 'ready');
  assert.equal(page.current.reportMessage, '');
  assert.equal(server.writes.length, 1);
});

test('no report is asked for when the interview is unfinished or every question was skipped', async () => {
  const skipped = interview(null);
  skipped.turns[0].answer_text = ' ';
  for (const session of [{ ...interview(null), status: 'in_progress' }, skipped]) {
    const server = fakeServer(session);
    const page = openPage(server);
    await page.settle();
    assert.deepEqual([page.current.status, page.current.reportStatus], ['ready', 'idle']);
    assert.equal(server.writes.length, 0);
  }
});

const soon = 1_500;

test('a queued report is checked until it is ready, then read', async () => {
  const server = queueServer(interview(null));
  const page = openPage(server);
  await page.settle();
  assert.deepEqual([page.current.reportStatus, server.posts, server.checks], ['scoring', 1, 1]);

  server.session = interview(4);
  await page.advance(soon);
  assert.equal(page.current.session.turns[0].evaluation.overall, 4);
  assert.equal(page.current.reportStatus, 'scoring');

  server.job = { status: 'ready', error_code: null };
  server.saved = written;
  await page.advance(3_000);
  assert.deepEqual([page.current.reportStatus, page.current.isScoring], ['ready', false]);
  assert.equal(page.current.report, written);
  assert.equal(page.isRefreshing, false);
});

test('checks slow down to one every four seconds', async () => {
  const server = queueServer(interview(null));
  const page = openPage(server);
  await page.settle();
  await page.advance(60_000);
  const before = server.checks;
  await page.advance(60_000);
  assert.equal(server.checks - before, 15);
});

test('a failed job offers a retry, which asks for the report again', async () => {
  const server = queueServer(interview(null));
  const page = openPage(server);
  await page.settle();
  server.job = { status: 'failed', error_code: 'report_failed' };
  await page.advance(soon);
  assert.equal(page.current.reportStatus, 'failed');
  assert.match(page.current.reportMessage, /couldn't write your report/);
  assert.equal(page.isRefreshing, false);

  page.current.retryReport();
  await page.settle();
  assert.deepEqual([page.current.reportStatus, server.posts], ['scoring', 2]);
});

test('a job that had failed before the page opened waits for the student, and hides its code', async () => {
  const server = queueServer(interview(null), { status: 'failed', error_code: 'something_new' });
  const page = openPage(server);
  await page.settle();
  assert.deepEqual([page.current.reportStatus, server.posts], ['failed', 0]);
  assert.ok(!page.current.reportMessage.includes('something_new'));
});

test('one failed check is not a failed report, and a busy reply delays the next check', async () => {
  const server = queueServer(interview(null));
  const page = openPage(server);
  await page.settle();

  const check = server.getReportStatus;
  server.getReportStatus = async () => { throw new AssistantError(503, 'Busy', 'busy', {}, 30); };
  await page.advance(soon);
  assert.equal(page.current.reportStatus, 'scoring');

  server.getReportStatus = check;
  const before = server.checks;
  await page.advance(29_000);
  assert.equal(server.checks, before);
  await page.advance(1_000);
  assert.equal(server.checks, before + 1);
});

test('a closed page stops checking and ignores a late reply', async () => {
  const server = queueServer(interview(null));
  const page = openPage(server);
  await page.settle();
  let reply;
  server.getReportStatus = () => new Promise((resolve) => { reply = resolve; });
  await page.advance(soon);

  page.close();
  reply({ status: 'failed', error_code: null });
  await page.settle();
  assert.equal(page.current.reportStatus, 'scoring');
  assert.equal(page.isRefreshing, false);
});

test('a pending job is checked without asking again', async () => {
  const server = queueServer(interview(null), { status: 'pending', error_code: null });
  server.generateAssistantReport = async () => { throw new AssistantError(503, 'Busy', 'ai_busy'); };
  const page = openPage(server);
  await page.settle();
  assert.equal(page.current.reportStatus, 'scoring');
  server.saved = written;
  server.job = { status: 'ready', error_code: null };
  await page.advance(soon);
  assert.equal(page.current.reportStatus, 'ready');
  assert.equal(server.posts, 0);
});

test('an error reply to the request is checked against the report and the job', async () => {
  for (const [outcome, expected] of [['pending', 'scoring'], ['failed', 'failed'], ['saved', 'ready'], ['none', 'error']]) {
    const server = queueServer(interview(null));
    server.generateAssistantReport = async () => {
      if (outcome === 'saved') server.saved = written;
      else server.job = { status: outcome, error_code: null };
      throw new AssistantError(502, 'Vertex AI returned status 500.');
    };
    const page = openPage(server);
    await page.settle();
    assert.equal(page.current.reportStatus, expected, outcome);
    assert.ok(!page.current.reportMessage.includes('500'));
  }
});

test('a retry does not carry over to the next interview', async () => {
  const server = queueServer(interview(null), { status: 'failed', error_code: null });
  const page = openPage(server);
  await page.settle();
  page.current.retryReport();
  await page.settle();
  assert.equal(server.posts, 1);

  server.session = { ...interview(null), session_id: 's2' };
  server.job = { status: 'failed', error_code: null };
  await page.show('s2');
  assert.deepEqual([page.current.reportStatus, server.posts], ['failed', 1]);
});

test('Retry-After from a check also holds the button and the next check', async () => {
  const server = queueServer(interview(null), { status: 'pending', error_code: null });
  const page = openPage(server);
  await page.settle();
  server.getReportStatus = async () => { throw new AssistantError(429, 'Slow down', 'rate_limited', {}, 600); };
  await page.advance(soon);
  assert.deepEqual([page.current.reportStatus, page.current.canAskAgain], ['slow', false]);
  await page.advance(599_000);
  assert.equal(page.current.canAskAgain, false);
  await page.advance(1_000);
  assert.equal(page.current.canAskAgain, true);
});

test('an expired sign-in stops at once, on whichever call finds it', async () => {
  const expired = async () => { throw new AssistantError(401, 'Sign in.'); };
  for (const call of ['getAssistantReport', 'getReportStatus', 'generateAssistantReport', 'getSessionDetail']) {
    const server = queueServer(interview(null));
    const page = openPage(server);
    if (call === 'getSessionDetail') {
      await page.settle();
      server[call] = expired;
      await page.advance(soon);
    } else {
      server[call] = expired;
      await page.settle();
    }
    assert.equal(page.current.reportStatus, 'signed_out', call);
    assert.equal(page.isRefreshing, false, call);
    if (call === 'getAssistantReport' || call === 'getReportStatus') assert.equal(server.posts, 0, call);
  }
});

test('a tab that slept past the cutoff gets one fresh check', async () => {
  for (const [status, expected] of [['ready', 'ready'], ['pending', 'slow']]) {
    const server = queueServer(interview(null), { status: 'pending', error_code: null });
    const page = openPage(server);
    await page.settle();
    server.job = { status, error_code: null };
    if (status === 'ready') server.getAssistantReport = async () => written;
    const before = server.checks;
    await page.wake(10 * 60_000);
    assert.deepEqual([page.current.reportStatus, server.checks - before], [expected, 1]);
  }
});

test('the next interview never shows the previous report, even on its first render', async () => {
  const server = fakeServer(interview(4));
  server.saved = written;
  const page = openPage(server);
  await page.settle();
  assert.equal(page.current.report, written);

  server.session = { ...interview(null), session_id: 's2', status: 'in_progress' };
  const first = await page.show('s2');
  assert.deepEqual([first.reportStatus, first.report], ['idle', null]);
});

test('a late reply for the previous interview is ignored', async () => {
  const server = fakeServer(interview(null));
  const page = openPage(server);
  await page.settle();

  server.session = { ...interview(null), session_id: 's2', status: 'in_progress' };
  await page.show('s2');
  server.writes[0].resolve(written);
  await page.settle();
  assert.deepEqual([page.current.reportStatus, page.current.report], ['idle', null]);
  assert.equal(page.isRefreshing, false);
});

test('a slow job stops being checked after five minutes, until the student asks', async () => {
  const server = queueServer(interview(null));
  const page = openPage(server);
  await page.settle();
  await page.advance(5 * 60_000);
  assert.equal(page.current.reportStatus, 'slow');
  assert.equal(page.isRefreshing, false);
  const before = server.checks;
  await page.advance(60_000);
  assert.equal(server.checks, before);

  server.saved = written;
  page.current.checkReportAgain();
  await page.settle();
  assert.equal(page.current.reportStatus, 'ready');
});

test('a direct reply shows the report at once', async () => {
  const server = queueServer(interview(null));
  server.generateAssistantReport = async () => written;
  const page = openPage(server);
  await page.settle();
  assert.deepEqual([page.current.reportStatus, page.current.report], ['ready', written]);
  assert.equal(page.isRefreshing, false);
});

test('a direct request that could not score offers a retry', async () => {
  const server = fakeServer(interview(null));
  const page = openPage(server);
  await page.settle();
  server.writes[0].reject(new AssistantError(502, 'Raw', 'scoring_failed'));
  await page.settle();
  assert.equal(page.current.reportStatus, 'failed');
  assert.match(page.current.reportMessage, /couldn't score your answers/);
});

test('a limit reply cannot be repeated until Retry-After has passed', async () => {
  const server = fakeServer(interview(null));
  const page = openPage(server);
  await page.settle();
  server.writes[0].reject(new AssistantError(429, 'Slow down', 'rate_limited', {}, 90));
  await page.settle();
  assert.deepEqual([page.current.reportStatus, page.current.canAskAgain], ['error', false]);
  await page.advance(90_000);
  assert.equal(page.current.canAskAgain, true);
});

test('limit replies are worded by status and code', () => {
  assert.match(limits.limitMessage(429, 'rate_limited', 90), /in about 2 minutes/);
  assert.match(limits.limitMessage(503, 'ai_busy', 5), /busy right now.*under a minute/);
  assert.equal(limits.limitMessage(429, 'daily_limit_reached', 90), undefined);
  assert.equal(limits.limitMessage(503, undefined, 5), undefined);
  assert.equal(limits.retryAfterSeconds('7'), 7);
  assert.equal(limits.retryAfterSeconds(null), undefined);
});

test('the next tip comes from the weakest answer, never from one with full marks', () => {
  const answer = (overall, ...gaps) => ({ overall, notable_gaps: gaps });
  assert.equal(assistant.improvementTip([answer(5, 'Great example'), answer(3, 'Add a result'), answer(2, 'Name your part')]), 'Name your part');
  assert.equal(assistant.improvementTip([answer(5, 'Great example'), null]), undefined);
});

function renderFeedbackPage(state) {
  const React = require('react');
  const { renderToStaticMarkup } = require('react-dom/server');
  const box = ({ children }) => children ?? null;
  const buttons = {};
  const ui = {
    'react/jsx-runtime': require('react/jsx-runtime'),
    'next/link': { default: ({ children }) => children },
    '@/components/ui/button': {
      Button: ({ children, onClick }) => { buttons[children] = onClick; return children; },
    },
    other: new Proxy({}, { get: () => box }),
  };
  const { InterviewFeedbackPage } = loadModule('components/practice/InterviewFeedbackPage.tsx', {
    '@/components/practice/ReportProgress': loadModule('components/practice/ReportProgress.tsx', ui),
    react: React,
    'react/jsx-runtime': require('react/jsx-runtime'),
    'next/link': { default: box },
    '@/components/ui/button': {
      Button: ({ children, onClick }) => { buttons[children] = onClick; return children; },
      buttonVariants: () => '',
    },
    '@/components/practice/AssistantReportCard': { AssistantReportCard: () => 'REPORT' },
    '@/hooks/use-interview-feedback': { useInterviewFeedback: () => state },
    '@/lib/services/interview-assistant': assistant,
    '@/lib/practice-session': { modeForSessionType: () => 'general', modeLabels: {}, practiceSeconds: () => 1 },
    other: new Proxy({}, { get: () => box }),
  });
  return { html: renderToStaticMarkup(React.createElement(InterviewFeedbackPage, { sessionId: 's1' })), buttons };
}

test('the page says where the report is, and offers the matching button', () => {
  const state = { status: 'ready', message: '', session: interview(null), report: null, reportMessage: '', isScoring: true, canAskAgain: true };
  const retryReport = () => {};
  const checkReportAgain = () => {};
  const render = (changes) => renderFeedbackPage({ ...state, retryReport, checkReportAgain, ...changes });

  const waiting = render({ reportStatus: 'scoring' });
  assert.ok(waiting.html.includes('Scoring in progress') && waiting.html.includes('leave this page and come back'));
  assert.ok(waiting.html.includes('role="status"'));
  assert.deepEqual(Object.keys(waiting.buttons), []);

  const slow = render({ reportStatus: 'slow' });
  assert.ok(slow.html.includes('longer than usual'));
  assert.equal(slow.buttons['Check Again'], checkReportAgain);
  assert.equal(slow.buttons['Try Again'], undefined);

  const failed = render({ reportStatus: 'failed', reportMessage: 'Please try again.' });
  assert.ok(failed.html.includes('Please try again.'));
  assert.equal(failed.buttons['Try Again'], retryReport);

  assert.ok(render({ reportStatus: 'signed_out' }).html.includes('Sign in again'));

  const ready = render({ reportStatus: 'ready', report: { report: {}, unscored_turns: [0] } });
  assert.ok(ready.html.includes('REPORT') && ready.html.includes('Scoring failed for Question 1'));
  assert.ok(!ready.html.includes('Scoring in progress'));
});

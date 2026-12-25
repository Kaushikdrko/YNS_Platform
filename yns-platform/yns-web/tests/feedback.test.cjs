const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

const source = ts.transpileModule(
  fs.readFileSync(path.join(__dirname, '..', 'lib/services/interview-assistant.ts'), 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } },
).outputText;
const assistant = {};
// The functions tested here call nothing that the imports provide.
vm.runInNewContext(source, { exports: assistant, require: () => ({}) });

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

// The feedback page's hook, with the server and the timer faked.

function loadModule(file, modules, globals = {}) {
  const { outputText } = ts.transpileModule(fs.readFileSync(path.join(__dirname, '..', file), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, jsx: ts.JsxEmit.ReactJSX },
  });
  const exports = {};
  // The host Error, so `instanceof Error` works on errors thrown by the fakes.
  vm.runInNewContext(outputText, { exports, require: (name) => modules[name] ?? modules.other, Error, ...globals });
  return exports;
}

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

function openPage(server) {
  const cells = [];
  let cursor = 0;
  let effects = [];
  let result;
  let dirty = false;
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
    useCallback: (callback) => callback,
    useEffect(run, inputs) {
      const at = cursor++;
      const before = cells[at];
      if (before && inputs.every((input, index) => input === before.inputs[index])) return;
      effects.push(() => {
        before?.cleanup();
        cells[at] = { inputs, cleanup: run() };
      });
    },
  };
  const timers = new Map();
  const { useInterviewFeedback: runHook } = loadModule(
    'hooks/use-interview-feedback.ts',
    { react, '@/lib/services/interview-assistant': {
      AssistantError: assistant.AssistantError,
      ...server,
      // Looked up on each call, so a test can change it.
      getSessionDetail: () => server.getSessionDetail(),
    } },
    {
      setInterval: (run) => { const id = {}; timers.set(id, run); return id; },
      clearInterval: (id) => timers.delete(id),
    },
  );
  const render = () => {
    do {
      dirty = false;
      cursor = 0;
      effects = [];
      result = runHook('s1');
      effects.forEach((effect) => effect());
    } while (dirty);
  };
  render();
  return {
    get current() { return result; },
    get isRefreshing() { return timers.size > 0; },
    tick() { for (const run of timers.values()) run(); },
    close() { for (const cell of cells) cell?.cleanup?.(); },
    async settle() {
      for (let round = 0; round < 5; round += 1) {
        await new Promise((resolve) => setImmediate(resolve));
        render();
      }
    },
  };
}

function fakeServer(session) {
  const server = { session, saved: null, writes: [] };
  return Object.assign(server, {
    getSessionDetail: async () => server.session,
    async getAssistantReport() {
      if (!server.saved) throw new Error('Report not found');
      return server.saved;
    },
    generateAssistantReport: () => new Promise((resolve, reject) => { server.writes.push({ resolve, reject }); }),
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

test('a wait that fails stops refreshing, and a retry finds a report finished meanwhile', async () => {
  const server = fakeServer(interview(null));
  const page = openPage(server);
  await page.settle();
  server.writes[0].reject(new Error('The server took too long to respond.'));
  await page.settle();
  assert.equal(page.current.reportStatus, 'error');
  assert.equal(page.current.reportMessage, 'The server took too long to respond.');
  assert.deepEqual([page.isRefreshing, page.current.isScoring], [false, false]);

  server.saved = written;
  page.current.retryReport();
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

function renderFeedbackPage(state) {
  const React = require('react');
  const { renderToStaticMarkup } = require('react-dom/server');
  const box = ({ children }) => children ?? null;
  const buttons = {};
  const { InterviewFeedbackPage } = loadModule('components/practice/InterviewFeedbackPage.tsx', {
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

test('the page says scoring is in progress, and offers a retry only after a failure', () => {
  const state = { status: 'ready', message: '', session: interview(null), report: null, reportMessage: '', isScoring: true };

  const waiting = renderFeedbackPage({ ...state, reportStatus: 'scoring' });
  assert.ok(waiting.html.includes('Scoring in progress'));
  assert.equal(waiting.buttons['Try Again'], undefined);

  const retryReport = () => {};
  const failed = renderFeedbackPage({ ...state, reportStatus: 'error', reportMessage: 'Too slow.', retryReport });
  assert.ok(failed.html.includes('Full AI report unavailable: Too slow.'));
  assert.equal(failed.buttons['Try Again'], retryReport);

  const ready = renderFeedbackPage({ ...state, reportStatus: 'ready', report: { report: {}, unscored_turns: [0] } });
  assert.ok(ready.html.includes('REPORT') && ready.html.includes('Scoring failed for Question 1'));
  assert.ok(!ready.html.includes('Scoring in progress'));
});

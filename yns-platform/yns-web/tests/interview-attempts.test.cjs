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
    exports, require: (name) => imports[name] ?? require(name), AbortController, ...globals,
  });
  return exports;
}

const scored = (name, score, rationale, quote) => ({ name, score, rationale, quote });
const item = {
  questionNumber: 1,
  questionText: 'What did you change?',
  userAnswer: 'I drew a map.',
  followUp: { kind: 'probe', question: 'Who used the map?', reply_text: 'Three neighbors.' },
  dimensions: [
    scored('ownership', 2, 'Names an action.', 'I drew'),
    scored('self_awareness', 3, 'Explains a choice.', null),
  ],
  score: 40,
  strengths: ['A clear action.'],
  improvements: ['Name the outcome.'],
};
const attempt = (status, extra = {}) => ({
  id: 'a1', turn_index: 0, answer_text: 'I mapped a safer route.', evaluation_status: status,
  evaluation: null, skill_changes: {}, ...extra,
});
const evaluation = {
  dimensions: [
    scored('specificity', 3, 'Names the outcome.', 'safer route'),
    scored('ownership', 4, 'Describes a contribution.', 'I mapped'),
  ],
  overall: 5,
  notable_strengths: [],
  notable_gaps: ['Say who used it.'],
};

class AssistantError extends Error {
  constructor(status) {
    super('Request failed.');
    this.status = status;
  }
}

test('revision requests use the authenticated assistant path and send only the revision text', async () => {
  const calls = [];
  const api = load('lib/services/interview-attempts.ts', {
    '@/lib/services/interview-assistant': {
      assistantFetch: async (...args) => {
        calls.push(args);
        return args[1] ? attempt('pending') : { attempts: [attempt('pending')] };
      },
    },
  });

  assert.equal((await api.getAttempts('s/1')).length, 1);
  await api.saveAttempt('s/1', 2, 'Revised text.');
  await api.scoreAttempt('s/1', 2);
  assert.deepEqual(calls.map(([url, options]) => [url, options?.method, options?.body]), [
    ['/api/sessions/s%2F1/attempts', undefined, undefined],
    ['/api/sessions/s%2F1/turns/2/attempts', 'POST', '{"answer_text":"Revised text."}'],
    ['/api/sessions/s%2F1/turns/2/attempts/score', 'POST', undefined],
  ]);
});

function mount(run) {
  const cells = [];
  let index = 0;
  let effects = [];
  let current;
  const memo = (value, inputs) => {
    const slot = index++;
    const previous = cells[slot];
    if (previous && inputs.every((input, i) => Object.is(input, previous.inputs[i]))) return previous.value;
    cells[slot] = { inputs, value };
    return value;
  };
  const hooks = {
    useState(initial) {
      const slot = index++;
      if (!(slot in cells)) cells[slot] = typeof initial === 'function' ? initial() : initial;
      return [cells[slot], (value) => {
        cells[slot] = typeof value === 'function' ? value(cells[slot]) : value;
      }];
    },
    useRef(initial) {
      const slot = index++;
      cells[slot] ??= { current: initial };
      return cells[slot];
    },
    useId: () => 'revision-field',
    useCallback: memo,
    useEffect(effect, inputs) {
      const slot = index++;
      const previous = cells[slot];
      if (previous && inputs.every((input, i) => Object.is(input, previous.inputs[i]))) return;
      effects.push(() => {
        previous?.cleanup?.();
        cells[slot] = { inputs, cleanup: effect() };
      });
    },
  };
  const render = run(hooks);
  return {
    get current() { return current; },
    render() {
      index = 0;
      effects = [];
      current = render();
      effects.forEach((effect) => effect());
    },
    async settle() {
      await new Promise((resolve) => setImmediate(resolve));
      this.render();
    },
    close() { cells.forEach((cell) => cell?.cleanup?.()); },
  };
}

function openAttempts(server, sessionId = 's1') {
  let now = 0;
  const timers = new Map();
  const screen = mount((react) => {
    const { useInterviewAttempts } = load('hooks/use-interview-attempts.ts', {
      react,
      '@/lib/services/interview-assistant': { AssistantError },
      '@/lib/services/interview-attempts': server,
    }, {
      Date: { now: () => now },
      setTimeout: (fn, delay) => {
        const id = {};
        timers.set(id, { fn, due: now + delay });
        return id;
      },
      clearTimeout: (id) => timers.delete(id),
    });
    return () => useInterviewAttempts(sessionId, true);
  });
  screen.render();
  return Object.assign(screen, {
    async tick(ms = 3_000) {
      now += ms;
      for (const [id, timer] of timers) {
        if (timer.due > now) continue;
        timers.delete(id);
        timer.fn();
      }
      await screen.settle();
    },
  });
}

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

test('double saves issue one write, and a failed save can be retried', async () => {
  const firstSave = deferred();
  const writes = [];
  const screen = openAttempts({
    getAttempts: async () => [],
    saveAttempt(...args) {
      writes.push(args);
      return writes.length === 1 ? firstSave.promise : Promise.resolve(attempt('pending'));
    },
  });
  await screen.settle();

  const { save } = screen.current.forTurn(0);
  void save('Revision text.');
  void save('Revision text.');
  assert.deepEqual(writes, [['s1', 0, 'Revision text.']]);
  firstSave.reject(new Error('Disconnected'));
  await screen.settle();
  assert.match(screen.current.forTurn(0).error, /Could not confirm the save/);
  await screen.current.forTurn(0).save('Revision text.');
  await screen.settle();
  assert.deepEqual(writes[1], writes[0]);
  assert.equal(screen.current.forTurn(0).isWaiting, true);
});

test('a conflict reads the saved revision without trying to overwrite it', async () => {
  let reads = 0;
  let writes = 0;
  const saved = attempt('scored', { evaluation });
  const screen = openAttempts({
    getAttempts: async () => (++reads === 1 ? [] : [saved]),
    async saveAttempt() {
      writes += 1;
      throw new AssistantError(409);
    },
  });
  await screen.settle();
  await screen.current.forTurn(0).save('A different draft.');
  await screen.settle();

  assert.equal(writes, 1);
  assert.equal(screen.current.forTurn(0).attempt, saved);
  assert.match(screen.current.forTurn(0).error, /draft is still here to copy/);
});

test('a failed initial read can be retried and find a scored revision', async () => {
  let reads = 0;
  const saved = attempt('scored', { evaluation });
  const screen = openAttempts({
    async getAttempts() {
      if (++reads === 1) throw new Error('Disconnected');
      return [saved];
    },
  });
  await screen.settle();
  assert.equal(screen.current.loadStatus, 'error');
  await screen.current.reload();
  await screen.settle();
  assert.equal(screen.current.loadStatus, 'ready');
  assert.equal(screen.current.forTurn(0).attempt, saved);
});

test('reload reads a saved pending revision, waits a bounded time, then retries only the score', async () => {
  let reads = 0;
  const scores = [];
  let saved = attempt('pending');
  const screen = openAttempts({
    getAttempts: async () => { reads += 1; return [saved]; },
    async scoreAttempt(...args) {
      scores.push(args);
      saved = attempt(scores.length === 1 ? 'failed' : 'pending');
      return saved;
    },
  });
  await screen.settle();
  assert.equal(screen.current.forTurn(0).isWaiting, true);
  assert.equal(screen.current.forTurn(0).attempt, saved);

  for (let step = 0; step < 15; step += 1) await screen.tick();
  assert.equal(screen.current.forTurn(0).isWaiting, false);
  assert.equal(reads, 15);
  await screen.tick(60_000);
  assert.equal(reads, 15);
  assert.deepEqual(scores, []);

  await screen.current.forTurn(0).score();
  await screen.settle();
  assert.equal(screen.current.forTurn(0).attempt.evaluation_status, 'failed');
  await screen.current.forTurn(0).score();
  await screen.settle();
  assert.deepEqual(scores, [['s1', 0], ['s1', 0]]);
  assert.equal(screen.current.forTurn(0).isWaiting, true);

  saved = attempt('scored', { evaluation });
  await screen.tick();
  assert.equal(screen.current.forTurn(0).attempt, saved);
  assert.equal(screen.current.forTurn(0).isWaiting, false);
});

test('a slow list response cannot roll back a newer scoring request', async () => {
  const refresh = deferred();
  const failed = attempt('failed', { id: 'a2', turn_index: 1 });
  const pending = attempt('pending', { id: 'a2', turn_index: 1 });
  let reads = 0;
  const screen = openAttempts({
    getAttempts: () => (++reads === 1 ? Promise.resolve([attempt('pending'), failed]) : refresh.promise),
    scoreAttempt: async () => pending,
  });
  await screen.settle();
  await screen.tick();
  await screen.current.forTurn(1).score();
  await screen.settle();
  refresh.resolve([attempt('pending'), failed]);
  await screen.settle();
  assert.equal(screen.current.forTurn(1).attempt, pending);
});

test('late responses after navigation cannot populate another session', async () => {
  const oldRead = deferred();
  const oldWrite = deferred();
  let reads = 0;
  const oldScreen = openAttempts({
    getAttempts: () => (++reads === 1 ? Promise.resolve([attempt('pending')]) : oldRead.promise),
    saveAttempt: () => oldWrite.promise,
  });
  await oldScreen.settle();
  await oldScreen.tick();
  void oldScreen.current.forTurn(1).save('Late revision.');
  oldScreen.close();

  const newScreen = openAttempts({ getAttempts: async () => [] }, 's2');
  oldRead.resolve([attempt('scored', { evaluation })]);
  oldWrite.resolve(attempt('pending', { turn_index: 1 }));
  await newScreen.settle();
  oldScreen.render();
  assert.equal(oldScreen.current.forTurn(0).attempt.evaluation_status, 'pending');
  assert.equal(oldScreen.current.forTurn(1).attempt, undefined);
  assert.equal(newScreen.current.forTurn(0).attempt, undefined);
});

const jsx = { 'react/jsx-runtime': require('react/jsx-runtime') };
const box = ({ children }) => children ?? null;
const button = React.forwardRef(function TestButton({ children, size, variant, ...props }, ref) {
  return React.createElement('button', { ...props, ref }, children);
});
const textarea = React.forwardRef(function TestTextarea(props, ref) {
  return React.createElement('textarea', { ...props, ref });
});
const { FollowUpExchange } = load('components/practice/FollowUpExchange.tsx', jsx);
const assistant = { skillName: (name) => name };
const comparison = load('components/practice/AnswerRevisionComparison.tsx', {
  ...jsx,
  '@/components/practice/FollowUpExchange': { FollowUpExchange },
  '@/lib/services/interview-assistant': assistant,
});
const panelImports = {
  ...jsx,
  '@/components/practice/AnswerRevisionComparison': comparison,
  '@/components/ui/button': { Button: button },
  '@/components/ui/textarea': { Textarea: textarea },
  '@/lib/interview-answers': { ANSWER_LIMIT: 10_000, answerLength: (text) => [...text.trim()].length },
};
const display = (Component, props) => renderToStaticMarkup(React.createElement(Component, props));

test('comparison aligns by name and displays only server-approved paired scores and changes', () => {
  const { AnswerRevisionComparison } = comparison;
  const base = attempt('scored', { evaluation, skill_changes: {} });
  const unqualified = display(AnswerRevisionComparison, { item, attempt: base });
  assert.match(unqualified, /Original answer.*Who used the map\?.*Three neighbors.*Revised answer/s);
  assert.match(unqualified, /ownership.*Names an action.*I drew.*Describes a contribution.*I mapped/s);
  assert.equal((unqualified.match(/This skill was not scored for this answer/g) ?? []).length, 2);
  assert.doesNotMatch(unqualified, /\d\/5|\+2 points/);

  const qualified = display(AnswerRevisionComparison, {
    item,
    attempt: { ...base, skill_changes: { ownership: 2, specificity: 1 } },
  });
  assert.match(qualified, /ownership.*\+2 points on this answer.*Original \(2\/5\).*Revision \(4\/5\)/s);
  assert.doesNotMatch(qualified, /\+1 point|3\/5|5\/5/);

  const lower = display(AnswerRevisionComparison, { item, attempt: { ...base, skill_changes: { ownership: -1 } } });
  assert.match(lower, /-1 point on this answer/);
});

test('only eligible questions show the revision action and saved comparison avoids duplicate originals', () => {
  const { AnswerRevisionPanel } = load('components/practice/AnswerRevisionPanel.tsx', { ...panelImports, react: React });
  const { FeedbackQuestionCard } = load('components/practice/FeedbackQuestionCard.tsx', {
    ...jsx,
    'lucide-react': { Lightbulb: () => null, MessageSquareText: () => null, Sparkles: () => null },
    '@/components/ui/badge': { Badge: box },
    '@/components/ui/card': { Card: box, CardContent: box, CardHeader: box, CardTitle: box },
    '@/components/ui/separator': { Separator: () => null },
    '@/lib/utils': { cn: (...classes) => classes.join(' ') },
    '@/components/practice/FollowUpExchange': { FollowUpExchange },
    '@/lib/services/interview-assistant': assistant,
  });
  let saved;
  const { FeedbackQuestionList } = load('components/practice/FeedbackQuestionList.tsx', {
    ...jsx,
    '@/components/practice/AnswerRevisionPanel': { AnswerRevisionPanel },
    '@/components/practice/FeedbackQuestionCard': { FeedbackQuestionCard },
    '@/components/ui/button': { Button: button },
    '@/hooks/use-interview-attempts': {
      useInterviewAttempts: () => ({
        loadStatus: 'ready',
        forTurn: () => ({ attempt: saved, isWaiting: false }),
      }),
    },
  });
  const props = {
    session: { status: 'completed', turns: [
      { turn_index: 0, evaluation_status: 'scored', evaluation, answer_text: item.userAnswer },
      { turn_index: 1, evaluation_status: 'failed', evaluation: null, answer_text: 'A partial answer.' },
      { turn_index: 2, evaluation_status: 'scored', evaluation, answer_text: ' ' },
    ] },
    items: [
      item,
      { ...item, questionNumber: 2, userAnswer: 'A partial answer.', followUp: null, score: undefined },
      { ...item, questionNumber: 3, userAnswer: '', followUp: null, score: undefined },
    ],
  };
  assert.equal((display(FeedbackQuestionList, props).match(/Try this answer again/g) ?? []).length, 1);
  assert.doesNotMatch(display(FeedbackQuestionList, { ...props, session: { ...props.session, status: 'in_progress' } }), /Try this answer again/);

  saved = attempt('scored', { evaluation });
  const compared = display(FeedbackQuestionList, props);
  for (const text of ['I drew a map.', 'Who used the map?', 'Names an action.', '40%', 'A clear action.', 'Name the outcome.']) {
    assert.equal(compared.split(text).length - 1, 1, text);
  }
  assert.match(compared, /Original skill scores.*ownership \(2\/5\)/s);
  assert.doesNotMatch(compared, /Try this answer again|Try scoring again/);

  for (const status of ['pending', 'failed']) {
    saved = attempt(status);
    const retryable = display(FeedbackQuestionList, props);
    assert.match(retryable, /Revision saved.*Try scoring again/s);
    assert.equal(retryable.split('I drew a map.').length - 1, 1);
    assert.equal(retryable.split('Names an action.').length - 1, 1);
  }
});

function find(element, predicate) {
  if (!React.isValidElement(element)) return undefined;
  if (predicate(element)) return element;
  for (const child of React.Children.toArray(element.props.children)) {
    const result = find(child, predicate);
    if (result) return result;
  }
}

test('the editor keeps its draft through a failed save and a conflicting saved answer', () => {
  const writes = [];
  let props = { item, isWaiting: false, save: async (text) => writes.push(text) };
  const screen = mount((react) => {
    const { AnswerRevisionPanel } = load('components/practice/AnswerRevisionPanel.tsx', { ...panelImports, react });
    return () => AnswerRevisionPanel(props);
  });
  screen.render();
  screen.current.props.onClick();
  screen.render();
  find(screen.current, (element) => element.type === textarea).props.onChange({ target: { value: 'My own draft. ' } });
  screen.render();
  screen.current.props.onSubmit({ preventDefault() {} });
  assert.deepEqual(writes, ['My own draft.']);
  props = { ...props, error: 'Save failed.' };
  screen.render();
  assert.equal(find(screen.current, (element) => element.type === textarea).props.value, 'My own draft. ');

  props = { ...props, attempt: attempt('scored', { evaluation }) };
  screen.render();
  const draft = find(screen.current, (element) => element.type === textarea);
  assert.equal(draft.props.value, 'My own draft. ');
  assert.equal(draft.props.readOnly, true);
});

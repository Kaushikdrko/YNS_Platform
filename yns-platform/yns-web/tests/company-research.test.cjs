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
  vm.runInNewContext(outputText, { exports, require: (name) => imports[name] ?? require(name), URL, ...globals });
  return exports;
}

const brief = (status, extra = {}) => ({ status, claims: [], message: null, ...extra });
const claim = (source_url, text = 'The shop repairs amplifiers.') => ({ text, excerpt: text, source_url });

test('company research uses the authenticated posting endpoints and sends no request body', async () => {
  const calls = [];
  const api = load('lib/services/company-research.ts', {
    '@/lib/services/interview-assistant': {
      assistantFetch: async (url, options, timeout) => {
        calls.push([url, options?.method, options?.body, timeout]);
        return url.endsWith('availability') ? { enabled: true } : brief('idle');
      },
    },
  });

  assert.equal(await api.isCompanyResearchAvailable(), true);
  await api.getCompanyResearch('p/1');
  await api.startCompanyResearch('p/1');
  assert.deepEqual(calls, [
    ['/api/job-postings/research-availability', undefined, undefined, 8000],
    ['/api/job-postings/p%2F1/research', undefined, undefined, 8000],
    ['/api/job-postings/p%2F1/research', 'POST', undefined, 8000],
  ]);
});

test('invalid research replies are treated as a failed optional request', async () => {
  const { getCompanyResearch } = load('lib/services/company-research.ts', {
    '@/lib/services/interview-assistant': {
      assistantFetch: async () => brief('ready', { claims: [{ text: {} }] }),
    },
  });
  await assert.rejects(getCompanyResearch('p1'), /Invalid company brief response/);
});

function mount(setup) {
  const cells = [];
  let slot = 0;
  let effects = [];
  let current;
  const hooks = {
    useState(initial) {
      const i = slot++;
      if (!(i in cells)) cells[i] = typeof initial === 'function' ? initial() : initial;
      return [cells[i], (next) => {
        cells[i] = typeof next === 'function' ? next(cells[i]) : next;
      }];
    },
    useRef(initial) {
      const i = slot++;
      cells[i] ??= { current: initial };
      return cells[i];
    },
    useCallback(fn) {
      return hooks.useRef(fn).current;
    },
    useEffect(effect, deps) {
      const i = slot++;
      const previous = cells[i];
      if (previous && deps.every((input, position) => Object.is(input, previous.deps[position]))) return;
      effects.push(() => {
        previous?.cleanup?.();
        cells[i] = { deps, cleanup: effect() };
      });
    },
  };
  const view = setup(hooks);
  return {
    get current() { return current; },
    render() {
      slot = 0;
      effects = [];
      current = view();
      effects.forEach((effect) => effect());
    },
    async settle() {
      await new Promise((resolve) => setImmediate(resolve));
      this.render();
    },
    close() { cells.forEach((cell) => cell?.cleanup?.()); },
  };
}

function openResearch(server, postingId = 'p1') {
  const timers = new Map();
  let now = 0;
  const screen = mount((react) => {
    const { useCompanyResearch: run } = load('hooks/use-company-research.ts', {
      react,
      '@/lib/services/company-research': server,
    }, {
      Date: { now: () => now },
      setTimeout: (fn, delay) => {
        const id = {};
        timers.set(id, { fn, due: now + delay });
        return id;
      },
      clearTimeout: (id) => timers.delete(id),
    });
    return () => run(postingId);
  });
  screen.render();
  return Object.assign(screen, {
    getTimers: () => timers.size,
    async tick(ms) {
      now += ms;
      for (const [id, timer] of [...timers]) {
        if (timer.due > now) continue;
        timers.delete(id);
        timer.fn();
      }
      await screen.settle();
    },
  });
}

test('an explicit click starts one request and pending research polls until ready', async () => {
  const calls = [];
  let release;
  const screen = openResearch({
    async getCompanyResearch(id) {
      calls.push(['GET', id]);
      return calls.length === 1 ? brief('idle') : brief('ready');
    },
    startCompanyResearch(id) {
      calls.push(['POST', id]);
      return new Promise((resolve) => { release = resolve; });
    },
  });
  await screen.settle();
  assert.deepEqual(calls, [['GET', 'p1']]);
  assert.equal(screen.current.brief.status, 'idle');

  const starting = screen.current.start();
  void screen.current.start();
  screen.render();
  assert.equal(screen.current.isRequesting, true);
  assert.deepEqual(calls, [['GET', 'p1'], ['POST', 'p1']]);
  release(brief('pending'));
  await starting;
  await screen.settle();
  assert.equal(screen.current.brief.status, 'pending');
  assert.equal(screen.getTimers(), 1);

  await screen.tick(2_000);
  assert.equal(screen.current.brief.status, 'ready');
  assert.equal(screen.getTimers(), 0);
  assert.deepEqual(calls, [['GET', 'p1'], ['POST', 'p1'], ['GET', 'p1']]);
});

test('a failed status poll recovers, with no automatic POST, before polling pauses', async () => {
  let reads = 0;
  const screen = openResearch({
    async getCompanyResearch() {
      reads += 1;
      if (reads === 2) throw new Error('temporary failure');
      return brief('pending');
    },
    startCompanyResearch: () => assert.fail('correction should use GET'),
  });
  await screen.settle();
  await screen.tick(2_000);
  assert.equal(screen.current.error, '');
  assert.equal(screen.getTimers(), 1);
  await screen.tick(2_000);
  assert.equal(reads, 3);
  await screen.tick(56_000);
  assert.equal(reads, 3);
  assert.equal(screen.current.pollingPaused, true);
  assert.equal(screen.getTimers(), 0);
  await screen.current.refresh();
  await screen.settle();
  assert.equal(reads, 4);
  assert.equal(screen.current.pollingPaused, false);
  assert.equal(screen.getTimers(), 1);
  screen.close();
  assert.equal(screen.getTimers(), 0);
});

test('a prior posting response cannot restart polling after selection changes', async () => {
  let release;
  const old = openResearch({
    getCompanyResearch: () => new Promise((resolve) => { release = resolve; }),
    startCompanyResearch: () => assert.fail('no clicks'),
  }, 'old');
  old.close();

  const current = openResearch({
    getCompanyResearch: async () => brief('disabled'),
    startCompanyResearch: () => assert.fail('disabled'),
  }, 'current');
  release(brief('pending'));
  await old.settle();
  await current.settle();
  assert.equal(old.current.brief, null);
  assert.equal(old.getTimers(), 0);
  assert.equal(current.current.brief.status, 'disabled');
  assert.equal(current.getTimers(), 0);
  await current.current.start();
  current.close();
});

test('read and start failures remain optional and do not start another request', async () => {
  const offline = openResearch({
    getCompanyResearch: async () => { throw new Error('private provider error'); },
    startCompanyResearch: () => assert.fail('availability is unknown'),
  });
  await offline.settle();
  assert.equal(offline.current.brief, null);
  assert.equal(offline.getTimers(), 0);
  assert.equal(offline.current.error.includes('private provider error'), false);

  let writes = 0;
  const idle = openResearch({
    getCompanyResearch: async () => brief('idle'),
    startCompanyResearch: async () => { writes += 1; throw new Error('private provider error'); },
  });
  await idle.settle();
  await idle.current.start();
  await idle.settle();
  assert.equal(idle.current.brief.status, 'idle');
  assert.match(idle.current.error, /You can still start your interview/);
  assert.equal(writes, 1);
  assert.equal(idle.getTimers(), 0);
});

test('availability is optional, starts only for an eligible draft, and survives later draft edits', async () => {
  let shouldCheck = false;
  let reads = 0;
  let reply;
  const screen = mount((react) => {
    const { useCompanyResearchAvailability: run } = load('hooks/use-company-research.ts', {
      react,
      '@/lib/services/company-research': {
        isCompanyResearchAvailable: () => {
          reads += 1;
          return new Promise((resolve) => { reply = resolve; });
        },
      },
    });
    return () => run(shouldCheck);
  });
  screen.render();
  assert.equal(reads, 0);
  shouldCheck = true;
  screen.render();
  assert.equal(screen.current, false);
  reply(true);
  await screen.settle();
  assert.equal(screen.current, true);
  shouldCheck = false;
  screen.render();
  assert.equal(screen.current, false);
  shouldCheck = true;
  screen.render();
  assert.equal(screen.current, true);
  assert.equal(reads, 1);
});

const passthrough = ({ children }) => children ?? null;
const icons = new Proxy({}, { get: () => () => null });

function renderPanel(state, matchesDraft = true) {
  const { CompanyResearchPanel } = load('components/practice/CompanyResearchPanel.tsx', {
    'lucide-react': icons,
    '@/components/ui/button': { Button: passthrough },
    '@/hooks/use-company-research': { useCompanyResearch: () => state },
  });
  return renderToStaticMarkup(React.createElement(CompanyResearchPanel, { postingId: 'p1', matchesDraft }));
}

test('disabled briefs and unsaved targets are hidden; visible claims use only safe source links', () => {
  assert.equal(renderPanel({ brief: brief('disabled') }), '');
  assert.equal(renderPanel({ brief: null }), '');
  assert.equal(renderPanel({ brief: brief('idle') }, false), '');
  const html = renderPanel({
    brief: brief('ready', {
      claims: [
        claim('https://public.example/about', '<script>untrusted text</script>'),
        claim('javascript:alert(1)', 'Unsafe script URL'),
        claim('data:text/plain,example', 'Unsafe data URL'),
        claim('https://fake-user@public.example/about', 'URL with credentials'),
        claim('//public.example/about', 'Relative URL'),
      ],
    }),
  });
  assert.match(html, /href="https:\/\/public\.example\/about"[^>]*rel="noopener noreferrer"/);
  assert.match(html, /&lt;script&gt;untrusted text&lt;\/script&gt;/);
  assert.doesNotMatch(html, /Unsafe (script|data) URL|URL with credentials|Relative URL/);
});

test('pending and insufficient briefs are explained without requiring a research result', () => {
  const pending = renderPanel({ brief: brief('pending') });
  assert.match(pending, /aria-live="polite"/);
  assert.match(pending, /You can start your interview while this runs/);
  const insufficient = renderPanel({ brief: brief('insufficient_evidence') });
  assert.match(insufficient, /Not enough information found/);
  assert.doesNotMatch(insufficient, /Research this company/);
});

function renderSetup(jobPosting, { available = false, mode = 'job_posting', onStart = () => {} } = {}) {
  const buttons = {};
  const research = [];
  const jsx = require('react/jsx-runtime');
  const panel = () => 'Company research panel';
  const capture = (Component, props, key) => {
    if (Component === panel) research.push({ ...props, key });
    return jsx.jsx(Component, props, key);
  };
  const { JobPostingSetup } = load('components/practice/JobPostingSetup.tsx', {
    'react/jsx-runtime': { ...jsx, jsx: capture },
    'next/link': { default: passthrough },
    'lucide-react': icons,
    '@/components/practice/CompanyResearchPanel': { CompanyResearchPanel: panel },
    '@/hooks/use-company-research': { useCompanyResearchAvailability: (check) => check && available },
    '@/components/ui/alert': { Alert: passthrough },
    '@/components/ui/button': {
      Button(props) {
        const text = React.Children.toArray(props.children).filter((child) => typeof child === 'string').join('');
        buttons[text] = props;
        return props.children;
      },
      buttonVariants: () => '',
    },
    '@/components/ui/card': { Card: passthrough, CardContent: passthrough, CardHeader: passthrough, CardTitle: passthrough },
    '@/components/ui/input': { Input: passthrough },
    '@/components/ui/label': { Label: passthrough },
    '@/components/ui/separator': { Separator: passthrough },
    '@/components/ui/textarea': { Textarea: passthrough },
    '@/lib/utils': { cn: () => '' },
  });
  renderToStaticMarkup(React.createElement(JobPostingSetup, { jobPosting, selectedMode: mode, onStart }));
  return { buttons, research };
}

test('a first-time posting can be saved without starting practice, then becomes eligible for research', async () => {
  const posting = {
    id: 'same-id', company: 'Birch Repair', job_title: 'Desk assistant',
    job_description: 'Help visitors at the repair counter.', posting_url: '',
  };
  let starts = 0;
  const saves = [];
  const screen = mount((react) => {
    const { useJobPosting: run, useSavedJobPostingLoad: loadPosting } = load('hooks/use-job-posting.ts', {
      react,
      '@/lib/services/job-postings': {
        getCurrentJobPosting: async () => null,
        saveCurrentJobPosting: async (draft) => {
          saves.push(draft);
          return { ...draft, id: posting.id };
        },
      },
    });
    return () => {
      const state = run('job_posting');
      loadPosting('job_posting', state);
      return state;
    };
  });
  screen.render();
  await screen.settle();
  screen.current.setJobCompany(posting.company);
  screen.current.setJobTitle(posting.job_title);
  screen.current.setJobDescription(posting.job_description);
  screen.render();

  const withAvailability = () => renderSetup(screen.current, { available: true, onStart: () => { starts += 1; } });
  assert.equal(renderSetup(screen.current).buttons['Save job posting'], undefined);
  let setup = withAvailability();
  assert.equal(setup.buttons['Save and Start Interview'].disabled, false);
  assert.equal(setup.research.length, 0);
  setup.buttons['Save job posting'].onClick();
  await screen.settle();
  assert.equal(starts, 0);
  assert.equal(saves.length, 1);
  setup = withAvailability();
  assert.equal(setup.buttons['Save job posting'], undefined);
  const [first] = setup.research;
  assert.equal(first.postingId, posting.id);
  assert.equal(first.matchesDraft, true);
  assert.equal(setup.buttons['Save and Start Interview'].disabled, false);

  screen.current.setJobTitle('Workshop assistant');
  screen.render();
  setup = withAvailability();
  assert.equal(setup.research[0].key, first.key);
  assert.equal(setup.research[0].matchesDraft, false);
  setup.buttons['Save job posting'].onClick();
  await screen.settle();
  const [updated] = withAvailability().research;
  assert.equal(updated.postingId, posting.id);
  assert.notEqual(updated.key, first.key);
  assert.equal(updated.matchesDraft, true);
  assert.equal(saves.length, 2);
  assert.equal(starts, 0);
});

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');

function load(file, modules) {
  const source = ts.transpileModule(fs.readFileSync(path.join(__dirname, '..', file), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, jsx: ts.JsxEmit.ReactJSX },
  }).outputText;
  const exports = {};
  const require_ = (name) => {
    assert.ok(name in modules, `${file} needs a mock for ${name}`);
    return modules[name];
  };
  // The host Error, so `instanceof` works on errors thrown by the mocks.
  vm.runInNewContext(source, { exports, require: require_, Error });
  return exports;
}

class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

// Just enough of React for this hook: state, and one effect that runs once.
async function renderPurpose({ load: getPurpose, save }) {
  const cells = [];
  let cursor = 0;
  let mounted = false;
  const react = {
    useState(initial) {
      const at = cursor++;
      if (!(at in cells)) cells[at] = initial;
      return [cells[at], (next) => { cells[at] = next; }];
    },
    useEffect(run) {
      if (!mounted) run();
      mounted = true;
    },
  };
  const { usePurpose } = load('hooks/use-purpose.ts', {
    react,
    '@/lib/services/purpose': { getPurpose, savePurpose: save },
    '@/lib/utils/api-client': { ApiError },
    '@/lib/validations/onboarding': {
      purposeError: (value) => (value.trim().length > 500 ? 'Too long.' : null),
    },
  });
  const render = () => {
    cursor = 0;
    return usePurpose();
  };
  render();
  await new Promise((resolve) => setImmediate(resolve));
  return render;
}

const saved = async () => ({ problem_to_solve: 'Old answer' });

test('a failed save keeps the typed text and says so, and a retry saves it', async () => {
  let fail = true;
  const page = await renderPurpose({
    load: saved,
    save: async (text) => {
      if (fail) throw new Error('Failed to fetch');
      return { problem_to_solve: text };
    },
  });
  page().edit();
  page().setDraft('Clean water');
  await page().save();

  assert.equal(page().draft, 'Clean water');
  assert.equal(page().purpose, 'Old answer');
  assert.equal(page().saveError, "We couldn't save your answer. Please try again.");
  assert.equal(page().isSaving, false);

  fail = false;
  await page().save();
  assert.equal(page().draft, null);
  assert.equal(page().purpose, 'Clean water');
  assert.equal(page().saveError, null);
});

test('a missing profile shows what the API says to do', async () => {
  const page = await renderPurpose({
    load: saved,
    save: async () => { throw new ApiError(404, 'Please finish onboarding.'); },
  });
  page().edit();
  await page().save();

  assert.equal(page().saveError, 'Please finish onboarding.');
});

test('too long is not sent, and cancel drops the draft', async () => {
  let sent = 0;
  const page = await renderPurpose({ load: saved, save: async () => { sent += 1; } });
  page().edit();
  page().setDraft('a'.repeat(501));
  await page().save();

  assert.equal(sent, 0);
  assert.equal(page().saveError, 'Too long.');
  page().cancel();
  assert.equal(page().draft, null);
  assert.equal(page().saveError, null);
  assert.equal(page().purpose, 'Old answer');
});

test('a failed load is reported', async () => {
  const page = await renderPurpose({ load: async () => { throw new Error('down'); } });

  assert.equal(page().loadFailed, true);
  assert.equal(page().isLoading, false);
});

function card(state) {
  const { PurposeCard } = load('components/profile/PurposeCard.tsx', {
    'react/jsx-runtime': require('react/jsx-runtime'),
    'lucide-react': { Loader2: () => null },
    '@/components/ui/textarea': { Textarea: (props) => React.createElement('textarea', { ...props, readOnly: true }) },
    '@/hooks/use-purpose': {
      usePurpose: () => ({ purpose: null, isLoading: false, loadFailed: false, draft: null, isSaving: false, saveError: null, ...state }),
    },
  });
  return renderToStaticMarkup(React.createElement(PurposeCard));
}

test('the card has a state for loading, a failed load, no answer, an answer and editing', () => {
  assert.match(card({ isLoading: true }), /Loading your answer/);
  assert.match(card({ loadFailed: true }), /couldn.*load your answer/);
  assert.doesNotMatch(card({ loadFailed: true }), /<button/);
  assert.match(card({}), /Add a sentence.*>Edit</);
  assert.match(card({ purpose: 'Clean water' }), /Clean water.*>Edit</);
  const editing = card({ draft: 'Typed text', saveError: 'Not saved.' });
  assert.match(editing, /<textarea aria-labelledby="purpose-question"[^>]*>Typed text<\/textarea>.*Not saved\..*>Save<.*>Cancel</);
});

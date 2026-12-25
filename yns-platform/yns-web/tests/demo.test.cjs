const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

function load(file, project, modules) {
  const { outputText } = ts.transpileModule(fs.readFileSync(path.join(__dirname, '..', file), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, jsx: ts.JsxEmit.ReactJSX },
  });
  const exports = {};
  vm.runInNewContext(outputText, {
    exports,
    process: { env: {
      NEXT_PUBLIC_FIREBASE_PROJECT_ID: project,
      NEXT_PUBLIC_FIREBASE_API_KEY: 'key',
      NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN: 'domain',
    } },
    require: (name) => modules[name] ?? require(name),
  });
  return exports;
}

const REAL_PROJECTS = ['yns-interview-staging', 'yns-interview-platform', 'my-demo-project', undefined];

function signIn(project) {
  const calls = [];
  const auth = { name: 'auth' };
  const client = load('lib/firebase/client.ts', project, {
    '@/lib/demo': load('lib/demo.ts', project, {}),
    'firebase/app': { getApps: () => [], initializeApp: () => ({}) },
    'firebase/auth': {
      getAuth: () => auth,
      connectAuthEmulator: (...args) => calls.push(args),
      onIdTokenChanged() {},
    },
  });
  client.getFirebaseAuth();
  client.getFirebaseAuth();
  return { calls, auth };
}

test('the demo signs in through the local emulator, connected once', () => {
  const { calls, auth } = signIn('demo-yns');
  assert.equal(calls.length, 1);
  assert.equal(calls[0][0], auth);
  assert.equal(calls[0][1], 'http://localhost:9099');
});

test('a real project never uses the emulator', () => {
  for (const project of REAL_PROJECTS.filter(Boolean)) assert.equal(signIn(project).calls.length, 0);
});

function renderLabel(project, path = '/history') {
  const { renderToStaticMarkup } = require('react-dom/server');
  const { DemoLabel } = load('components/shared/DemoLabel.tsx', project, {
    '@/lib/demo': load('lib/demo.ts', project, {}),
    'next/navigation': { usePathname: () => path },
  });
  return renderToStaticMarkup(require('react').createElement(DemoLabel));
}

test('only the demo says that its feedback is simulated', () => {
  assert.match(renderLabel('demo-yns'), /Demo: simulated AI feedback/);
  for (const project of REAL_PROJECTS) assert.equal(renderLabel(project), '');
});

test('only the recorded interview says that its feedback came from real AI', () => {
  const recorded = '/history/00000000-0000-4000-8000-0000000000aa';
  assert.match(renderLabel('demo-yns', recorded), /recorded from real AI/);
  assert.doesNotMatch(renderLabel('demo-yns', recorded), /Demo: simulated/);
  assert.match(renderLabel('demo-yns', '/history/00000000-0000-4000-8000-000000000001'), /simulated AI feedback/);
  assert.equal(renderLabel('yns-interview-staging', recorded), '');
});

test('the root layout holds the label, so every page shows it', () => {
  assert.match(fs.readFileSync(path.join(__dirname, '../app/layout.tsx'), 'utf8'), /<DemoLabel \/>/);
});

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

// The helpers only import types, so they run without any mocked modules.
const source = ts.transpileModule(
  fs.readFileSync(path.join(__dirname, '../lib/practice-session.ts'), 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } },
).outputText;
const helpers = {};
vm.runInNewContext(source, { exports: helpers });
// Values made inside the vm have their own prototypes, so compare plain copies.
const plain = (value) => JSON.parse(JSON.stringify(value));

test('unknown or missing modes fall back to behavioral', () => {
  for (const mode of ['behavioral', 'technical', 'resume', 'job_posting', 'general']) {
    assert.equal(helpers.getPracticeMode(mode), mode);
  }
  assert.equal(helpers.getPracticeMode(null), 'behavioral');
  assert.equal(helpers.getPracticeMode('other'), 'behavioral');
});

test('times and word counts are formatted for display', () => {
  assert.equal(helpers.formatTime(0), '0:00');
  assert.equal(helpers.formatTime(65), '1:05');
  assert.equal(helpers.countWords('  '), 0);
  assert.equal(helpers.countWords(' one  two\nthree '), 3);
});

test('planned questions map to the page shape', () => {
  assert.deepEqual(
    plain(helpers.mapPlannedQuestion({ id: 'q', text: 'Why?', intent: 'goal', rubric_focus: ['x'] }, 'resume')),
    { id: 'q', mode: 'resume', question: 'Why?', intent: 'goal', rubricFocus: ['x'] },
  );
});

test('a saved mixed interview opens in general mode', () => {
  assert.equal(helpers.modeForSessionType('mixed'), 'general');
  assert.equal(helpers.modeForSessionType('job_posting'), 'job_posting');
  assert.equal(helpers.sessionPath('general', 'abc'), '/practice/session?mode=general&session=abc');
  assert.equal(helpers.sessionPath('technical'), '/practice/session?mode=technical');
});

test('time is left blank for an interview resumed much later', () => {
  const start = '2026-01-01T10:00:00Z';
  assert.equal(helpers.practiceSeconds(start, '2026-01-01T10:01:05Z'), 65);
  assert.equal(helpers.practiceSeconds(start, '2026-01-01T14:00:00Z'), 14400);
  assert.equal(helpers.practiceSeconds(start, '2026-01-03T10:00:00Z'), null);
  assert.equal(helpers.practiceSeconds(start, start), 0);
});

test("the question count is the plan's, not the number of saved answers", () => {
  assert.equal(helpers.questionCount({ questions: [{}, {}, {}, {}, {}] }, 2), 5);
  // A session without a stored plan still counts what it has.
  assert.equal(helpers.questionCount({ questions: [] }, 2), 2);
});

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

test('a resubmitted answer replaces the earlier one in place', () => {
  const answers = [{ questionId: 'a', answer: 'first' }, { questionId: 'b', answer: 'second' }];
  assert.deepEqual(
    plain(helpers.upsertSubmittedAnswer(answers, { questionId: 'a', answer: 'edited' })),
    [{ questionId: 'a', answer: 'edited' }, { questionId: 'b', answer: 'second' }],
  );
  assert.equal(helpers.upsertSubmittedAnswer(answers, { questionId: 'c' }).length, 3);
  assert.equal(answers[0].answer, 'first');
});

test('planned questions and evaluations map to the page shapes', () => {
  assert.deepEqual(
    plain(helpers.mapPlannedQuestion({ id: 'q', text: 'Why?', intent: 'goal', rubric_focus: ['x'] }, 'resume')),
    { id: 'q', mode: 'resume', question: 'Why?', intent: 'goal', rubricFocus: ['x'] },
  );
  assert.deepEqual(
    plain(helpers.getEvaluationFeedback({
      overall: 4,
      dimensions: [{ name: 'Specificity', rationale: 'Clear example.' }],
      notable_strengths: ['s'],
      notable_gaps: ['g'],
    })),
    { aiFeedback: 'Overall score: 4/5. Specificity: Clear example.', score: 80, strengths: ['s'], improvements: ['g'] },
  );
});

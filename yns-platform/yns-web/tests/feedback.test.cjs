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

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');
const ts = require('typescript');

function read(file) {
  return readFileSync(path.join(__dirname, '..', file), 'utf8');
}

function load(file, dependencies = {}) {
  const { outputText } = ts.transpileModule(read(file), {
    compilerOptions: {
      target: ts.ScriptTarget.ES2020,
      module: ts.ModuleKind.CommonJS,
      jsx: ts.JsxEmit.ReactJSX,
    },
  });
  const exports = {};
  vm.runInNewContext(outputText, {
    exports,
    require: (name) => dependencies[name] ?? require(name),
    File: class File {},
  });
  return exports;
}

test('onboarding validates the length of the trimmed purpose', () => {
  const { onboardingSchema } = load('lib/validations/onboarding.ts');
  const payload = {
    name: 'Sample',
    user_type: 'high_school',
    grade: '12',
    target_colleges: 'Example College',
    interested_major_or_field: 'Biology',
    interview_type: 'college_admissions',
    has_specific_prompt: false,
  };
  const purpose = 'x'.repeat(500);

  assert.equal(onboardingSchema.parse({ ...payload, problem_to_solve: `  ${purpose}\n` }).problem_to_solve, purpose);
  assert.equal(onboardingSchema.safeParse({ ...payload, problem_to_solve: purpose + 'x' }).success, false);
});

test('the first onboarding step reports a purpose that is too long', () => {
  const { purposeError } = load('lib/validations/onboarding.ts');
  const form = read('components/onboarding/OnboardingForm.tsx');
  const firstStep = form.match(/const validateCurrentStep[\s\S]*?if \(isCollegeFlow\)/)?.[0];

  assert.equal(purposeError(`  ${'x'.repeat(500)}\n`), null);
  assert.equal(purposeError('x'.repeat(501)), 'Use 500 characters or fewer.');
  assert.match(firstStep, /purposeError\(values\.problem_to_solve\)/);
});

test('the purpose textarea leaves length validation to the trimmed schema', () => {
  const form = read('components/onboarding/OnboardingForm.tsx');
  const purposeField = form.match(/name="problem_to_solve"[\s\S]*?<\/FormField>/)?.[0];

  assert.match(purposeField, /<Textarea\b/);
  assert.doesNotMatch(purposeField, /\bmaxLength\b/);
});

test('the profile resume picker visibly describes its 5 MB limit', () => {
  const { NextStep } = load('components/profile/NextStep.tsx', {
    '@/lib/services/resumes': { uploadResume() {} },
  });
  const html = renderToStaticMarkup(React.createElement(NextStep));

  assert.match(html, /id="profile-resume-limit"[^>]*>Maximum file size is 5 MB\./);
  assert.match(html, /<button[^>]*aria-describedby="profile-resume-limit"/);
});

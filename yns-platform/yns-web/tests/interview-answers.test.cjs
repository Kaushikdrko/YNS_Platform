const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

// These files only import types, so they run without any mocked modules.
function load(file, globals = {}) {
  const source = ts.transpileModule(fs.readFileSync(path.join(__dirname, '..', file), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText;
  const exports = {};
  vm.runInNewContext(source, { exports, ...globals });
  return exports;
}

const rules = load('lib/interview-answers.ts');
// Values made inside the vm have their own prototypes, so compare plain copies.
const plain = (value) => JSON.parse(JSON.stringify(value));
const turn = (text, version, status = 'pending') => ({
  turn_index: 0,
  answer_text: text,
  answer_version: version,
  evaluation_status: status,
});

function memoryStorage() {
  const items = new Map();
  return {
    get length() { return items.size; },
    key: (index) => [...items.keys()][index] ?? null,
    getItem: (key) => items.get(key) ?? null,
    setItem: (key, value) => items.set(key, value),
    removeItem: (key) => items.delete(key),
  };
}

test('a resumed interview opens at the first question with nothing saved', () => {
  const saved = rules.restoreAnswer(turn('a', 1), null);
  const skipped = rules.restoreAnswer(turn('', 1, 'not_needed'), null);
  const empty = rules.restoreAnswer(null, null);
  assert.equal(rules.firstOpenQuestion([saved, skipped, empty, empty]), 2);
  assert.equal(rules.firstOpenQuestion([saved, skipped]), 1);
  assert.equal(rules.canOpenQuestion([saved, empty, empty], 1), true);
  assert.equal(rules.canOpenQuestion([saved, empty, empty], 2), false);
  assert.equal(rules.canOpenQuestion([saved, empty, empty], 0), true);
});

test('an old draft keeps its old version so saving it conflicts', () => {
  const answer = rules.restoreAnswer(turn('newer', 3), { text: 'my draft', baseVersion: 1 });
  assert.equal(answer.text, 'my draft');
  assert.equal(answer.baseVersion, 1);
  assert.equal(rules.getAnswerStatus(answer), 'unsaved');
  // A draft that matches, or is blank, gives way to the saved answer.
  for (const text of [' newer ', '  ']) {
    const restored = rules.restoreAnswer(turn('newer', 3), { text, baseVersion: 1 });
    assert.deepEqual([restored.text, restored.baseVersion], ['newer', 3]);
  }
});

test('blank text never counts as an unsaved change', () => {
  const answer = { ...rules.restoreAnswer(turn('kept', 1), null), text: '' };
  assert.equal(rules.isUnsaved(answer), false);
  assert.deepEqual(plain(rules.unsavedAtFinish([answer], [{ text: ' ', baseVersion: 1 }], 0)), []);
});

test('finishing warns about text the request will not send', () => {
  const saved = rules.restoreAnswer(turn('kept', 1), null);
  const edited = { ...saved, text: 'edited' };
  const draft = (text) => ({ text, baseVersion: 1 });
  // The current box is sent; other boxes are not.
  assert.deepEqual(plain(rules.unsavedAtFinish([edited, edited], [draft('edited'), draft('edited')], 0)), [
    { index: 1, text: 'edited' },
  ]);
  // Another tab's drafts, including a different one for the current question.
  assert.deepEqual(plain(rules.unsavedAtFinish([edited, saved], [draft('theirs'), draft('other')], 0)), [
    { index: 0, text: 'theirs' },
    { index: 1, text: 'other' },
  ]);
  assert.deepEqual(plain(rules.unsavedAtFinish([saved], [draft('kept')], 0)), []);

  const shown = [{ index: 1, text: 'a' }];
  assert.equal(rules.hasUnshown(shown, shown), false);
  assert.equal(rules.hasUnshown(shown, []), false);
  assert.equal(rules.hasUnshown(shown, [{ index: 1, text: 'b' }]), true);
});

test('text typed while saving stays unsaved on the new version', () => {
  const sending = { ...rules.emptyAnswer, text: 'first and more', isSaving: true };
  const answer = rules.applySaved(sending, turn('first', 1));
  assert.deepEqual([answer.text, answer.baseVersion, answer.isSaving], ['first and more', 1, false]);
  assert.equal(rules.getAnswerStatus(answer), 'unsaved');
  assert.equal(rules.getAnswerStatus(rules.applySaved({ ...sending, text: 'first ' }, turn('first', 1))), 'saved');
});

test('a conflict asks the student and overwrites nothing first', () => {
  const mine = { ...rules.restoreAnswer(turn('old', 1), null), text: 'mine' };
  const conflicted = rules.applyConflict(mine, turn('theirs', 2));
  assert.equal(rules.getAnswerStatus(conflicted), 'conflict');
  assert.deepEqual([conflicted.text, conflicted.baseVersion], ['mine', 1]);
  const theirs = rules.takeSavedAnswer(conflicted);
  assert.deepEqual([theirs.text, theirs.baseVersion, theirs.conflict], ['theirs', 2, null]);
  // A skip has no text of the student's to keep, so the saved answer is shown.
  const skip = rules.applyConflict(rules.emptyAnswer, turn('theirs', 1));
  assert.deepEqual([skip.text, skip.conflict], ['theirs', null]);
});

test('only waiting or failed answers need scoring', () => {
  assert.equal(rules.needsEvaluation(turn('a', 1, 'pending')), true);
  assert.equal(rules.needsEvaluation(turn('a', 1, 'failed')), true);
  assert.equal(rules.needsEvaluation(turn('a', 1, 'scored')), false);
  assert.equal(rules.needsEvaluation(turn('', 1, 'not_needed')), false);
});

test('the limit counts trimmed code points', () => {
  assert.equal(rules.answerLength(`  ${'😀'.repeat(3)}  `), 3);
});

test('drafts are cleared by question, by session and all at once', () => {
  const localStorage = memoryStorage();
  localStorage.setItem('unrelated', 'x');
  const drafts = load('lib/answer-drafts.ts', { window: { localStorage } });
  for (const [session, index] of [['a', 0], ['a', 1], ['b', 0], ['c', 0]]) {
    drafts.writeDraft(session, index, { text: 't', baseVersion: 2 });
  }
  assert.deepEqual(plain(drafts.readDraft('a', 0)), { text: 't', baseVersion: 2 });
  drafts.clearDraft('a', 0);
  assert.equal(drafts.readDraft('a', 0), null);
  drafts.clearSessionDrafts('a');
  assert.equal(drafts.readDraft('a', 1), null);
  assert.ok(drafts.readDraft('b', 0));
  drafts.clearAllDrafts();
  assert.equal(localStorage.length, 1);
});

test('blocked or damaged storage never throws', () => {
  const blocked = load('lib/answer-drafts.ts', {
    window: { get localStorage() { throw new Error('blocked'); } },
  });
  assert.equal(blocked.readDraft('a', 0), null);
  blocked.writeDraft('a', 0, { text: 't', baseVersion: 0 });
  blocked.clearAllDrafts();

  const localStorage = memoryStorage();
  localStorage.setItem('yns-draft:a:0', '{');
  assert.equal(load('lib/answer-drafts.ts', { window: { localStorage } }).readDraft('a', 0), null);
});

test("a save leaves another tab's draft alone", () => {
  const drafts = load('lib/answer-drafts.ts', { window: { localStorage: memoryStorage() } });
  const mine = { text: 'from A', baseVersion: 0 };
  const theirs = { text: 'from B', baseVersion: 0 };
  // A submits, B types, then A's save lands.
  drafts.writeDraft('s', 0, mine);
  drafts.writeDraft('s', 0, theirs);
  drafts.replaceDraft('s', 0, mine, null);
  drafts.replaceDraft('s', 0, mine, { text: 'from A', baseVersion: 1 });
  drafts.replaceDraft('s', 0, undefined, null);
  assert.deepEqual(plain(drafts.readDraft('s', 0)), theirs);
  // Its own draft is rewritten, then cleared.
  const rebased = drafts.replaceDraft('s', 0, theirs, { text: 'from B', baseVersion: 1 });
  assert.equal(drafts.readDraft('s', 0).baseVersion, 1);
  drafts.replaceDraft('s', 0, rebased, null);
  assert.equal(drafts.readDraft('s', 0), null);
  // A cleared draft is not brought back.
  drafts.replaceDraft('s', 0, mine, mine);
  assert.equal(drafts.readDraft('s', 0), null);
});

test('only a signed-in user becoming signed out counts as signing out', () => {
  let count = 0;
  const listener = load('lib/answer-drafts.ts').watchForSignOut(() => { count += 1; });
  listener(null);
  listener(null);
  assert.equal(count, 0);
  listener({});
  listener({});
  listener(null);
  listener(null);
  assert.equal(count, 1);
});

test('a creation key is reused only for the same request', () => {
  let made = 0;
  const crypto = { randomUUID: () => `key-${++made}` };
  const sessionStorage = memoryStorage();
  const keys = load('lib/creation-key.ts', { crypto, window: { sessionStorage } });
  assert.deepEqual(plain(keys.claimCreationKey('a')), { key: 'key-1', isReused: false });
  // A reloaded page finds it again.
  const reloaded = load('lib/creation-key.ts', { crypto, window: { sessionStorage } });
  assert.deepEqual(plain(reloaded.claimCreationKey('a')), { key: 'key-1', isReused: true });
  assert.deepEqual(plain(reloaded.claimCreationKey('b')), { key: 'key-2', isReused: false });
  reloaded.dropCreationKey();
  assert.equal(reloaded.claimCreationKey('b').isReused, false);
});

test('blocked session storage still lets an interview start and retry', () => {
  const keys = load('lib/creation-key.ts', {
    crypto: { randomUUID: () => 'key' },
    window: { get sessionStorage() { throw new Error('blocked'); } },
  });
  assert.equal(keys.claimCreationKey('a').isReused, false);
  assert.equal(keys.claimCreationKey('a').isReused, true);
  keys.dropCreationKey();
  assert.equal(keys.claimCreationKey('a').isReused, false);
});

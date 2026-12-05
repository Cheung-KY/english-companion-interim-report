import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import assert from "node:assert/strict";
import { fileURLToPath, pathToFileURL } from "node:url";
import { install, all } from "./dom.mjs";

// Runs the REAL Practice page code (web/pages/practice/main.js) with a tiny stub DOM against a RUNNING server
// (default http://127.0.0.1:8000, override with API_BASE) and plays every seed task to the end.
const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, "../..");
const seed = JSON.parse(fs.readFileSync(path.resolve(webDir, "../data/content/ks1_static_content.json"), "utf8"));
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "practice-smoke-"));
fs.cpSync(webDir, tmp, { recursive: true });
fs.writeFileSync(path.join(tmp, "package.json"), '{"type":"module"}');
const page = path.join(tmp, "pages/practice/main.js");
fs.writeFileSync(page, fs.readFileSync(page, "utf8").replaceAll('"/js/', '"../../js/'));  // browser-absolute imports -> relative
const { app } = install();
await import(pathToFileURL(page).href);
await settle();

const text = () => app.textContent;
const buttons = () => all(app, (e) => e.tagName === "BUTTON");
const btn = (label) => buttons().find((b) => b.textContent.trim().startsWith(label) && !b.disabled);
const click = async (b) => { assert.ok(b, "button missing"); b.click(); await settle(); };
const has = (e, cls) => e.className.split(" ").includes(cls);
const byClass = (cls, root = app) => all(root, (e) => has(e, cls));
const units = (item) => item.activities.flatMap((a) => a.units || []);
const same = (a, b) => JSON.stringify([...a].sort()) === JSON.stringify([...b].sort());
const drag = async (from, to) => { from.fire("dragstart"); to.fire("dragover"); to.fire("drop"); from.fire("dragend"); await settle(); };

const BANNED = /nearly|almost|not the best|try again|not quite right/i;
const MAX_LINES = { P1: 2, P2: 2, P3: 3 };
function checkFeedback(expectCorrect, grade) {        // hard rules for feedback
  const fb = byClass("feedback")[0];
  assert.ok(fb, "feedback missing");
  const t = fb.textContent;
  assert.ok(t.startsWith(expectCorrect ? "Correct!" : "Not correct."), "must start with Correct! / Not correct.: " + t);
  assert.ok(all(fb, (e) => e.tagName === "STRONG").length >= 1, "the answer must be bold: " + t);
  assert.ok(!BANNED.test(t) && !t.includes("**"), t);
  assert.ok(fb.children.length <= MAX_LINES[grade], `${grade} feedback too long: ${t}`);
}
let refChecks = 0;
function referenceVisible(item, unit) {                // dialogue / story / menu stay on screen beside the question
  const act = item.activities.find((a) => (a.units || []).some((u) => u.unit_id === unit.unit_id));
  if (!act?.reference) return;
  const d = item.activities.find((a) => a.activity_id === act.reference).display;
  const sample = d.turns?.[0].line || d.text?.slice(0, 20) || "Menu";
  assert.ok(text().includes(sample), `reference material must stay visible for ${unit.unit_id}`);
  refChecks++;
}
let dragChecks = 0;

async function runTask(item, { roleIndex = 0, wrongFirstChoice = true } = {}) {
  let total = units(item).reduce((s, u) => s + ({ choice: 1, order: 1, order_items: u.items?.length, fill_blanks: u.answer?.length }[u.input]), 0);
  if (item.item_type === "role_play_scenario") {   // only the learner's own turns are asked and scored
    const me = ["A", "B"][roleIndex], rp = item.activities.find((a) => a.kind === "role_play");
    const mine = new Set(rp.script.filter((t) => t.unit_id && (t.role === me || t.role === "A and B")).map((t) => t.unit_id));
    total = units(item).filter((u) => !u.unit_id.startsWith("T") || mine.has(u.unit_id)).length;
  }
  let lost = 0, wrongDone = !wrongFirstChoice, sawWrong = false, sawBlankBoxes = 0, orderDragDone = false;
  const refBefore = refChecks, dragBefore = dragChecks, seenWords = new Set();
  assert.ok(text().includes("What shall we do today?"), "picker not shown");
  assert.ok(!/minutes/i.test(text()), "no estimated minutes on the picker");
  const card = all(app, (e) => e.tagName === "ARTICLE").find((a) => a.textContent.includes(item.title));
  await click(all(card, (e) => e.tagName === "BUTTON")[0]);
  assert.ok(text().includes("Why we do this") && text().includes(item.task_features.product), "intro must show the five features");
  assert.ok(!/minutes/i.test(text()), "no estimated minutes on the intro");
  for (let guard = 0; guard < 500; guard++) {
    if (text().includes("You finished")) break;
    if (byClass("feedback").length) {                 // a question has just been answered -> go on
      await click(btn("Next") || btn("Continue") || btn("Finish role play")); continue;
    }
    const wcards = byClass("wcard");
    if (wcards.length) {                              // word cards: only a few at a time, each with a picture
      const words = item.activities.find((a) => a.kind === "read").display;
      assert.ok(wcards.length <= words.per_page, `${wcards.length} words shown, per_page is ${words.per_page}`);
      for (const c of wcards) {
        assert.ok(byClass("pic", c).length === 1, "every word has a picture");
        const w = words.words.find((x) => x.word === byClass("fourline", c)[0].attributes["aria-label"]);
        assert.ok(w.example_sentences.every((s) => c.textContent.includes(s)), "sentence(s) shown");
        assert.equal(c.textContent.includes(w.definition || "\u0000"), Boolean(w.definition), "definition only where the grade has one");
        seenWords.add(w.word);
      }
      const nxt = btn("Next word") || btn("More words");
      if (nxt) { await click(nxt); continue; }
      assert.equal(seenWords.size, words.words.length, "every word was shown");
    }
    const b = btn("Let's start") || btn("I have read it") || btn("Finish role play");
    if (b) { await click(b); continue; }
    if (text().includes("Who do you want to be?")) { await click(buttons().filter((x) => x.textContent.includes(":"))[roleIndex]); continue; }
    if (btn("Finish") && all(app, (e) => e.attributes.type === "checkbox").length) { await click(btn("Finish")); continue; }
    assert.equal(all(app, (e) => e.tagName === "INPUT" && e.attributes.type === "text").length, 0, "no free typing for P1-P3");
    const cs = byClass("choice");                     // choice / order_items buttons
    const tiles = byClass("tile");
    const slots = byClass("slot");
    const chips = () => byClass("wordchip");
    if (slots.length) {                               // fill-in: pull words out of the word box (drag), or tap
      const lineText = byClass("blanks")[0].textContent;
      const u = units(item).find((x) => x.input === "fill_blanks" && x.prompt.replaceAll("____", "") === lineText);
      assert.ok(u, "fill_blanks unit not found: " + lineText);
      assert.equal(slots.length, u.answer.length, "one slot per blank");
      assert.equal(chips().map((c) => c.textContent).sort().join("|"), [...u.word_box].sort().join("|"), "word box");
      assert.ok(chips().every((c) => c.attributes.draggable === "true"), "word-box words can be pulled out");
      assert.equal(btn("Check"), undefined, "Check stays disabled until every slot is filled");
      sawBlankBoxes += slots.length; referenceVisible(item, u);
      await drag(chips().find((c) => c.textContent === u.answer[0]), slots[0]);      // pull the word out of the box ...
      assert.equal(slots[0].textContent, u.answer[0]); dragChecks++;
      await click(slots[0]);                                                          // ... put it back (tap the slot) ...
      assert.equal(slots[0].textContent, "");
      assert.equal(chips().find((c) => c.textContent === u.answer[0]).disabled, false);
      for (let i = 0; i < u.answer.length; i++) {                                     // ... and fill every slot: drag, last one by tap
        const chip = chips().find((c) => c.textContent === u.answer[i] && !c.disabled);
        if (i < u.answer.length - 1 || u.answer.length === 1) await drag(chip, slots[i]); else await click(chip);
      }
      assert.deepEqual(slots.map((x) => x.textContent), u.answer);
      await click(btn("Check")); checkFeedback(true, item.grade_level); continue;
    }
    if (tiles.length) {
      const u = units(item).find((x) => x.input === "order" && same(x.tiles, tiles.map((t) => t.textContent)) && text().includes(x.prompt));
      assert.ok(u, "order unit not found");
      const line = byClass("answerline")[0], pool = byClass("tiles")[0];
      const tile = (w) => byClass("tile").find((t) => t.textContent === w && t.parentNode === pool);
      const words = u.answer.split(" ");
      if (!orderDragDone && words.length >= 3) {      // drag tiles out of the box, and drop one before another to re-order
        await drag(tile(words[1]), line); await drag(tile(words[0]), line.children[0]);   // 2nd word first, then the 1st dropped before it
        assert.deepEqual(line.children.map((t) => t.textContent), [words[0], words[1]], "drop-before re-ordering");
        for (const w of words.slice(2)) await drag(tile(w), line);
        orderDragDone = true; dragChecks += 2;
      } else for (const w of words) await click(tile(w));
      assert.equal(line.children.map((t) => t.textContent).join(" "), u.answer);
      await click(btn("Check")); checkFeedback(true, item.grade_level); continue;
    }
    if (cs.length) {
      const opts = cs.map((c) => c.attributes["data-v"]);
      let u = units(item).find((x) => x.input === "choice" && same(x.options, opts) && (text().includes(x.prompt) || x.prompt === "What do you say?"));
      if (!u) { // order_items: buttons are labelled 'A. text'
        u = units(item).find((x) => x.input === "order_items");
        assert.ok(u && cs.length === u.items.length, "unit not found for " + opts);
        referenceVisible(item, u);
        for (const l of u.answer_order) await click(cs.find((c) => c.attributes["data-v"] === l));
        checkFeedback(true, item.grade_level); continue;
      }
      referenceVisible(item, u);
      if (u.picture_options) {                         // picture matching: options are pictures only (no caption text)
        assert.ok(cs.every((c) => byClass("pic", c).length === 1 && !c.textContent.includes(c.attributes["data-v"])), "picture options show pictures only");
      }
      if (u.picture) assert.ok(byClass("pic").length >= 1, "question picture shown");
      let pick = u.answer;
      if (!wrongDone) { pick = opts.find((o) => o !== u.answer); wrongDone = true; lost += 1; }
      await click(cs.find((c) => c.attributes["data-v"] === pick));
      checkFeedback(pick === u.answer, item.grade_level); sawWrong ||= pick !== u.answer;
      if (pick !== u.answer) assert.ok(byClass("wrong").length === 1 && byClass("right").length === 1);
      continue;
    }
    assert.fail("stuck on screen: " + text().slice(0, 1200) + " || BUTTONS: " + JSON.stringify(buttons().map((x) => [x.textContent, x.className, x.disabled])));
  }
  assert.ok(text().includes("You finished"), "never reached the summary");
  const score = byClass("score")[0].textContent;
  assert.equal(score, `${total - lost} / ${total}`, "score");
  assert.ok(item.product_display.lines.every((l) => text().includes(l)), "finished product must be shown");
  console.log(`ok  ${item.item_id}  score ${score}  wrong-answer feedback:${sawWrong}  word-box slots:${sawBlankBoxes}  reference checks:${refChecks - refBefore}  drag checks:${dragChecks - dragBefore}`);
}

const byId = Object.fromEntries(seed.items.map((i) => [i.item_id, i]));
for (const item of seed.items.filter((i) => i.item_type !== "role_play_scenario")) { await runTask(item); await click(btn("Choose another task")); }
await runTask(byId["KS1-RP-P2-001"], { roleIndex: 0 }); await click(btn("Choose another task"));
await runTask(byId["KS1-RP-P2-001"], { roleIndex: 1, wrongFirstChoice: false });
assert.ok(!/\bundefined\b|\bnull\b/.test(text()), "stray undefined/null text on screen");
assert.ok(refChecks >= 10 && dragChecks >= 5, `too few reference/drag checks: ${refChecks}/${dragChecks}`);
console.log(`ALL TASKS COMPLETED THROUGH THE REAL PAGE CODE (reference material visible for ${refChecks} questions, ${dragChecks} drag-and-drop checks)`);

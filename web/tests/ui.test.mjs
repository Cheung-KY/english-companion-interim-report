// Run from the repo root:  node --test web/tests
import test from "node:test";
import assert from "node:assert/strict";
import { add, set, richText } from "../js/ui.js";
import { install, all } from "./smoke/dom.mjs";

const fakeParent = () => ({ items: [], append(x) { this.items.push(x); }, replaceChildren() { this.items = []; } });

test("add skips null, undefined and false instead of printing them", () => {
  const p = fakeParent();
  add(p, undefined, "a", null, false, ["b", undefined], 0);
  assert.deepEqual(p.items, ["a", "b", "0"]);
});

test("set replaces existing children", () => {
  const p = fakeParent();
  add(p, "old");
  set(p, "new", undefined);
  assert.deepEqual(p.items, ["new"]);
});

test("richText turns **bold** into <strong> and leaves no raw markers", () => {
  install();
  const parent = document.createElement("div");
  parent.append(richText("Not correct. The answer is **No, I don't.** Example: Do you like milk?"));
  assert.equal(parent.textContent, "Not correct. The answer is No, I don't. Example: Do you like milk?");
  assert.deepEqual(all(parent, (e) => e.tagName === "STRONG").map((e) => e.textContent), ["No, I don't."]);
});

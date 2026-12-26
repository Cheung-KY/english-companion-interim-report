import { api } from "/js/api.js";
import { $, add, set, el, clear, nav, note, fourLine, richText } from "/js/ui.js";

nav("practice");
const app = $("#app");
const TYPES = { grammar_task: "Grammar", vocabulary_exploration_task: "Words", reading_comprehension_task: "Reading", role_play_scenario: "Role-play" };
const STAGES = { before: "Get ready", during: "Practise", task: "Do the task", after: "Finish" };
let task = null, ai = 0, score = { got: 0, of: 0 };

/** A picture represented by its emoji. Returns null when there is nothing to show. */
function pictureFrame(m, small = false) {
  if (!m?.emoji && !m?.alt) return null;
  return el("div", { class: "pic" + (small ? " small" : "") },
    m.emoji && el("span", { class: "emoji", "aria-hidden": "true" }, m.emoji),
    m.alt && el("span", { class: "pic-caption" }, m.alt)
  );
}

// ---------- 1. choose a task ----------
async function showPicker(error) {
  clear(app);
  const grade = el("select", { id: "g", onchange: load }, [["", "All levels"], ["KS1", "All of Key Stage 1"], ["KS2", "All of Key Stage 2"], ["P1", "P1"], ["P2", "P2"], ["P3", "P3"], ["P4", "P4"], ["P5", "P5"], ["P6", "P6"]].map(([v, t]) => el("option", { value: v }, t)));
  const list = el("div", { "aria-live": "polite" });
  add(app, el("h1", {}, "What shall we do today?"), error && note("care", error),
    el("div", { class: "row", style: "margin-bottom: 1.2rem" }, el("div", {}, el("label", { for: "g" }, "Level"), grade)), list);
  // async function load() {
  //   try {
  //     const { tasks } = await api.tasks({ grade_level: grade.value });
  //     set(list, ...(tasks.length ? tasks.map((t) => el("article", { class: "card" },
  //       el("h3", {}, t.title), el("p", {}, el("span", { class: "badge" }, TYPES[t.item_type] || t.item_type), el("span", { class: "badge" }, t.grade_level)),
  //       el("p", {}, t.purpose), el("button", { onclick: () => startTask(t.item_id) }, "Start"))) : [note("info", "No tasks are available yet. A teacher can approve tasks in the Library.")]));
  //   } catch (e) { set(list, note("care", e.message)); }
  // }

    async function load() {
    try {
      let gradeValue = grade.value;
      let tasks = [];

      if (gradeValue === "KS1") {
        // Fetch P1, P2, P3 and combine
        const results = await Promise.all([
          api.tasks({ grade_level: "P1" }),
          api.tasks({ grade_level: "P2" }),
          api.tasks({ grade_level: "P3" })
        ]);
        tasks = results.flatMap(r => r.tasks);
      } else if (gradeValue === "KS2") {
        const results = await Promise.all([
          api.tasks({ grade_level: "P4" }),
          api.tasks({ grade_level: "P5" }),
          api.tasks({ grade_level: "P6" })
        ]);
        tasks = results.flatMap(r => r.tasks);
      } else {
        const res = await api.tasks({ grade_level: gradeValue });
        tasks = res.tasks;
      }

      set(list, ...(tasks.length ? tasks.map((t) => el("article", { class: "card" },
        el("h3", {}, t.title), 
        el("p", {}, el("span", { class: "badge" }, TYPES[t.item_type] || t.item_type), el("span", { class: "badge" }, t.grade_level)),
        el("p", {}, t.purpose), 
        el("button", { onclick: () => startTask(t.item_id) }, "Start")
      )) : [note("info", "No tasks are available yet. A teacher can approve tasks in the Library.")]));
    } catch (e) { 
      set(list, note("care", e.message)); 
    }
  }
  load();
}

async function startTask(id) {
  try { task = await api.task(id); } catch (e) { showPicker(e.message); return; }
  ai = 0; score = { got: 0, of: 0 };
  showIntro();
}

// ---------- 2. the five task features, in child-friendly words ----------
function showIntro() {
  const tf = task.task_features;
  clear(app);
  add(app, el("h1", {}, task.title),
    el("p", {}, el("span", { class: "badge" }, TYPES[task.item_type]), el("span", { class: "badge" }, task.grade_level), el("span", { class: "muted small" }, task.module ? `${task.module} · ${task.unit}` : task.theme)),
    el("div", { class: "facts" },
      el("div", {}, el("b", {}, "Why we do this"), tf.purpose),
      el("div", {}, el("b", {}, "Where it happens"), tf.context),
      el("div", {}, el("b", {}, "How we think and do"), tf.mode_of_thinking_and_doing),
      el("div", {}, el("b", {}, "You will make"), tf.product)),
    el("h2", {}, "Our steps"),
    el("ol", { class: "steps" }, task.process.map((s) => el("li", {}, el("span", { class: "stage" }, STAGES[s.stage]), s.student_action))),
    el("div", { class: "row", style: "margin-top:1rem" }, el("button", { onclick: showActivity }, "Let's start"), el("button", { class: "quiet", onclick: () => showPicker() }, "Choose another task")));
}

// ---------- 3. activities ----------
function advance() { ai += 1; if (ai >= task.activities.length) showSummary(); else showActivity(); }

function showActivity() {
  const act = task.activities[ai];
  clear(app);
  const body = withReference(act, { read: renderRead, questions: runUnits, role_play: renderRolePlay, self_check: renderSelfCheck }[act.kind](act));
  add(app, el("p", { class: "progress" }, el("span", { class: "stage" }, STAGES[act.stage]), `Step ${ai + 1} of ${task.activities.length}`),
    el("h1", {}, act.title), el("p", { class: "muted" }, act.instruction), body);
}

const nextButton = (label = "Next") => el("button", { onclick: advance }, label);

function renderCard(card) {
  return el("div", { class: "card cardbox" }, el("h3", {}, card.title), card.note && el("p", { class: "muted small" }, card.note),
    el("table", {}, el("tbody", {}, card.rows.map((r) => el("tr", {}, el("td", {}, el("b", {}, r.label)), el("td", {}, r.value))))));
}

/** Questions that refer back to a dialogue, story or menu keep that material visible beside them. */
function withReference(act, content) {
  const ref = act.reference && task.activities.find((a) => a.activity_id === act.reference);
  if (!ref) return content;
  return el("div", { class: "withref" },
    el("aside", { class: "refpanel", "aria-label": "Look at this while you answer" },
      el("p", { class: "small muted" }, `Look here: ${ref.title}`), renderDisplay(ref.display)), content);
}

function renderRead(act) {
  const d = act.display || {};
  if (d.type === "word_cards" && d.words?.length) return renderWordCards(d);
  return el("div", {}, renderDisplay(d), el("div", { style: "margin-top:1rem" }, nextButton("I have read it")));
}

/** Word cards a few at a time: P1 one word, P2 two or three, P3 a small group. */
function renderWordCards(d) {
  const per = d.per_page || 1, pages = [];
  for (let i = 0; i < d.words.length; i += per) pages.push(d.words.slice(i, i + per));
  let p = 0;
  const holder = el("div"), controls = el("div", { class: "row", style: "margin-top:1rem" });
  const show = () => {
    const first = p * per + 1, last = Math.min(d.words.length, (p + 1) * per);
    set(holder, el("p", { class: "progress" }, per === 1 ? `Word ${first} of ${d.words.length}` : `Words ${first} to ${last} of ${d.words.length}`),
      el("div", { class: "bigcards" }, pages[p].map((w) => wordCard(w))));
    // set(controls, p > 0 && el("button", { class: "quiet", onclick: () => { p -= 1; show(); } }, "Back"),
    //   p < pages.length - 1 ? el("button", { onclick: () => { p += 1; show(); } }, per === 1 ? "Next word" : "More words") : nextButton("I have read it"));
    set(controls,p < pages.length - 1? el("button", { onclick: () => { p += 1; show(); } }, per === 1 ? "Next word" : "More words") : nextButton("I have read it"),
      p > 0 && el("button", { class: "quiet", onclick: () => { p -= 1; show(); } }, "Back")
    );
  };
  show();
  return el("div", {}, holder, controls);
}

function wordCard(w) {   // word + picture + sentence(s); P3 also shows a simple definition
  return el("div", { class: "card wcard" }, pictureFrame(w.picture), fourLine(w.word), w.definition && el("p", { class: "prompt" }, w.definition),
        el("ul", { class: "examples" }, (w.example_sentences || []).map((e) => el("li", {}, e))));
}

function renderDisplay(d) {
  if (!d) return el("div");
  const list = (x) => x || [];
  const keyPhrases = () => el("ul", {}, list(d.key_language_points).map((k) =>
    el("li", {}, el("b", {}, k.pattern), ` – ${k.meaning}. `, el("i", {}, k.example))));

  if (d.type === "dialogue") {
    return el("div", { class: "dialogue" }, list(d.turns).map((t, i) =>
      el("div", { class: "bubble" + (i % 2 === 1 ? " you" : "") }, el("b", {}, t.speaker), t.line)));
  }
  if (d.type === "passage") {
    return el("div", {},
      el("div", { class: "card" }, el("h2", {}, d.title), el("p", { class: "doctext" }, d.text)),
      el("div", { class: "pictures" }, list(d.pictures).map((m) => pictureFrame(m))),
      el("h3", {}, "Word help"),
      el("ul", {}, list(d.vocabulary_support).map((v) => el("li", {}, el("b", {}, v.word), ": ", v.meaning))));
  }
  if (d.type === "word_cards") {
    return el("div", { class: "bigcards" }, list(d.words).map((w) => wordCard(w)));
  }
  if (d.type === "key_phrases") {
    return el("div", {},
      el("div", { class: "card" }, el("h2", {}, d.title), el("ul", {}, list(d.notes).map((n) => el("li", {}, n)))),
      el("h3", {}, "Key phrases"), keyPhrases());
  }
  if (d.type === "notice") {
    return el("div", { class: "card" }, el("h2", {}, d.title),
      list(d.lines).map((line) => el("p", {}, line)));
  }
  if (d.type === "data_table") {
    return el("div", { class: "card", style: "overflow-x:auto" }, el("h2", {}, d.title),
      el("table", {},
        el("thead", {}, el("tr", {}, list(d.headers).map((h) => el("th", { style: "text-align:left;padding:.3rem .8rem" }, h)))),
        el("tbody", {}, list(d.rows).map((row) => el("tr", {}, list(row).map((cell) => el("td", { style: "padding:.3rem .8rem" }, cell)))))),
      d.note && el("p", { class: "muted small" }, d.note));
  }
  if (d.type === "menu" || d.menu) {
    return el("div", {},
      el("div", { class: "card" }, el("h2", {}, "Menu"), el("table", {}, el("tbody", {}, list(d.menu).map((m) =>
        el("tr", {}, el("td", {}, `${m.emoji || ""} ${m.article || ""} ${m.item}`.trim()), el("td", {}, `$${m.price_dollars}`)))))),
      el("h3", {}, "Key phrases"), keyPhrases());
  }
  // any other type: show whatever text it has, never a blank box
  const texts = [d.text, ...list(d.lines), ...list(d.notes)].filter(Boolean);
  return el("div", { class: "card" }, d.title && el("h2", {}, d.title),
    texts.length ? texts.map((x) => el("p", {}, x)) : el("p", {}, `Cannot show this content (type: ${d.type}).`));
}

/** Feedback for one checked question. The server writes the text (grade P1 to P3 style); **bold** marks the answer. */
function showFeedback(box, res, unit) {
  const feedbackEl = el("div", { class: "feedback " + (res.correct ? "good" : "care") },
      res.feedback.split("\n").map((line) => el("div", {}, richText(line))));

    // Add vocab right below if available
    if (unit && unit.vocab) {
      const vocab = el("div", { class: "vocab-after", style: "margin-top:.6rem;padding:.5rem;background:#f8fafc;border-radius:8px" },
        el("b", {}, "Word: "), unit.vocab.word,
        unit.vocab.meaning && el("span", {}, " – ", unit.vocab.meaning)
      );
      feedbackEl.append(vocab);
    }

    set(box, feedbackEl);
  }

/** One question. `onDone(res)` runs after the server has checked the answer. */
function unitView(unit, onDone) {
  const feedback = el("div", { "aria-live": "polite" });
  let locked = false, dragging = null;   // `dragging`: the word or tile being pulled out of the word box
  async function send(response, buttons, restore) {
    if (locked) return;
    locked = true; buttons?.forEach((b) => (b.disabled = true));
    let res;
    try { res = await api.checkTask(task.item_id, { unit_id: unit.unit_id, response }); }
    catch (e) { locked = false; buttons?.forEach((b) => (b.disabled = false)); restore?.(); set(feedback, note("care", e.message)); return; }
    if (res.marks_possible) { score.got += res.marks_awarded; score.of += res.marks_possible; }
    showFeedback(feedback, res, unit);
    buttons?.forEach((b) => {
      if (b.dataset.v === String(response)) b.classList.add(res.correct ? "right" : "wrong");
      else if (!res.correct && b.dataset.v === String(res.answer)) b.classList.add("right");
    });
    onDone(res);
  }
  function renderTypedAnswers(unit) {
    const answerCount = unit.input === "text" ? 1 : unit.prompt.split("____").length - 1;
    const fields = Array.from({ length: answerCount }, (_, i) =>
      el("input", { type: "text", autocomplete: "off", "aria-label": answerCount === 1 ? "Your answer" : `Blank ${i + 1}` }));
    const check = el("button", { type: "button" }, "Check");
    check.addEventListener("click", () => {
      const answers = fields.map((field) => field.value.trim());
      if (answers.some((answer) => !answer)) {
        set(feedback, note("info", "Please fill in every answer."));
        return;
      }
      send(unit.input === "text" ? answers[0] : answers, [check, ...fields]);
    });
    return el("div", { class: "typed-answers" },
      fields.map((field, i) => el("label", {}, answerCount === 1 ? "Your answer" : `Blank ${i + 1}`, field)),
      check);
  }
  let input;
  if (unit.input === "choice") {
    const buttons = unit.options.map((o) => {
      const media = unit.picture_options && unit.option_media?.[o];
      const m = media?.emoji ? media : null;   // no emoji: show the option text instead
      // const m = unit.picture_options && unit.option_media?.[o];   // picture matching: the options are pictures
      return el("button", { class: "choice" + (m ? " piccard" : ""), "data-v": o, "aria-label": m ? o : null, onclick: () => send(o, buttons) }, m ? pictureFrame(m) : o);
    });
    input = el("div", { class: "choices", role: "group", "aria-label": "Answers" }, buttons);

  } else if (unit.input === "order") {
    const line = el("div", { class: "answerline", "aria-label": "Your sentence" }), pool = el("div", { class: "tiles" });
    const tiles = unit.tiles.map((t) => {
      const b = el("button", { class: "tile quiet", draggable: "true" }, t);
      b.addEventListener("click", () => { if (!locked) (b.parentNode === pool ? line : pool).append(b); });
      b.addEventListener("dragstart", (ev) => { if (b.disabled || locked) return; dragging = b; ev.dataTransfer?.setData("text/plain", t); });
      b.addEventListener("dragend", () => { dragging = null; });
      b.addEventListener("dragover", (ev) => ev.preventDefault());
      b.addEventListener("drop", (ev) => { ev.preventDefault(); ev.stopPropagation?.(); if (!dragging || dragging === b || locked) return; (b.parentNode === line ? line : pool).insertBefore(dragging, b); dragging = null; });
      return b;
    });
    pool.append(...tiles);
    for (const zone of [line, pool]) {
      zone.addEventListener("dragover", (ev) => ev.preventDefault());
      zone.addEventListener("drop", (ev) => { ev.preventDefault(); if (dragging && !locked) zone.append(dragging); dragging = null; });
    }

    const warning = el("p", { class: "muted small", style: "margin:0.5rem 0;color:#b45309" });
    const go = el("button", {}, "Check");

    go.addEventListener("click", () => {
      if (line.children.length !== tiles.length) {
        set(warning, `Please drag all the words into the line first (${line.children.length} of ${tiles.length}).`);
        return;
      }
      set(warning, "");
      tiles.forEach((b) => (b.disabled = true));
      go.disabled = true;
      send([...line.children].map((b) => b.textContent).join(" "), null, () => {
        tiles.forEach((b) => (b.disabled = false));
        go.disabled = false;
      });
    });

    input = el("div", {}, line, pool, warning, go);
  } else if (unit.input === "order_items") {
    const picked = [], out = el("p", { class: "muted" }, "Tap the sentences in order, from first to last. Tap again to change your choice.");
    let submitted = false;
    const buttons = unit.items.map((it) => el("button", { class: "choice", "data-v": it.label, onclick: (e) => {
      if (submitted) return;
      const idx = picked.indexOf(it.label);
      if (idx === -1) {
        picked.push(it.label);
        e.currentTarget.classList.add("picked");
      } else {
        picked.splice(idx, 1);
        e.currentTarget.classList.remove("picked");
      }
      out.textContent = picked.length
        ? "Your order: " + picked.join(" → ")
        : "Tap the sentences in order, from first to last. Tap again to undo.";
      if (picked.length === unit.items.length) {
          submitted = true;
          buttons.forEach((b) => (b.disabled = true));
          send(picked.join(","), null);
        }
      } }, `${it.label}. ${it.text}`));
      input = el("div", {}, el("div", { class: "choices" }, buttons), out);
    } else if (unit.input === "fill_blanks" && unit.word_box?.length) {
    const grade = String(task?.grade_level || unit?.grade_level || "");
    const hintOnly = Boolean(unit.allow_typing) || /\b(p4|primary\s*4)\b/i.test(grade);

    if (hintOnly) {
      const hints = unit.word_box.map((w) =>
        el("span", { class: "wordchip", style: "cursor:default;pointer-events:none;user-select:none" }, w)
      );
      input = el("div", {},
        el("div", { class: "wordbox" }, el("b", {}, "Word box: "), ...hints),
        renderTypedAnswers(unit)
      );
    } else {
      const parts = unit.prompt.split("____");
      const slots = [];
      const line = el("p", { class: "prompt blanks" });
      const go = el("button", { type: "button", disabled: true }, "Check");

      const chips = (unit.word_box || []).map((w) => {
        const chip = el("button", { class: "wordchip", type: "button" }, w);
        chip.addEventListener("click", () => {
          if (locked || chip.disabled) return;
          const free = slots.find((s) => !s.chip);
          if (!free) return;
          free.chip = chip;
          free.btn.textContent = w;
          chip.disabled = true;
          go.disabled = slots.some((s) => !s.chip);
        });
        return chip;
      });

      parts.forEach((part, i) => {
        line.append(document.createTextNode(part));
        if (i < parts.length - 1) {
          const slot = { chip: null, btn: el("button", { class: "slot", type: "button" }, "____") };
          slot.btn.addEventListener("click", () => {
            if (!slot.chip || locked) return;
            slot.chip.disabled = false;
            slot.chip = null;
            slot.btn.textContent = "____";
            go.disabled = true;
          });
          slots.push(slot);
          line.append(slot.btn);
        }
      });
      go.addEventListener("click", () => {
        if (locked || go.disabled) return;
        go.disabled = true;
        chips.forEach((c) => c.disabled = true);
        send(slots.map((s) => s.chip.textContent), null);
      });
      input = el("div", {}, line, el("div", { class: "wordbox" }, el("b", {}, "Word box: "), ...chips), go);
    }
  } else if (unit.input === "text" || unit.input === "fill_blanks") {
    input = renderTypedAnswers(unit);
  }
  return el("div", {}, input, feedback);
}  

function runUnits(act) {
  const holder = el("div");
  let i = 0;
  const show = () => {
    const u = act.units[i], area = el("div");
    const hasWordBox = u.input === "fill_blanks" && u.word_box?.length && task.grade_level !== "P4";
    const view = unitView(u, () => set(area, el("button", { onclick: () => { i += 1; if (i < act.units.length) show(); else advance(); } }, i === act.units.length - 1 ? "Continue" : "Next")));
    set(holder, el("p", { class: "progress" }, `Question ${i + 1} of ${act.units.length}`),
      el("div", { class: "card" }, pictureFrame(u.picture),
        !hasWordBox && el("p", { class: "prompt" }, u.prompt), view, area));
  };
  show();
  return el("div", {}, act.card && renderCard(act.card), holder);
}

function renderRolePlay(act) {
  const names = Object.fromEntries(act.roles.map((r) => [r.role_id, r.name])), stage = el("div", { class: "dialogue", "aria-live": "polite" }), holder = el("div");
  const choose = el("div", { class: "card" }, el("p", { class: "prompt" }, "Who do you want to be?"), el("div", { class: "row" },
    act.roles.filter((r) => r.learner_role).map((r) => el("button", { onclick: () => play(r.role_id) }, `${r.name}: ${r.description}`))));
  const unitFor = (id) => act.units.find((u) => u.unit_id === id);
  function play(me) {
    let t = 0;
    const controls = el("div");
    set(holder, stage, controls);
    const bubble = (who, line, you) => stage.append(el("div", { class: "bubble" + (you ? " you" : "") }, el("b", {}, you ? `${who} (you)` : who), line));
    const step = () => {
      while (t < act.script.length) {
        // const turn = act.script[t], mine = turn.unit_id && (turn.role === me || turn.role === "A and B");
        // const who = turn.role === "A and B" ? "Amy and Ken" : names[turn.role];
        const turn = act.script[t];
        const speakers = (turn.role || "").split(" and ");
        const mine = turn.unit_id && speakers.includes(me);
        const who = speakers.map((r) => names[r] || r).join(" and ");
        if (!mine) { bubble(who, turn.line, false); t += 1; continue; }
        const area = el("div");
        set(controls, el("p", { class: "prompt" }, "Your turn: what do you say?"),
          unitView(unitFor(turn.unit_id), (res) => { bubble(who, res.answer, true); t += 1; set(area, el("button", { onclick: step }, "Continue")); }), area);
        return;
      }
      set(controls, nextButton("Finish role play"));
    };
    step();
  }
  set(holder, choose);
  return holder;
}

function renderSelfCheck(act) {
  return el("div", {}, el("ul", { class: "checklist" }, act.items.map((t, i) => el("li", {}, el("label", { for: `sc${i}` }, el("input", { type: "checkbox", id: `sc${i}` }), t)))),
    nextButton("Finish"));
}

// ---------- 4. summary and the finished product ----------
async function showSummary() {
  clear(app);
  let product = null;
  try { product = await api.taskProduct(task.item_id); } catch { /* the summary still works without it */ }
  add(app, el("div", { class: "card" }, el("h1", {}, "Well done!"), el("p", {}, `You finished “${task.title}”.`),
    score.of ? el("p", { class: "score" }, `${score.got} / ${score.of}`) : null,
    score.of ? el("p", {}, score.got === score.of ? "Every answer was right. Brilliant!" : "Keep practising. Doing it again helps you remember.") : null,
    product ? el("div", { class: "cardbox card" }, el("h3", {}, "You made: " + product.title), el("p", { class: "muted small" }, "The best version of your work, with every answer in place:"),
      el("ul", { class: "examples" }, product.lines.map((l) => el("li", {}, l)))) : el("p", {}, el("b", {}, "You made: "), task.task_features.product),
    el("div", { class: "row" }, el("button", { onclick: () => startTask(task.item_id) }, "Do it again"), el("button", { class: "quiet", onclick: () => showPicker() }, "Choose another task"))));
}

showPicker();

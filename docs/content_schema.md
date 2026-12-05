# Learning-task content schema (Key Stage 1)

Tasks live in SQLite (`content_items`), seeded from `data/content/ks1_static_content.json` and extended by
**Library → Learning tasks → Import tasks** (or `POST /api/v1/content/import`). Every item is validated
(`app/content/schema.py`) before it is stored; invalid items are rejected with the list of problems.

Rules enforced: Key Stage 1 only (P1–P3) · all five essential task features present (`purpose`, `context`,
`mode_of_thinking_and_doing`, `process`, `product`) · at least one activity in the `task` stage · every graded
answer is among its options / tiles / labels · unique unit ids · role-play scripts point to real units.

Imported or edited items are hidden from learners until a teacher ticks **Approved**.

## Item
`item_id`, `item_type` (`grammar_task` | `vocabulary_exploration_task` | `reading_comprehension_task` |
`role_play_scenario`), `key_stage`, `grade_level`, `module`, `unit`, `title`, `estimated_minutes`,
`learning_targets`, `task_features`, `language_focus`, `content` (human-readable record), `feedback`
(`on_correct`, `on_incorrect`, `self_check_smileys`), `safety_and_inclusion_check`, `references`,
`review_status`, `content_version`, and **`activities`** (what the app runs).

## Rules for every question
1. **Exactly one best answer.** `choice` questions have one `answer` (no `accept` list). Every other option needs an entry in
   `option_feedback` saying why it is not correct; the learner sees the reason for the option they chose.
2. **No free typing (P1 to P3).** Learners only choose or tap. `fill_blanks` shows one slot per `____` in the prompt and a
   word box; tapping a word fills the next empty slot, tapping a filled slot takes the word back. `answer` has one best
   word per blank, `word_box` must contain all answers plus at least one extra word, and every extra word needs a
   `blank_feedback` entry. A `choice` question can have at most one blank.
3. **Reference material stays visible.** If a question needs an earlier dialogue, story, picture or menu, set the
   activity's `reference` to the `activity_id` of an earlier `read` activity. The app shows that material beside the questions.
4. **Individual work.** One learner with the companion; no pair or group work. The finished product is `product_display`
   (title + lines), shown at the end of the task.
5. **Feedback is composed by the server** (`app/content/feedback.py`) from your fields, the same way for every question type:
   - always starts with **Correct!** or **Not correct.** and shows the correct answer in **bold**;
   - never uses: Nearly, Almost, Not the best, Try again, Not quite right (the import check rejects these);
   - length by grade of the task: **P1** very short (1 to 2 lines: the answer, plus one very short reason when wrong);
     **P2** short and simple (2 lines: wrong adds one short reason and ONE example); **P3** a clear explanation
     (2 to 3 lines: wrong adds a clear reason, then an example).
   Fields used: `explanation` (why the answer is right), `option_feedback` / `blank_feedback` (why the chosen option is
   wrong), `example` (one short example sentence; required for every P2 and P3 question, not shown to the learner
   before the question is answered).

## Vocabulary tasks: rules by grade (checked on import)
| | P1 (age 6–7) | P2 (age 7–8) | P3 (age 8–9) |
|---|---|---|---|
| Words per set | 4–6 | 6–8 | 8–10 |
| Words shown at a time (`per_page`) | 1 | 2–3 | a small group (up to 5) |
| Each word shows | word + 1 short sentence + picture | word + 1–2 short sentences + picture | word + simple definition + 2 example sentences + picture |
| Sentence length | 4–6 words | 6–8 words | simple (3–12 words) |
| Activity `style` allowed | `picture_matching`, `riddle`, `click_to_choose` | `picture_matching`, `riddle`, `word_sentence_matching` | `matching`, `riddle`, `correct_sentence`, `word_box` |
| Questions per activity | at most 6 | at most 6 | at most 5 |
| Feedback | very short (1–2 lines) | short + 1 simple example (2 lines) | clear explanation + example (2–3 lines) |

Common to all grades: answers are clicked, tapped or dragged (no typing); every word has a picture (`picture`:
`{image, emoji, alt}`); individual work only; feedback starts with **Correct!** or **Not correct.** and shows the
answer in bold. `definition` is only allowed for P3.

Pictures: `image` is the path of a real photo under `web/assets/img/` (see `web/assets/img/vocab/README.md`). While the
file is missing the page shows the `emoji` instead. `python backend/scripts/check_pictures.py` lists missing files.
For picture matching, set `picture_options: true` and give `option_media` {option: picture} so the options are
pictures only. For click-to-choose, give the question a `picture`.

Word boxes: in fill-in questions and word-order questions the learner pulls (drags) a word out of the word box into
its box, or taps it to fill the next empty box. Nothing is typed.

## Activities (`stage`: before | during | task | after)
| `kind` | Fields | Notes |
|---|---|---|
| `read` | `display` {`type`: dialogue / passage (with `pictures`) / word_cards (with `per_page`) / menu_and_language, …} | display only; word cards are shown `per_page` at a time |
| `questions` | `units`, optional `style` (required for vocabulary tasks), optional `card` {title, note, rows[{label, value}]}, optional `reference` | one question at a time; `card` stays visible above them |
| `role_play` | `roles`, `script`, `units`, optional `reference` | the learner picks a role; the other roles are played from the script |
| `self_check` | `items` | "I can…" tick list |

## Questions (`input`)
| `input` | Answer fields |
|---|---|
| `choice` | `options`, `answer`, `option_feedback` {wrong option: why it is not correct} |
| `order` | `tiles`, `answer` (the sentence) |
| `order_items` | `items` [{label, text}], `answer_order`; partial marks per correct position |
| `fill_blanks` | `answer` [one word per blank], `word_box` (answers + extra words), `blank_feedback` {extra word: why not}; one mark per slot |

Common: `unit_id`, `prompt`, `explanation`, `example` (P2/P3), `marks` (default: 1, or one per position / box),
`picture`. Answers, explanations, examples, `option_feedback`, `blank_feedback`, `answer_order` and `product_display` are
removed from the learner view and only returned after a question is checked (the product at the end of the task).

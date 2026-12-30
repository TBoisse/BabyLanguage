"use strict";

/* Introduction pages. Every visual is rendered in its final state by the server: without
   JavaScript, or when the visitor asks for less motion, the pages simply stay still. */

const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const pause = (ms) => new Promise((done) => { setTimeout(done, ms); });
const one = (list, chosen) => { for (const el of list) el.toggleAttribute("data-on", el === chosen); };
const normalize = (text) => text.toLowerCase().replace(/[^\p{L}\p{N} ]/gu, "").replace(/\s+/g, " ").trim();

/* --- Movement --------------------------------------------------------------------------- */

const EASE = "cubic-bezier(.2,.8,.2,1)";

// Moves elements from where they were to where `change` puts them.
function flip(elements, change, { duration = 500, stagger = 0 } = {}) {
  const before = elements.map((el) => el.getBoundingClientRect());
  change();
  if (still) return;
  elements.forEach((el, i) => {
    const now = el.getBoundingClientRect();
    const x = before[i].left - now.left;
    const y = before[i].top - now.top;
    if (x || y) el.animate([{ transform: `translate(${x}px, ${y}px)` }, { transform: "none" }], { duration, delay: i * stagger, easing: EASE, fill: "backwards" });
  });
}

const bump = (el) => { if (!still) el.animate([{ scale: 1 }, { scale: 1.06 }, { scale: 1 }], { duration: 300 }); };

/* Plays a scene again and again while its element is on the screen. `sleep` is where a scene
   stops once out of sight. */
function play(element, { reset, run }) {
  if (still || !element) return;
  let visible = false;
  let wake = () => {};
  new IntersectionObserver((entries) => {
    visible = entries.at(-1).isIntersecting;
    if (visible) wake();
  }, { rootMargin: "-15% 0px" }).observe(element);
  const sleep = async (ms) => {
    await pause(ms);
    while (!visible) await new Promise((done) => { wake = done; });
  };
  reset?.();
  (async () => {
    await sleep(0);
    for (;;) {
      await run(sleep);
      reset?.();
    }
  })();
}

const setAll = (elements, state) => { for (const el of elements) el.dataset.state = state; };

/* --- Exercises: played by the visitor, or by `run` ------------------------------------------ */

function cardExercise(root) {
  const words = JSON.parse(root.dataset.card);
  const reveal = $("[data-reveal]", root);
  const ratings = $("[data-ratings]", root);
  const translation = $("[data-translation]", root);
  let index = 0;
  const show = (open) => {
    translation.classList.toggle("invisible", !open);
    ratings.classList.toggle("invisible", !open);
    reveal.classList.toggle("invisible", open);
  };
  const next = (done) => {
    index = done;
    [$("[data-word]", root).textContent, translation.textContent] = words[done % words.length];
    $("[data-progress]", root).style.width = `${(100 * done) / words.length}%`;
    $("[data-progress-text]", root).textContent = `${done} / ${words.length}`;
    show(false);
  };
  reveal.addEventListener("click", () => { show(true); $('[data-rate="good"]', root).focus({ preventScroll: true }); });
  for (const button of $$("[data-rate]", root)) {
    button.addEventListener("click", () => {
      // "Encore": the same word comes back, as in a real session.
      next(button.dataset.rate === "again" ? index : index >= words.length ? 0 : index + 1);
      reveal.focus({ preventScroll: true });
      if (index === words.length) setTimeout(() => { if (index === words.length) next(0); }, 1200);
    });
  }
  next(0);
  return {
    reset: () => next(0),
    async run(sleep) {
      for (let i = 0; i < 3; i += 1) {
        await sleep(700);
        show(true);
        await sleep(900);
        bump($('[data-rate="good"]', root));
        await sleep(250);
        next(i + 1);
      }
      await sleep(500);
    },
  };
}

function orderExercise(root) {
  const slots = $$("[data-slot]", root);
  const bank = $("[data-bank]", root);
  const pieces = $$("[data-piece]", root);
  const verdict = $("[data-verdict]", root);
  const meaning = verdict.textContent;
  const move = (piece, place) => flip(pieces, () => place.append(piece), { duration: 350 });
  const say = (text, good) => {
    verdict.textContent = text;
    verdict.classList.toggle("text-accent", good);
    for (const slot of slots) slot.classList.toggle("border-accent", good);
  };
  const place = (piece) => {
    if (piece.parentElement !== bank) { move(piece, bank); say(meaning, false); return; }
    move(piece, slots.find((slot) => !slot.firstElementChild));
    if (bank.children.length) return;
    if (slots.map((slot) => slot.textContent.trim()).join(" ") === root.dataset.order) { say("Phrase reconstruite.", true); return; }
    say("Pas dans cet ordre : touchez un mot pour le reprendre.", false);
  };
  for (const piece of pieces) piece.addEventListener("click", () => place(piece));
  return {
    reset() { bank.append(...pieces); say(meaning, false); },
    async run(sleep) {
      for (const word of root.dataset.order.split(" ")) {
        const piece = pieces.find((p) => p.textContent === word && p.parentElement === bank);
        if (!piece) continue;
        await sleep(650);
        place(piece);
      }
      await sleep(1500);
    },
  };
}

function listenExercise(root) {
  const sentence = root.dataset.listen;
  const input = $("[data-answer]", root);
  const verdict = $("[data-verdict]", root);
  const speak = $("[data-speak]", root);
  const meaning = verdict.textContent;
  const say = (text, good) => { verdict.textContent = text; verdict.classList.toggle("text-accent", good); };
  verdict.textContent = "";
  speak.addEventListener("click", () => {
    if (!window.speechSynthesis) { say("Votre navigateur ne sait pas lire à voix haute.", false); return; }
    speechSynthesis.cancel();
    const speech = new SpeechSynthesisUtterance(sentence);
    speech.lang = "es-ES";
    speech.rate = 0.9;
    speech.onstart = () => { root.dataset.sound = ""; };
    speech.onend = () => { delete root.dataset.sound; };
    speech.onerror = (event) => {
      delete root.dataset.sound;
      if (!["canceled", "interrupted"].includes(event.error)) say("Lecture impossible sur cet appareil.", false);
    };
    speechSynthesis.speak(speech);
  });
  root.addEventListener("submit", (event) => {
    event.preventDefault();
    if (normalize(input.value) === normalize(sentence)) { say(`Correct. ${meaning}`, true); return; }
    const given = normalize(input.value).split(" ");
    say(sentence.split(" ").map((w, i) => (normalize(w) === given[i] ? w : "…")).join(" "), false);
  });
  return {
    reset() { input.value = ""; say("", false); delete root.dataset.sound; },
    async run(sleep) {
      root.dataset.sound = "";
      await sleep(1300);
      for (const letter of sentence) { input.value += letter; await sleep(45); }
      delete root.dataset.sound;
      await sleep(300);
      say(`Correct. ${meaning}`, true);
      await sleep(1400);
    },
  };
}

/* --- Sections --------------------------------------------------------------------------- */

const phrases = $('[data-scene="phrases"]');
if (phrases) {
  const languages = $$("[data-language]", phrases);
  const sentences = $$("[data-sentence]", phrases);
  let i = 0;
  play(phrases, {
    async run(sleep) {
      const chips = $$("[data-chip]", sentences[i]);
      const colours = chips.map((chip) => (chip.dataset.colour ??= chip.dataset.state));
      setAll(chips, "unknown");
      one(languages, languages[i]);
      one(sentences, sentences[i]);
      await sleep(500);
      for (const [n, chip] of chips.entries()) { chip.dataset.state = colours[n]; await sleep(300); }
      await sleep(1700);
      i = (i + 1) % sentences.length;
    },
  });
}

const ribbon = $("[data-ribbon]");
if (ribbon) {
  const track = $("ul", ribbon);
  const tiles = $$("[data-tile]", ribbon);
  const follow = () => {
    const box = ribbon.getBoundingClientRect();
    const progress = Math.min(1, Math.max(0, (innerHeight - box.top) / (innerHeight + box.height)));
    const shift = progress * (track.scrollWidth - innerWidth);
    track.style.transform = `translateX(${-shift}px)`;
    for (const tile of tiles) {
      const ahead = tile.offsetLeft - shift - innerWidth * 0.4;
      tile.dataset.state = ahead < 0 ? "known" : ahead < 200 ? "learning" : ahead < 400 ? "to_learn" : "unknown";
    }
  };
  if (still) ribbon.classList.replace("overflow-hidden", "overflow-x-auto");
  else { follow(); addEventListener("scroll", () => requestAnimationFrame(follow), { passive: true }); addEventListener("resize", follow); }
}

const sources = $('[data-scene="sources"]');
if (sources) {
  const buttons = $$("[data-source]", sources);
  const frame = $("[data-frame]", sources);
  const scan = $("[data-scan]", sources);
  const chips = $$("[data-chip]", sources);
  let i = 0;
  let turnId = 0; // a click starts another turn: the previous one stops
  const show = async (sleep) => {
    turnId += 1;
    const id = turnId;
    frame.dataset.frame = buttons[i].dataset.source;
    one(buttons, buttons[i]);
    if (still) return false;
    setAll(chips, "unknown");
    await sleep(700);
    if (id !== turnId) return false;
    const width = frame.clientWidth;
    scan.animate([{ opacity: 1, transform: "none" }, { opacity: 1, transform: `translateX(${width}px)` }], { duration: 1600, easing: "linear" });
    // The line lights up the words it passes over.
    const left = frame.getBoundingClientRect().left;
    for (const chip of chips) {
      setTimeout(() => { if (id === turnId) chip.dataset.state = "seen"; }, (1600 * (chip.getBoundingClientRect().left - left)) / width);
    }
    await sleep(4200);
    return id === turnId;
  };
  buttons.forEach((button, n) => button.addEventListener("click", async () => { i = n; await show(pause); }));
  play(sources, {
    async run(sleep) {
      if (await show(sleep)) i = (i + 1) % buttons.length;
      else await sleep(8000); // the visitor has chosen: leave it a while
    },
  });
}

const rows = $('[data-scene="rows"]');
if (rows) {
  const list = $$("[data-row]", rows);
  play(rows, {
    async run(sleep) {
      for (const row of list) { one(list, row); await sleep(900); }
    },
  });
}

// Learning: the parts of a day, one after the other.
const training = $('[data-scene="training"]');
if (training) {
  const panels = $$("[data-panel]", training);
  const box = $("[data-panels]", training);
  const parts = $$("[data-part]", training);
  const reading = $$("[data-chip]", panels[1]);
  const colours = reading.map((_, i) => ["known", "seen", "learning"][i % 3]);
  const spoken = $$("[data-spoken]", panels[3]);
  const exercises = [
    cardExercise($("[data-card]", training)),
    {
      reset: () => setAll(reading, "unknown"),
      async run(sleep) {
        for (const [i, chip] of reading.entries()) { chip.dataset.state = colours[i]; await sleep(220); }
        await sleep(900);
      },
    },
    listenExercise($("[data-listen]", training)),
    {
      reset() { for (const word of spoken) word.classList.remove("text-accent"); delete panels[3].dataset.sound; },
      async run(sleep) {
        panels[3].dataset.sound = "";
        for (const word of spoken) { await sleep(450); word.classList.add("text-accent"); }
        delete panels[3].dataset.sound;
        await sleep(900);
      },
    },
    orderExercise($("[data-order]", training)),
  ];
  let taken = false; // the visitor has chosen a part and plays it
  const count = (part, done) => {
    $("[data-count]", part).textContent = `${done ? part.dataset.total : 0} / ${part.dataset.total}`;
    part.toggleAttribute("data-done", done);
  };
  const open = (i) => {
    exercises[i].reset();
    one(panels, panels[i]);
    one(parts, parts[i]);
  };
  for (const part of parts) count(part, false);
  box.inert = !still;
  parts.forEach((part, i) => part.addEventListener("click", () => {
    taken = true;
    box.inert = false;
    for (const p of parts) count(p, false);
    open(i);
    // Reading and speaking have nothing to click: they are shown.
    if (!still && (i === 1 || i === 3)) exercises[i].run((ms) => (parts[i].hasAttribute("data-on") ? pause(ms) : new Promise(() => {})));
  }));
  play(training, {
    async run(sleep) {
      const wait = async (ms) => { await sleep(ms); if (taken) await new Promise(() => {}); };
      for (const part of parts) count(part, false);
      for (const [i, exercise] of exercises.entries()) {
        open(i);
        await wait(500);
        await exercise.run(wait);
        count(parts[i], true);
      }
      await wait(2500);
    },
  });
}

"use strict";

const profileId = document.body.dataset.profile;

async function api(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    credentials: "same-origin",
    // FormData: the browser sets the multipart content type itself.
    headers: options.body instanceof FormData ? {} : { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    let detail = "Erreur";
    try { detail = (await response.json()).detail || detail; } catch { /* non-JSON body */ }
    throw new Error(typeof detail === "string" ? detail : "Erreur");
  }
  return response.status === 204 ? null : response.json();
}

function toast(message) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = message;
  el.classList.remove("hidden");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.add("hidden"), 2500);
}

/* --- Vocabulary: states of the 1000 most frequent words ------------------------------- */

async function refreshCoverage() {
  const section = document.getElementById("coverage");
  if (!section || !profileId) return;
  try {
    const c = await api(`/profiles/${profileId}/coverage`);
    const percent = (n) => ((100 * n) / c.total).toFixed(1).replace(".", ",");
    section.querySelector('[data-coverage="seen"]').textContent = percent(c.seen);
    section.querySelector('[data-coverage="studying"]').textContent = percent(c.to_learn + c.learning);
    section.querySelector('[data-coverage="known"]').textContent = percent(c.known);
    for (const key of ["seen", "to_learn", "learning", "known"]) {
      section.querySelector(`[data-coverage-bar="${key}"]`).style.width = `${(100 * c[key]) / c.total}%`;
    }
  } catch { /* keep the previous figures */ }
}

/* --- "⋯" menu of a word row ----------------------------------------------------------- */

const menu = document.getElementById("word-menu");
let menuRow = null;

function closeMenu() {
  menu?.classList.add("hidden");
  menuRow = null;
}

function openMenu(button, row) {
  menuRow = row;
  // Word from the annotated text: show base form, reading and translation at the top of the menu.
  const info = document.getElementById("word-menu-info");
  const isChip = row.classList.contains("word-chip");
  info.hidden = !isChip;
  if (isChip) {
    document.getElementById("word-menu-lemma").textContent = row.dataset.text;
    document.getElementById("word-menu-reading").textContent = row.dataset.reading;
    document.getElementById("word-menu-translation").textContent = row.dataset.translation || "—";
  }
  const status = row.dataset.status;
  const hidden = row.dataset.hidden === "true";
  for (const item of menu.querySelectorAll("[data-action]")) {
    const action = item.dataset.action;
    item.hidden = (action === "hide" && hidden) || (action === "show" && !hidden);
    item.classList.toggle("text-accent", action === status);
  }
  menu.classList.remove("hidden");
  const rect = button.getBoundingClientRect();
  const height = menu.offsetHeight;
  const below = rect.bottom + 4 + height < window.innerHeight - 80;
  menu.style.top = `${below ? rect.bottom + 4 : rect.top - height - 4}px`;
  menu.style.left = `${Math.max(8, rect.right - menu.offsetWidth)}px`;
}

function applyWordState(row, word) {
  // Every occurrence of the word (list row and words of the annotated text).
  for (const el of document.querySelectorAll(`[data-lemma="${row.dataset.lemma}"]`)) {
    el.dataset.status = word.status;
    el.dataset.hidden = String(word.hidden);
    el.dataset.state = word.hidden ? "hidden" : word.status;
  }
}

document.addEventListener("click", async (event) => {
  const button = event.target.closest(".word-menu, .word-chip");
  if (button) {
    event.stopPropagation();
    const row = button.closest(".word-row, .word-chip");
    if (menuRow === row) closeMenu(); else openMenu(button, row);
    return;
  }
  const item = event.target.closest("#word-menu [data-action]");
  if (item && menuRow) {
    const row = menuRow;
    closeMenu();
    const previous = { status: row.dataset.status, hidden: row.dataset.hidden === "true" };
    // Optimistic update: the UI responds immediately.
    const action = item.dataset.action;
    applyWordState(row, {
      status: ["unknown", "to_learn", "known"].includes(action) ? action : previous.status,
      hidden: action === "hide" ? true : action === "show" ? false : previous.hidden,
    });
    try {
      const word = await api(`/profiles/${profileId}/words/${row.dataset.lemma}`, {
        method: "PATCH",
        body: JSON.stringify({ action }),
      });
      applyWordState(row, word);
      refreshCoverage();
    } catch (error) {
      applyWordState(row, previous);
      toast(error.message);
    }
    return;
  }
  if (!event.target.closest("#word-menu")) closeMenu();
});
window.addEventListener("scroll", closeMenu, { passive: true });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenu(); });

/* --- Confirmation dialog -------------------------------------------------------------- */

// A button with `data-confirm` (question; `-text`: consequence, `-label` and `-keep`: the two
// buttons, each saying what it does; `-danger`: something is lost) only submits its form once confirmed.
const confirmDialog = document.getElementById("confirm-dialog");
let toConfirm = null;
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-confirm]");
  if (!button) return;
  event.preventDefault();
  toConfirm = button;
  const { confirm, confirmText, confirmLabel, confirmKeep, confirmDanger } = button.dataset;
  document.getElementById("confirm-title").textContent = confirm;
  const text = document.getElementById("confirm-text");
  text.textContent = confirmText ?? "";
  text.classList.toggle("hidden", !confirmText);
  const ok = document.getElementById("confirm-ok");
  ok.textContent = confirmLabel;
  ok.classList.toggle("btn-danger", confirmDanger !== undefined);
  ok.classList.toggle("btn-accent", confirmDanger === undefined);
  document.getElementById("confirm-keep").textContent = confirmKeep;
  confirmDialog.showModal(); // the focus goes to the first button, which changes nothing
});
confirmDialog?.addEventListener("click", (event) => {
  if (event.target === confirmDialog || event.target.id === "confirm-keep") confirmDialog.close();
  if (event.target.id !== "confirm-ok") return;
  confirmDialog.close();
  toConfirm.form.requestSubmit(toConfirm);
});

/* --- Vocabulary: back to the top of the page ------------------------------------------ */

function setUpBackToTop() {
  const button = document.getElementById("back-to-top");
  if (!button) return;
  const update = () => { button.hidden = window.scrollY < window.innerHeight / 2; };
  window.addEventListener("scroll", update, { passive: true });
  update(); // position restored by the browser
  button.addEventListener("click", () => {
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: still ? "auto" : "smooth" });
  });
}
setUpBackToTop();

/* --- Vocabulary: filters and infinite scroll ------------------------------------------ */

const vocabulary = document.getElementById("vocabulary");
let wordObserver = null;

function watchWordList() {
  wordObserver?.disconnect();
  const sentinel = document.getElementById("word-sentinel"); // only when there may be more words
  if (!sentinel) return;
  const list = vocabulary.querySelector(".word-list");
  const pageSize = Number(vocabulary.dataset.pageSize);
  let loading = false;
  const observer = new IntersectionObserver(async ([entry]) => {
    if (!entry.isIntersecting || loading) return;
    loading = true;
    const params = new URLSearchParams({
      offset: vocabulary.dataset.offset,
      status: vocabulary.dataset.status,
      q: vocabulary.dataset.q,
    });
    try {
      const html = await (await fetch(`/partials/words?${params}`)).text();
      if (!list.isConnected) return; // another search was made meanwhile
      const template = document.createElement("template");
      template.innerHTML = html;
      const rows = template.content.querySelectorAll(".word-row").length;
      list.append(template.content);
      vocabulary.dataset.offset = String(Number(vocabulary.dataset.offset) + rows);
      if (rows < pageSize) observer.disconnect();
    } finally {
      loading = false;
    }
  }, { rootMargin: "600px" });
  observer.observe(sentinel);
  wordObserver = observer;
}
if (vocabulary) watchWordList();

const SEARCH_DELAY = 350; // ms without typing before searching (debounce)

/** Runs `search` when a filter form changes, instead of reloading the page. */
function onFilter(form, search) {
  let timer;
  const run = () => { clearTimeout(timer); search(); };
  form.addEventListener("input", (event) => {
    clearTimeout(timer);
    timer = setTimeout(run, event.target.type === "radio" ? 0 : SEARCH_DELAY);
  });
  form.addEventListener("submit", (event) => { // Enter: no need to wait
    event.preventDefault();
    run();
  });
}

const filterParams = (form) => new URLSearchParams([...new FormData(form)].filter(([, value]) => value));

/** Replaces the content of `element` by the one it has in this page with other parameters:
    what is being typed elsewhere is kept. `done` is called once it is replaced. */
function partLoader(element, done) {
  let request = null;
  return async (params) => {
    request?.abort(); // only the last search matters
    const current = request = new AbortController();
    const url = `${window.location.pathname}${params.size ? `?${params}` : ""}`;
    try {
      const response = await fetch(url, { signal: current.signal });
      if (!response.ok) throw new Error();
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      const found = page.getElementById(element.id);
      if (!found) { window.location.href = url; return; } // signed out
      Object.assign(element.dataset, found.dataset);
      element.replaceChildren(...found.childNodes);
      window.history.replaceState(null, "", url);
      done();
    } catch (error) {
      if (error.name !== "AbortError") toast("Chargement impossible");
    }
  };
}

const filters = document.getElementById("word-filters");
if (filters && vocabulary) {
  const load = partLoader(vocabulary, () => {
    closeMenu();
    const hidden = vocabulary.getBoundingClientRect().top - filters.getBoundingClientRect().bottom;
    if (hidden < 0) window.scrollBy(0, hidden - 16); // back to the first results
    watchWordList();
  });
  onFilter(filters, () => load(filterParams(filters)));
}

// Planning: weeks before.
const calendar = document.getElementById("calendar");
if (calendar) {
  let arrow = null; // focused again once the weeks are replaced
  const load = partLoader(calendar, () => {
    (calendar.querySelector(`[data-page="${arrow}"]`) ?? calendar.querySelector("[data-page]"))?.focus({ preventScroll: true });
  });
  calendar.addEventListener("click", (event) => {
    const page = event.target.closest("[data-page]");
    if (!page || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    arrow = page.dataset.page;
    load(new URL(page.href).searchParams);
  });
}

// Meaning of the colours: shown on hover or keyboard focus, on tap with a touch screen.
const tip = document.getElementById("tip");
if (tip) {
  const [title, text] = tip.children;
  let current = null;
  const hide = () => { tip.classList.add("hidden"); current = null; };
  const show = (button) => {
    current = button;
    title.textContent = button.querySelector("[data-tip-title]").textContent;
    text.textContent = button.dataset.tip;
    tip.classList.remove("hidden");
    const rect = button.getBoundingClientRect();
    const right = document.documentElement.clientWidth - tip.offsetWidth - 8;
    tip.style.top = `${rect.bottom + 4}px`;
    tip.style.left = `${Math.max(8, Math.min(rect.left, right))}px`;
  };
  for (const button of document.querySelectorAll("[data-tip]")) {
    button.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") show(button); });
    button.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") hide(); });
    button.addEventListener("focus", () => { if (button.matches(":focus-visible")) show(button); });
    button.addEventListener("blur", hide);
    button.addEventListener("click", (e) => {
      if (current === button && e.pointerType !== "mouse") hide(); else show(button);
    });
  }
  document.addEventListener("click", (e) => { if (!e.target.closest("[data-tip]")) hide(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") hide(); });
  window.addEventListener("scroll", hide, { passive: true });
}

/* --- Extraction ------------------------------------------------------------------------ */

for (const tab of document.querySelectorAll("[data-tab]")) {
  tab.addEventListener("click", () => {
    for (const other of document.querySelectorAll("[data-tab]")) {
      const active = other === tab;
      other.classList.toggle("border-accent", active);
      other.classList.toggle("text-accent", active);
      other.classList.toggle("border-line", !active);
      other.classList.toggle("text-neutral-400", !active);
    }
    for (const panel of document.querySelectorAll("[data-panel]")) {
      const active = panel.dataset.panel === tab.dataset.tab;
      panel.classList.toggle("hidden", !active);
      if ("flex" in panel.dataset) panel.classList.toggle("flex", active); // forms, lists
    }
  });
}

for (const form of document.querySelectorAll(".extract-form")) {
  form.addEventListener("submit", async (event) => {
    const button = form.querySelector("button");
    const file = form.querySelector("input[type=file]")?.files?.[0];
    if (file && profileId && form.dataset.checked !== "true") {
      // Video already processed (same name, same size): open the result without uploading it again.
      event.preventDefault();
      button.disabled = true;
      let existing = null;
      try {
        const params = new URLSearchParams({ name: file.name, size: String(file.size) });
        existing = await api(`/profiles/${profileId}/extractions/video?${params}`);
      } catch { /* never processed: upload it */ }
      if (existing) {
        const title = form.elements.title.value.trim();
        if (title) {
          await api(`/extractions/${existing.id}`, { method: "PATCH", body: JSON.stringify({ title }) })
            .catch(() => {});
        }
        window.location.href = `/extract/${existing.id}`;
        return;
      }
      form.dataset.checked = "true";
      button.textContent = "Envoi…";
      form.submit();
      return;
    }
    button.disabled = true;
    button.textContent = "Extraction…";
  });
}

// Images: several choices and photos add up; the list gives the reading order.
const imagesForm = document.getElementById("images-form");
if (imagesForm) {
  const list = document.getElementById("images-list");
  const submit = imagesForm.querySelector("button.btn-accent");
  const max = Number(imagesForm.dataset.max);
  let images = []; // { file, url }

  const action = (label, text, disabled, run) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = text;
    button.disabled = disabled;
    button.setAttribute("aria-label", label);
    button.className = "cursor-pointer px-2 py-2 text-neutral-400 hover:text-neutral-100 disabled:invisible";
    button.addEventListener("click", run);
    return button;
  };
  const move = (from, to) => {
    images.splice(to, 0, ...images.splice(from, 1));
    render();
  };
  const render = () => {
    list.replaceChildren(...images.map(({ file, url }, i) => {
      const row = document.createElement("li");
      row.className = "flex items-center gap-3 text-sm";
      const number = document.createElement("span");
      number.className = "w-5 shrink-0 text-right tabular-nums text-neutral-500";
      number.textContent = i + 1;
      const thumbnail = document.createElement("img");
      thumbnail.src = url;
      thumbnail.alt = "";
      thumbnail.className = "size-12 shrink-0 rounded-md object-cover";
      const name = document.createElement("span");
      name.className = "min-w-0 flex-1 truncate";
      name.textContent = file.name;
      const actions = document.createElement("span");
      actions.className = "flex shrink-0";
      actions.append(
        action("Monter", "↑", i === 0, () => move(i, i - 1)),
        action("Descendre", "↓", i === images.length - 1, () => move(i, i + 1)),
        action("Retirer", "×", false, () => {
          URL.revokeObjectURL(url);
          images.splice(i, 1);
          render();
        }),
      );
      row.append(number, thumbnail, name, actions);
      return row;
    }));
    // The form sends this hidden field: its files, in this order.
    const transfer = new DataTransfer();
    for (const { file } of images) transfer.items.add(file);
    imagesForm.elements.files.files = transfer.files;
    submit.disabled = images.length === 0;
  };
  for (const input of imagesForm.querySelectorAll("[data-add-images]")) {
    input.addEventListener("change", () => {
      const added = [...input.files];
      input.value = ""; // the same file can be chosen again after being removed
      if (images.length + added.length > max) toast(`${max} images au maximum`);
      images = images.concat(added.slice(0, max - images.length)
        .map((file) => ({ file, url: URL.createObjectURL(file) })));
      render();
    });
  }
  imagesForm.addEventListener("submit", () => {
    submit.disabled = true;
    submit.textContent = "Envoi…";
  });
}

// Library of extractions: filters, pages, multiple selection then deletion (confirmed).
// Its content is replaced by the filters and pages: elements are looked up when needed.
const historyForm = document.getElementById("history");
if (historyForm) {
  const boxes = () => [...historyForm.querySelectorAll("input[name=ids]")];
  const find = (name) => historyForm.querySelector(`[data-select-${name}]`);
  let selecting = false;
  const refresh = () => {
    const n = boxes().filter((b) => b.checked).length;
    const remove = find("delete");
    remove.disabled = n === 0;
    remove.textContent = n ? `Supprimer (${n})` : "Supprimer";
    remove.dataset.confirm = n > 1 ? `Supprimer ces ${n} extractions ?` : "Supprimer cette extraction ?";
    remove.dataset.confirmLabel = n > 1 ? `Supprimer les ${n} extractions` : "Supprimer l'extraction";
    remove.dataset.confirmKeep = n > 1 ? "Garder les extractions" : "Garder l'extraction";
  };
  const setSelecting = (on) => {
    selecting = on;
    for (const box of boxes()) {
      box.classList.toggle("hidden", !on);
      if (!on) box.checked = false;
    }
    find("start").classList.toggle("hidden", on);
    find("cancel").classList.toggle("hidden", !on);
    find("delete").classList.toggle("hidden", !on);
    refresh();
  };

  let arrow = null; // page link followed, focused again once the page is turned
  const load = partLoader(historyForm, () => {
    selecting = false;
    if (arrow) (historyForm.querySelector(`[data-page="${arrow}"]`) ?? historyForm.querySelector("[data-page]"))?.focus({ preventScroll: true });
    arrow = null;
  });
  const libraryFilters = document.getElementById("library-filters");
  if (libraryFilters) onFilter(libraryFilters, () => { arrow = null; load(filterParams(libraryFilters)); });

  historyForm.addEventListener("change", refresh);
  historyForm.addEventListener("click", (event) => {
    if (event.target.closest("[data-select-start]")) setSelecting(true);
    if (event.target.closest("[data-select-cancel]")) setSelecting(false);
    const page = event.target.closest("[data-page]");
    if (page && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
      event.preventDefault();
      arrow = page.dataset.page;
      load(new URL(page.href).searchParams);
    }
    // While selecting, a click on a row toggles it instead of opening the extraction.
    const link = event.target.closest("li a");
    if (!selecting || !link) return;
    event.preventDefault();
    const box = link.parentElement.querySelector("input[name=ids]");
    if (!box.disabled) box.checked = !box.checked;
    refresh();
  });
}

// Colours of the annotated text: one switch per word state, plus one for all of them;
// always on when the page opens.
const colorToggles = document.getElementById("color-toggles");
const annotated = document.getElementById("annotated-text");
if (colorToggles && annotated) {
  const all = colorToggles.querySelector('[data-color="all"]');
  const states = [...colorToggles.querySelectorAll("[data-color]")].filter((s) => s !== all);
  const isOn = (toggle) => toggle.getAttribute("aria-checked") === "true";
  const set = (toggle, on) => toggle.setAttribute("aria-checked", String(on));
  colorToggles.addEventListener("click", (event) => {
    const toggle = event.target.closest("[data-color]");
    if (!toggle) return;
    const on = !isOn(toggle);
    for (const other of toggle === all ? states : [toggle]) set(other, on);
    set(all, states.every(isOn));
    annotated.dataset.off = states.filter((s) => !isOn(s)).map((s) => s.dataset.color).join(" ");
  });
}

// Japanese: reading above the kanji, remembered on this device.
const furiganaToggle = document.getElementById("furigana-toggle");
if (furiganaToggle && annotated) {
  const FURIGANA_KEY = "furigana";
  const showReadings = (on) => {
    furiganaToggle.setAttribute("aria-checked", String(on));
    annotated.toggleAttribute("data-furigana", on);
  };
  showReadings(localStorage.getItem(FURIGANA_KEY) === "true");
  furiganaToggle.addEventListener("click", () => {
    const on = furiganaToggle.getAttribute("aria-checked") !== "true";
    showReadings(on);
    localStorage.setItem(FURIGANA_KEY, String(on));
  });
}

document.getElementById("copy-text")?.addEventListener("click", async () => {
  try {
    const text = annotated.cloneNode(true);
    for (const reading of text.querySelectorAll("rt")) reading.remove();
    await navigator.clipboard.writeText(text.textContent); // absent without HTTPS
    toast("Texte copié");
  } catch {
    toast("Copie impossible dans ce navigateur");
  }
});

// Title of an extraction: editable at any time; emptied = default title (first words).
const titleInput = document.getElementById("extraction-title");
if (titleInput) {
  let saved = titleInput.value;
  const save = async () => {
    const title = titleInput.value.trim();
    if (title === saved) return;
    try {
      const extraction = await api(`/extractions/${titleInput.dataset.extraction}`, {
        method: "PATCH",
        body: JSON.stringify({ title }),
      });
      saved = extraction.custom_title ?? "";
      titleInput.value = saved;
      titleInput.placeholder = extraction.title;
      toast("Titre enregistré");
    } catch (error) {
      toast(error.message);
    }
  };
  titleInput.addEventListener("change", save);
  titleInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") titleInput.blur();
    if (event.key === "Escape") {
      titleInput.value = saved;
      titleInput.blur();
    }
  });
}

const pending = document.getElementById("extraction-pending");
if (pending) {
  const poll = async () => {
    try {
      const extraction = await api(`/extractions/${pending.dataset.extraction}`);
      if (extraction.status === "done" || extraction.status === "failed") {
        window.location.reload();
        return;
      }
    } catch { /* network error: retry */ }
    setTimeout(poll, 3000);
  };
  setTimeout(poll, 2000);
}

/* --- Learning ------------------------------------------------------------------------- */

const study = document.getElementById("study");
if (study && profileId) {
  const $ = (id) => document.getElementById(id);
  let state = null;
  let revealed = false;
  let busy = false;

  const render = (data) => {
    state = data;
    revealed = false;
    const pct = data.total ? Math.round((data.done / data.total) * 100) : 0;
    $("study-progress").style.width = `${pct}%`;
    $("study-count").textContent = data.total ? `${data.done} / ${data.total}` : "";
    const card = data.card;
    $("study-card").classList.toggle("hidden", !card);
    $("study-card").classList.toggle("flex", !!card);
    $("study-actions").classList.toggle("hidden", !card);
    $("study-empty").classList.toggle("hidden", !!card);
    $("study-empty").classList.toggle("flex", !card);
    if (!card) {
      $("study-empty-text").textContent = data.total
        ? "Vocabulaire du jour terminé."
        : "Rien à réviser aujourd'hui.";
      return;
    }
    $("card-kind").textContent =
      { to_learn: "À apprendre", learning: "En cours" }[card.word.status] ?? "";
    $("card-word").textContent = card.word.text;
    $("card-reading").textContent = card.word.reading || "";
    $("card-translation").textContent = card.word.translation || "—";
    $("card-translation").classList.add("invisible");
    $("reveal").classList.remove("hidden");
    $("ratings").classList.add("hidden");
    $("ratings").classList.remove("grid");
  };

  const reveal = () => {
    if (!state?.card || revealed) return;
    revealed = true;
    $("card-translation").classList.remove("invisible");
    $("reveal").classList.add("hidden");
    $("ratings").classList.remove("hidden");
    $("ratings").classList.add("grid");
  };

  const rate = async (rating) => {
    if (!state?.card || !revealed || busy) return;
    busy = true;
    try {
      const data = await api(`/profiles/${profileId}/study/items/${state.card.item_id}`, {
        method: "POST",
        body: JSON.stringify({ rating }),
      });
      if (data.card) render(data);
      else window.location.replace("/learn"); // stack finished: back to all the parts
    } catch (error) {
      toast(error.message);
      render(await api(`/profiles/${profileId}/study`));
    } finally {
      busy = false;
    }
  };

  $("study-card").addEventListener("click", reveal);
  $("reveal").addEventListener("click", reveal);
  for (const button of document.querySelectorAll("[data-rating]")) {
    button.addEventListener("click", () => rate(button.dataset.rating));
  }
  document.addEventListener("keydown", (event) => {
    if (event.target.matches("input, textarea, select, a")) return;
    if (event.key === " " || event.key === "Enter") { event.preventDefault(); reveal(); }
    const rating = { 1: "again", 2: "hard", 3: "good", 4: "easy" }[event.key];
    if (rating) rate(rating);
  });

  api(`/profiles/${profileId}/study`).then(render).catch((error) => toast(error.message));
}

/* --- Training program ------------------------------------------------------------------ */

// Choice of the texts: exactly as many as the level asks for. The list only shows one page, so
// the chosen texts are kept apart, as the hidden fields sent to the server (`#chosen-texts`).
const programTexts = document.getElementById("program-texts");
if (programTexts) {
  const list = document.getElementById("text-list");
  const chosen = document.getElementById("chosen-texts");
  const start = programTexts.querySelector("button[type=submit]");
  const levels = document.querySelectorAll("input[name=level]");
  const field = (id) => chosen.querySelector(`[value="${id}"]`);

  const refresh = () => {
    const count = Number([...levels].find((l) => l.checked).dataset.count);
    const n = chosen.children.length;
    document.getElementById("text-count").textContent = count;
    for (const box of list.querySelectorAll("[data-text]")) {
      box.checked = Boolean(field(box.dataset.text));
      box.disabled = n >= count && !box.checked;
    }
    start.disabled = n !== count;
    start.textContent = n === count ? "Commencer le programme" : `${n} / ${count} textes`;
  };

  list.addEventListener("change", ({ target }) => {
    const { text } = target.dataset;
    if (target.checked) {
      const added = document.createElement("input");
      Object.assign(added, { type: "hidden", name: "ids", value: text });
      chosen.append(added);
    } else {
      field(text)?.remove();
    }
    refresh();
  });
  for (const level of levels) level.addEventListener("change", refresh);

  let arrow = null; // page link followed, focused again once the page is turned
  const load = partLoader(list, () => {
    refresh();
    if (arrow) (list.querySelector(`[data-page="${arrow}"]`) ?? list.querySelector("[data-page]"))?.focus({ preventScroll: true });
    arrow = null;
  });
  const filters = document.getElementById("text-filters");
  onFilter(filters, () => { arrow = null; load(filterParams(filters)); });
  list.addEventListener("click", (event) => {
    const page = event.target.closest("[data-page]");
    if (!page || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    arrow = page.dataset.page;
    load(new URL(page.href).searchParams);
  });

  programTexts.addEventListener("submit", () => { start.disabled = true; });
  window.addEventListener("pageshow", refresh); // also after "back"
}

const exercise = document.getElementById("exercise");
if (exercise && profileId) {
  const { kind, lang, langName, number } = exercise.dataset;
  const path = `/profiles/${profileId}/program/items/${exercise.dataset.item}`;
  const next = document.getElementById("exercise-next");

  const record = document.getElementById("record");
  const speak = document.getElementById("speak");
  const form = document.getElementById("answer-form");
  const input = form?.querySelector("input[name=answer]"); // dictation
  const wordOrder = document.getElementById("word-order"); // writing
  const slots = [...(wordOrder?.querySelectorAll("[data-slot]") ?? [])];
  const placedWords = () => slots.map((slot) => slot.firstElementChild).filter(Boolean);
  const continueTraining = () => window.location.replace(`/learn/${kind}`);
  const fail = (error) => {
    // Pass already over (other tab, "back" button): go on with the next exercise.
    if (error.message === "Exercice déjà fait") continueTraining();
    else toast(error.message);
  };

  // The server gives the solution once the pass is over: right answer or no attempt left.
  const showCorrection = ({ correct, attempts_left: left, pieces, placed = [], transcript }) => {
    const verdict = document.getElementById("correction-verdict");
    verdict.textContent = correct ? "Correct"
      : left ? `À revoir, encore ${left} essai${left > 1 ? "s" : ""}` : "Solution";
    verdict.className = `text-sm ${correct ? "text-accent" : "text-red-400"}`;
    document.getElementById("correction-pieces").replaceChildren(...pieces.map(([text, ok]) => {
      const span = document.createElement("span");
      span.textContent = text;
      if (ok !== null) span.className = ok ? "text-accent" : "text-red-400 underline";
      return span;
    }));
    document.getElementById("correction-heard").textContent =
      transcript === undefined || correct ? "" : `Entendu : ${transcript || "rien"}`;
    placedWords().forEach((word, i) => {
      if (word.matches("[data-word]")) word.classList.add(placed[i] ? "text-accent" : "text-red-400"); // not the hints
    });
    if (left) {
      input?.focus();
      input?.select();
      return;
    }
    if (input) input.disabled = true;
    wordOrder?.classList.add("hidden"); // the solution is shown underneath
    for (const button of [record, speak, document.getElementById("check")]) button?.classList.add("hidden");
    next.classList.remove("hidden");
    next.focus();
  };

  next.addEventListener("click", async () => {
    next.disabled = true;
    try {
      if (kind === "reading") { // the others are recorded by their last answer
        await api(`${path}/passes`, { method: "POST", body: JSON.stringify({ number: Number(number) }) });
      }
      continueTraining();
    } catch (error) {
      next.disabled = false;
      fail(error);
    }
  });

  let busy = false; // answer being corrected
  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy) return;
    busy = true;
    const button = document.getElementById("check");
    button.disabled = true;
    try {
      const answers = input ? [input.value] : placedWords().map((word) => word.textContent);
      showCorrection(await api(`${path}/check`, { method: "POST", body: JSON.stringify({ answers, number: Number(number) }) }));
    } catch (error) {
      fail(error);
    } finally {
      busy = false;
      button.disabled = false;
    }
  });

  // Writing: a tapped word goes to the first free place, a placed one goes back to the bank.
  if (wordOrder) {
    const bank = document.getElementById("word-bank");
    const button = document.getElementById("check");
    const words = [...bank.children];
    bank.style.minHeight = `${bank.offsetHeight}px`; // the button does not move
    const texts = new Map(words.map((word) => [word, word.textContent]));
    const capitalize = () => { // the first word of the sentence, whichever it is
      for (const [word, text] of texts) {
        word.textContent = word.parentElement === slots[0] ? text[0].toUpperCase() + text.slice(1) : text;
      }
    };
    for (const word of words) {
      word.addEventListener("click", () => {
        if (busy) return;
        word.classList.remove("text-accent", "text-red-400");
        if (word.parentElement === bank) {
          slots.find((slot) => !slot.firstElementChild).append(word);
        } else {
          const following = words.slice(words.indexOf(word) + 1);
          bank.insertBefore(word, following.find((w) => w.parentElement === bank) ?? null);
        }
        capitalize();
        button.disabled = bank.childElementCount > 0;
        (bank.firstElementChild ?? button).focus();
      });
    }
  }

  // Listening: voice of the browser, nothing to generate or store on the server.
  if (speak) {
    let left = Number(speak.dataset.left);
    const synthesis = window.speechSynthesis;
    const codes = lang === "nb" ? ["nb", "no"] : [lang];
    synthesis?.getVoices(); // starts loading the voices (asynchronous in Chrome)
    const findVoice = () => {
      const voices = synthesis?.getVoices() ?? [];
      const voice = voices.find((v) => codes.includes(v.lang.toLowerCase().split(/[-_]/)[0]));
      return { voice, missing: !synthesis || (voices.length > 0 && !voice) };
    };
    const showLeft = () => {
      speak.removeAttribute("aria-label");
      speak.textContent = `Écouter (${left})`;
      speak.disabled = left <= 0;
    };
    const play = () => {
      const { voice, missing } = findVoice(); // the voices may have been loaded meanwhile
      if (missing) {
        showLeft();
        toast(`Aucune voix en ${langName} sur cet appareil`);
        return;
      }
      const utterance = new SpeechSynthesisUtterance(speak.dataset.sentence);
      utterance.lang = voice?.lang ?? lang;
      if (voice) utterance.voice = voice;
      utterance.addEventListener("start", () => { // counted only if it is really played
        left -= 1;
        showLeft();
        api(`${path}/listens`, { method: "POST", body: JSON.stringify({ number: Number(number) }) }).catch(fail);
      });
      utterance.addEventListener("error", (e) => {
        showLeft();
        if (!["canceled", "interrupted"].includes(e.error)) toast("Lecture impossible");
      });
      synthesis.speak(utterance);
    };

    // First playback of the page: three dots turn green one after the other while the voice loads.
    const LOADING_STEP = 500; // ms: 3 dots, then the sentence after 4 steps (2 s)
    let loaded = false;
    let loading = false;
    const load = () => {
      loading = true;
      // A silent utterance loads the voice, and lets Safari speak later, out of the click.
      const silent = new SpeechSynthesisUtterance(".");
      const { voice } = findVoice();
      silent.volume = 0;
      silent.lang = voice?.lang ?? lang;
      if (voice) silent.voice = voice;
      synthesis.speak(silent);

      const dots = Array.from({ length: 3 }, () => {
        const dot = document.createElement("span");
        dot.className = "size-2 rounded-full bg-neutral-600 transition-colors";
        return dot;
      });
      const row = document.createElement("span");
      row.className = "flex h-6 items-center gap-2";
      row.append(...dots);
      speak.setAttribute("aria-label", "Chargement de la voix");
      speak.replaceChildren(row);
      dots.forEach((dot, i) => setTimeout(() => dot.classList.replace("bg-neutral-600", "bg-accent"), (i + 1) * LOADING_STEP));
      setTimeout(() => {
        loading = false;
        loaded = true;
        if (!speak.classList.contains("hidden")) play(); // hidden: answered meanwhile
      }, (dots.length + 1) * LOADING_STEP);
    };

    speak.addEventListener("click", () => {
      if (loading) return;
      if (findVoice().missing) {
        toast(`Aucune voix en ${langName} sur cet appareil`);
        return;
      }
      if (synthesis.speaking || synthesis.pending) return;
      if (loaded) play(); else load();
      input.focus();
    });
  }

  // Speaking: see `setUpSpeaking`.
  if (record) setUpSpeaking(record, async (blob) => {
    const body = new FormData();
    body.append("file", blob, "speech");
    body.append("number", number);
    return api(`${path}/speech`, { method: "POST", body });
  }, showCorrection, fail);
}

/* --- Speaking: recorded here, transcribed and corrected by the server ------------------- */

/** Recorder of a sentence: levels of the voice while recording, stop after a silence, then the
    recording can be played, deleted or sent. `send` gives the correction of a recording. */
function setUpSpeaking(record, send, showCorrection, fail) {
  const MAX_DURATION = 30_000; // ms, like the other durations
  const SILENCE = 1_300;
  const TICK = 50;
  const BARS = 48;
  const MIN_VOICE = 0.01; // level (RMS) under which nothing is a voice

  const $ = (id) => document.getElementById(id);
  const status = $("recording-status");
  const play = $("take-play");
  const remove = $("take-delete");
  const submit = $("take-send");
  const bars = Array.from({ length: BARS }, () => {
    const bar = document.createElement("span");
    bar.className = "h-full flex-1 rounded-full bg-neutral-600";
    return bar;
  });
  $("recording-levels").append(...bars);

  let recorder = null;
  let take = null; // { blob, url, audio, duration }

  const toggle = (element, shown) => {
    element.classList.toggle("hidden", !shown);
    if (element !== record) element.classList.toggle("flex", shown);
  };
  const showTime = (ms) => { $("recording-time").textContent = `${(ms / 1000).toFixed(1).replace(".", ",")} s`; };
  const draw = (levels, isGreen) => bars.forEach((bar, i) => {
    bar.style.transform = `scaleY(${Math.max(0.06, Math.min(1, Math.sqrt(levels[i] ?? 0) * 2))})`;
    bar.classList.toggle("bg-accent", isGreen(i));
    bar.classList.toggle("bg-neutral-600", !isGreen(i));
  });

  const stopPlaying = () => {
    if (!take) return;
    take.audio.pause();
    take.audio.currentTime = 0;
    play.textContent = "Réécouter";
    draw(take.levels, () => true);
    showTime(take.duration);
  };
  const discard = () => {
    if (!take) return;
    take.audio.pause();
    URL.revokeObjectURL(take.url);
    take = null;
    play.textContent = "Réécouter";
    toggle($("take"), false);
    toggle($("recording"), false);
    toggle(record, true);
  };

  const keep = (blob, levels, duration, heard) => {
    // The whole recording in the bars: loudest level of each part.
    const size = Math.max(1, levels.length / BARS);
    const summary = bars.map((_, i) => Math.max(0, ...levels.slice(Math.floor(i * size), Math.ceil((i + 1) * size))));
    const url = URL.createObjectURL(blob);
    take = { blob, url, duration, levels: summary, audio: new Audio(url) };
    take.audio.addEventListener("ended", stopPlaying);
    const { audio } = take;
    audio.addEventListener("timeupdate", () => {
      if (audio.paused) return;
      const position = audio.currentTime * 1000;
      draw(summary, (i) => i / BARS <= position / duration);
      showTime(position);
    });
    draw(summary, () => true);
    showTime(duration);
    status.textContent = heard ? "Voix enregistrée" : "Aucune voix détectée : réécoutez avant d'envoyer";
    toggle(record, false);
    toggle($("take"), true);
    submit.focus();
  };

  /** Follows the level of the microphone and stops the recorder; returns what it measured. */
  const listen = (stream) => {
    const context = new AudioContext();
    context.resume(); // Safari starts it suspended
    const analyser = context.createAnalyser();
    analyser.fftSize = 2048;
    context.createMediaStreamSource(stream).connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    const started = performance.now();
    const levels = [];
    const voiced = [];
    let noise = null; // background level: falls at once, rises very slowly
    let lastVoice = null;
    const timer = setInterval(() => {
      analyser.getFloatTimeDomainData(samples);
      const level = Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length);
      noise = noise === null || level < noise ? level : noise + (level - noise) * 0.001;
      const now = performance.now();
      const voice = level > Math.max(MIN_VOICE, noise * 3);
      if (voice) {
        if (lastVoice === null) status.textContent = "Voix captée";
        lastVoice = now;
      }
      levels.push(level);
      voiced.push(voice);
      const first = Math.max(0, levels.length - BARS);
      draw(levels.slice(first), (i) => Boolean(voiced[first + i]));
      showTime(now - started);
      // The silence before the first word does not count: time to read the sentence.
      if ((lastVoice !== null && now - lastVoice >= SILENCE) || now - started >= MAX_DURATION) stop();
    }, TICK);
    return () => {
      clearInterval(timer);
      context.close();
      return { levels, duration: performance.now() - started, heard: lastVoice !== null };
    };
  };
  const stop = () => { if (recorder?.state === "recording") recorder.stop(); };

  record.addEventListener("click", async () => {
    if (recorder) {
      stop();
      return;
    }
    if (!navigator.mediaDevices || !window.MediaRecorder) { // absent without HTTPS
      toast("Enregistrement impossible dans ce navigateur");
      return;
    }
    record.disabled = true;
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      toast("Accès au micro refusé");
      return;
    } finally {
      record.disabled = false;
    }
    const chunks = [];
    recorder = new MediaRecorder(stream);
    status.textContent = "Parlez, l'enregistrement s'arrête après 1,3 s de silence";
    const finish = listen(stream);
    recorder.addEventListener("dataavailable", (e) => chunks.push(e.data));
    recorder.addEventListener("stop", () => {
      const { levels, duration, heard } = finish();
      for (const track of stream.getTracks()) track.stop();
      const blob = new Blob(chunks, { type: recorder.mimeType });
      recorder = null;
      record.textContent = "Recommencer";
      keep(blob, levels, duration, heard);
    });
    recorder.start();
    record.textContent = "Arrêter";
    toggle($("recording"), true);
  });

  play.addEventListener("click", async () => {
    if (!take.audio.paused) {
      stopPlaying();
      return;
    }
    try {
      play.textContent = "Arrêter la lecture";
      await take.audio.play();
    } catch (error) {
      if (error.name === "AbortError") return; // stopped or deleted meanwhile
      stopPlaying();
      toast("Lecture impossible");
    }
  });
  remove.addEventListener("click", () => {
    discard();
    record.focus();
  });
  submit.addEventListener("click", async () => {
    stopPlaying();
    const buttons = [play, remove, submit];
    for (const button of buttons) button.disabled = true;
    submit.textContent = "Analyse…";
    try {
      const correction = await send(take.blob);
      discard();
      showCorrection(correction);
    } catch (error) {
      fail(error); // the recording is kept: it can be sent again
    } finally {
      for (const button of buttons) button.disabled = false;
      submit.textContent = "Envoyer";
    }
  });
}

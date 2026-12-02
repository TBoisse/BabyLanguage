"use strict";

const profileId = document.body.dataset.profile;

async function api(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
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

/* --- Inline confirmation (no native confirm()) ---------------------------------------- */

document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-confirm]");
  if (!button) return;
  if (button.dataset.armed === "true") return; // second click: let the form submit
  event.preventDefault();
  button.dataset.armed = "true";
  const original = button.textContent;
  button.textContent = "Confirmer la suppression";
  button.classList.add("text-red-400");
  setTimeout(() => {
    button.dataset.armed = "false";
    button.textContent = original;
    button.classList.remove("text-red-400");
  }, 4000);
});

/* --- Vocabulary: filters and infinite scroll ------------------------------------------ */

const filters = document.getElementById("word-filters");
if (filters) {
  let timer;
  filters.addEventListener("input", (event) => {
    clearTimeout(timer);
    timer = setTimeout(() => filters.requestSubmit(), event.target.type === "radio" ? 0 : 350);
  });
  const q = filters.querySelector("input[name=q]");
  if (q && q.value) { q.focus(); q.setSelectionRange(q.value.length, q.value.length); }
}

const vocabulary = document.getElementById("vocabulary");
const sentinel = document.getElementById("word-sentinel");
if (vocabulary && sentinel) {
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

// Extraction history: multiple selection, then deletion (inline confirmation).
const historyForm = document.getElementById("history");
if (historyForm) {
  const boxes = [...historyForm.querySelectorAll("input[name=ids]")];
  const start = historyForm.querySelector("[data-select-start]");
  const cancel = historyForm.querySelector("[data-select-cancel]");
  const remove = historyForm.querySelector("[data-select-delete]");
  let selecting = false;
  const refresh = () => {
    const n = boxes.filter((b) => b.checked).length;
    remove.disabled = n === 0;
    if (remove.dataset.armed !== "true") remove.textContent = n ? `Supprimer (${n})` : "Supprimer";
  };
  const setSelecting = (on) => {
    selecting = on;
    for (const box of boxes) {
      box.classList.toggle("hidden", !on);
      if (!on) box.checked = false;
    }
    start.classList.toggle("hidden", on);
    cancel.classList.toggle("hidden", !on);
    remove.classList.toggle("hidden", !on);
    refresh();
  };
  start?.addEventListener("click", () => setSelecting(true));
  cancel?.addEventListener("click", () => setSelecting(false));
  historyForm.addEventListener("change", refresh);
  // While selecting, a click on a row toggles it instead of opening the extraction.
  historyForm.addEventListener("click", (event) => {
    const link = event.target.closest("li a");
    if (!selecting || !link) return;
    event.preventDefault();
    const box = link.parentElement.querySelector("input[name=ids]");
    if (!box.disabled) box.checked = !box.checked;
    refresh();
  });
}

// Colours of the annotated text: can be switched off; always on when the page opens.
const colorsToggle = document.getElementById("colors-toggle");
const annotated = document.getElementById("annotated-text");
if (colorsToggle && annotated) {
  const apply = (on) => {
    colorsToggle.setAttribute("aria-checked", String(on));
    annotated.dataset.colors = on ? "on" : "off";
  };
  apply(true);
  colorsToggle.addEventListener("click", () => {
    apply(colorsToggle.getAttribute("aria-checked") !== "true");
  });
}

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
        ? "Session du jour terminée."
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
      render(await api(`/profiles/${profileId}/study/items/${state.card.item_id}`, {
        method: "POST",
        body: JSON.stringify({ rating }),
      }));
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
    if (event.target.matches("input, textarea, select")) return;
    if (event.key === " " || event.key === "Enter") { event.preventDefault(); reveal(); }
    const rating = { 1: "again", 2: "hard", 3: "good" }[event.key];
    if (rating) rate(rating);
  });

  api(`/profiles/${profileId}/study`).then(render).catch((error) => toast(error.message));
}

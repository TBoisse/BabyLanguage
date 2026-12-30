"use strict";

/* Sign-in and registration pages. The forms work without it: it ticks the rules of the password
   while typing, shows it and changes the greeting. */

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const form = $("[data-auth]");
const password = $("#password");

if (form.elements.timezone) form.elements.timezone.value = Intl.DateTimeFormat().resolvedOptions().timeZone || "Europe/Paris";

const RULES = {
  length: (text) => [...text].length >= 8,
  digit: (text) => /[0-9]/.test(text),
  special: (text) => /[^\p{L}\p{N}\s]/u.test(text),
};
const refreshRules = () => {
  for (const item of $$("[data-rule]")) {
    const ok = RULES[item.dataset.rule](password.value);
    item.toggleAttribute("data-ok", ok);
    $("[data-rule-state]", item).textContent = ok ? " : rempli" : " : manquant";
  }
};
password.addEventListener("input", refreshRules);
refreshRules();

const show = $("[data-show]");
const hiddenLabel = show.textContent;
show.addEventListener("click", () => {
  const visible = password.type === "password";
  password.type = visible ? "text" : "password";
  show.setAttribute("aria-pressed", visible);
  show.textContent = visible ? hiddenLabel.replace("Afficher", "Masquer") : hiddenLabel;
});
form.addEventListener("submit", () => { password.type = "password"; });

/* --- Greetings, in each language --- */

const greetings = $$("[data-greetings] > *");
if (greetings.length && !still) {
  let i = 0;
  setInterval(() => {
    greetings[i].removeAttribute("data-on");
    i = (i + 1) % greetings.length;
    greetings[i].setAttribute("data-on", "");
  }, 2200);
}

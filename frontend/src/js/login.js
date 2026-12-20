/*
 * Login page: show / hide the password, warn when Caps Lock is on, show a busy
 * state while the form is submitted, and drive the mascot (its eyes follow the
 * username; it covers them while the password is typed, and peeks when shown). Strings come from data attributes on
 * [data-kora-login] (translated, escaped by the template).
 */
import { icon } from "./icons.js";

function passwordToggle(input, strings) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "kora-password-toggle";
  const sync = () => {
    const shown = input.type === "text";
    button.replaceChildren(icon(shown ? "eye-off" : "eye"));
    button.setAttribute("aria-label", shown ? strings.hide : strings.show);
    button.setAttribute("aria-pressed", String(shown));
  };
  button.addEventListener("click", () => {
    input.type = input.type === "password" ? "text" : "password";
    sync();
    input.focus();
  });
  sync();
  return button;
}

function capsLockHint(input, text) {
  const hint = document.createElement("p");
  hint.className = "kora-caps-hint";
  hint.id = "kora-caps-hint";
  hint.setAttribute("role", "status");
  hint.hidden = true;
  hint.append(icon("circle-alert"), document.createTextNode(` ${text}`));
  const update = (event) => {
    if (typeof event.getModifierState !== "function") return;
    hint.hidden = !event.getModifierState("CapsLock");
  };
  input.addEventListener("keydown", update);
  input.addEventListener("keyup", update);
  input.addEventListener("blur", () => {
    hint.hidden = true;
  });
  return hint;
}

const LOOK_RANGE = 6; /* px the pupils travel, left to right, along the username */
const LOOK_CHARS = 28; /* characters after which the pupils reach the right end */

function mascot(form, password) {
  const figure = document.querySelector("[data-kora-mascot]");
  if (!figure) return;
  const look = (x, y) => {
    figure.style.setProperty("--kora-look-x", `${x}px`);
    figure.style.setProperty("--kora-look-y", `${y}px`);
  };
  const username = form.querySelector('input[name="username"]');
  if (username) {
    const follow = () => {
      const progress = Math.min(username.value.length / LOOK_CHARS, 1);
      look(-LOOK_RANGE + progress * 2 * LOOK_RANGE, 4);
    };
    username.addEventListener("focus", follow);
    username.addEventListener("input", follow);
    username.addEventListener("blur", () => look(0, 0));
  }
  if (password) {
    const sync = () => {
      const focused = document.activeElement === password || password.parentElement.contains(document.activeElement);
      figure.classList.toggle("is-hiding", focused);
      figure.classList.toggle("is-peeking", password.type === "text");
    };
    password.parentElement.addEventListener("focusin", sync);
    password.parentElement.addEventListener("focusout", () => setTimeout(sync));
    password.parentElement.addEventListener("click", () => setTimeout(sync));
  }
}

export function initLogin() {
  const config = document.querySelector("[data-kora-login]");
  const form = document.getElementById("login-form");
  if (!config || !form) return;
  const strings = config.dataset;
  const password = form.querySelector('input[type="password"]');
  if (password) {
    const field = document.createElement("div");
    field.className = "kora-password-field";
    password.replaceWith(field);
    field.append(password, passwordToggle(password, strings));
    field.after(capsLockHint(password, strings.caps));
  }
  mascot(form, password);
  form.addEventListener("submit", () => {
    // After the submit event the browser has already taken the form data.
    form.classList.add("kora-is-submitting");
    form.setAttribute("aria-busy", "true");
  });
  form.querySelector('input[name="username"]')?.focus();
}

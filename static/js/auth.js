/* ==========================================================================
   Auth pages — password strength, username availability, submit feedback
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;

  const password = document.getElementById("id_password1") || document.getElementById("id_new_password1");
  const confirm = document.getElementById("id_password2") || document.getElementById("id_new_password2");
  const strength = document.getElementById("password-strength");
  const hint = document.getElementById("password-hint");

  function scorePassword(value) {
    if (!value) return 0;
    let score = 0;
    if (value.length >= 8) score += 1;
    if (value.length >= 12) score += 1;
    if (/[a-z]/.test(value) && /[A-Z]/.test(value)) score += 1;
    if (/\d/.test(value)) score += 1;
    if (/[^A-Za-z0-9]/.test(value)) score += 1;
    return Math.max(1, Math.min(4, Math.ceil((score / 5) * 4)));
  }

  if (password && strength) {
    const labels = ["", "Weak", "Fair", "Good", "Strong"];
    password.addEventListener("input", () => {
      const score = scorePassword(password.value);
      strength.dataset.score = String(score);
      if (hint) {
        hint.textContent = password.value
          ? labels[score] + " password — " + (score >= 3 ? "nice work." : "add length, numbers or symbols.")
          : "Use at least 8 characters, mixing words and numbers.";
      }
    });
  }

  /* Username availability -------------------------------------------------- */
  const username = document.getElementById("id_username");
  const usernameHint = document.getElementById("username-hint");
  let timer = null;

  if (username && usernameHint) {
    const original = usernameHint.innerHTML;
    username.addEventListener("input", () => {
      clearTimeout(timer);
      const value = username.value.trim();
      if (!value) {
        usernameHint.innerHTML = original;
        usernameHint.style.color = "";
        return;
      }
      timer = setTimeout(async () => {
        if (!/^[A-Za-z0-9_]{3,30}$/.test(value)) {
          usernameHint.textContent = "Use 3–30 letters, numbers or underscores.";
          usernameHint.style.color = "var(--error)";
          return;
        }
        try {
          const result = await LV.api("/api/accounts/username-available/?username=" + encodeURIComponent(value));
          const data = result.data || {};
          usernameHint.textContent = data.message || "";
          usernameHint.style.color = data.available ? "var(--success)" : "var(--error)";
        } catch (error) {
          usernameHint.innerHTML = original;
          usernameHint.style.color = "";
        }
      }, 420);
    });
  }

  /* Submit feedback -------------------------------------------------------- */
  const form = document.getElementById("register-form") || document.getElementById("login-form");
  if (!form) return;
  const submit = form.querySelector('button[type="submit"]');

  form.addEventListener("submit", (event) => {
    if (password && confirm && password.value !== confirm.value) {
      event.preventDefault();
      LV.toast("Passwords don't match. Please retype them.", "error");
      confirm.focus();
      return;
    }
    if (usernameHint) usernameHint.style.color = "";
    if (submit) {
      LV.busy(submit, true, form.id === "register-form" ? "Creating account…" : "Signing in…");
    }
    // Re-enable if the browser restores the page from cache.
    setTimeout(() => {
      if (submit) LV.busy(submit, false);
    }, 12000);
  });
})();

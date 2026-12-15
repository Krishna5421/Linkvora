/* ==========================================================================
   Email OTP — digit inputs, auto-submit, paste, expiry and resend timers
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV || {};

  const form = document.querySelector("[data-otp-form]");
  if (!form) return;

  const inputs = Array.from(form.querySelectorAll(".otp-input"));
  const submit = form.querySelector("[data-otp-submit]");
  let submitting = false;

  function digitsOnly(value) {
    return (value || "").replace(/\D/g, "");
  }

  function syncFilled() {
    inputs.forEach((input) => input.classList.toggle("is-filled", input.value.length === 1));
  }

  function isComplete() {
    return inputs.length > 0 && inputs.every((input) => input.value.length === 1);
  }

  function busyStart() {
    if (submit && typeof LV.busy === "function") LV.busy(submit, true, "Verifying…");
  }

  function submitIfComplete() {
    if (submitting || !isComplete()) return;
    submitting = true;
    busyStart();
    // Bypass the submit listener so the busy state is not started twice.
    HTMLFormElement.prototype.submit.call(form);
  }

  function fillFrom(startIndex, value) {
    const digits = digitsOnly(value);
    let index = startIndex;
    for (const digit of digits) {
      if (index >= inputs.length) break;
      inputs[index].value = digit;
      index += 1;
    }
    syncFilled();
    const next = inputs[Math.min(index, inputs.length - 1)];
    if (next) next.focus();
    submitIfComplete();
  }

  inputs.forEach((input, index) => {
    input.addEventListener("input", () => {
      const digits = digitsOnly(input.value);
      input.value = "";
      if (!digits) {
        syncFilled();
        return;
      }
      fillFrom(index, digits);
    });

    input.addEventListener("keydown", (event) => {
      if (event.key === "Backspace" && !input.value && index > 0) {
        event.preventDefault();
        inputs[index - 1].value = "";
        inputs[index - 1].focus();
        syncFilled();
      } else if (event.key === "ArrowLeft" && index > 0) {
        event.preventDefault();
        inputs[index - 1].focus();
      } else if (event.key === "ArrowRight" && index < inputs.length - 1) {
        event.preventDefault();
        inputs[index + 1].focus();
      }
    });

    input.addEventListener("paste", (event) => {
      event.preventDefault();
      const data = (event.clipboardData || window.clipboardData).getData("text");
      fillFrom(index, data);
    });

    input.addEventListener("focus", () => input.select());
  });

  form.addEventListener("submit", (event) => {
    if (submitting) {
      event.preventDefault();
      return;
    }
    if (!isComplete()) {
      event.preventDefault();
      const empty = inputs.find((input) => !input.value);
      if (empty) empty.focus();
      if (typeof LV.toast === "function") LV.toast("Enter all 6 digits of the code.", "error");
      return;
    }
    submitting = true;
    busyStart();
    setTimeout(() => {
      submitting = false;
      if (submit && typeof LV.busy === "function") LV.busy(submit, false);
    }, 12000);
  });

  if (inputs[0]) inputs[0].focus();

  /* Resend cooldown ------------------------------------------------------- */
  document.querySelectorAll("[data-otp-resend]").forEach((box) => {
    const button = box.querySelector("[data-otp-resend-button]");
    if (!button) return;
    const label = box.querySelector("[data-otp-resend-label]") || button;
    const readyLabel = box.dataset.label || "Resend code";
    let remaining = parseInt(box.dataset.cooldown || "0", 10) || 0;

    function render() {
      if (remaining > 0) {
        button.disabled = true;
        label.textContent = "Resend code in " + remaining + "s";
      } else {
        button.disabled = false;
        label.textContent = readyLabel;
      }
    }

    render();
    if (remaining > 0) {
      const timer = setInterval(() => {
        remaining -= 1;
        render();
        if (remaining <= 0) clearInterval(timer);
      }, 1000);
    }
  });

  /* Expiry countdown ------------------------------------------------------ */
  document.querySelectorAll("[data-otp-expiry]").forEach((node) => {
    let remaining = parseInt(node.dataset.secondsLeft || "0", 10) || 0;

    function render() {
      if (remaining > 0) {
        const minutes = Math.floor(remaining / 60);
        const seconds = String(remaining % 60).padStart(2, "0");
        node.textContent = "Code expires in " + minutes + ":" + seconds;
        node.classList.remove("otp-expired");
      } else {
        node.textContent = "This code has expired. Request a new code.";
        node.classList.add("otp-expired");
      }
    }

    render();
    if (remaining > 0) {
      const timer = setInterval(() => {
        remaining -= 1;
        render();
        if (remaining <= 0) clearInterval(timer);
      }, 1000);
    }
  });
})();

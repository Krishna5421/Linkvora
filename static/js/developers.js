/* ==========================================================================
   Developer platform — API keys and webhooks
   ========================================================================== */

(function () {
  "use strict";
  const LV = window.LV;
  if (!LV) return;

  function icons() {
    if (window.lucide && window.lucide.createIcons) {
      try {
        window.lucide.createIcons({ attrs: { "stroke-width": 1.8 } });
      } catch (error) {
        /* noop */
      }
    }
  }

  const keysPage = document.getElementById("keys-page");
  if (keysPage) {
    const modal = document.getElementById("key-modal");
    const form = document.getElementById("key-form");
    const reveal = document.getElementById("key-reveal");
    const errorBox = document.getElementById("key-error");
    const submit = document.getElementById("key-submit");

    icons();

    keysPage.querySelectorAll("[data-modal-open='#key-modal']").forEach((button) => {
      if (button.id === "new-key") return;
      button.addEventListener("click", () => {
        form.hidden = false;
        reveal.hidden = true;
        errorBox.hidden = true;
        form.reset();
      });
    });

    document.getElementById("new-key")?.addEventListener("click", () => {
      form.hidden = false;
      reveal.hidden = true;
      errorBox.hidden = true;
      form.reset();
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      errorBox.hidden = true;
      const name = document.getElementById("key-name").value.trim();
      if (!name) {
        errorBox.querySelector("span").textContent = "Give this key a name.";
        errorBox.hidden = false;
        return;
      }
      LV.busy(submit, true);
      try {
        const result = await LV.api("/api/keys/", { method: "POST", body: { name } });
        document.getElementById("key-value").textContent = result.data.raw_key;
        document.getElementById("key-copy").onclick = (copyEvent) =>
          LV.copy(result.data.raw_key, copyEvent.currentTarget);
        form.hidden = true;
        reveal.hidden = false;
        LV.toast("API key created. Copy it now.", "success");
      } catch (error) {
        errorBox.querySelector("span").textContent = error.message;
        errorBox.hidden = false;
      } finally {
        LV.busy(submit, false);
      }
    });

    keysPage.addEventListener("click", async (event) => {
      const revoke = event.target.closest("[data-revoke-key]");
      if (!revoke) return;
      const confirmed = await LV.confirm({
        title: 'Revoke “' + revoke.dataset.keyName + '”?',
        message: "Any integration using this key stops working immediately. This cannot be undone.",
        confirmText: "Revoke key",
        danger: true,
      });
      if (!confirmed) return;
      try {
        await LV.api("/api/keys/" + revoke.dataset.revokeKey + "/", { method: "DELETE" });
        LV.toast("API key revoked.", "success");
        window.location.reload();
      } catch (error) {
        LV.toast(error.message, "error");
      }
    });
  }

  const hooksPage = document.getElementById("webhooks-page");
  if (hooksPage) {
    const modal = document.getElementById("webhook-modal");
    const form = document.getElementById("webhook-form");
    const secretPanel = document.getElementById("hook-secret");
    const errorBox = document.getElementById("hook-error");
    const submit = document.getElementById("hook-submit");
    const deliveriesModal = document.getElementById("deliveries-modal");
    const deliveriesBody = document.getElementById("deliveries-body");

    icons();

    hooksPage.querySelectorAll("[data-modal-open='#webhook-modal']").forEach((button) => {
      if (button.id === "new-webhook") return;
      button.addEventListener("click", () => {
        form.hidden = false;
        secretPanel.hidden = true;
        errorBox.hidden = true;
        form.reset();
      });
    });

    document.getElementById("new-webhook")?.addEventListener("click", () => {
      form.hidden = false;
      secretPanel.hidden = true;
      errorBox.hidden = true;
      form.reset();
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      errorBox.hidden = true;
      const events = Array.from(form.querySelectorAll('input[name="hook-events"]:checked')).map(
        (input) => input.value
      );
      const payload = {
        name: document.getElementById("hook-name").value.trim(),
        url: document.getElementById("hook-url").value.trim(),
        events,
        is_active: true,
      };
      if (!payload.name || !payload.url) {
        errorBox.querySelector("span").textContent = "A name and an endpoint URL are required.";
        errorBox.hidden = false;
        return;
      }
      if (!events.length) {
        errorBox.querySelector("span").textContent = "Choose at least one event.";
        errorBox.hidden = false;
        return;
      }
      LV.busy(submit, true);
      try {
        const result = await LV.api("/api/webhooks/", { method: "POST", body: payload });
        document.getElementById("hook-secret-value").textContent = result.data.secret || "";
        document.getElementById("hook-secret-copy").onclick = (copyEvent) =>
          LV.copy(result.data.secret || "", copyEvent.currentTarget);
        form.hidden = true;
        secretPanel.hidden = false;
        LV.toast("Webhook created.", "success");
      } catch (error) {
        errorBox.querySelector("span").textContent = error.message;
        errorBox.hidden = false;
      } finally {
        LV.busy(submit, false);
      }
    });

    async function openDeliveries(id, name) {
      document.getElementById("deliveries-subtitle").textContent = name + " · latest 50 attempts";
      deliveriesBody.innerHTML =
        '<div class="skeleton" style="height:14px;margin-bottom:8px"></div><div class="skeleton" style="height:14px;width:70%"></div>';
      LV.openModal(deliveriesModal);
      try {
        const result = await LV.api("/api/webhooks/" + id + "/deliveries/");
        const items = (result.data && result.data.items) || [];
        deliveriesBody.innerHTML = "";
        if (!items.length) {
          deliveriesBody.innerHTML =
            '<p class="small muted" style="padding:16px">No deliveries yet. Use “Send test” to try the endpoint.</p>';
          return;
        }
        const table = LV.el("table", { class: "data-table" });
        table.innerHTML =
          "<thead><tr><th>Event</th><th>Status</th><th>Attempt</th><th>When</th><th></th></tr></thead>";
        const tbody = document.createElement("tbody");
        items.forEach((item) => {
          const row = document.createElement("tr");
          const status = LV.el("span", {
            class: "badge " + (item.success ? "badge--active" : "badge--error"),
            text: item.status_code ? String(item.status_code) : item.success ? "OK" : "Failed",
          });
          const attempts = LV.el("td", { class: "small", text: String(item.attempt) });
          const when = LV.el("td", { class: "small muted", text: LV.formatDate(item.created_at, true) });
          const action = document.createElement("td");
          if (!item.success) {
            const retry = LV.el("button", { class: "btn btn--outline btn--sm", type: "button", text: "Retry" });
            retry.addEventListener("click", async () => {
              LV.busy(retry, true);
              try {
                const response = await LV.api("/api/webhook-deliveries/" + item.id + "/retry/", { method: "POST" });
                LV.toast(response.message, response.data.success ? "success" : "warning");
                openDeliveries(id, name);
              } catch (error) {
                LV.toast(error.message, "error");
                LV.busy(retry, false);
              }
            });
            action.appendChild(retry);
          }
          row.append(
            LV.el("td", { class: "mono small", text: item.event }),
            (() => {
              const cell = document.createElement("td");
              cell.appendChild(status);
              return cell;
            })(),
            attempts,
            when,
            action
          );
          tbody.appendChild(row);
        });
        table.appendChild(tbody);
        deliveriesBody.appendChild(table);
      } catch (error) {
        deliveriesBody.innerHTML = "";
        deliveriesBody.appendChild(LV.el("p", { class: "small muted", style: "padding:16px", text: error.message }));
      }
    }

    hooksPage.addEventListener("click", async (event) => {
      const test = event.target.closest("[data-hook-test]");
      if (test) {
        LV.busy(test, true);
        try {
          const result = await LV.api("/api/webhooks/" + test.dataset.hookTest + "/test/", { method: "POST" });
          LV.toast(result.message, result.data.success ? "success" : "warning");
        } catch (error) {
          LV.toast(error.message, "error");
        } finally {
          LV.busy(test, false);
        }
        return;
      }

      const toggle = event.target.closest("[data-hook-toggle]");
      if (toggle) {
        const active = toggle.dataset.hookActive === "1";
        try {
          await LV.api("/api/webhooks/" + toggle.dataset.hookToggle + "/", {
            method: "PATCH",
            body: { is_active: !active },
          });
          LV.toast(active ? "Webhook disabled." : "Webhook enabled.", "success");
          window.location.reload();
        } catch (error) {
          LV.toast(error.message, "error");
        }
        return;
      }

      const history = event.target.closest("[data-hook-deliveries]");
      if (history) {
        openDeliveries(history.dataset.hookDeliveries, history.dataset.hookName);
        return;
      }

      const del = event.target.closest("[data-hook-delete]");
      if (del) {
        const confirmed = await LV.confirm({
          title: 'Delete “' + del.dataset.hookName + '”?',
          message: "The endpoint stops receiving events and its delivery history is removed.",
          confirmText: "Delete webhook",
          danger: true,
        });
        if (!confirmed) return;
        try {
          await LV.api("/api/webhooks/" + del.dataset.hookDelete + "/", { method: "DELETE" });
          LV.toast("Webhook deleted.", "success");
          window.location.reload();
        } catch (error) {
          LV.toast(error.message, "error");
        }
      }
    });
  }
})();

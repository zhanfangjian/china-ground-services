/* Inquiry form: client-side validation plus a two-tier hand-off.
   config/site.json is the single source of truth:
     - contactEmail: shown on the page and used for the mailto fallback;
     - formEndpoint: optional direct-delivery endpoint (FormSubmit ajax). When set,
       the enquiry is POSTed there as JSON; when it is unreachable (offline, or a
       file:// page where fetch is blocked) we fall back to opening the visitor's
       email app pre-filled. Nothing is stored in the browser.
*/
(function () {
  var form = document.getElementById("inquiry-form");
  if (!form) return;

  var status = document.getElementById("form-status");
  var email = "";
  var endpoint = "";
  var busy = false;

  function loadConfig() {
    var attempts = ["../config/site.json", "/config/site.json"];
    return attempts.reduce(function (chain, url) {
      return chain.catch(function () {
        return fetch(url, { cache: "no-store" }).then(function (r) {
          return r.ok ? r.json() : null;
        });
      });
    }, Promise.reject()).catch(function () { return null; });
  }

  function paintConfig(cfg) {
    if (cfg) {
      if (cfg.contactEmail) email = cfg.contactEmail;
      if (cfg.formEndpoint) endpoint = String(cfg.formEndpoint);
    }
    var slots = document.querySelectorAll("[data-email]");
    slots.forEach(function (el) {
      if (email) {
        el.textContent = email;
        if (el.tagName === "A") el.setAttribute("href", "mailto:" + email);
      } else {
        el.textContent = "not configured yet";
        el.classList.add("muted");
      }
    });
    var warn = document.getElementById("email-warning");
    if (warn) warn.hidden = !!email;
  }

  function show(msg, ok) {
    status.textContent = msg;
    status.className = "form-status " + (ok ? "ok" : "err");
  }

  function val(id) {
    var el = document.getElementById(id);
    return el ? el.value.trim() : "";
  }

  function clearInvalid() {
    form.querySelectorAll("[aria-invalid]").forEach(function (el) {
      el.removeAttribute("aria-invalid");
    });
  }

  function markInvalid(id) {
    var el = document.getElementById(id);
    if (el) el.setAttribute("aria-invalid", "true");
  }

  function flagInvalid(id) {
    markInvalid(id);
    var el = document.getElementById(id);
    if (el) el.focus();
  }

  function setBusy(next) {
    busy = next;
    var btn = form.querySelector('button[type="submit"]');
    if (!btn) return;
    btn.disabled = next;
    btn.setAttribute("aria-busy", String(next));
    btn.textContent = next ? "Sending…" : "Send enquiry";
  }

  function bodyText() {
    return [
      "Name: " + val("f-name"),
      "Email: " + val("f-email"),
      "Destination(s): " + val("f-destination"),
      "Travel dates: " + val("f-dates"),
      "Travellers: " + (val("f-people") || "not specified"),
      "Budget range: " + (val("f-budget") || "not specified"),
      "Notes: " + (val("f-notes") || "-")
    ].join("\n");
  }

  function openMailto(dest, dates, text) {
    var subject = encodeURIComponent("Booking enquiry — " + dest + " (" + dates + ")");
    window.location.href = "mailto:" + email + "?subject=" + subject +
      "&body=" + encodeURIComponent(text);
  }

  function deliver(dest, dates, name, mail, text) {
    var ctrl = new AbortController();
    var timer = setTimeout(function () { ctrl.abort(); }, 12000);
    var payload = {
      name: name,
      email: mail,
      _replyto: mail,
      _subject: "Booking enquiry — " + dest + " (" + dates + ")",
      message: text
    };
    fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify(payload),
      signal: ctrl.signal
    }).then(function (r) {
      clearTimeout(timer);
      if (!r.ok) throw new Error("endpoint status " + r.status);
      return r.text().catch(function () { return ""; });
    }).then(function (txt) {
      var rejected = /"success"\s*:\s*"?false/i.test(txt) || /needs Activation/i.test(txt);
      if (rejected) throw new Error("endpoint not activated");
      setBusy(false);
      form.reset();
      clearInvalid();
      show("Thank you — your enquiry has been sent to our coordinator. We reply within one working day.", true);
    }).catch(function (err) {
      setBusy(false);
      openMailto(dest, dates, text);
      show(err && err.message === "endpoint not activated"
        ? "Direct delivery is not activated yet, so we opened your email app with the enquiry pre-filled. Nothing is stored on this site."
        : "Direct delivery did not go through, so we opened your email app with the enquiry pre-filled. Nothing is stored on this site.", false);
    });
  }

  form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    if (busy) return;
    if (!email) {
      show("We cannot take enquiries yet: the contact address is not configured.", false);
      return;
    }
    var name = val("f-name");
    var mail = val("f-email");
    var dest = val("f-destination");
    var dates = val("f-dates");
    clearInvalid();
    var missing = [["f-name", name], ["f-destination", dest], ["f-dates", dates]].filter(function (pair) {
      return !pair[1];
    });
    if (missing.length) {
      show("Please fill in your name, destination and travel dates.", false);
      missing.forEach(function (pair) { markInvalid(pair[0]); });
      var firstField = document.getElementById(missing[0][0]);
      if (firstField) firstField.focus();
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(mail)) {
      show("Please enter a valid email address so we can reply.", false);
      flagInvalid("f-email");
      return;
    }
    var text = bodyText();
    if (endpoint) {
      setBusy(true);
      deliver(dest, dates, name, mail, text);
    } else {
      openMailto(dest, dates, text);
      show("Opening your email app with the enquiry pre-filled. Nothing is stored on this site.", true);
    }
  });

  loadConfig().then(paintConfig).catch(function () { paintConfig(null); });
})();

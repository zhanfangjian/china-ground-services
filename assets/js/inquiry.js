/* Inquiry form: client-side validation plus a mailto hand-off.
   The contact address lives only in config/site.json (single source of truth).
   When no address is configured, or the page is opened from file:// where fetch
   is blocked, the form blocks submission and says exactly what is missing. */
(function () {
  var form = document.getElementById("inquiry-form");
  if (!form) return;

  var status = document.getElementById("form-status");
  var email = "";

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

  function paintEmail(cfg) {
    if (cfg && cfg.contactEmail) email = cfg.contactEmail;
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

  form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    if (!email) {
      show("We cannot take enquiries yet: the contact address is not configured.", false);
      return;
    }
    var name = val("f-name");
    var mail = val("f-email");
    var dest = val("f-destination");
    var dates = val("f-dates");
    if (!name || !dest || !dates) {
      show("Please fill in your name, destination and travel dates.", false);
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(mail)) {
      show("Please enter a valid email address so we can reply.", false);
      return;
    }
    var people = val("f-people");
    var budget = val("f-budget");
    var notes = val("f-notes");
    var body = [
      "Name: " + name,
      "Email: " + mail,
      "Destination(s): " + dest,
      "Travel dates: " + dates,
      "Travellers: " + (people || "not specified"),
      "Budget range: " + (budget || "not specified"),
      "Notes: " + (notes || "-")
    ].join("\n");
    var subject = encodeURIComponent("Booking enquiry — " + dest + " (" + dates + ")");
    window.location.href = "mailto:" + email + "?subject=" + subject +
      "&body=" + encodeURIComponent(body);
    show("Opening your email app with the enquiry pre-filled. Nothing is stored on this site.", true);
  });

  loadConfig().then(paintEmail).catch(function () { paintEmail(null); });
})();

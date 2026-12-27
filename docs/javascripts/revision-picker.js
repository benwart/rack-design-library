/* Accessible WAI-ARIA hardware revision dropdown with inline SVG previews.
 * Security invariant: zero innerHTML / insertAdjacentHTML / outerHTML usage.
 * All SVG previews are sanitized at build time and cloned via DOM cloneNode(true).
 */
(function () {
  "use strict";

  function initPicker(picker) {
    if (picker.getAttribute("data-initialized") === "true") {
      return;
    }
    picker.setAttribute("data-initialized", "true");

    var trigger = picker.querySelector(".rdl-rev-trigger");
    var listbox = picker.querySelector('[role="listbox"]');
    if (!trigger || !listbox) {
      return;
    }

    var options = Array.prototype.slice.call(
      listbox.querySelectorAll('[role="option"]')
    );
    var panels = Array.prototype.slice.call(
      document.querySelectorAll("[data-revision-panel]")
    );
    if (options.length === 0) {
      return;
    }

    var triggerThumb = trigger.querySelector(".rdl-rev-trigger-thumb");
    var triggerTitle = trigger.querySelector(".rdl-rev-trigger-title");
    var triggerSub = trigger.querySelector(".rdl-rev-trigger-sub");

    var activeIndex = 0;
    var defaultRev = picker.getAttribute("data-default-rev") || "";

    function findIndexByRev(revId) {
      for (var i = 0; i < options.length; i += 1) {
        if (options[i].getAttribute("data-rev-id") === revId) {
          return i;
        }
      }
      return 0;
    }

    function setActiveOption(index) {
      var clamped = Math.max(0, Math.min(options.length - 1, index));
      activeIndex = clamped;
      for (var i = 0; i < options.length; i += 1) {
        options[i].classList.toggle("is-active", i === clamped);
      }
      var activeOpt = options[clamped];
      if (activeOpt && activeOpt.id) {
        listbox.setAttribute("aria-activedescendant", activeOpt.id);
      }
    }

    function selectRevision(revId) {
      var idx = findIndexByRev(revId);
      var selectedOpt = options[idx];
      if (!selectedOpt) {
        return;
      }

      for (var i = 0; i < options.length; i += 1) {
        options[i].setAttribute(
          "aria-selected",
          i === idx ? "true" : "false"
        );
      }
      setActiveOption(idx);

      var revLabel = selectedOpt.getAttribute("data-rev-label") || revId;
      var revSummary = selectedOpt.getAttribute("data-rev-summary") || "";
      if (triggerTitle) {
        triggerTitle.textContent = revLabel;
      }
      if (triggerSub) {
        triggerSub.textContent = revSummary
          ? revId + " · " + revSummary
          : revId;
      }
      if (triggerThumb) {
        var optSvg = selectedOpt.querySelector("svg");
        if (optSvg) {
          triggerThumb.replaceChildren(optSvg.cloneNode(true));
        } else {
          triggerThumb.replaceChildren();
        }
      }

      for (var j = 0; j < panels.length; j += 1) {
        var panelRev = panels[j].getAttribute("data-revision-panel");
        panels[j].hidden = panelRev !== revId;
      }
    }

    function isOpen() {
      return !listbox.hidden;
    }

    function openListbox() {
      listbox.hidden = false;
      trigger.setAttribute("aria-expanded", "true");
      setActiveOption(activeIndex);
      listbox.focus();
    }

    function closeListbox(restoreFocus) {
      listbox.hidden = true;
      trigger.setAttribute("aria-expanded", "false");
      if (restoreFocus) {
        trigger.focus();
      }
    }

    trigger.addEventListener("click", function () {
      if (isOpen()) {
        closeListbox(true);
      } else {
        openListbox();
      }
    });

    trigger.addEventListener("keydown", function (event) {
      if (
        event.key === "ArrowDown" ||
        event.key === "ArrowUp" ||
        event.key === "Enter" ||
        event.key === " "
      ) {
        event.preventDefault();
        openListbox();
      }
    });

    listbox.addEventListener("keydown", function (event) {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setActiveOption((activeIndex + 1) % options.length);
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        setActiveOption((activeIndex - 1 + options.length) % options.length);
      } else if (event.key === "Home") {
        event.preventDefault();
        setActiveOption(0);
      } else if (event.key === "End") {
        event.preventDefault();
        setActiveOption(options.length - 1);
      } else if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        var chosen = options[activeIndex];
        if (chosen) {
          selectRevision(chosen.getAttribute("data-rev-id") || "");
        }
        closeListbox(true);
      } else if (event.key === "Escape") {
        event.preventDefault();
        closeListbox(true);
      }
    });

    for (var k = 0; k < options.length; k += 1) {
      (function (opt, idx) {
        opt.addEventListener("click", function () {
          setActiveOption(idx);
          selectRevision(opt.getAttribute("data-rev-id") || "");
          closeListbox(true);
        });
      })(options[k], k);
    }

    document.addEventListener("click", function (event) {
      if (isOpen() && !picker.contains(event.target)) {
        closeListbox(false);
      }
    });

    // Progressive enhancement: activate default revision while leaving static HTML readable without JS
    selectRevision(defaultRev || options[0].getAttribute("data-rev-id") || "");
  }

  var LAST_PAGE_KEY = "rdl:lastPage";
  var TITLE_SUFFIX_RE = /\s+[-–—|]\s+Rack Design Library$/;

  function cleanPageTitle(rawTitle) {
    if (typeof rawTitle !== "string") {
      return "";
    }
    return rawTitle.trim().replace(TITLE_SUFFIX_RE, "").trim();
  }

  function parseSafeSameOriginUrl(rawUrl) {
    if (typeof rawUrl !== "string") {
      return null;
    }
    var trimmed = rawUrl.trim();
    if (!trimmed || trimmed.indexOf("\\") !== -1) {
      return null;
    }
    var parsed;
    try {
      parsed = new URL(trimmed, window.location.origin);
    } catch (_err) {
      return null;
    }
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return null;
    }
    if (parsed.origin !== window.location.origin) {
      return null;
    }
    if (parsed.pathname === window.location.pathname) {
      return null;
    }
    if (
      parsed.pathname.charAt(0) !== "/" ||
      parsed.pathname.indexOf("//") === 0
    ) {
      return null;
    }
    return parsed.pathname + parsed.search + parsed.hash;
  }

  function labelFromReferrerPath(safePath) {
    var cleanPath = safePath.split("?")[0].split("#")[0].replace(/\/+$/, "");
    var segments = cleanPath.split("/").filter(Boolean);
    var last = segments.length > 0 ? segments[segments.length - 1] : "";
    if (!last) {
      return "Overview";
    }
    if (last === "devices") {
      return "Device Catalog";
    }
    if (last === "manufacturers") {
      return "Manufacturers";
    }
    if (last === "types") {
      return "Device Types";
    }
    if (last === "components") {
      return "Device Catalog";
    }
    return last
      .split("-")
      .map(function (part) {
        return part ? part.charAt(0).toUpperCase() + part.slice(1) : "";
      })
      .join(" ");
  }

  function readLastPage() {
    try {
      var raw = window.sessionStorage.getItem(LAST_PAGE_KEY);
      if (!raw) {
        return null;
      }
      var parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== "object") {
        return null;
      }
      return {
        path: typeof parsed.path === "string" ? parsed.path : "",
        title: typeof parsed.title === "string" ? parsed.title : "",
      };
    } catch (_err) {
      return null;
    }
  }

  function writeLastPage() {
    try {
      var currentPath =
        window.location.pathname + window.location.search + window.location.hash;
      var payload = JSON.stringify({
        path: currentPath,
        title: cleanPageTitle(document.title) || "Previous Page",
      });
      window.sessionStorage.setItem(LAST_PAGE_KEY, payload);
    } catch (_err) {
      // Ignore storage errors in restricted browsing contexts
    }
  }

  function initBackLink() {
    var backLink = document.querySelector("[data-rdl-back-link]");
    if (!backLink) {
      writeLastPage();
      return;
    }

    var targetPath = null;
    var targetTitle = "";

    var stored = readLastPage();
    if (stored) {
      var safeStoredPath = parseSafeSameOriginUrl(stored.path);
      if (safeStoredPath) {
        targetPath = safeStoredPath;
        targetTitle = cleanPageTitle(stored.title) || labelFromReferrerPath(safeStoredPath);
      }
    }

    if (!targetPath && document.referrer) {
      var safeReferrerPath = parseSafeSameOriginUrl(document.referrer);
      if (safeReferrerPath) {
        targetPath = safeReferrerPath;
        targetTitle = labelFromReferrerPath(safeReferrerPath);
      }
    }

    if (targetPath && targetTitle) {
      backLink.setAttribute("href", targetPath);
      backLink.textContent = "\u2190 Back to " + targetTitle;
    }
  }

  function initAll() {
    initBackLink();
    var pickers = document.querySelectorAll(".rdl-rev-picker");
    for (var i = 0; i < pickers.length; i += 1) {
      initPicker(pickers[i]);
    }
  }

  if (window.document$ && typeof window.document$.subscribe === "function") {
    window.document$.subscribe(initAll);
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initAll);
  } else {
    initAll();
  }
})();

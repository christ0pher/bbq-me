// Generic client-side widgets, driven by data attributes in server-rendered HTML.
// No business logic and no application state lives here: the server renders
// everything, these only enhance markup after each htmx swap.
//
//   .js-theme-toggle               light/dark switch (stored per browser)
//   form.js-sortable               drag & drop list; posts its hidden inputs on drop.
//                                  Its .js-drag handles also move with ↑/↓, [data-move=up|down] buttons too
//   pre.js-mermaid                 Mermaid diagram in the theme's colours, drawn once visible
//   [data-step-link]               (and Mermaid nodes) open #step-<key> and scroll to it
//   .js-diff[data-comment-url]     diff2html view of the unified diff in its <template>;
//                                  line numbers (click, or focus + Enter) open a comment form
//   [data-open-dialog]             load a URL into #comment-dialog and show it
//   [data-open-wide]               load a URL into #wide-dialog (nearly the whole window) and show it
//   [data-presence=url]            the page tells that URL when its tab is hidden (again every
//                                  data-presence-every seconds), visible again, or left
//   [data-close-dialog]            closes the dialog it is in
//   [role=tab][data-slug]          session parts (top bar): click, ←/→, [ and ]; the shown part is in the URL hash
//   details[data-menu]             a menu: closes on a click outside or Escape
//   [data-view-switch=name]        shows its tab panel as that view (plan: steps | graph), remembered per browser
//   [data-once=name]               a hint shown only where it first appears on the page
//   [data-list-keys]               J / K between the [data-list-toggle]s inside it, O presses the focused one;
//                                  another letter presses the [data-hotkey=<letter>] button of that item
//   #shortcuts                     the keyboard sheet, opened with ?
//   [data-show-modal=id]           opens that <dialog>
//   [data-goto-tab][data-goto]     open that part, then open, scroll to and flash the element (comment targets);
//                                  with [data-goto-load] + [data-goto-target]: first load the view that shows it
//   [data-open-tab]                switch to the session part with that data-slug
//   [data-document-title]          becomes the browser tab's title
//   [data-attention]               space-separated tab slugs that get the "waiting for you" dot
//   form[data-autosave]            shows its .js-saved-tick after each successful save
//   [data-fill-answer]             writes its data-value into the form's textarea and saves
//   [data-carry-into]              clicking it writes its data-carry-value into that input: view
//                                  state a region sends along with its live refreshes
//   [data-scroll-into-view]        scrolled into view once after a swap; its first field takes the focus
//                                  (not with ="keep-focus")
//   details[data-keep-open]        live refreshes (morphs) keep the viewer's open/closed state
//   form[data-choice-keys]         the question in focus ([data-question]): keys 1–9 pick a choice, 0 the
//                                  "agent decides" box, Enter presses [data-send] (untouched: [data-send-recommended]),
//                                  ⌘/Ctrl+Enter sends from a text field
//   [data-sidenotes]               its [data-sidenote]s sit in the margin beside their line (placed by the
//                                  stylesheet); one that would cover the note above moves down
//   [data-scroll-spy]              its links' [data-spy=<id>]: the one whose section is being read gets aria-current
//   [data-text-size]               text size switch (s, m, l; stored per browser)
//   [data-counts]                  "slug:n …": a count badge on those tabs (open comments)
//   [data-done] [data-current]     tab slugs of finished phases and of the current one (session header)
//   time.js-localtime              ISO timestamp shown in the browser's time zone
//   pre code.language-*            syntax highlighting (highlight.js, loaded on first use)
(() => {
  const THEME_KEY = "bbq-me-theme";
  const SIZE_KEY = "bbq-me-text-size";
  const LIGHT = "plan-light";
  const DARK = "plan-dark";
  const loaded = {};
  const darkQuery = window.matchMedia("(prefers-color-scheme: dark)");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  function loadScript(src) {
    loaded[src] ||= new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = src;
      script.onload = resolve;
      script.onerror = reject;
      document.head.appendChild(script);
    });
    return loaded[src];
  }

  function announce(text) {
    const region = document.getElementById("announcer");
    if (region) region.textContent = text;
  }

  // --- theme ------------------------------------------------------------------

  function currentTheme() {
    return document.documentElement.dataset.theme || (darkQuery.matches ? DARK : LIGHT);
  }

  function toggleTheme() {
    const next = currentTheme() === DARK ? LIGHT : DARK;
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem(THEME_KEY, next); } catch (_) { /* private mode */ }
    redrawMermaid();
  }

  // --- sortable lists ---------------------------------------------------------

  function initSortable(form) {
    if (form._sortable || !window.Sortable) return;
    form._sortable = Sortable.create(form.querySelector(".js-sortable-items") || form, {
      handle: ".js-drag",
      animation: reducedMotion.matches ? 0 : 150,
      ghostClass: "sortable-ghost",
      // htmx posts the form (hidden inputs in their new order) on this event.
      onEnd: event => {
        if (event.oldIndex !== event.newIndex) form.dispatchEvent(new Event("end", {bubbles: true}));
      },
    });
  }

  // Keyboard (and button) alternative to dragging: move the item one place and post.
  let refocusKey = null;

  function moveItem(item, direction) {
    const form = item.closest("form.js-sortable");
    const sibling = direction === "up" ? item.previousElementSibling : item.nextElementSibling;
    if (!form || !sibling) return;
    if (direction === "up") sibling.before(item); else sibling.after(item);
    refocusKey = item.dataset.key;
    const position = [...item.parentElement.children].indexOf(item) + 1;
    announce(`${item.querySelector(".js-drag")?.getAttribute("aria-label") || ""} → ${position}`);
    form.dispatchEvent(new Event("end", {bubbles: true}));
  }

  function refocusMovedItem() {
    if (!refocusKey) return;
    const item = document.querySelector(`[data-key="${CSS.escape(refocusKey)}"]`);
    refocusKey = null;
    item?.querySelector(".js-drag")?.focus({preventScroll: false});
  }

  // --- mermaid ----------------------------------------------------------------

  // Mermaid wants hex colours; the theme speaks OKLCH. A 1px canvas converts.
  const probe = document.createElement("canvas").getContext("2d", {willReadFrequently: true});

  function themeColor(name, alpha = 1) {
    const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    probe.clearRect(0, 0, 1, 1);
    probe.fillStyle = "#000";
    probe.fillStyle = value || "#000";
    probe.fillRect(0, 0, 1, 1);
    const [r, g, b] = probe.getImageData(0, 0, 1, 1).data;
    if (alpha === 1) return "#" + [r, g, b].map(c => c.toString(16).padStart(2, "0")).join("");
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }

  function mermaidConfig() {
    return {
      startOnLoad: false,
      securityLevel: "strict",
      theme: "base",
      flowchart: {curve: "basis", padding: 12, nodeSpacing: 28, rankSpacing: 36},
      themeVariables: {
        fontFamily: getComputedStyle(document.body).fontFamily,
        // the user's reading size (S/M/L), a step below body text
        fontSize: `${parseFloat(getComputedStyle(document.documentElement).fontSize) * 0.875}px`,
        background: themeColor("--color-base-100"),
        primaryColor: themeColor("--color-base-200"),
        primaryTextColor: themeColor("--color-base-content"),
        primaryBorderColor: themeColor("--color-base-300"),
        lineColor: themeColor("--color-base-content", 0.45),
        textColor: themeColor("--color-base-content"),
      },
    };
  }

  function visible(element) {
    return element.offsetParent !== null || element.getClientRects().length > 0;
  }

  function redrawMermaid() {
    document.querySelectorAll("pre.js-mermaid[data-source]").forEach(pre => {
      pre.removeAttribute("data-processed");
      pre.innerHTML = "";
      pre.textContent = pre.dataset.source;
    });
    renderMermaid([...document.querySelectorAll("pre.js-mermaid:not([data-processed])")]);
  }

  // Mermaid measures text, so a diagram in a hidden tab is drawn when its tab opens.
  async function renderMermaid(candidates) {
    const nodes = candidates.filter(visible);
    if (!nodes.length) return;
    await loadScript("/static/vendor/mermaid/mermaid.min.js");
    mermaid.initialize(mermaidConfig());
    nodes.forEach(pre => { pre.dataset.source ||= pre.textContent; });
    try {
      await mermaid.run({nodes, suppressErrors: true});
    } catch (_) {
      // A live refresh replaced the node while Mermaid drew it; the new node renders on its own.
    }
    nodes.filter(pre => pre.isConnected).forEach(linkMermaidNodes);
  }

  function linkMermaidNodes(pre) {
    pre.querySelectorAll("g.node").forEach(node => {
      // Mermaid ids look like "flowchart-<nodeId>-<n>"; node ids are step keys.
      const match = /^flowchart-(.+)-\d+$/.exec(node.id);
      if (!match) return;
      node.style.cursor = "pointer";
      node.setAttribute("tabindex", "0");
      node.setAttribute("role", "link");
      node.addEventListener("click", () => openStep(match[1]));
      node.addEventListener("keydown", event => {
        if (event.key === "Enter" || event.key === " ") { event.preventDefault(); openStep(match[1]); }
      });
    });
  }

  function openStep(key) {
    const step = document.getElementById(`step-${key}`);
    if (!step) return;
    showView(step.closest('[role="tabpanel"]'), "steps");
    const details = step.querySelector("details");
    if (details) details.open = true;
    step.scrollIntoView({behavior: reducedMotion.matches ? "auto" : "smooth", block: "center"});
    step.classList.add("ring-2", "ring-primary");
    setTimeout(() => step.classList.remove("ring-2", "ring-primary"), 1200);
  }

  // --- tabs, title, attention ---------------------------------------------------

  // Session parts are WAI-ARIA tabs in the top bar: ←/→ (Home/End) inside the tab list,
  // [ and ] anywhere (outside text fields) for the previous / next part. The part shown
  // is kept in the URL (#plan), so a reload or a shared link opens the same part.
  function tabs() {
    return [...document.querySelectorAll('[role="tab"][data-slug]')];
  }

  function openTab(slug, {focus = false, remember = true} = {}) {
    const tab = document.querySelector(`[role="tab"][data-slug="${CSS.escape(slug)}"]`);
    if (!tab) return;
    const changed = tab.getAttribute("aria-selected") !== "true";
    tabs().forEach(other => {
      const selected = other === tab;
      other.setAttribute("aria-selected", String(selected));
      other.tabIndex = selected ? 0 : -1;
      const panel = document.getElementById(other.getAttribute("aria-controls"));
      if (panel) panel.hidden = !selected;
    });
    if (focus) tab.focus();
    tab.scrollIntoView({block: "nearest", inline: "nearest"});
    if (remember) history.replaceState(null, "", `#${slug}`);
    // Another part starts at its top; a jump inside the part already shown keeps the place.
    if (changed && window.scrollY > 0) window.scrollTo({top: 0, behavior: "instant"});
    requestAnimationFrame(() => renderMermaid([...document.querySelectorAll("pre.js-mermaid:not([data-processed])")]));
    window.dispatchEvent(new Event("scroll"));
  }

  // Bring a comment's target into view: open it (a plan step, a commit) and flash it.
  function reveal(element) {
    if (!element) return;
    const box = element.matches("label[for]") ? document.getElementById(element.htmlFor) : null;
    if (box && !box.checked) box.click();
    showView(element.closest('[role="tabpanel"]'), "steps");
    const details = element.querySelector("details");
    if (details) details.open = true;
    const item = element.closest("li") || element;
    item.scrollIntoView({behavior: reducedMotion.matches ? "auto" : "smooth", block: "center"});
    item.classList.add("ring-2", "ring-primary");
    setTimeout(() => item.classList.remove("ring-2", "ring-primary"), 1200);
  }

  // A tab panel shown as one of its views (the plan: steps or graph). The panel is outside the
  // live-refreshed region, so the choice survives refreshes; it is remembered per browser.
  const VIEW_KEY = "bbq-me-plan-view";

  function showView(panel, name) {
    if (!panel || !panel.querySelector("[data-view-switch]")) return;
    panel.dataset.view = name;
    panel.querySelectorAll("[data-view-switch]").forEach(button => {
      const on = button.dataset.viewSwitch === name;
      button.classList.toggle("btn-active", on);
      button.setAttribute("aria-pressed", String(on));
    });
    try { localStorage.setItem(VIEW_KEY, name); } catch (_) { /* private mode */ }
    requestAnimationFrame(() => renderMermaid([...panel.querySelectorAll("pre.js-mermaid:not([data-processed])")]));
  }

  function restoreView(button) {
    const panel = button.closest('[role="tabpanel"]');
    if (!panel || panel.dataset.view) return showView(panel, panel?.dataset.view || "steps");
    let stored = "steps";
    try { stored = localStorage.getItem(VIEW_KEY) || "steps"; } catch (_) { /* private mode */ }
    showView(panel, stored);
  }

  function stepTab(delta, options) {
    const all = tabs();
    const index = all.findIndex(tab => tab.getAttribute("aria-selected") === "true");
    const next = all[(index + delta + all.length) % all.length];
    if (next) openTab(next.dataset.slug, options);
  }

  function slugs(value) {
    return new Set((value || "").split(/\s+/).filter(Boolean));
  }

  function applyTabState(element) {
    const attention = slugs(element.dataset.attention);
    const done = slugs(element.dataset.done);
    const current = element.dataset.current;
    // data-counts="feedback:3 plan:1": a number next to the tab's label (hidden at 0)
    const counts = new Map((element.dataset.counts || "").split(/\s+/).filter(Boolean).map(pair => pair.split(":")));
    tabs().forEach(tab => {
      tab.classList.toggle("has-attention", attention.has(tab.dataset.slug));
      tab.classList.toggle("is-done", done.has(tab.dataset.slug));
      tab.classList.toggle("is-current", tab.dataset.slug === current);
      const count = tab.querySelector(".phase-tab-count");
      if (count) {
        const n = Number(counts.get(tab.dataset.slug) || 0);
        count.textContent = n > 0 ? String(n) : "";
        count.setAttribute("aria-label", n > 0 ? `${n} ${element.dataset.countText || "open"}` : "");
      }
      const state = tab.querySelector(".phase-tab-state");
      if (state) {
        state.textContent = attention.has(tab.dataset.slug) ? ` (${element.dataset.waitingText || "waiting for you"})`
          : done.has(tab.dataset.slug) ? ` (${element.dataset.doneText || "done"})` : "";
      }
    });
  }

  // Hints marked [data-once="name"] show only at their first place on the page.
  function showOnce() {
    const seen = new Set();
    document.querySelectorAll("[data-once]").forEach(hint => {
      hint.hidden = seen.has(hint.dataset.once);
      seen.add(hint.dataset.once);
    });
  }

  // --- text size ------------------------------------------------------------------

  function setTextSize(size) {
    document.documentElement.dataset.textSize = size;
    try { localStorage.setItem(SIZE_KEY, size); } catch (_) { /* private mode */ }
    document.querySelectorAll("[data-text-size]").forEach(button => {
      button.setAttribute("aria-pressed", String(button.dataset.textSize === size));
    });
    redrawMermaid();
  }

  // --- one question at a time -------------------------------------------------------

  function carry(element) {
    const input = document.getElementById(element.dataset.carryInto);
    if (input) input.value = element.dataset.carryValue;
  }

  function bringIntoView(element) {
    const keepFocus = element.dataset.scrollIntoView === "keep-focus";
    element.removeAttribute("data-scroll-into-view");
    requestAnimationFrame(() => {
      element.scrollIntoView({behavior: reducedMotion.matches ? "auto" : "smooth", block: keepFocus ? "nearest" : "start"});
      if (!keepFocus) element.querySelector("input:not([type=hidden]):not(:disabled), textarea")?.focus({preventScroll: true});
    });
  }

  function openChoiceForm() {
    return [...document.querySelectorAll("form[data-choice-keys]")].find(visible) || null;
  }

  function choiceKeys(event) {
    if (event.metaKey || event.ctrlKey || event.altKey) return false;
    const target = event.target;
    if (target.closest?.("textarea, select, input[type=text], [contenteditable], dialog")) return false;
    const form = openChoiceForm();
    if (!form) return false;
    if (/^[0-9]$/.test(event.key)) {
      const choice = event.key === "0"
        ? form.querySelector('input[name="delegated"]')
        : form.querySelectorAll('input[name="choice"]')[Number(event.key) - 1];
      if (!choice || choice.disabled) return false;
      choice.click();
      choice.focus({preventScroll: true});
      return true;
    }
    // Enter sends only from inside the question in focus (or with nothing focused), never from elsewhere.
    const inside = target === document.body || form.closest("[data-question]")?.contains(target);
    if (event.key === "Enter" && inside && !target.closest?.("button, a, summary")) {
      // Nothing picked, written or delegated yet: Enter accepts the agent's recommendation.
      const untouched = !form.querySelector('input[name="choice"]:checked, input[name="delegated"]:checked')
        && ![...form.querySelectorAll("textarea")].some(area => area.value.trim());
      const recommended = form.querySelector("[data-send-recommended]");
      (untouched && recommended ? recommended : form.querySelector("[data-send]"))?.click();
      return true;
    }
    return false;
  }

  function typing(target) {
    return Boolean(target.closest?.("textarea, select, input:not([type=radio]):not([type=checkbox]), [contenteditable], dialog"));
  }

  // J / K move between the items of a visible list[data-list-keys], O opens or closes one.
  function listKeys(event) {
    if (event.metaKey || event.ctrlKey || event.altKey || typing(event.target)) return false;
    const key = event.key.toLowerCase();
    if (!/^[a-z]$/.test(key)) return false;
    const list = [...document.querySelectorAll("[data-list-keys]")].find(visible);
    if (!list) return false;
    const toggles = [...list.querySelectorAll("[data-list-toggle]")];
    if (!toggles.length) return false;
    const index = toggles.findIndex(toggle => (toggle.closest("li") || toggle).contains(document.activeElement));
    if (!["j", "k", "o"].includes(key)) {
      // An item's own action by its letter: the item in focus, else the open one.
      const item = toggles[index]?.closest("li") || list.querySelector("details[open]")?.closest("li");
      const button = item?.querySelector(`[data-hotkey="${key}"]:not([disabled])`);
      if (!button) return false;
      button.click();
      return true;
    }
    if (key === "o") {
      const toggle = toggles[Math.max(index, 0)];
      toggle.click();
      toggle.focus({preventScroll: true});
      return true;
    }
    const next = toggles[index < 0 ? 0 : Math.min(Math.max(index + (key === "j" ? 1 : -1), 0), toggles.length - 1)];
    next.focus({preventScroll: true});
    (next.closest("li") || next).scrollIntoView({block: "nearest", behavior: reducedMotion.matches ? "auto" : "smooth"});
    return true;
  }

  // --- margin notes -----------------------------------------------------------------

  // Notes beside their line are out of the flow (the text keeps its rhythm), so two notes on
  // neighbouring lines would overlap: each starts no higher than the end of the one above.
  function layoutNotes(container) {
    if (!container) return;
    let floor = -Infinity;
    container.querySelectorAll("[data-sidenote]").forEach(note => {
      note.style.translate = "";
      if (getComputedStyle(note).position !== "absolute") return; // narrow screens: under the line, in the flow
      const box = note.getBoundingClientRect();
      const shift = Math.max(0, Math.ceil(floor - box.top));
      if (shift) note.style.translate = `0 ${shift}px`;
      floor = box.top + shift + box.height + 8;
    });
    // The last note may end below the document: keep what follows clear of it.
    const bottom = container.getBoundingClientRect().bottom;
    container.style.marginBottom = floor > bottom ? `${Math.ceil(floor - bottom)}px` : "";
  }

  // Notes load and grow by themselves (threads, replies), tabs open, windows resize.
  const noteObserver = new ResizeObserver(entries => {
    new Set(entries.map(entry => entry.target.closest("[data-sidenotes]"))).forEach(layoutNotes);
  });

  function watchNotes(container) {
    noteObserver.observe(container);
    container.querySelectorAll("[data-sidenote]").forEach(note => noteObserver.observe(note));
    layoutNotes(container);
  }

  // --- contents: where the reader is ---------------------------------------------------

  // The section being read is the last heading above the upper third of the window.
  function spy(list) {
    const links = [...list.querySelectorAll("[data-spy]")];
    if (!links.length || list._spy) return;
    list._spy = true;
    const update = () => {
      if (!list.isConnected) return window.removeEventListener("scroll", schedule);
      if (!visible(list)) return;
      const line = window.innerHeight / 3;
      let current = links[0];
      links.forEach(link => {
        const target = document.getElementById(link.dataset.spy);
        if (target && target.getBoundingClientRect().top <= line) current = link;
      });
      links.forEach(link => link.setAttribute("aria-current", String(link === current)));
    };
    let frame = 0;
    const schedule = () => { cancelAnimationFrame(frame); frame = requestAnimationFrame(update); };
    window.addEventListener("scroll", schedule, {passive: true});
    update();
  }

  // --- autosave -------------------------------------------------------------------

  function showSaved(form) {
    const tick = form.querySelector(".js-saved-tick");
    if (!tick) return;
    tick.classList.add("is-visible");
    clearTimeout(tick._timer);
    tick._timer = setTimeout(() => tick.classList.remove("is-visible"), 1400);
  }

  // --- diffs ------------------------------------------------------------------

  // Side by side only where it helps: changed lines on a wide screen. New or deleted
  // files, and phones, get one column.
  function diffFormat(container, text) {
    const wanted = container.dataset.format || "line-by-line";
    if (wanted !== "auto") return wanted;
    const files = (text.match(/^diff --git /gm) || []).length || 1;
    const wholeFiles = (text.match(/^(new|deleted) file mode /gm) || []).length;
    return container.clientWidth >= 900 && wholeFiles < files ? "side-by-side" : "line-by-line";
  }

  async function renderDiffs(containers) {
    if (!containers.length) return;
    await loadScript("/static/vendor/diff2html/diff2html-ui.min.js");
    containers.forEach(container => {
      // An attribute, not a property: a morph swap removes it and the diff is drawn again.
      if (container.hasAttribute("data-rendered")) return;
      container.setAttribute("data-rendered", "");
      const source = container.querySelector("template");
      const text = source ? source.content.textContent : "";
      const target = container.querySelector(".js-diff-target") || container;
      target.innerHTML = "";
      const ui = new Diff2HtmlUI(target, text, {
        drawFileList: container.dataset.fileList === "true" && (text.match(/^diff --git /gm) || []).length > 1,
        fileListToggle: true,
        fileListStartVisible: false,
        matching: "lines",
        outputFormat: diffFormat(container, text),
        colorScheme: "light", // its light variables are mapped to the theme in app.css
        highlight: true,
        synchronisedScroll: true,
        fileContentToggle: false,
        stickyFileHeaders: false,
      });
      ui.draw();
      ui.highlightCode();
      markCommentedLines(container);
      if (container.dataset.commentUrl) wireLineComments(container);
    });
  }

  function lineOf(cell) {
    const newLine = cell.querySelector(".line-num2")?.textContent.trim();
    const oldLine = cell.querySelector(".line-num1")?.textContent.trim();
    if (newLine) return {line: newLine, side: "new"};
    if (oldLine) return {line: oldLine, side: "old"};
    const text = cell.textContent.trim();
    return text ? {line: text, side: cell.closest(".d2h-file-side-diff:first-child") ? "old" : "new"} : null;
  }

  function fileOf(cell) {
    return cell.closest(".d2h-file-wrapper")?.querySelector(".d2h-file-name")?.textContent.trim();
  }

  function lineCells(container) {
    return container.querySelectorAll(".d2h-code-linenumber, .d2h-code-side-linenumber");
  }

  function markCommentedLines(container) {
    const commented = new Set((container.dataset.commented || "").split("|").filter(Boolean));
    lineCells(container).forEach(cell => {
      const where = lineOf(cell);
      if (!where) return;
      if (commented.has(`${fileOf(cell)}:${where.side}:${where.line}`)) cell.classList.add("has-comment");
      if (container.dataset.commentUrl) {
        cell.tabIndex = 0;
        cell.setAttribute("role", "button");
        cell.setAttribute("aria-label", `Comment on ${fileOf(cell)} line ${where.line} (${where.side})`);
      }
    });
  }

  function wireLineComments(container) {
    const open = cell => {
      const where = lineOf(cell);
      const file = fileOf(cell);
      if (!where || !file) return;
      const url = new URL(container.dataset.commentUrl, window.location.origin);
      url.searchParams.set("file", file);
      url.searchParams.set("line", where.line);
      url.searchParams.set("side", where.side);
      openDialog(url.pathname + url.search);
    };
    const cellOf = event => event.target.closest(".d2h-code-linenumber, .d2h-code-side-linenumber");
    container.addEventListener("click", event => { const cell = cellOf(event); if (cell) open(cell); });
    container.addEventListener("keydown", event => {
      const cell = cellOf(event);
      if (cell && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); open(cell); }
    });
  }

  async function openDialog(url) {
    await htmx.ajax("GET", url, {target: "#comment-dialog-body", swap: "innerHTML"});
    const dialog = document.getElementById("comment-dialog");
    dialog.showModal();
    dialog.querySelector("textarea")?.focus();
  }

  // The dialog is shown before its content loads: what loads into it measures its width
  // (a diff is drawn side by side only where there is room).
  async function openWide(url) {
    const dialog = document.getElementById("wide-dialog");
    const body = document.getElementById("wide-dialog-body");
    [...body.children].forEach(child => { child.hidden = true; }); // what it showed last time
    body.setAttribute("aria-busy", "true");
    dialog.showModal();
    try {
      await htmx.ajax("GET", url, {target: "#wide-dialog-body", swap: "innerHTML"});
    } finally {
      body.removeAttribute("aria-busy");
    }
    dialog.querySelector("[data-close-dialog]")?.focus();
  }

  // --- presence -----------------------------------------------------------------

  // A hidden tab has no event stream (htmx pauses it), so the server cannot tell it from a
  // closed one. The page says so itself: "hidden" when it goes to the background and again
  // while it stays there, "visible" when it is back, "left" when it is closed or goes elsewhere.
  const tabId = window.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  let presenceTimer = 0;

  function tellPresence(state) {
    const element = document.querySelector("[data-presence]");
    if (!element) return;
    const url = new URL(element.dataset.presence, window.location.origin);
    url.searchParams.set("tab", tabId);
    url.searchParams.set("state", state);
    navigator.sendBeacon?.(url.pathname + url.search); // a POST that survives the page going away
  }

  function watchPresence() {
    clearInterval(presenceTimer);
    const element = document.querySelector("[data-presence]");
    if (!element) return;
    if (!document.hidden) return tellPresence("visible");
    tellPresence("hidden");
    presenceTimer = setInterval(() => tellPresence("hidden"), (Number(element.dataset.presenceEvery) || 60) * 1000);
  }

  // --- code -------------------------------------------------------------------

  async function highlight(blocks) {
    if (!blocks.length) return;
    await loadScript("/static/vendor/highlight/highlight.min.js");
    blocks.forEach(block => hljs.highlightElement(block));
  }

  // --- times ------------------------------------------------------------------

  const timeFormat = new Intl.DateTimeFormat(document.documentElement.lang || undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });

  function localTime(element) {
    const date = new Date(element.getAttribute("datetime"));
    if (!Number.isNaN(date.getTime())) element.textContent = timeFormat.format(date);
  }

  // --- wiring -----------------------------------------------------------------

  function init(root) {
    const scope = root instanceof Element ? root : document;
    const all = selector => [
      ...(scope.matches?.(selector) ? [scope] : []),
      ...scope.querySelectorAll(selector),
    ];
    all("form.js-sortable").forEach(initSortable);
    renderMermaid(all("pre.js-mermaid:not([data-processed])"));
    renderDiffs(all(".js-diff"));
    all("time.js-localtime").forEach(localTime);
    highlight(all("pre code[class*='language-']:not([data-highlighted])"));
    all("[data-document-title]").forEach(element => { document.title = element.dataset.documentTitle; });
    all("[data-attention]").forEach(applyTabState);
    all("[data-scroll-into-view]").forEach(bringIntoView);
    all("[data-view-switch]").forEach(restoreView);
    all("[data-sidenotes]").forEach(watchNotes);
    all("[data-scroll-spy]").forEach(spy);
    showOnce();
    refocusMovedItem();
  }

  document.addEventListener("click", event => {
    const target = event.target;
    if (target.closest(".js-theme-toggle")) toggleTheme();
    const opener = target.closest("[data-open-dialog]");
    if (opener) {
      event.preventDefault();
      openDialog(opener.dataset.openDialog);
    }
    const wide = target.closest("[data-open-wide]");
    if (wide) {
      event.preventDefault();
      openWide(wide.dataset.openWide);
    }
    target.closest("[data-close-dialog]")?.closest("dialog")?.close();
    // Menus (details[data-menu]) close on a click outside (text size and theme can be tried in place).
    document.querySelectorAll("details[data-menu][open]").forEach(menu => {
      if (!menu.contains(target)) menu.open = false;
    });
    const modal = target.closest("[data-show-modal]");
    if (modal) document.getElementById(modal.dataset.showModal)?.showModal();
    const viewSwitch = target.closest("[data-view-switch]");
    if (viewSwitch) showView(viewSwitch.closest('[role="tabpanel"]'), viewSwitch.dataset.viewSwitch);
    const goto = target.closest("[data-goto-tab]");
    if (goto) {
      event.preventDefault();
      openTab(goto.dataset.gotoTab);
      const show = () => {
        if (goto.dataset.goto) requestAnimationFrame(() => reveal(document.querySelector(goto.dataset.goto)));
      };
      // The element may not be on the page (one step in focus at a time): load the view that shows it.
      if (goto.dataset.gotoLoad) {
        htmx.ajax("GET", goto.dataset.gotoLoad, {target: goto.dataset.gotoTarget, swap: "innerMorph"}).then(show);
      } else show();
    }
    const tabLink = target.closest("[data-open-tab]");
    if (tabLink) openTab(tabLink.dataset.openTab);
    const tab = target.closest('[role="tab"][data-slug]');
    if (tab) openTab(tab.dataset.slug);
    const stepLink = target.closest("[data-step-link]");
    if (stepLink) {
      event.preventDefault();
      openStep(stepLink.dataset.stepLink);
    }
    const carrier = target.closest("[data-carry-into]");
    if (carrier) carry(carrier);
    const sizer = target.closest("[data-text-size]");
    if (sizer) setTextSize(sizer.dataset.textSize);
    const mover = target.closest("[data-move]");
    if (mover) moveItem(mover.closest("[data-key]"), mover.dataset.move);
    const filler = target.closest("[data-fill-answer]");
    if (filler) {
      const form = filler.closest("form");
      form.querySelector("textarea").value = filler.dataset.value;
      form.dispatchEvent(new Event("change", {bubbles: true}));
    }
  });

  document.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      const menu = event.target.closest?.("details[data-menu][open]") || document.querySelector("details[data-menu][open]");
      if (menu) { menu.open = false; menu.querySelector("summary")?.focus(); return; }
    }
    const tab = event.target.closest?.('[role="tab"][data-slug]');
    if (tab && ["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) {
      event.preventDefault();
      if (event.key === "Home") openTab(tabs()[0].dataset.slug, {focus: true});
      else if (event.key === "End") openTab(tabs().at(-1).dataset.slug, {focus: true});
      else stepTab(event.key === "ArrowRight" ? 1 : -1, {focus: true});
      return;
    }
    if ((event.key === "[" || event.key === "]") && !event.metaKey && !event.ctrlKey && !event.altKey
        && !event.target.closest?.("textarea, select, input:not([type=radio]):not([type=checkbox]), [contenteditable], dialog")
        && tabs().length) {
      event.preventDefault();
      stepTab(event.key === "]" ? 1 : -1);
      return;
    }
    if (listKeys(event)) {
      event.preventDefault();
      return;
    }
    if (event.key === "?" && !typing(event.target)) {
      event.preventDefault();
      document.getElementById("shortcuts")?.showModal();
      return;
    }
    if (choiceKeys(event)) {
      event.preventDefault();
      return;
    }
    // ⌘/Ctrl + Enter in a question's text field sends the answer.
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
      const send = event.target.closest?.("form[data-choice-keys]")?.querySelector("[data-send]");
      if (send) {
        event.preventDefault();
        send.click();
        return;
      }
    }
    const handle = event.target.closest?.(".js-drag");
    if (handle && (event.key === "ArrowUp" || event.key === "ArrowDown")) {
      event.preventDefault();
      moveItem(handle.closest("[data-key]"), event.key === "ArrowUp" ? "up" : "down");
    }
    // ⌘/Ctrl + Enter sends the comment form.
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter" && event.target.closest?.("#comment-dialog form")) {
      event.preventDefault();
      event.target.closest("form").requestSubmit();
    }
  });

  // A morph would reset <details open> to the server's markup; keep what the viewer chose.
  document.addEventListener("htmx:before:morph:attr", event => {
    if (event.detail?.attrName === "open" && event.target.matches?.("details[data-keep-open]")) event.preventDefault();
  });

  document.addEventListener("htmx:after:request", event => {
    const form = event.target.closest?.("form[data-autosave]");
    const status = event.detail?.ctx?.response?.status;
    if (form && status && status < 400) showSaved(form);
  });

  // A saved comment (HX-Trigger: comment-saved) closes the dialog after a moment.
  document.addEventListener("comment-saved", () => {
    setTimeout(() => document.getElementById("comment-dialog")?.close(), 1200);
  });

  document.addEventListener("visibilitychange", watchPresence);
  window.addEventListener("pagehide", () => {
    clearInterval(presenceTimer);
    tellPresence("left");
  });

  // The OS switched light/dark and no manual theme is set: redraw the diagrams.
  darkQuery.addEventListener("change", () => {
    if (!document.documentElement.dataset.theme) redrawMermaid();
  });

  document.addEventListener("DOMContentLoaded", () => {
    setTimeout(() => document.documentElement.classList.add("is-live"), 1500);
    const wanted = location.hash.slice(1);
    if (wanted && document.querySelector(`[role="tab"][data-slug="${CSS.escape(wanted)}"]`)) openTab(wanted, {remember: false});
    const size = document.documentElement.dataset.textSize || "m";
    document.querySelectorAll("[data-text-size]").forEach(button => {
      button.setAttribute("aria-pressed", String(button.dataset.textSize === size));
    });
    htmx.onLoad(init);
    init(document);
    if (document.hidden) watchPresence(); // opened in the background: no stream yet
  });
})();

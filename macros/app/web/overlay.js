/* Macros: the in-game overlay */
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const S = SW.state;
  let collapsed = false, bannerTimer = null, cdShown = null;

  function set(el, t) { if (el && el.textContent !== t) el.textContent = t; }
  function hk(slot) { return (S.hotkeys && S.hotkeys[slot]) || (slot === "toggle" ? "⌃⌥P" : "⌃⌥Q"); }

  $("#rows").innerHTML = SW.MACHINES.map((m) => `<div class="mrow" data-m="${m.key}">${SW.FOOD_ART[m.food]}${[0, 1, 2, 3, 4].map((k) => `<div class="t" data-k="${k}"><span></span><i></i></div>`).join("")}</div>`).join("");

  // ----------------------------------------------------------- render
  function render() {
    const b = S.bot, ph = b.phase, st = S.status || {}, m = SW.macro();
    document.body.dataset.macro = m.key;
    document.body.dataset.theme = (S.settings && S.settings.theme) || "ocean";
    $("#ov").dataset.phase = ph;
    const live = ph === "running" || ph === "starting";
    let a, d = "";
    if (live && st.blocked) { a = "macOS is asking you something"; d = "Answer the dialog. It carries on once it's gone."; }
    else if (live) {
      a = st.activity || "Switching to Roblox";
      d = st.detail || "";
      if (st.wait_until && st.wait_until > SW.now()) d = `${d ? d + " " : ""}Next step in ${SW.hms(st.wait_until - SW.now())}.`;
    } else if (ph === "countdown") { a = "Hands off the mouse"; }
    else if (ph === "paused") {
      a = "Paused";
      const r = b.pause_reason || "";
      d = /mouse|keyboard|touch/i.test(r) ? "You touched the mouse or keyboard." : /from the app|hotkey/i.test(r) ? "" : r;
    } else if (ph === "stopping") a = "Stopping";
    else { a = "Stopped"; d = b.stop_reason || ""; }
    const aEl = $("#act-a");
    if (aEl.dataset.a !== a) {
      aEl.dataset.a = a;
      aEl.classList.add("out");
      clearTimeout(aEl._t);
      aEl._t = setTimeout(() => { aEl.textContent = a; aEl.classList.remove("out"); post(); }, 90);
    }
    set($("#act-d"), d);
    const ses = SW.session(), time = ses ? SW.hms(ses.run) : "";
    if (!$("#art")._k || $("#art")._k !== m.key) { $("#art")._k = m.key; $("#art").innerHTML = SW.MACRO_ART[m.key] || SW.LOGO; }
    set($("#name"), m.name);
    set($("#run"), time); set($("#slim-time"), time);
    set($("#slim-t"), { idle: "Stopped", countdown: "Starting", starting: "Starting", paused: "Paused", stopping: "Stopping" }[ph] || (st.blocked ? "Waiting for you" : m.name));
    // machines
    if (m.key === "sandwicher") {
      const ms = SW.machines();
      let open = 0;
      for (const g of SW.MACHINES) ms[g.key].forEach((o, i) => {
        const t = document.querySelector(`.mrow[data-m="${g.key}"] [data-k="${i}"]`);
        const cls = `t ${o.state}${o.target ? " target" : ""}`;
        if (t.className !== cls) t.className = cls;
        t.lastElementChild.style.transform = `scaleX(${o.state === "cooking" ? o.progress.toFixed(3) : 0})`;
        set(t.firstElementChild, { open: "Empty", loaded: "Start", unknown: "?" }[o.state] || SW.tiny(o.left));
        if (o.state === "open") open += 1;
      });
      const bal = st.balance, figs = !ses ? [] : [["Delivered", ses.delivered], ["Pulls", ses.pulls], ["Balance", bal == null ? "—" : SW.money(bal)]];
      figures(figs);
      const nf = SW.nextFree(ms), parts = [], held = SW.live() && SW.FOOD_NAME[S.status.holding];
      if (held) parts.push(`Holding ${held}`);
      if (open) parts.push(`${open} empty`);
      else if (nf) parts.push(`${nf.mk === "board" && !(SW.live() ? S.status : S.state).boards_positional ? "A board" : `${nf.one} ${nf.k + 1}`} done in ${SW.hms(nf.left)}`);
      set($("#facts"), parts.join(", "));
    } else {
      const f = SW.finds().slice(-1)[0];
      figures(!ses ? [] : [["Rolls", ses.rolls.toLocaleString()], ["Bought", ses.bought], ["A minute", ses.rolls > 4 ? (60 * ses.rolls / ses.run).toFixed(1) : "—"]]);
      set($("#facts"), f ? `Last buy: ${SW.troop(f)}, ${SW.clock(f.t)}` : "Nothing bought yet");
    }
    // the keys
    const bp = $("#b-pause"), cd = ph === "countdown" && b.countdown;
    bp.classList.toggle("main", ph === "paused" || !!cd);
    set($("#b-pause-t"), ph === "paused" ? "Resume" : cd ? `Cancel (${Math.max(0, Math.ceil(cd.end - SW.now()))})` : "Pause");
    bp.querySelector("kbd").style.display = cd ? "none" : "";
    bp.disabled = $("#b-stop").disabled = ph === "stopping" || ph === "idle";
    document.querySelectorAll("[data-hk]").forEach((k) => set(k, hk(k.dataset.hk)));
    const dr = $("#drain");
    if (cd && cdShown !== cd.end) {
      cdShown = cd.end;
      const left = Math.max(0.05, cd.end - SW.now()), total = cd.total || left;
      dr.style.transition = "none"; dr.style.transform = `scaleX(${1 - left / total})`;
      requestAnimationFrame(() => requestAnimationFrame(() => { dr.style.transition = `transform ${left}s linear`; dr.style.transform = "scaleX(1)"; }));
    } else if (!cd && cdShown) { cdShown = null; dr.style.transition = "none"; dr.style.transform = "scaleX(0)"; }
  }
  function figures(list) {
    const h = list.map(([l, v]) => `<div><span>${l}</span><b>${v}</b></div>`).join("");
    if ($("#figs")._h !== h) { $("#figs")._h = h; $("#figs").innerHTML = h; }
  }
  function banner(text, kind) {
    const el = $("#banner");
    el.textContent = text;
    el.className = `banner on ${kind === "error" ? "error" : ""}`;
    clearTimeout(bannerTimer);
    bannerTimer = setTimeout(() => { el.className = "banner"; post(); }, 6000);
    post();
  }

  // ----------------------------------------------------------- size
  let lastH = 0;
  function post() {
    // (no requestAnimationFrame: it never fires while the panel is hidden)
    setTimeout(() => {
      const h = $("#ov").offsetHeight;       // (whole points: the window takes this height)
      if (h && h !== lastH) { lastH = h; SW.post("overlaySize", { h }); }
    }, 0);
  }
  new ResizeObserver(post).observe($("#ov"));

  // ------------------------------------------------------- controls
  $("#b-pause").addEventListener("click", () => {
    const ph = S.bot.phase;
    if (ph === "paused") SW.post("resume");
    else if (ph === "countdown") SW.post("cancel");
    else SW.post("pause");
  });
  $("#b-stop").addEventListener("click", () => SW.post("stop"));
  function setCollapsed(on, save) {
    collapsed = on;
    $("#ov").classList.toggle("collapsed", on);
    if (save) SW.post("settings", { patch: { overlay: { collapsed: on } } });
    post();
  }
  $("#collapse").addEventListener("click", (e) => { e.stopPropagation(); setCollapsed(true, true); });
  $("#expand").addEventListener("click", (e) => { e.stopPropagation(); setCollapsed(false, true); });
  // drag by the title (or the slim bar)
  let drag = null;
  function startDrag(e) {
    if (e.target.closest("button")) return;
    drag = { x: e.screenX, y: e.screenY, moved: false };
    $("#ov").classList.add("dragging");
    e.currentTarget.setPointerCapture(e.pointerId);
  }
  function moveDrag(e) {
    if (!drag) return;
    const dx = e.screenX - drag.x, dy = e.screenY - drag.y;
    if (!dx && !dy) return;
    drag.x = e.screenX; drag.y = e.screenY; drag.moved = true;
    SW.post("overlayDrag", { dx, dy });
  }
  function endDrag() {
    if (!drag) return;
    if (drag.moved) SW.post("overlayDragEnd");
    drag = null;
    $("#ov").classList.remove("dragging");
  }
  for (const id of ["#head", "#slim"]) {
    $(id).addEventListener("pointerdown", startDrag);
    $(id).addEventListener("pointermove", moveDrag);
    $(id).addEventListener("pointerup", endDrag);
    $(id).addEventListener("pointercancel", endDrag);
  }
  $("#slim").addEventListener("dblclick", () => setCollapsed(false, true));

  // ------------------------------------------------------- messages
  SW.on("init", () => { setCollapsed(!!(S.settings && S.settings.overlay && S.settings.overlay.collapsed), false); render(); post(); });
  SW.on("any", (kind, data) => {
    if (kind === "toast") { if (data.kind === "warn" || data.kind === "error") banner(data.text, data.kind); return; }
    if (kind === "hover") { $("#ov").classList.toggle("hover", !!data.on); return; }
    if (["bot", "status", "state", "settings"].includes(kind)) render();
    if (kind === "bot") post();
  });
  setInterval(render, 1000);
  setInterval(() => { if (S.bot.phase === "countdown") render(); }, 200);
  SW.scene.start(document.getElementById("ov"), false);
  SW.post("ready");
})();

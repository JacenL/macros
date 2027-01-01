/* Macros: the main window */
(function () {
  "use strict";
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const S = SW.state;
  const PERM = {
    screen: { name: "Screen Recording", why: "To see the game." },
    accessibility: { name: "Accessibility", why: "To press keys and click in Roblox." },
    input: { name: "Input Monitoring", why: "To notice when you touch the mouse, and for the keys." },
  };
  const LIVE = ["starting", "running", "paused", "stopping"];
  let page = "dashboard";
  let askedPerm = false, greeted = false;
  let seenErrors = 0;

  // ================================================================ helpers
  function set(el, text) { if (el && el.textContent !== text) el.textContent = text; }
  function html(el, h) { if (el && el._h !== h) { el._h = h; el.innerHTML = h; return true; } return false; }
  function say(el, h, now) {             // the headline changes: the old one leaves, the new one arrives
    if (el._h === h) return;
    const first = el._h === undefined;
    el._h = h;
    clearTimeout(el._t);
    if (first || now) { el.classList.remove("out"); el.innerHTML = h; return; }
    el.classList.add("out");
    el._t = setTimeout(() => { el.innerHTML = el._h; el.classList.remove("out"); }, 90);
  }
  function hk(slot) { return (S.hotkeys && S.hotkeys[slot]) || (slot === "toggle" ? "⌃⌥P" : "⌃⌥Q"); }
  const n = (k, one, many) => `${k.toLocaleString()} ${k === 1 ? one : many || one + "s"}`;
  function machineName(m, k) {
    const one = { toaster: "toaster", pan: "pan", board: "cutting board" }[m] || m;
    return k == null ? `a ${one}` : `${one} ${k + 1}`;
  }
  const totalDelivered = (stats) => Object.values((stats && stats.delivered) || {}).reduce((a, b) => a + b, 0);
  const allStats = () => (SW.live() ? S.status.stats : S.state.stats) || {};
  const missingPerms = () => Object.keys(PERM).filter((k) => !S.perms[k]);
  const list = (a) => (a.length < 2 ? a.join("") : `${a.slice(0, -1).join(", ")} and ${a[a.length - 1]}`);

  function toast(text, kind) {
    const el = document.createElement("div");
    el.className = `toast ${kind || ""}`;
    el.textContent = text;
    $("#toasts").appendChild(el);
    const kill = () => { el.classList.add("out"); setTimeout(() => el.remove(), 200); };
    el.addEventListener("click", kill);
    setTimeout(kill, kind === "error" ? 9000 : kind === "warn" ? 6500 : 3200);
    while ($("#toasts").children.length > 3) $("#toasts").firstChild.remove();
  }
  let cfYes = null;
  function ask(title, text, yes, fn) {
    set($("#cf-title"), title); set($("#cf-text"), text); set($("#cf-yes"), yes);
    cfYes = fn; $("#confirm").classList.add("open");
  }

  // ================================================================== pages
  function go(p, section) {
    if (!["dashboard", "activity", "settings", "guide"].includes(p)) return;
    page = p;
    $$(".nav button").forEach((b) => b.classList.toggle("active", b.dataset.page === p));
    $$(".page").forEach((s) => s.classList.toggle("active", s.id === `page-${p}`));
    if (p === "activity") { seenErrors = 0; set($("#act-badge"), ""); scrollLogEnd(true); }
    if (section) { const el = document.getElementById(section); if (el) el.scrollIntoView(); }
  }

  // ================================================================= macros
  function renderMacros() {
    const cur = SW.macro(), ph = S.bot.phase, ses = SW.session();
    document.body.dataset.macro = cur.key;
    document.body.dataset.phase = ph;
    const all = S.macros || [];
    if (html($("#macros"), all.map((m) => `<button class="macro" role="radio" data-macro-key="${m.key}">${SW.MACRO_ART[m.key] || SW.LOGO}<span><b>${SW.esc(m.name)}</b><small></small></span></button>`).join(""))) $("#slab").style.transition = "none";
    $$(".macro").forEach((b) => {
      const m = all.find((x) => x.key === b.dataset.macroKey), on = m.key === cur.key;
      b.classList.toggle("on", on); b.setAttribute("aria-checked", on);
      const what = { running: "Running", starting: "Starting", countdown: "Starting", paused: "Paused", stopping: "Stopping" }[ph];
      set($("small", b), on && what ? (ses && ph === "running" ? `Running, ${SW.hms(ses.run)}` : what) : m.ready ? m.game : "Can't run yet");
    });
    $("#slab").style.transform = `translateY(${Math.max(0, all.findIndex((m) => m.key === cur.key)) * 54}px)`;
    requestAnimationFrame(() => { $("#slab").style.transition = ""; });
    $$("[data-macro-game]").forEach((el) => set(el, cur.game));
  }
  function chooseMacro(key) {
    const cur = SW.macro(), to = (S.macros || []).find((m) => m.key === key);
    if (!to || key === cur.key) return;
    if (S.bot.phase === "idle") { SW.post("macro", { key }); return; }
    ask(`Stop ${cur.name}?`, "Only one macro can run at a time.",
      `Stop and open ${to.name}`, () => SW.post("macro", { key, stop: true }));
  }

  // ====================================================== status and controls
  let cdShown = null;
  function board() {                      // the 15 machines in one line
    const ms = SW.machines(), c = SW.counts([].concat(...SW.MACHINES.map((m) => ms[m.key])));
    return { ms, open: c.open || 0, cooking: c.cooking || 0, loaded: c.loaded || 0, unknown: c.unknown || 0, next: SW.nextFree(ms) };
  }
  function renderHero() {
    const b = S.bot, ph = b.phase, st = S.status || {}, m = SW.macro(), miss = missingPerms(), sand = m.key === "sandwicher";
    const err = b.exit && (b.exit.error || (b.exit.code && !b.stop_reason));
    let title, sub = "", key = "Start";
    if (!m.ready && ph === "idle") {
      title = `${SW.esc(m.name)} can't run yet`; sub = `It's for <i>${SW.esc(m.game)}</i>, and it's still being made.`;
    } else if (ph === "idle") {
      const k = sand ? board() : {};
      if (miss.length) { title = "macOS needs your OK first"; sub = `${list(miss.map((p) => PERM[p].name))} ${miss.length > 1 ? "are" : "is"} still off.`; key = "Set up"; }
      else if (err || b.stop_reason) { title = `${SW.esc(m.name)} stopped`; sub = SW.esc((b.exit && b.exit.text) || b.stop_reason || ""); }
      else {
        title = k.open ? `${n(k.open, "machine")} ${k.open > 1 ? "are" : "is"} empty` : k.next && !k.unknown && !k.loaded ? `All cooking until ${SW.clock(k.next.ready_at)}` : "Ready to start";
        sub = S.robloxInstalled === false ? `Roblox isn't installed. <a href="#" data-action="open-roblox" style="color:inherit">Get it</a>`
          : !S.roblox.running ? `Roblox isn't open. <a href="#" data-action="${SW.mine().server_link ? "join" : "open-roblox"}" style="color:inherit">${SW.mine().server_link ? "Join your server" : "Open it"}</a>`
            : `${sand ? "Stand on your own plot" : "Stand at the Roll button"}, then press Start.`;
      }
    } else if (ph === "countdown") {
      title = "Hands off the mouse"; key = "";
      sub = b.countdown.action === "restart" ? "It crashed, and starts again by itself." : "Roblox is about to come to the front.";
    } else if (ph !== "paused" && ph !== "stopping" && st.blocked) {
      title = "macOS is asking you something"; key = "Pause";
      sub = `Answer the dialog over Roblox. ${SW.esc(m.name)} won't touch it, and carries on once it's gone.`;
    } else if (ph === "starting" || ph === "running") {
      title = SW.esc(st.activity || "Switching to Roblox"); key = "Pause";
      const w = st.wait_until && st.wait_until > SW.now() ? `Next step in ${SW.hms(st.wait_until - SW.now())}.` : "";
      sub = [SW.esc(st.detail || ""), w].filter(Boolean).join(" ");
    } else if (ph === "paused") {
      const r = b.pause_reason || "";
      title = "Paused"; key = "Resume";
      sub = /mouse|keyboard|touch/i.test(r) ? "You touched the mouse or keyboard." : /from the app|hotkey/i.test(r) ? "" : SW.esc(r);
    } else { title = "Stopping"; sub = "Letting go of the keys and saving."; key = "Stopping"; }
    say($("#hero-title"), title);
    say($("#hero-sub"), sub, ph === "running" || ph === "starting");
    // the keys
    const big = $("#big-btn"), cd = ph === "countdown" && b.countdown;
    big.hidden = !m.ready && ph === "idle";
    big.disabled = ph === "stopping";
    big.classList.toggle("main", ["idle", "countdown", "paused"].includes(ph));
    $("kbd", big).hidden = !!cd || key === "Set up" || ph === "stopping";
    if (!cd) set($("#big-t"), key);
    $("#big-i").setAttribute("d", { Start: "M2.500 1.200v9.600L11 6z", Resume: "M2.500 1.200v9.600L11 6z", Pause: "M2 1.500h2.800v9H2zM7.200 1.500H10v9H7.200z" }[cd ? "" : key] || "");
    $("#big-i").parentNode.toggleAttribute("hidden", !$("#big-i").getAttribute("d"));
    $$('[data-action^="test-"]').forEach((t) => { t.disabled = ph !== "idle"; });
    $("#stop-btn").hidden = !["starting", "running", "paused"].includes(ph);
    // the Start button empties while it counts down
    const d = $("#drain");
    if (cd && cdShown !== b.countdown.end) {
      cdShown = b.countdown.end;
      const left = Math.max(0.05, cd.end - SW.now()), total = cd.total || left;
      d.style.transition = "none"; d.style.transform = `scaleX(${1 - left / total})`;
      requestAnimationFrame(() => requestAnimationFrame(() => { d.style.transition = `transform ${left}s linear`; d.style.transform = "scaleX(1)"; }));
    } else if (!cd && cdShown) { cdShown = null; d.style.transition = "none"; d.style.transform = "scaleX(0)"; }
    tickCountdown();
    renderFigures();
  }
  function tickCountdown() {
    const b = S.bot;
    if (b.phase === "countdown" && b.countdown) set($("#big-t"), `Cancel (${Math.max(0, Math.ceil(b.countdown.end - SW.now()))})`);
  }
  let shown = {};
  function fig(label, value, more, key) {  // a figure that changed slides in
    const up = key && shown[key] !== undefined && shown[key] !== value;
    if (key) shown[key] = value;
    return `<div${key === "h" ? ' class="words"' : ""}><span>${label}</span><b${key ? "" : ' id="fig-run"'} class="${up ? "tick" : ""}">${value}</b><small>${more}</small></div>`;
  }
  function renderFigures() {
    const el = $("#figs");
    if (SW.macro().key !== "sandwicher") { show(el, armyFigures()); return; }
    const ses = SW.session(), all = allStats(), total = totalDelivered(all), pulls = all.pulls || 0, k = board();
    const num = (v) => v.toLocaleString(), per = (p, d) => (d ? `${(p / d).toFixed(1)} per food` : "");
    const out = [];
    if (ses) {
      const run = SW.hms(ses.run), bal = S.status && S.status.balance, held = SW.live() && SW.FOOD_NAME[S.status.holding], cb = SW.mine().collect_below;
      out.push([S.bot.phase === "idle" ? "Last run" : "Running", run, `since ${SW.clock(ses.started)}`],
        ["Delivered", num(ses.delivered), `${num(total)} in all`, "d"], ["Lever pulls", num(ses.pulls), per(ses.pulls, ses.delivered) || `${num(pulls)} in all`, "p"],
        ["Balance", SW.money(bal), bal == null ? "not read yet" : cb > 0 && cb < 1e100 ? `collects under ${SW.money(cb)}` : "", "b"],
        held ? ["Holding", held, k.open ? `${k.open} empty` : k.next ? `next done in ${SW.mins(k.next.left)}` : "", "h"] : nextFig(k));
    } else {
      shown = {};
      out.push(["Cooking", k.unknown === 15 ? "—" : `${k.cooking}<i> of 15</i>`, k.open ? `${k.open} empty` : k.unknown ? `${k.unknown} not read yet` : "none empty", "c"],
        ["Delivered", num(total), "in all", "d"], ["Lever pulls", num(pulls), "in all", "p"],
        ["Pulls per food", total ? (pulls / total).toFixed(1) : "—", "on average", "a"], nextFig(k));
    }
    show(el, out);
    if (k.next && $("#fig-next")) set($("#fig-next"), SW.hms(k.next.left));
  }
  function show(el, out) {
    const sig = JSON.stringify(out.map((o) => (o[3] ? o : o[0])));
    if (el._sig === sig) { set($("#fig-run"), out[0][1]); }
    else { el._sig = sig; el.innerHTML = out.map((o) => fig(...o)).join(""); }
  }
  function armyFigures() {
    const ses = SW.session(), all = allStats(), rolls = all.rolls || 0, num = (v) => v.toLocaleString();
    const got = Object.values(all.bought || {}).reduce((a, b) => a + b, 0), f = SW.finds().slice(-1)[0];
    const last = ["Last buy", f ? SW.esc(SW.troop(f)) : "—", f ? when(f.t) : "none yet", "h"];
    if (!ses) {
      shown = {};
      return [["Rolls", num(rolls), "in all", "r"], ["Bought", num(got), "in all", "g"], ["Rolls per buy", got ? (rolls / got).toFixed(1) : "—", "on average", "a"],
        ["Not read", num(all.unread || 0), rolls ? `${(100 * (all.unread || 0) / rolls).toFixed(1)}% of rolls` : "no rolls yet", "u"], last];
    }
    return [[S.bot.phase === "idle" ? "Last run" : "Running", SW.hms(ses.run), `since ${SW.clock(ses.started)}`],
      ["Rolls", num(ses.rolls), `${num(rolls)} in all`, "r"], ["Bought", num(ses.bought), `${num(got)} in all`, "g"],
      ["Rolls a minute", ses.rolls > 4 ? (60 * ses.rolls / ses.run).toFixed(1) : "—", ses.rolls > 4 ? "this run" : "after 5 rolls"], last];
  }
  const when = (t) => (new Date(t * 1000).toDateString() === new Date().toDateString() ? SW.clock(t) : new Date(t * 1000).toLocaleDateString([], { month: "short", day: "numeric" }));
  const who = (o) => (o.mk === "board" && !(SW.live() ? S.status : S.state).boards_positional ? "a board" : `${o.one.toLowerCase()} ${o.k + 1}`);
  const nextFig = (k) => (k.next ? ["Next one done", `<span id="fig-next" style="all:unset"></span>`, `${who(k.next)}, ${SW.clock(k.next.ready_at)}`, "n"] : ["Next one done", "—", "nothing is cooking", "n"]);

  // ================================================== Platooner: stands and troops
  function renderArmy() {
    if (SW.macro().key !== "platooner") return;
    const last = (S.status && S.status.last) || [], all = allStats(), box = $("#stands");
    const sig = JSON.stringify(last) + ((S.status && S.status.stats) || {}).rolls;
    if (box._sig !== sig) {
      box._sig = sig;
      const cells = [0, 1, 2].map((i) => last[i] || { name: "Not read", none: true });
      box.innerHTML = cells.map((c) => `<div class="stand${c.want ? " want" : c.none ? " none" : ""}">${c.want ? SW.TROOP_ART[c.want] : ""}<b>${SW.esc(c.name)}</b><span>${c.want ? "wanted" : c.none ? "" : "passed"}</span></div>`).join("");
    }
    $("#roll-sec").hidden = !last.length;
    set($("#roll-note"), `number ${(all.rolls || 0).toLocaleString()}`);
    html($("#troops"), Object.keys(SW.TROOPS).map((k) => {
      const count = (all.bought || {})[k] || 0, by = Object.entries((all.versions || {})[k] || {}).sort((a, b) => b[1] - a[1]);
      const plain = count - by.reduce((a, b) => a + b[1], 0);
      const text = by.length ? [...by.map(([v, c]) => `${c} ${v}`), ...(plain > 0 ? [`${plain} normal`] : [])].join(", ") : "";
      return `<div class="nx tr">${SW.TROOP_ART[k]}<span>${SW.TROOPS[k]}${text ? `<i>${SW.esc(text)}</i>` : ""}</span><b>${count.toLocaleString()}</b></div>`;
    }).join(""));
  }

  // ============================================================ the machines
  function buildBoard() {
    $("#board").innerHTML = SW.MACHINES.map((m) => `<div class="grp" data-m="${m.key}"><div class="gl">${SW.FOOD_ART[m.food]}<h3>${m.name}</h3><p>${SW.FOOD_NAME[m.food]}</p><p class="n"></p></div>
        <div class="tiles">${[0, 1, 2, 3, 4].map((k) => `<div class="tile" data-k="${k}" data-at="${m.key}${k}"><div class="k"><span>${k + 1}</span><i></i></div><b class="v"></b><div class="d"></div><div class="bar"><i></i></div></div>`).join("")}</div></div>`).join("");
  }
  function renderBoard() {
    if (SW.macro().key !== "sandwicher") return;
    const { ms, cooking, unknown } = board(), all = [];
    let routes = 0;
    for (const m of SW.MACHINES) {
      const done = ((allStats().delivered || {})[m.food] || 0);
      set($(`#board [data-m="${m.key}"] .n`), done ? `${done.toLocaleString()} delivered` : "");
      ms[m.key].forEach((o, i) => {
        const r = $(`#board [data-m="${m.key}"] [data-k="${i}"]`), cook = o.state === "cooking";
        const was = r._s; r._s = o.state;
        const cls = `tile ${o.state}${o.target ? " target" : ""}${r.classList.contains("same") ? " same" : ""}${cook && o.left < 300 ? " soon" : ""}${cook && was && was !== "cooking" ? " fresh" : r.classList.contains("fresh") && cook ? " fresh" : ""}`;
        if (r.className !== cls) r.className = cls;
        set($(".k i", r), cook ? `${Math.floor(o.progress * 100)}%` : "");
        set($(".v", r), cook ? SW.hms(o.left) : { open: "Empty", loaded: "Not started", unknown: "Not read" }[o.state]);
        html($(".d", r), o.target ? "on its way" : cook ? `<em>done </em>${SW.clock(o.ready_at)}` : { open: "ready for food", loaded: "has food in it", unknown: "" }[o.state]);
        $(".bar i", r).style.transform = `scaleX(${cook ? o.progress.toFixed(3) : 0})`;
        r.title = cook ? `${m.one} ${i + 1}: started ${SW.clock(o.ready_at - SW.COOK[m.key])}, done ${SW.clock(o.ready_at)}${o.route ? ". Walk learned." : ""}` : "";
        if (o.route) routes += 1;
        if (cook) all.push(Object.assign({ one: m.one, mk: m.key, food: m.food }, o));
      });
    }
    const at = S.state && S.state.saved_at, parts = [];
    if (unknown === 15) parts.push("Sandwicher reads the timers when it starts");
    else {
      parts.push(`${cooking} of 15 cooking`);
      if (!SW.live() && at) parts.push(`last read ${SW.clock(at)}`);
      if (routes) parts.push(`${routes} walks learned`);
    }
    set($("#below"), parts.join(", "));
    all.sort((a, b) => a.left - b.left);
    const nx = all.slice(0, 6), box = $("#next"), sig = nx.map((o) => o.mk + o.k + Math.round(o.ready_at)).join();
    if (box._sig !== sig) {
      box._sig = sig;
      box.innerHTML = nx.map((o) => { const w = who(o); return `<div class="nx" data-at="${o.mk}${o.k}">${SW.FOOD_ART[o.food]}<span>${w[0].toUpperCase() + w.slice(1)}</span><b></b><time>${SW.clock(o.ready_at)}</time></div>`; }).join("") || `<p class="empty">Nothing is cooking.</p>`;
    }
    $$(".nx b", box).forEach((el, i) => set(el, SW.hms(nx[i].left)));
  }

  // ================================================================ activity
  function eventText(e) {
    const food = SW.FOOD_NAME[e.food] || "Food", why = e.text || "";
    switch (e.kind) {
      case "delivered": return [`${food} into ${machineName(e.machine, e.k)}`, e.ready_at ? `done at ${SW.clock(e.ready_at)}` : ""];
      case "rolled": return [`Got ${food}`, `after ${n(e.pulls, "pull")}`];
      case "started": return [`Started ${machineName(e.machine, e.k)}`, "it already had food in it"];
      case "collected": return ["Collected money", `${SW.money(e.before)} to ${SW.money(e.after)}`];
      case "trashed": return ["Threw the food away", why];
      case "bought": return [`Bought ${SW.troop(e)}`, ""];
      case "missed": return [`Couldn't buy ${SW.troop(e)}`, "", "bad"];
      case "recover": return [SW.macro().key === "platooner" ? "Lost its way" : "Lost its place, starting over from home", why];
      case "rejoin": return [`Rejoined ${e.public ? "a public server" : "your private server"}`, ""];
      case "crash": return ["Quit by itself", why, "bad"];
      case "error": return [why || "Error", "", "bad"];
      case "paused": return ["Paused", /mouse|keyboard/i.test(why) ? "mouse or keyboard" : /from the app|hotkey/i.test(why) ? "" : why];
      case "resumed": return ["Resumed", ""];
      default: return [why || e.kind, ""];
    }
  }
  const GLYPH = { session: "M6 4v10l8-5z", resumed: "M6 4v10l8-5z", paused: "M6 4.500v9M12 4.500v9", collected: "M9 3v12M12 5.500C9.500 3.800 6 5 6.200 7c.3 2.400 5.800 1.700 5.800 4.300 0 2-3.500 2.800-6 1",
    recover: "M14 9a5 5 0 1 1-1.500-3.600M14 3v3h-3", rejoin: "M14 9a5 5 0 1 1-1.500-3.600M14 3v3h-3", error: "M9 4v6M9 13.500v.1", missed: "M9 4v6M9 13.500v.1", crash: "M9 4v6M9 13.500v.1", other: "M5 9h8" };
  function eventRow(e, fresh) {
    const [text, more, cls] = eventText(e);
    const day = new Date(e.t * 1000), today = day.toDateString() === new Date().toDateString();
    return `<div class="ev ${cls || ""}${fresh ? " new" : ""}">${SW.FOOD_ART[e.food] || (e.kind === "bought" && SW.TROOP_ART[e.troop]) || `<svg class="gy" viewBox="0 0 18 18"><path d="${GLYPH[e.kind] || GLYPH.other}"/></svg>`}<span>${SW.esc(text)}${more ? `<i>, ${SW.esc(more)}</i>` : ""}</span><time title="${SW.esc(day.toLocaleString())}">${today ? SW.clock(e.t) : day.toLocaleDateString([], { month: "short", day: "numeric" })}</time></div>`;
  }
  const LISTS = [["#dash-tl", 6], ["#full-tl", 300]];
  function renderTimeline() {
    const items = S.timeline.slice().reverse();
    for (const [id, max] of LISTS) $(id).innerHTML = items.length ? items.slice(0, max).map((e) => eventRow(e)).join("") : `<p class="empty">Nothing since Macros was opened.</p>`;
  }
  function addTimeline(e) {
    if (e.kind === "delivered" || e.kind === "bought") SW.scene.cheer();
    for (const [id, max] of LISTS) {
      const box = $(id);
      if ($(".empty", box)) box.innerHTML = "";
      box.insertAdjacentHTML("afterbegin", eventRow(e, true));
      while (box.children.length > max) box.lastElementChild.remove();
    }
    if ((e.kind === "error" || e.kind === "crash") && page !== "activity") { seenErrors += 1; set($("#act-badge"), String(seenErrors)); }
  }

  let logLvl = "all", logQ = "";
  function logMatch(e) {
    if (logLvl === "problems" && !["warning", "error"].includes(e.lvl)) return false;
    if (logLvl === "important" && (e.lvl === "debug" || e.lvl === "plain")) return false;
    return !logQ || `${e.msg} ${e.src}`.toLowerCase().includes(logQ);
  }
  const logRow = (e) => `<div class="logline ${e.lvl}"><span class="lt">${SW.esc(e.t || "")}</span><span class="ls">${SW.esc(e.src || "")}</span><span class="lm">${SW.esc(e.msg)}</span></div>`;
  const nearBottom = (el) => el.scrollHeight - el.scrollTop - el.clientHeight < 60;
  function scrollLogEnd(force) { const el = $("#logbox"); if (force || nearBottom(el)) el.scrollTop = el.scrollHeight; }
  function renderLogs() {
    const rows = S.logs.filter(logMatch).slice(-1500);
    $("#logbox").innerHTML = rows.length ? rows.map(logRow).join("") : `<p class="empty">${logQ || logLvl !== "all" ? "No lines match." : "Empty until a macro runs."}</p>`;
    scrollLogEnd(true);
  }
  function addLogs(lines) {
    const box = $("#logbox"), stick = nearBottom(box), rows = lines.filter(logMatch);
    if (!rows.length) return;
    if ($(".empty", box)) box.innerHTML = "";
    box.insertAdjacentHTML("beforeend", rows.map(logRow).join(""));
    while (box.children.length > 1500) box.firstElementChild.remove();
    if (stick) box.scrollTop = box.scrollHeight;
  }

  // ========================================================= what needs doing
  function notice(title, text, btn) { return `<div class="notice"><div><b>${title}</b><p>${text}</p></div>${btn || ""}</div>`; }
  function renderNotices() {
    const out = [], b = S.bot, sand = SW.macro().key === "sandwicher";
    if (SW.macro().ready && b.phase === "idle" && !missingPerms().length) {
      if (b.exit && b.exit.error) out.push(notice("Not sure why it stopped?", "The last lines of the log usually say.", `<button class="key" data-action="see-log">Show the log</button>`));
      if (!S.tapOk) out.push(notice("The keys don't work yet", "macOS hasn't given Macros Input Monitoring. Relaunching usually does it.", `<button class="key" data-action="relaunch">Relaunch</button>`));
      if (sand && !SW.mine().server_link) out.push(notice("No private server link", "After a disconnect, Sandwicher would join a public server.", `<button class="key" data-goto="settings">Add it</button>`));
      if (sand && S.screen && S.screen.ok === false) out.push(notice("This screen has a different shape", "Sandwicher was measured on a 14-inch MacBook Pro. It may miss things here, so try a test run first.", `<button class="key" data-action="test-once">Test run</button>`));
    }
    html($("#notices"), out[0] || "");        // one at a time, the most pressing first
  }
  function renderChecks() {
    const miss = missingPerms();
    const row = (k) => `<div class="need"><b>${PERM[k].name}</b><p>${PERM[k].why}</p>${S.perms[k] ? `<span class="yes">On</span>` : `<button class="key${k === miss[0] ? " main" : ""}" data-perm="${k}">Allow</button>`}</div>`;
    html($("#setup-perms"), Object.keys(PERM).map(row).join(""));
    html($("#perm-checks"), Object.keys(PERM).map((k) => `<div class="opt"><div><b>${PERM[k].name}</b><p>${PERM[k].why}</p></div>${S.perms[k] ? `<span class="muted">On</span>` : `<button class="key" data-perm-open="${k}">Open System Settings</button>`}</div>`).join(""));
    $("#relaunch-note").hidden = !(askedPerm && miss.length);
    set($("#set-badge"), miss.length ? String(miss.length) : "");
    html($("#setup-roblox"), S.robloxInstalled === false ? `<div class="need"><b>Roblox isn't installed</b><p></p><button class="key" data-action="open-roblox">Get it</button></div>`
      : S.roblox.running ? `<div class="need"><b>Roblox is open</b><p></p><span class="yes">Yes</span></div>`
        : `<div class="need"><b>Roblox isn't open</b><p></p><button class="key" data-action="${SW.mine().server_link ? "join" : "open-roblox"}">Open it</button></div>`);
    renderNotices();
  }
  function renderHealth() {
    const h = S.health || {}, parts = [];
    if (h.bot_mb != null) parts.push(`${h.bot_mb} MB used`);
    if (h.free_pct != null) parts.push(`${h.free_pct}% of the Mac free`);
    $("#mem-opt").hidden = !parts.length;
    set($("#mem-line"), parts.join(", "));
  }

  // ================================================================ settings
  const getSetting = (path) => path.split(".").reduce((o, k) => (o ? o[k] : undefined), S.settings);
  function saveSetting(path, v) {
    const [a, b] = path.split(".");
    SW.post("settings", { patch: b ? { [a]: { [b]: v } } : { [a]: v } });
  }
  const THEMES = {            // the name, and what it answers to
    ocean: ["Ocean", "Click to splash."], beach: ["Beach", "Click the sand to leave a footprint."], blossom: ["Sakura", "The petals make way for you. Click to shake the branch."], forest: ["Forest", "The fireflies come to your pointer."],
    midnight: ["Midnight", "Click to place stars of your own."], graphite: ["Graphite", "The lines bend round your pointer. Click to send a wave."], kanji: ["Kanji", "It says: fall seven times, get up eight. Click to drop ink."], samurai: ["Samurai", "A click is a cut."],
    crane: ["Crane", "Click to let feathers go."], koi: ["Koi", "The koi follow you. Click to feed them."], fuji: ["Fuji", "Click to send up birds."], china: ["China", "Click to let a lantern go."],
    korea: ["Korea", "Click for a flurry of snow."], sashiko: ["Sashiko", "The stitches light up under your pointer. Click to run a wave through the cloth."], frieren: ["Frieren", "Click the sky for the shield, the field for flowers. The butterflies follow you. Leave the chest alone."], overlook: ["Overlook", "The drone follows you. Click to take a photo."],
  };
  function renderSettings() {
    if (!S.settings) return;
    const theme = S.settings.theme || "ocean";
    if (document.body.dataset.theme !== theme) document.body.dataset.theme = theme;
    html($("#themes"), Object.entries(THEMES).map(([k, name]) => `<button class="theme" role="radio" data-theme="${k}"><i></i>${name[0]}</button>`).join(""));
    $$(".theme").forEach((b) => { const on = b.dataset.theme === theme; b.classList.toggle("on", on); b.setAttribute("aria-checked", on); });
    set($("#theme-tip"), (THEMES[theme] || THEMES.ocean)[1]);
    $$("#look .key").forEach((b) => b.classList.toggle("active", b.dataset.look === (S.settings.look || "auto")));
    $$("[data-set]").forEach((b) => { const on = !!getSetting(b.dataset.set); b.classList.toggle("on", on); b.setAttribute("role", "switch"); b.setAttribute("aria-checked", on); });
    $("#cd-range").value = S.settings.countdown_s;
    set($("#cd-val"), `${S.settings.countdown_s} s`);
    $$("[data-link]").forEach((i) => { if (document.activeElement !== i) i.value = SW.mine().server_link || ""; });
    $$("#collect-seg button").forEach((b) => b.classList.toggle("active", Number(b.dataset.v) === SW.mine().collect_below));
    set($("#key-state"), S.settings.rescue.has_key ? "Your key is saved." : "");
    $("#clear-key").hidden = !S.settings.rescue.has_key;
    $$("[data-hk-rec]").forEach((b) => { if (!b.classList.contains("rec")) set(b, hk(b.dataset.hkRec)); });
    $$("[data-hk]").forEach((k) => set(k, hk(k.dataset.hk)));
    set($("#data-dir"), S.dataDir || "");
    set($("#g-data-dir"), S.dataDir || "your Library folder.");
    set($("#g-version"), S.version || "");
    $("#sample").hidden = !S.sample;
  }
  function saveLink(v) {
    v = (v || "").trim();
    if (v && !/^https:\/\/(www\.)?roblox\.com\/share\?/.test(v)) { toast("That isn't a Roblox share link. It should start with https://www.roblox.com/share", "warn"); return false; }
    SW.post("settings", { patch: SW.minePatch({ server_link: v }) });
    toast(v ? "Link saved" : "Link removed");
    return true;
  }
  let rec = null;                         // the hotkey being recorded
  function startRec(btn) {
    stopRec();
    rec = btn.dataset.hkRec;
    btn.classList.add("rec"); btn.textContent = "Press keys";
    set($(`#hk-err-${rec}`), "");
    SW.post("recording", { on: true });
  }
  function stopRec() {
    if (!rec) return;
    const b = $(`[data-hk-rec="${rec}"]`);
    b.classList.remove("rec"); b.textContent = hk(rec);
    rec = null;
    SW.post("recording", { on: false });
  }
  window.addEventListener("keydown", (e) => {
    if (rec) {
      e.preventDefault(); e.stopPropagation();
      if (["Shift", "Control", "Alt", "Meta", "CapsLock", "Fn"].includes(e.key)) return;
      if (e.code === "Escape") { stopRec(); return; }
      const mods = [];
      if (e.ctrlKey) mods.push("ctrl"); if (e.altKey) mods.push("alt"); if (e.shiftKey) mods.push("shift"); if (e.metaKey) mods.push("cmd");
      SW.post("hotkey", { slot: rec, code: e.code, mods });
      return;
    }
    if (e.key === "Escape") $("#confirm").classList.remove("open");
  }, true);

  // =================================================================== guide
  function buildGuide() {
    $("#toc").innerHTML = $$(".text section").map((s) => `<a href="#" data-sec="${s.id}"${s.dataset.for ? ` data-for="${s.dataset.for}"` : ""}>${s.dataset.title}</a>`).join("");
    const pg = $("#page-guide");
    const mark = () => {
      let on = null;
      for (const s of $$(".text section")) if (s.offsetParent && (!on || s.offsetTop - pg.scrollTop < 120)) on = s.id;
      $$("#toc a").forEach((a) => a.classList.toggle("active", a.dataset.sec === on));
    };
    pg.addEventListener("scroll", mark, { passive: true });
    mark();
  }

  // =================================================================== setup
  let step = 0;
  const STEPS = 3;
  function openSetup(at) { $("#setup").classList.add("open"); showStep(at || 0); }
  function showStep(k) {
    step = k;
    $$(".step").forEach((s) => s.classList.toggle("active", Number(s.dataset.step) === k));
    set($("#setup-n"), `${k + 1} of ${STEPS}`);
    $("#setup-back").hidden = k === 0;
    $("#setup-next").classList.toggle("main", k > 0 || !missingPerms().length);
    set($("#setup-next"), k === STEPS - 1 ? "Done" : k === 0 && missingPerms().length ? "Later" : "Next");
  }

  // ================================================================= actions
  const ACT = {
    setup: () => openSetup(0),
    "test-once": () => { SW.post("start", { mode: "once" }); go("dashboard"); },
    "test-dry": () => { SW.post("start", { mode: "dry" }); go("dashboard"); },
    stop: () => SW.post("stop"),
    "open-roblox": () => SW.post("roblox", { action: "open" }),
    join: () => SW.post("roblox", { action: "join" }),
    "open-data": () => SW.post("open", { what: "data" }),
    "open-log": () => SW.post("open", { what: "log" }),
    "see-log": () => { go("activity"); showTab("log"); },
    "copy-log": () => { SW.post("copy", { text: S.logs.filter(logMatch).map((e) => `${e.t} ${e.lvl} ${e.src}: ${e.msg}`).join("\n") }); toast("Copied"); },
    "clear-log": () => { S.logs = []; renderLogs(); },
    "overlay-reset": () => { SW.post("overlayReset"); toast("It's back at the right edge"); },
    "save-key": () => {
      const v = $("#api-key").value.trim();
      if (!v) { toast("Paste your Anthropic key first", "warn"); return; }
      SW.post("settings", { patch: { rescue: { api_key: v } } });
      $("#api-key").value = ""; toast("Key saved");
    },
    "clear-key": () => { SW.post("settings", { patch: { rescue: { api_key: "", enabled: false } } }); toast("Key removed"); },
    "reset-routes": () => ask("Forget the learned walks?", "Sandwicher also forgets its camera settings. It takes a while to learn them all again.", "Forget them", () => SW.post("reset", { what: "routes" })),
    "reset-timers": () => ask("Forget the timers?", "Sandwicher reads all 15 machines again at the next start.", "Forget them", () => SW.post("reset", { what: "timers" })),
    relaunch: () => SW.post("relaunch"),
    "confirm-yes": () => { $("#confirm").classList.remove("open"); const f = cfYes; cfYes = null; if (f) f(); },
    "confirm-no": () => { $("#confirm").classList.remove("open"); cfYes = null; },
  };
  function showTab(t) {
    $$("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === t));
    $("#tab-timeline").hidden = t !== "timeline"; $("#tab-log").hidden = t !== "log";
    if (t === "log") scrollLogEnd(true);
  }
  function wire() {
    const on = (sel, fn) => ({ sel, fn });
    const CLICKS = [
      on(".nav button", (b) => go(b.dataset.page)),
      on("[data-macro-key]", (b) => chooseMacro(b.dataset.macroKey)),
      on("[data-goto]", (b) => go(b.dataset.goto)),
      on("[data-sec]", (b) => document.getElementById(b.dataset.sec).scrollIntoView({ behavior: "smooth" })),
      on("[data-save-link]", (b) => saveLink($(`#${b.dataset.saveLink}`).value)),
      on("[data-set]", (b) => {
        const path = b.dataset.set, v = !getSetting(path);
        b.classList.toggle("on", v);
        if (path === "rescue.enabled" && v && !S.settings.rescue.has_key) toast("It needs your Anthropic key, below", "warn");
        saveSetting(path, v);
      }),
      on(".theme", (b) => { const r = $("i", b).getBoundingClientRect(); SW.scene.change(b.dataset.theme, r.left + r.width / 2, r.top + r.height / 2); saveSetting("theme", b.dataset.theme); }),
      on("[data-look]", (b) => saveSetting("look", b.dataset.look)),
      on("[data-hk-rec]", (b) => (rec === b.dataset.hkRec ? stopRec() : startRec(b))),
      on("[data-perm]", (b) => { askedPerm = true; SW.post("perm", { action: "request", which: b.dataset.perm }); renderChecks(); }),
      on("[data-perm-open]", (b) => SW.post("perm", { action: "open", which: b.dataset.permOpen })),
      on("#collect-seg button", (b) => { SW.post("settings", { patch: SW.minePatch({ collect_below: Number(b.dataset.v) }) }); $$("#collect-seg button").forEach((x) => x.classList.toggle("active", x === b)); }),
      on("#log-lvl button", (b) => { logLvl = b.dataset.l; $$("#log-lvl button").forEach((x) => x.classList.toggle("active", x === b)); renderLogs(); }),
      on("#tabs button", (b) => showTab(b.dataset.tab)),
      on("[data-action]", (b) => ACT[b.dataset.action]()),
    ];
    document.addEventListener("click", (e) => {
      if (e.target.closest("a")) e.preventDefault();
      for (const c of CLICKS) { const el = e.target.closest(c.sel); if (el) { c.fn(el); return; } }
    });
    document.addEventListener("pointerover", (e) => {
      const m = e.target.closest && e.target.closest("[data-at]"), key = m ? m.dataset.at : "";
      $$("[data-at]").forEach((el) => el.classList.toggle("same", !!key && el.dataset.at === key));
    }, { passive: true });
    document.addEventListener("pointermove", (e) => {            // the light on a glass button follows the pointer
      const k = e.target.closest && e.target.closest(".key");
      if (!k) return;
      const r = k.getBoundingClientRect();
      k.style.setProperty("--mx", `${e.clientX - r.left}px`); k.style.setProperty("--my", `${e.clientY - r.top}px`);
    }, { passive: true });
    $("#big-btn").addEventListener("click", () => (S.bot.phase === "idle" && missingPerms().length ? openSetup(0) : SW.post("toggle")));
    $("#cd-range").addEventListener("input", (e) => set($("#cd-val"), `${e.target.value} s`));
    $("#cd-range").addEventListener("change", (e) => saveSetting("countdown_s", Number(e.target.value)));
    $("#log-q").addEventListener("input", (e) => { logQ = e.target.value.trim().toLowerCase(); renderLogs(); });
    $$("[data-link]").forEach((i) => i.addEventListener("keydown", (e) => { if (e.key === "Enter") saveLink(i.value); }));
    $("#setup-next").addEventListener("click", () => {
      if (step === 1 && $("#setup-link").value.trim() !== (SW.mine().server_link || "") && !saveLink($("#setup-link").value)) return;
      if (step < STEPS - 1) { showStep(step + 1); return; }
      $("#setup").classList.remove("open"); SW.post("onboarded"); go("dashboard");
    });
    $("#setup-back").addEventListener("click", () => showStep(Math.max(0, step - 1)));
  }

  // ================================================================ messages
  function render() { renderMacros(); renderHero(); renderBoard(); renderArmy(); }
  SW.scene.start($("#app"), true);
  SW.on("init", () => {
    cdShown = null; shown = {}; $("#figs")._sig = null; $("#next")._sig = $("#stands")._sig = null;
    render(); renderSettings(); renderChecks(); renderHealth(); renderTimeline(); renderLogs();
    seenErrors = 0; set($("#act-badge"), "");
    go(page);
    $("#app").classList.add("ready");
    if (S.settings && !S.settings.onboarded && !greeted) { greeted = true; setTimeout(() => openSetup(0), 350); }
  });
  SW.on("bot", () => { render(); renderNotices(); });
  SW.on("status", render);
  SW.on("state", render);
  SW.on("perms", () => { renderChecks(); renderHero(); if (step === 0) showStep(0); });
  SW.on("roblox", () => { renderChecks(); renderHero(); });
  SW.on("tap", renderChecks);
  SW.on("health", renderHealth);
  SW.on("settings", () => { renderSettings(); renderChecks(); renderHero(); });
  SW.on("timeline", addTimeline);
  SW.on("logs", addLogs);
  SW.on("toast", (d) => toast(d.text, d.kind));
  SW.on("askMacro", (d) => chooseMacro(d.key));
  SW.on("needSetup", () => openSetup(0));
  SW.on("show", (d) => (d.page === "about" ? go("guide", "g-about") : go(d.page)));
  SW.on("hotkeyResult", (d) => {
    const b = $(`[data-hk-rec="${d.slot}"]`);
    if (!b) return;
    if (d.error) {
      set($(`#hk-err-${d.slot}`), d.error);
      b.classList.remove("shake"); void b.offsetWidth; b.classList.add("shake");
      return;                                     // keep recording: try another
    }
    set($(`#hk-err-${d.slot}`), "");
    rec = null;
    b.classList.remove("rec");
    SW.post("recording", { on: false });
    b.textContent = hk(d.slot);
  });

  buildBoard();
  buildGuide();
  wire();
  setInterval(render, 1000);
  setInterval(tickCountdown, 200);
  SW.post("ready");
})();

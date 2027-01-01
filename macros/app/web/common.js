/* Shared by the main window and the in-game overlay: the bridge to the app,
   formatting, drawings and the machine model. */
(function () {
  "use strict";
  window.addEventListener("error", (e) => {
    try { window.webkit.messageHandlers.sw.postMessage(JSON.stringify({ type: "jsError", msg: String(e.message), src: String(e.filename || "").split("/").pop(), line: e.lineno, col: e.colno })); } catch (_) { /* plain browser */ }
  });

  const SW = (window.SW = {
    state: {
      settings: null, perms: {}, roblox: {}, bot: { phase: "idle" }, status: {}, state: {},
      logs: [], timeline: [], hotkeys: {}, foods: {}, screen: {}, hover: false,
    },
    handlers: {},
    // Python -> page
    recv(msg) {
      const { kind, data } = msg;
      const st = SW.state;
      switch (kind) {
        case "init": Object.assign(st, data); break;
        case "bot": st.bot = data; break;
        case "status": st.status = data || {}; break;
        case "state": st.state = data || {}; break;
        case "perms": st.perms = data; break;
        case "roblox": st.roblox = data; break;
        case "settings": st.settings = data.settings; st.hotkeys = data.hotkeys; break;
        case "logs": st.logs.push(...data); if (st.logs.length > 3000) st.logs.splice(0, st.logs.length - 3000); break;
        case "timeline": st.timeline.push(data); if (st.timeline.length > 300) st.timeline.shift(); break;
        case "hover": st.hover = data.on; break;
        case "tap": st.tapOk = data.ok; break;
        case "health": st.health = data; break;
      }
      const h = SW.handlers[kind];
      if (h) h(data);
      if (SW.handlers.any) SW.handlers.any(kind, data);
    },
    // page -> Python
    post(type, extra) {
      const m = Object.assign({ type }, extra || {});
      try { window.webkit.messageHandlers.sw.postMessage(JSON.stringify(m)); }
      catch (e) { console.log("post", m); }
    },
    on(kind, fn) { SW.handlers[kind] = fn; },
  });

  // ------------------------------------------------------------ time
  // the bot, the app and this page share the Mac's clock: no correction. One taken
  // from a message delivered late (a hidden window runs scripts late) put every
  // countdown behind the game's timers
  SW.now = () => Date.now() / 1000;
  SW.pad = (n) => String(n).padStart(2, "0");
  SW.hms = (s) => {
    s = Math.max(0, Math.floor(s));
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
    return h ? `${h}:${SW.pad(m)}:${SW.pad(x)}` : `${m}:${SW.pad(x)}`;
  };
  SW.mins = (s) => {           // in a sentence: 42 min, 1 h 5 min, under a minute
    const m = Math.ceil(Math.max(0, s) / 60);
    if (s < 60) return "under a minute";
    return m < 60 ? `${m} min` : m % 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m / 60} h`;
  };
  SW.tiny = (s) => {           // for 30px tiles: 42m, 1h5, 9s
    s = Math.max(0, Math.round(s));
    if (s < 60) return `${s}s`;
    const m = Math.ceil(s / 60);
    if (m < 60) return `${m}m`;
    return m % 60 ? `${Math.floor(m / 60)}h${SW.pad(m % 60)}` : `${m / 60}h`;
  };
  SW.clock = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  SW.money = (v) => {
    if (v == null || !isFinite(v)) return "—";
    const short = (x, u) => `$${+x.toFixed(x >= 100 ? 0 : x >= 10 ? 1 : 2)}${u}`;
    const units = [["Qi", 1e18], ["Qa", 1e15], ["T", 1e12], ["B", 1e9], ["M", 1e6], ["K", 1e3]];
    for (const [u, n] of units) if (v >= n) return short(v / n, u);
    return `$${Math.round(v)}`;
  };
  SW.esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // ---------------------------------------------------------- machines
  SW.MACHINES = [
    { key: "toaster", name: "Toasters", one: "Toaster", food: "strudel" },
    { key: "pan", name: "Pans", one: "Pan", food: "raspberry" },
    { key: "board", name: "Cutting boards", one: "Cutting board", food: "kiwi" },
  ];
  SW.FOOD_NAME = { strudel: "Toaster Strudel", raspberry: "Raspberry", kiwi: "Kiwi" };
  SW.COOK = { toaster: 90 * 60, pan: 120 * 60, board: 105 * 60 };

  SW.live = () => ["starting", "running", "paused", "stopping"].includes(SW.state.bot.phase) && SW.state.status && (SW.state.status.slots || SW.state.status.finds);

  /* Every machine's state: unknown | open | cooking | loaded, with time left. Toasters
     and pans are numbered along their row, boards from the left as seen where the
     floor button lands (older bots did not tell boards apart: sorted then). */
  SW.machines = () => {
    const st = SW.state, live = SW.live();
    const src = live ? st.status : st.state;
    const slots = (src && src.slots) || {};
    const pending = (live && st.status.pending) || {};
    const routes = (src && src.routes) || {};
    const margin = (live && st.status.margin) || 3;
    const tgt = live && st.status.target;
    const now = SW.now();
    const out = {};
    for (const m of SW.MACHINES) {
      const raw = slots[m.key] || [null, null, null, null, null];
      let list = raw.map((r, k) => {
        const o = { k, machine: m.key, ready_at: r, route: (routes[m.key] || []).includes(k), target: false };
        if ((pending[m.key] || []).includes(k)) o.state = "loaded";
        else if (r == null) o.state = "unknown";
        else if (r + margin <= now) o.state = "open";
        else {
          o.state = "cooking";
          o.left = r - now;
          o.progress = Math.min(1, Math.max(0, 1 - o.left / SW.COOK[m.key]));
        }
        if (tgt && tgt.machine === m.key && tgt.k === k && (m.key !== "board" || src.boards_positional)) o.target = true;
        return o;
      });
      if (m.key === "board" && !src.boards_positional) {
        const rank = { open: 0, loaded: 1, cooking: 2, unknown: 3 };
        list = list.slice().sort((a, b) => rank[a.state] - rank[b.state] || (a.left || 0) - (b.left || 0))
          .map((o, i) => Object.assign(o, { k: i }));
      }
      out[m.key] = list;
    }
    return out;
  };
  SW.counts = (list) => list.reduce((c, o) => (c[o.state] = (c[o.state] || 0) + 1, c), {});
  SW.nextFree = (ms) => {
    let best = null;
    for (const m of SW.MACHINES) for (const o of ms[m.key]) {
      if (o.state === "cooking" && (!best || o.left < best.left)) best = Object.assign({ one: m.one, mk: m.key }, o);
    }
    return best;
  };
  SW.tileText = (o) => ({ open: "open", loaded: "start", unknown: "" }[o.state] || SW.tiny(o.left));
  // the chosen macro's own settings, and a settings patch for them
  SW.mine = () => { const s = SW.state.settings; return (s && s.macros && s.macros[s.macro]) || {}; };
  SW.minePatch = (p) => ({ macros: { [SW.state.settings.macro]: p } });
  SW.session = () => {
    const s = SW.state.bot.session;
    if (!s) return null;
    const run = s.run_s + (s.seg ? SW.now() - s.seg : 0);
    const stats = (SW.state.status && SW.state.status.stats) || {};
    const sum = (o) => Object.values(o || {}).reduce((a, b) => a + b, 0), total = sum(stats.delivered), s0 = s.stats0;
    return {
      run, started: s.started,
      delivered: !s0 ? 0 : Math.max(0, total - sum(s0.delivered)),
      rolls: !s0 ? 0 : Math.max(0, (stats.rolls || 0) - (s0.rolls || 0)),
      bought: !s0 ? 0 : Math.max(0, sum(stats.bought) - sum(s0.bought)),
      pulls: !s.stats0 ? 0 : Math.max(0, (stats.pulls || 0) - (s.stats0.pulls || 0)),
    };
  };

  // ------------------------------------------------------------- Platooner's troops
  SW.TROOPS = { medevac: "Medevac", titan: "Titan", atlas: "Atlas Walker" };
  SW.troop = (f) => [f.version, SW.TROOPS[f.troop]].filter(Boolean).join(" ");
  SW.finds = () => ((SW.live() ? SW.state.status : SW.state.state) || {}).finds || [];
  SW.TROOP_ART = {
    medevac: `<svg viewBox="0 0 32 32"><rect x="4" y="4" width="24" height="24" rx="8" fill="#5d9c94"/><path d="M16 10v12M10 16h12" stroke="#fff" stroke-width="4.200" stroke-linecap="round"/></svg>`,
    titan: `<svg viewBox="0 0 32 32"><path d="M7 13a9 9 0 0 1 18 0v11a4 4 0 0 1-4 4H11a4 4 0 0 1-4-4z" fill="#8592a3"/><rect x="10" y="13" width="12" height="4.600" rx="2.300" fill="#262a31"/><path d="M13 22.500h6" stroke="#5c6776" stroke-width="2" stroke-linecap="round"/></svg>`,
    atlas: `<svg viewBox="0 0 32 32"><path d="M11 17l-4 5.500 2 5.500M21 17l4 5.500-2 5.500" fill="none" stroke="#7a6a4c" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/><rect x="7" y="5" width="18" height="13" rx="5" fill="#c0a063"/><circle cx="16" cy="11.500" r="2.600" fill="#3a3122"/></svg>`,
  };

  // ------------------------------------------------------------- drawings: flat, no outlines, no gradients
  SW.FOOD_ART = {
    strudel: `<svg viewBox="0 0 32 32"><rect x="4" y="9" width="24" height="15" rx="4.5" fill="#e8ae63" stroke="#c98a3f" stroke-width="1.2"/><path d="M8 14.5l2.7 2.7 2.7-2.7 2.7 2.7 2.7-2.7 2.7 2.7 2.7-2.7" stroke="#fff8ec" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
    raspberry: `<svg viewBox="0 0 32 32"><path d="M16 6.5c-1.5-2.5-5-2.5-6-1 2 .3 4 1.4 5 2.8M16 6.5c1.5-2.5 5-2.5 6-1-2 .3-4 1.4-5 2.8" fill="#5bbf4a"/><g fill="#ff4f7b"><circle cx="12.5" cy="12" r="3.2"/><circle cx="19.5" cy="12" r="3.2"/><circle cx="16" cy="11" r="3.2"/><circle cx="10.6" cy="17" r="3.2"/><circle cx="16" cy="16.5" r="3.4"/><circle cx="21.4" cy="17" r="3.2"/><circle cx="13" cy="21.8" r="3.2"/><circle cx="19" cy="21.8" r="3.2"/><circle cx="16" cy="25.4" r="2.8"/></g><g fill="#fff" opacity=".35"><circle cx="11.6" cy="11" r=".9"/><circle cx="15" cy="15.4" r=".9"/><circle cx="20.4" cy="16" r=".9"/></g></svg>`,
    kiwi: `<svg viewBox="0 0 32 32"><circle cx="16" cy="16" r="12.5" fill="#8a6235"/><circle cx="16" cy="16" r="10.6" fill="#8bd75a"/><circle cx="16" cy="16" r="7" fill="#b7ec84"/><circle cx="16" cy="16" r="3.2" fill="#f4fbe6"/><g fill="#2b2a1c"><circle cx="16" cy="9.6" r=".8"/><circle cx="21.5" cy="12.6" r=".8"/><circle cx="21.5" cy="19.4" r=".8"/><circle cx="16" cy="22.4" r=".8"/><circle cx="10.5" cy="19.4" r=".8"/><circle cx="10.5" cy="12.6" r=".8"/></g></svg>`,
  };
  const BURGER = `<svg viewBox="0 0 64 64" class="logo-svg"><defs>
      <linearGradient id="lg-bun" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffd27a"/><stop offset="1" stop-color="#f29a33"/></linearGradient>
      <linearGradient id="lg-bun2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f6b157"/><stop offset="1" stop-color="#d9771f"/></linearGradient></defs>
    <path d="M9 29.5C9 18.5 19.3 11 32 11s23 7.5 23 18.5c0 2-1.4 3.2-3.4 3.2H12.4C10.4 32.7 9 31.5 9 29.5z" fill="url(#lg-bun)"/>
    <g fill="#fff4dc"><ellipse cx="22" cy="20.5" rx="1.9" ry="1.1" transform="rotate(-25 22 20.5)"/><ellipse cx="31" cy="17" rx="1.9" ry="1.1"/><ellipse cx="40.5" cy="20" rx="1.9" ry="1.1" transform="rotate(25 40.5 20)"/><ellipse cx="27" cy="25.5" rx="1.7" ry="1" transform="rotate(-10 27 25.5)"/><ellipse cx="36" cy="25" rx="1.7" ry="1" transform="rotate(12 36 25)"/></g>
    <path d="M8.5 35.5c2.6 0 2.6 2.6 5.2 2.6s2.6-2.6 5.2-2.6 2.6 2.6 5.2 2.6 2.6-2.6 5.2-2.6 2.6 2.6 5.2 2.6 2.6-2.6 5.2-2.6 2.6 2.6 5.2 2.6 2.6-2.6 5.2-2.6" stroke="#7fd957" stroke-width="4.2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
    <rect x="10.5" y="39.4" width="43" height="5" rx="2.5" fill="#ff5d73"/>
    <path d="M10 44.2h44l-5.2 5.6-4.6-3.6-5.6 4.8-4.8-4.6-5.4 4.6-4.8-4.6-4.6 3.6z" fill="#ffd84d"/>
    <rect x="9.5" y="46.5" width="45" height="8.4" rx="4.2" fill="url(#lg-bun2)"/></svg>`;
  const STRIPES = `<svg viewBox="0 0 64 64"><path d="M17 8h30a6 6 0 0 1 6 6v25a6 6 0 0 1-2.700 5L35.300 54a6 6 0 0 1-6.600 0L13.700 44a6 6 0 0 1-2.700-5V14a6 6 0 0 1 6-6z" fill="#7f9b6c"/><g fill="none" stroke="#fbfaf4" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"><path d="M21.500 27.500 32 20l10.500 7.500"/><path d="M21.500 39.500 32 32l10.500 7.500"/></g></svg>`;
  // the app: one key, pressed by nobody
  SW.LOGO = `<svg viewBox="0 0 64 64"><defs><linearGradient id="lg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a3c42"/><stop offset="1" stop-color="#212226"/></linearGradient></defs><rect width="64" height="64" rx="14.400" fill="url(#lg)"/><path d="M18.200 43V21.800L32 35.800 45.800 21.800V43" fill="none" stroke="#fff" stroke-width="5.400" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  SW.MACRO_ART = { sandwicher: BURGER, platooner: STRIPES };
  // the chosen macro: {key, name, game, ready}
  SW.macro = () => (SW.state.macros || []).find((m) => m.key === SW.state.macro) || { key: "sandwicher", name: "Sandwicher", game: "My Giant Sandwich", ready: true };
})();

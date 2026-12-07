// JARVIS Link — lets JARVIS (Nihar Sahu) work in YOUR Chrome, with your own logins, in its own "JARVIS" tab group.
//
// How it works: this extension connects to JARVIS on this computer only (ws://127.0.0.1:9334). JARVIS sends one small
// command at a time (open a page, read it, click, type, press a key); the extension does it in the JARVIS tab using
// Chrome's debugger API (Chrome shows a "JARVIS Link started debugging this browser" bar while it works — that is the
// sign it is active; press Cancel on that bar to stop it at once).
//
// Safety built in here too (JARVIS has the same rules): it never types into password / OTP / PIN / card / secret boxes,
// it only works inside the tab it opened, and it never touches your other tabs.

const BRIDGE = "ws://127.0.0.1:9334/";
let ws = null;
let agentTab = null;            // the one tab JARVIS may control
let attached = false;
let pingTimer = null;

const SECRET_RE = /pass(word|code)?|otp|one.?time|\bpin\b|mpin|cvv|cvc|card.?(number|no)|secret|token|api.?key|verification.?code|2fa|totp|security.?code/i;

// ── connection ───────────────────────────────────────────────────────────────
function setState(patch) { chrome.storage.session.set(patch).catch(() => {}); }

function connect() {
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
  try { ws = new WebSocket(BRIDGE); } catch (e) { return; }
  ws.onopen = () => {
    setState({ connected: true, since: Date.now() });
    ws.send(JSON.stringify({ hello: "jarvis-link", version: chrome.runtime.getManifest().version }));
    clearInterval(pingTimer);
    pingTimer = setInterval(() => { try { ws.send(JSON.stringify({ ping: Date.now() })); } catch (e) {} }, 20000);
  };
  ws.onclose = () => { setState({ connected: false }); clearInterval(pingTimer); ws = null; setTimeout(connect, 5000); };
  ws.onerror = () => {};
  ws.onmessage = async (ev) => {
    let m;
    try { m = JSON.parse(ev.data); } catch (e) { return; }
    if (!m || m.id === undefined) return;
    try {
      const result = await run(m.cmd, m.args || {});
      ws.send(JSON.stringify({ id: m.id, ok: true, result }));
    } catch (e) {
      ws.send(JSON.stringify({ id: m.id, ok: false, error: String((e && e.message) || e) }));
    }
  };
}

chrome.runtime.onStartup.addListener(connect);
chrome.runtime.onInstalled.addListener(connect);
chrome.alarms.create("jarvis-reconnect", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener((a) => { if (a.name === "jarvis-reconnect") connect(); });
connect();

// ── the JARVIS tab ───────────────────────────────────────────────────────────
async function tabAlive(id) {
  if (id == null) return false;
  try { await chrome.tabs.get(id); return true; } catch (e) { return false; }
}

async function ensureTab(url) {
  if (!(await tabAlive(agentTab))) {
    // a service worker has no "current window": pick the last used normal Chrome window, or open one
    let win = null;
    try { win = await chrome.windows.getLastFocused({ windowTypes: ["normal"] }); } catch (e) {}
    if (!win) { const all = await chrome.windows.getAll({ windowTypes: ["normal"] }); win = all[0] || null; }
    let t;
    if (win) {
      t = await chrome.tabs.create({ url: url || "about:blank", active: true, windowId: win.id });
    } else {
      const w = await chrome.windows.create({ url: url || "about:blank", focused: true });
      t = w.tabs[0];
    }
    agentTab = t.id; attached = false;
    try {
      const g = await chrome.tabs.group({ tabIds: [t.id] });
      await chrome.tabGroups.update(g, { title: "JARVIS", color: "cyan" });
    } catch (e) {}
    setState({ tab: agentTab });
    if (url) await waitLoad();
    return true;
  }
  return false;
}

async function attach() {
  await ensureTab();
  if (attached) return;
  await chrome.debugger.attach({ tabId: agentTab }, "1.3");
  attached = true;
}

chrome.debugger.onDetach.addListener((src) => { if (src.tabId === agentTab) attached = false; });
chrome.tabs.onRemoved.addListener((id) => { if (id === agentTab) { agentTab = null; attached = false; } });

function cdp(method, params) { return chrome.debugger.sendCommand({ tabId: agentTab }, method, params || {}); }

async function evaluate(expr) {
  await attach();
  const r = await cdp("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true, userGesture: true });
  if (r.exceptionDetails) throw new Error((r.exceptionDetails.exception && r.exceptionDetails.exception.description) || "page script failed");
  return r.result ? r.result.value : null;
}

async function waitLoad(ms = 20000) {
  const t0 = Date.now();
  await new Promise((r) => setTimeout(r, 300));
  while (Date.now() - t0 < ms) {
    try {
      const t = await chrome.tabs.get(agentTab);
      if (t.status === "complete") return true;
    } catch (e) { return false; }
    await new Promise((r) => setTimeout(r, 250));
  }
  return false;
}

async function center(index) {
  const v = await evaluate(`(() => { const e = document.querySelector('[data-jv="${Number(index)}"]'); if (!e) return null;
    e.scrollIntoView({block: 'center', inline: 'center'}); const r = e.getBoundingClientRect();
    return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })()`);
  if (!v) throw new Error("element " + index + " is gone; read the page again");
  return v;
}

async function isSecretFocused() {
  return await evaluate(`(() => { const e = document.activeElement; if (!e) return false;
    const a = [e.type, e.name, e.id, e.getAttribute('placeholder'), e.getAttribute('aria-label'), e.getAttribute('autocomplete')].join(' ');
    return e.type === 'password' || ${SECRET_RE}.test(a); })()`);
}

// ── commands from JARVIS ─────────────────────────────────────────────────────
async function run(cmd, a) {
  setState({ last: cmd, lastAt: Date.now() });
  switch (cmd) {
    case "status":
      return { tab: agentTab, attached, alive: await tabAlive(agentTab) };
    case "open": {
      const created = await ensureTab(a.url);
      if (!created) { await chrome.tabs.update(agentTab, { url: a.url, active: true }); await waitLoad(); }
      return await info();
    }
    case "info":
      return await info();
    case "eval":
      return await evaluate(String(a.expr || "null"));
    case "click": {
      const p = await center(a.index);
      await attach();
      for (const type of ["mouseMoved", "mousePressed", "mouseReleased"])
        await cdp("Input.dispatchMouseEvent", { type, x: p.x, y: p.y, button: "left", clickCount: 1 });
      await new Promise((r) => setTimeout(r, 400));
      return await info();
    }
    case "type": {
      const p = await center(a.index);
      await attach();
      for (const type of ["mousePressed", "mouseReleased"])
        await cdp("Input.dispatchMouseEvent", { type, x: p.x, y: p.y, button: "left", clickCount: 1 });
      if (await isSecretFocused()) throw new Error("refused: that is a password / code box. The person types it.");
      await evaluate(`(() => { const e = document.activeElement; if (e && 'value' in e) { e.select && e.select(); } else if (e && e.isContentEditable) { document.execCommand('selectAll'); } })()`);
      await cdp("Input.insertText", { text: String(a.text || "") });
      if (a.enter) await key("Enter");
      return await info();
    }
    case "select":
      return await evaluate(`(() => { const e = document.querySelector('[data-jv="${Number(a.index)}"]'); if (!e || !e.options) return 'not a dropdown';
        const o = [...e.options].find(o => o.label.trim().toLowerCase() === ${JSON.stringify(String(a.label || "").toLowerCase())}
                                         || o.text.trim().toLowerCase() === ${JSON.stringify(String(a.label || "").toLowerCase())});
        if (!o) return 'option not found'; e.value = o.value; e.dispatchEvent(new Event('input', {bubbles: true}));
        e.dispatchEvent(new Event('change', {bubbles: true})); return 'chose ' + o.text; })()`);
    case "press":
      await key(String(a.key || "Enter"));
      return await info();
    case "scroll":
      await evaluate(`window.scrollBy(0, ${a.up ? -700 : 700})`);
      return await info();
    case "back":
      await evaluate("history.back()");
      await waitLoad();
      return await info();
    case "reload_extension":            // pick up a new version of these files without a click in chrome://extensions
      setTimeout(() => chrome.runtime.reload(), 200);
      return "reloading";
    case "release":
      if (attached) { try { await chrome.debugger.detach({ tabId: agentTab }); } catch (e) {} attached = false; }
      return "released";
    default:
      throw new Error("unknown command " + cmd);
  }
}

const KEYS = { Enter: 13, Tab: 9, Escape: 27, Backspace: 8, ArrowDown: 40, ArrowUp: 38, ArrowLeft: 37, ArrowRight: 39, PageDown: 34, PageUp: 33, Space: 32 };

async function key(k) {
  await attach();
  const code = KEYS[k] || 0;
  const base = { key: k === "Space" ? " " : k, code: k, windowsVirtualKeyCode: code, nativeVirtualKeyCode: code };
  await cdp("Input.dispatchKeyEvent", { type: "keyDown", ...base, text: k === "Enter" ? "\r" : undefined });
  await cdp("Input.dispatchKeyEvent", { type: "keyUp", ...base });
  await new Promise((r) => setTimeout(r, 500));
  await waitLoad(15000);
}

async function info() {
  const t = await chrome.tabs.get(agentTab);
  return { url: t.url, title: t.title, status: t.status };
}

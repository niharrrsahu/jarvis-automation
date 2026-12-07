async function show() {
  const s = await chrome.storage.session.get(["connected", "since", "last", "lastAt", "tab"]);
  document.getElementById("dot").className = "dot" + (s.connected ? " on" : "");
  document.getElementById("st").textContent = s.connected ? "Connected to JARVIS" : "JARVIS is not running";
  const parts = [];
  if (!s.connected) parts.push("Start JARVIS on this computer; the link connects by itself within 30 seconds.");
  if (s.last) parts.push(`Last action: ${s.last} at ${new Date(s.lastAt).toLocaleTimeString()}`);
  document.getElementById("det").textContent = parts.join(" ");
}
document.getElementById("rel").onclick = async () => {
  const s = await chrome.storage.session.get(["tab"]);
  if (s.tab != null) { try { await chrome.debugger.detach({ tabId: s.tab }); } catch (e) {} }
  document.getElementById("det").textContent = "Released. JARVIS will ask again next time it needs the tab.";
};
show();
setInterval(show, 1500);

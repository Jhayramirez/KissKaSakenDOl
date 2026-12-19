const $ = (id) => document.getElementById(id);

let settings = {};
let proxy = null;
let pollTimer = null;
let pollOrderId = null;
let mailTimer = null;
let mailOrderId = null;
let geoToken = 0;
let browserReady = false;
let browserTimer = null;
let deskState = null;
let sessionReady = false;
let applying = false;
let linkenWatch = 0;

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || `Request failed (${response.status})`);
  }
  return data;
}

function setHint(id, text, kind) {
  const node = $(id);
  node.textContent = text || "";
  node.classList.toggle("good", kind === "good");
  node.classList.toggle("bad", kind === "bad");
}

function openPanel() {
  $("conn-panel").hidden = false;
  $("conn-backdrop").hidden = false;
  $("kiss-login").focus();
}

function closePanel() {
  $("conn-panel").hidden = true;
  $("conn-backdrop").hidden = true;
}

function bytes(value) {
  const n = Number(value || 0);
  const sign = n < 0 ? "-" : "";
  const abs = Math.abs(n);
  if (abs < 1000) return `${sign}${abs} B`;
  if (abs < 1000 * 1000) return `${sign}${(abs / 1000).toFixed(1)} KB`;
  if (abs < 1000 * 1000 * 1000) return `${sign}${(abs / 1000 / 1000).toFixed(1)} MB`;
  return `${sign}${(abs / 1000 / 1000 / 1000).toFixed(2)} GB`;
}

function dataLeft() {
  if (!settings.va_name) return "";
  if (!settings.data_ok) return settings.data_detail || "";
  if (settings.data_limited) return `${bytes(settings.data_left_bytes)} left of ${bytes(settings.data_quota_bytes)}`;
  return `${bytes(settings.data_left_bytes)} plan left`;
}

function paintSettings() {
  $("app-version").textContent = settings.version ? `v${settings.version}` : "v1.0.2";
  $("linken-port").value = settings.linken_port || 40080;
  $("kiss-login").placeholder = settings.kiss_login_set ? `Saved · ends ${settings.kiss_login_hint}` : "Paste the VA login key";
  const left = dataLeft();
  $("va-locked").textContent = settings.va_name ? `${settings.va_name}${left ? " · " + left : ""}` : "Save the login key in Connections";
  $("conn-label").textContent = settings.va_name ? settings.va_name : `Linken ${settings.linken_port || ""}`.trim();
  const kissNote = settings.kiss_error
    ? settings.kiss_error
    : settings.va_name
      ? `${settings.va_name} · AnyIP ${settings.anyip_set ? "on" : "off"} · SMS ${settings.diddy_set ? "on" : "off"} · Mail ${settings.anymessage_set ? "on" : "off"}${left ? " · " + left : ""}`
      : "";
  setHint("kiss-status", kissNote, settings.kiss_error ? "bad" : settings.va_name ? "good" : "");
  $("generate").disabled = !settings.anyip_set || !sessionReady;
  $("sms-buy").disabled = !settings.diddy_set || !sessionReady;
  $("mail-buy").disabled = !settings.anymessage_set || !sessionReady;
  $("session-create").disabled = !(deskState && deskState.active_desk_id);
  $("open-linken").disabled = !browserReady;
  $("rotate").disabled = !proxy;
  $("recheck").disabled = !proxy;
}

async function loadSettings() {
  settings = await api("/api/settings");
  paintSettings();
}

async function watchLinken() {
  const token = ++linkenWatch;
  const port = settings.linken_port || 40080;
  try {
    const data = await api("/api/linken/check", {
      method: "POST",
      body: JSON.stringify({ linken_port: port }),
    });
    if (token !== linkenWatch) return;
    $("conn-dot").className = "dot on";
    $("conn-open").title = data.detail || "Linken Sphere is connected.";
    if (!$("conn-panel").hidden) setHint("linken-result", data.detail, "good");
  } catch (error) {
    if (token !== linkenWatch) return;
    $("conn-dot").className = "dot off";
    $("conn-open").title = error.message;
    if (!$("conn-panel").hidden) setHint("linken-result", error.message, "bad");
  }
}

function startLinkenWatch() {
  const tick = () => {
    watchLinken().finally(() => setTimeout(tick, 12000));
  };
  tick();
}

function showGeo(geo) {
  const place = [geo.city, geo.region, geo.country].filter(Boolean).join(", ");
  $("geo-ip").textContent = geo.ip || "";
  $("geo-place").textContent = place;
  $("geo-zone").textContent = geo.timezone || "";
  $("geo-isp").textContent = geo.isp || "";
  $("geo-facts").hidden = false;
  setHint("geo-status", "");
}

async function checkGeo() {
  if (!proxy) return;
  const token = ++geoToken;
  $("geo-facts").hidden = true;
  $("recheck").disabled = true;
  setHint("geo-status", "Checking the exit IP…");
  try {
    const data = await api("/api/proxy/check", { method: "POST", body: "{}" });
    if (token !== geoToken) return;
    showGeo(data.geo);
  } catch (error) {
    if (token !== geoToken) return;
    setHint("geo-status", error.message, "bad");
  } finally {
    if (token === geoToken) $("recheck").disabled = !proxy;
  }
}

function setBreaks(id, value) {
  const node = $(id);
  const parts = String(value || "").split(",");
  node.replaceChildren();
  parts.forEach((part, index) => {
    if (index) {
      node.append(",");
      node.append(document.createElement("wbr"));
    }
    node.append(part);
  });
}

function showProxy(next) {
  proxy = next;
  const has = Boolean(proxy);
  $("proxy-result").hidden = !has;
  $("proxy-empty").hidden = has;
  if (!has) {
    paintSettings();
    return;
  }
  $("qr").innerHTML = proxy.qr_svg;
  $("proxy-label").textContent = proxy.profile_name || proxy.label;
  $("proxy-host").textContent = proxy.host;
  $("proxy-port").textContent = String(proxy.port);
  setBreaks("proxy-user", proxy.username);
  $("proxy-pass").textContent = proxy.password;
  if (proxy.rotation_ready) {
    $("rotation-line").textContent = proxy.rotation_url;
  } else {
    $("rotation-line").textContent = "Rotate gives this proxy a new session and a new QR.";
  }
  $("rotate-result").hidden = true;
  paintSettings();
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    document.body.append(area);
    area.select();
    document.execCommand("copy");
    area.remove();
  }
}

function formatPhone(value) {
  const digits = String(value || "").replace(/\D/g, "");
  if (digits.length === 10) return `+1${digits}`;
  if (digits.length === 11 && digits.startsWith("1")) return `+${digits}`;
  return String(value || "").replace(/[^\d+]/g, "");
}

function showOrder(order) {
  $("sms-card").hidden = false;
  $("sms-phone").textContent = formatPhone(order.phone_number);
  $("sms-status").textContent = order.status || "";
  $("sms-code").textContent = order.sms_code || "Waiting for the code";
  $("sms-message").textContent = order.sms_message || "";
  $("sms-cancel").hidden = order.status !== "active";
}

function confirmLink(url) {
  const raw = String(url || "").trim();
  let text = raw;
  try {
    text = decodeURIComponent(raw);
  } catch (error) {
    text = raw;
  }
  const low = text.toLowerCase();
  if (!low.includes("/accounts/confirm_email") || low.includes("notmyaccount")) return "";
  if (/\.(png|jpe?g|gif|webp|svg|ico)(\?|#|$)/i.test(low)) return "";
  if (low.includes("sc-cdn.net")) return "";
  return raw;
}

function showMail(mail) {
  if (!mail) return;
  $("mail-card").hidden = false;
  const same = Boolean(mailOrderId) && String(mail.id || "") === String(mailOrderId);
  if (mail.email) $("mail-address").textContent = mail.email;
  let link = confirmLink(mail.link);
  if (!link && same && mail.status !== "canceled" && mail.status !== "ended") {
    link = confirmLink($("mail-link").textContent);
  }
  const labels = {
    waiting: "Waiting for the link",
    received: "Link ready",
    canceled: "Canceled",
    ended: "This iCloud order ended.",
  };
  $("mail-status").textContent = labels[mail.status] || mail.status || "";
  $("mail-link").hidden = !link;
  $("mail-link").textContent = link;
  if (link) $("mail-link").href = link;
  else $("mail-link").removeAttribute("href");
  $("mail-copy").hidden = !link;
  $("mail-preview").textContent = link ? "" : mail.preview || "";
  $("mail-cancel").hidden = mail.status !== "waiting";
}

function stopMailPoll() {
  mailOrderId = null;
  if (mailTimer) clearTimeout(mailTimer);
  mailTimer = null;
}

function startMailPoll(orderId) {
  stopMailPoll();
  mailOrderId = orderId;
  const tick = async () => {
    if (mailOrderId !== orderId) return;
    try {
      const data = await api(`/api/anymessage/orders/${orderId}`);
      if (data.db) deskState = data.db;
      showMail(data.mail);
      const pending = data.mail.status === "waiting" || (!data.mail.link && data.mail.status !== "canceled" && data.mail.status !== "ended");
      if (pending && mailOrderId === orderId) {
        mailTimer = setTimeout(tick, 3000);
      }
    } catch (error) {
      setHint("mail-error", error.message, "bad");
      if (mailOrderId === orderId) mailTimer = setTimeout(tick, 3000);
    }
  };
  tick();
}

function stopPoll() {
  pollOrderId = null;
  if (pollTimer) clearTimeout(pollTimer);
  pollTimer = null;
}

function startPoll(orderId) {
  stopPoll();
  pollOrderId = orderId;
  const tick = async () => {
    if (pollOrderId !== orderId) return;
    try {
      const data = await api(`/api/diddy/orders/${orderId}`);
      showOrder(data.order);
      if (data.order.status === "active" && pollOrderId === orderId) {
        pollTimer = setTimeout(tick, 3000);
      }
    } catch (error) {
      setHint("sms-error", error.message, "bad");
      if (pollOrderId === orderId) pollTimer = setTimeout(tick, 3000);
    }
  };
  tick();
}

async function saveSettings() {
  const payload = { linken_port: $("linken-port").value.trim() };
  if ($("kiss-login").value.trim()) payload.kiss_login_key = $("kiss-login").value.trim();
  settings = await api("/api/settings", { method: "PUT", body: JSON.stringify(payload) });
  $("kiss-login").value = "";
  paintSettings();
  setHint("settings-note", "Saved.", "good");
  watchLinken();
  if (proxy) {
    const latest = await api("/api/proxy");
    showProxy(latest.proxy);
  }
  document.getElementById("account-user").dispatchEvent(new Event("input"));
}

document.addEventListener("DOMContentLoaded", async () => {
  $("conn-open").addEventListener("click", openPanel);
  $("conn-close").addEventListener("click", closePanel);
  $("conn-backdrop").addEventListener("click", closePanel);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closePanel();
  });

  $("settings-save").addEventListener("click", () => saveSettings().catch((error) => setHint("settings-note", error.message, "bad")));
  $("generate").addEventListener("click", async () => {
    $("generate").disabled = true;
    setHint("proxy-error", "Generating…");
    try {
      const data = await api("/api/proxy", { method: "POST", body: JSON.stringify({ req: $("account-req").value, username: $("account-user").value }) });
      setHint("proxy-error", "");
      showProxy(data.proxy);
      if (data.db) renderDesk(data.db, false);
      await checkGeo();
    } catch (error) {
      setHint("proxy-error", error.message, "bad");
    } finally {
      paintSettings();
    }
  });

  $("copy-line").addEventListener("click", () => proxy && copyText(proxy.line));
  $("copy-rocket").addEventListener("click", () => proxy && copyText(proxy.shadowrocket));
  $("recheck").addEventListener("click", () => checkGeo());
  $("rotate").addEventListener("click", async () => {
    $("rotate").disabled = true;
    $("rotate-result").hidden = false;
    $("rotate-result").textContent = "Rotating…";
    try {
      const data = await api("/api/rotate", { method: "POST", body: "{}" });
      if (data.proxy) showProxy(data.proxy);
      if (data.db) renderDesk(data.db, false);
      $("rotate-result").textContent = data.result.body || `HTTP ${data.result.status}`;
      await checkGeo();
    } catch (error) {
      $("rotate-result").textContent = error.message;
    } finally {
      $("rotate").disabled = !proxy;
    }
  });

  $("sms-buy").addEventListener("click", async () => {
    $("sms-buy").disabled = true;
    setHint("sms-error", "Renting a Snapchat number…");
    try {
      const data = await api("/api/diddy/orders", { method: "POST", body: "{}" });
      setHint("sms-error", "");
      showOrder(data.order);
      startPoll(data.order.id);
    } catch (error) {
      setHint("sms-error", error.message, "bad");
    } finally {
      paintSettings();
    }
  });
  $("sms-phone").addEventListener("click", () => {
    const number = $("sms-phone").textContent.replace(/[^\d+]/g, "");
    if (!number) return;
    copyText(number).then(() => setHint("sms-error", "Copied.", "good"));
  });

  $("mail-buy").addEventListener("click", async () => {
    $("mail-buy").disabled = true;
    setHint("mail-error", "Renting an iCloud address…");
    try {
      const data = await api("/api/anymessage/order", { method: "POST", body: "{}" });
      setHint("mail-error", "");
      if (data.db) deskState = data.db;
      showMail(data.mail);
      startMailPoll(data.mail.id);
    } catch (error) {
      setHint("mail-error", error.message, "bad");
    } finally {
      paintSettings();
    }
  });
  $("mail-address").addEventListener("click", () => {
    const address = $("mail-address").textContent.trim();
    if (!address) return;
    copyText(address).then(() => setHint("mail-error", "Copied.", "good"));
  });
  $("mail-copy").addEventListener("click", () => {
    const link = $("mail-link").textContent.trim();
    if (!link) return;
    copyText(link).then(() => setHint("mail-error", "Copied.", "good"));
  });
  $("mail-cancel").addEventListener("click", async () => {
    if (!mailOrderId) return;
    const orderId = mailOrderId;
    try {
      const data = await api(`/api/anymessage/orders/${orderId}/cancel`, { method: "POST", body: "{}" });
      stopMailPoll();
      showMail(data.mail);
    } catch (error) {
      setHint("mail-error", error.message, "bad");
    }
  });

  $("sms-cancel").addEventListener("click", async () => {
    if (!pollOrderId) return;
    const orderId = pollOrderId;
    try {
      const data = await api(`/api/diddy/orders/${orderId}/cancel`, { method: "POST", body: "{}" });
      stopPoll();
      showOrder(data.order);
    } catch (error) {
      setHint("sms-error", error.message, "bad");
    }
  });

  function browserBody() {
    return {
      username: $("account-user").value,
      password: $("account-pass").value,
      connection: $("mars-line").value,
      req: $("account-req").value,
    };
  }

  const sampleName = $("profile-name").textContent;
  const sampleDescription = $("desc-preview").textContent;

  async function refreshBrowser() {
    const body = browserBody();
    const empty = !body.username.trim() && !body.password && !body.connection.trim();
    if (!applying && sessionReady) {
      try {
        const saved = await api("/api/session", { method: "PUT", body: JSON.stringify(body) });
        if (saved) renderDesk(saved, false);
      } catch (error) {
        setHint("linken-error", error.message, "bad");
      }
    }
    if (empty) {
      $("profile-name").textContent = sampleName;
      $("desc-preview").textContent = sampleDescription;
      browserReady = false;
      setHint("linken-error", "");
      paintSettings();
      return;
    }
    try {
      const data = await api("/api/linken/preview", { method: "POST", body: JSON.stringify(body) });
      $("profile-name").textContent = data.name || body.username.trim() || sampleName;
      if (data.description) $("desc-preview").textContent = data.description;
      else $("desc-preview").textContent = data.missing || "Enter the username, password, and MarsProxy line.";
      browserReady = Boolean(data.ready && sessionReady);
      if (data.ready && sessionReady) setHint("linken-error", "");
      else if (data.ready) setHint("linken-error", "Create a desk and a session so this is kept.", "bad");
      else if (data.missing) setHint("linken-error", data.missing, "bad");
    } catch (error) {
      browserReady = false;
      setHint("linken-error", error.message, "bad");
    }
    paintSettings();
  }

  function scheduleBrowser() {
    clearTimeout(browserTimer);
    browserTimer = setTimeout(() => refreshBrowser().catch((error) => setHint("linken-error", error.message, "bad")), 300);
  }

  for (const id of ["account-user", "account-pass", "mars-line", "account-req"]) {
    $(id).addEventListener("input", scheduleBrowser);
  }

  $("open-linken").addEventListener("click", async () => {
    $("open-linken").disabled = true;
    setHint("linken-error", "Opening…");
    try {
      const data = await api("/api/linken/open", { method: "POST", body: JSON.stringify(browserBody()) });
      if (data.db) renderDesk(data.db, false);
      setHint("linken-error", "");
      $("linken-card").hidden = false;
      $("linken-name").textContent = data.session.name;
      $("linken-meta").textContent = data.session.debug_port
        ? `${data.session.uuid} · debug ${data.session.debug_port}`
        : data.session.uuid;
      $("conn-dot").className = "dot on";
    } catch (error) {
      setHint("linken-error", error.message, "bad");
      $("conn-dot").className = "dot off";
    } finally {
      paintSettings();
    }
  });

  async function check(path, body, hintId) {
    setHint(hintId, "Checking…");
    try {
      const data = await api(path, { method: "POST", body: JSON.stringify(body) });
      setHint(hintId, data.detail, "good");
      if (path.endsWith("linken/check")) $("conn-dot").className = "dot on";
    } catch (error) {
      setHint(hintId, error.message, "bad");
      if (path.endsWith("linken/check")) $("conn-dot").className = "dot off";
    }
  }

  $("linken-check").addEventListener("click", () => check("/api/linken/check", { linken_port: $("linken-port").value }, "linken-result"));

  function localToday() {
    const now = new Date();
    const month = String(now.getMonth() + 1).padStart(2, "0");
    const day = String(now.getDate()).padStart(2, "0");
    return `${now.getFullYear()}-${month}-${day}`;
  }

  function applySession(session) {
    clearTimeout(browserTimer);
    applying = true;
    stopPoll();
    stopMailPoll();
    if (!session) {
      $("account-user").value = "";
      $("account-pass").value = "";
      $("account-req").value = "";
      $("mars-line").value = "";
      showProxy(null);
      $("geo-facts").hidden = true;
      setHint("geo-status", "");
      $("sms-card").hidden = true;
      stopMailPoll();
      $("mail-card").hidden = true;
      $("linken-card").hidden = true;
      $("copy-sheet").hidden = true;
      applying = false;
      refreshBrowser();
      return;
    }
    $("account-user").value = session.username || "";
    $("account-pass").value = session.password || "";
    $("account-req").value = session.req || "";
    $("mars-line").value = session.connection || "";
    if (session.proxy) showProxy(session.proxy);
    else showProxy(null);
    if (session.geo) showGeo(session.geo);
    else {
      $("geo-facts").hidden = true;
      setHint("geo-status", session.proxy ? "Check runs after generate." : "");
    }
    if (session.sms) {
      showOrder(session.sms);
      if (session.sms.status === "active" && session.sms.id) startPoll(session.sms.id);
    } else {
      $("sms-card").hidden = true;
      $("sms-phone").textContent = "";
      $("sms-status").textContent = "";
      $("sms-code").textContent = "";
      $("sms-message").textContent = "";
    }
    if (session.mail) {
      showMail(session.mail);
      if (session.mail.status === "waiting" && session.mail.id) startMailPoll(session.mail.id);
    } else {
      $("mail-card").hidden = true;
      $("mail-address").textContent = "";
      $("mail-status").textContent = "";
      $("mail-link").hidden = true;
      $("mail-link").textContent = "";
      $("mail-link").removeAttribute("href");
      $("mail-copy").hidden = true;
      $("mail-preview").textContent = "";
    }
    if (session.linken) {
      $("linken-card").hidden = false;
      $("linken-name").textContent = session.linken.name || "";
      $("linken-meta").textContent = session.linken.uuid || "";
      if (session.linken.description) $("desc-preview").textContent = session.linken.description;
    } else {
      $("linken-card").hidden = true;
    }
    applying = false;
    refreshBrowser();
  }

  function renderDesk(db, apply) {
    deskState = db;
    sessionReady = Boolean(db && db.active_session_id);
    const desks = $("desk-list");
    desks.innerHTML = "";
    for (const desk of (db && db.desks) || []) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "ghost";
      button.textContent = desk.label;
      button.setAttribute("aria-pressed", desk.id === db.active_desk_id ? "true" : "false");
      button.addEventListener("click", () => {
        api("/api/db/desks/select", { method: "POST", body: JSON.stringify({ desk_id: desk.id }) })
          .then((next) => renderDesk(next, true))
          .catch((error) => setHint("desk-error", error.message, "bad"));
      });
      desks.append(button);
    }
    const list = $("session-list");
    list.innerHTML = "";
    const active = ((db && db.desks) || []).find((item) => item.id === db.active_desk_id);
    const sessions = (active && active.sessions) || [];
    if (!sessions.length) {
      const row = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = 7;
      cell.className = "muted";
      cell.textContent = "No sessions on this date yet.";
      row.append(cell);
      list.append(row);
    }
    for (const session of sessions) {
      const row = document.createElement("tr");
      row.setAttribute("aria-selected", session.id === db.active_session_id ? "true" : "false");
      const cells = [
        [String(session.index), "num"],
        [session.time || "—", "num"],
        [session.username || "—", ""],
        [session.password || "—", "mono"],
        [session.sms || "—", ""],
        [session.connection || "—", "mono"],
      ];
      for (const [text, kind] of cells) {
        const cell = document.createElement("td");
        if (kind) cell.className = kind;
        cell.textContent = text;
        row.append(cell);
      }
      const action = document.createElement("td");
      const tools = document.createElement("div");
      tools.className = "actions";
      const button = document.createElement("button");
      button.type = "button";
      button.className = "ghost";
      const current = session.id === db.active_session_id;
      button.textContent = current ? "Active" : "Activate";
      button.setAttribute("aria-pressed", current ? "true" : "false");
      button.addEventListener("click", (event) => {
        event.stopPropagation();
        activate(session.id);
      });
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "ghost";
      remove.textContent = "Delete";
      remove.addEventListener("click", (event) => {
        event.stopPropagation();
        if (remove.dataset.armed !== "true") {
          remove.dataset.armed = "true";
          remove.textContent = "Sure?";
          setTimeout(() => {
            if (!remove.isConnected) return;
            remove.dataset.armed = "false";
            remove.textContent = "Delete";
          }, 2500);
          return;
        }
        removeSession(session.id);
      });
      tools.append(button, remove);
      action.append(tools);
      row.append(action);
      row.addEventListener("click", () => activate(session.id));
      list.append(row);
    }
    $("copy-sheet").hidden = !(db.session && db.session.sheet);
    $("active-label").textContent = activeTitle(db);
    if (apply) applySession(db.session || null);
    else paintSettings();
  }

  function activeTitle(db) {
    if (!db || !db.session) return "Choose a session to fill the desk.";
    const desk = (db.desks || []).find((item) => item.id === db.active_desk_id);
    const row = ((desk && desk.sessions) || []).find((item) => item.id === db.session.id);
    const who = db.session.username || "New";
    return row ? `Session ${row.index} · ${who} is active` : `${who} is active`;
  }

  function removeSession(sessionId) {
    clearTimeout(browserTimer);
    applying = true;
    api("/api/db/sessions/delete", { method: "POST", body: JSON.stringify({ session_id: sessionId }) })
      .then((next) => renderDesk(next, true))
      .catch((error) => {
        applying = false;
        setHint("desk-error", error.message, "bad");
      });
  }

  function activate(sessionId) {
    if (deskState && deskState.active_session_id === sessionId) {
      applySession(deskState.session);
      return;
    }
    clearTimeout(browserTimer);
    applying = true;
    api("/api/db/sessions/select", { method: "POST", body: JSON.stringify({ session_id: sessionId }) })
      .then((next) => renderDesk(next, true))
      .catch((error) => {
        applying = false;
        setHint("desk-error", error.message, "bad");
      });
  }

  $("desk-create").addEventListener("click", () => {
    api("/api/db/desks", { method: "POST", body: JSON.stringify({ date: $("desk-date").value }) })
      .then((data) => {
        renderDesk(data, true);
        setHint("desk-error", data.created ? "Desk created." : "That date is already here.", "good");
      })
      .catch((error) => setHint("desk-error", error.message, "bad"));
  });
  $("session-create").addEventListener("click", () => {
    api("/api/db/sessions", { method: "POST", body: "{}" })
      .then((data) => {
        renderDesk(data, true);
        setHint("desk-error", "");
      })
      .catch((error) => setHint("desk-error", error.message, "bad"));
  });
  $("copy-sheet").addEventListener("click", () => {
    const line = deskState && deskState.session && deskState.session.sheet;
    if (!line) return;
    copyText(line).then(() => setHint("linken-error", "Copied. Paste it into the sheet.", "good"));
  });

  try {
    await loadSettings();
    setInterval(() => loadSettings().catch(() => {}), 2000);
    startLinkenWatch();
    $("desk-date").value = localToday();
    renderDesk(await api("/api/db"), true);
  } catch (error) {
    setHint("proxy-error", error.message, "bad");
  }
});

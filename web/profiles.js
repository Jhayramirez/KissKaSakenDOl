const findInput = document.querySelector("#find");
const list = document.querySelector("#list");
const note = document.querySelector("#note");
const counts = document.querySelector("#counts");
let board = { profiles: [] };
let filter = "all";
let opening = "";

async function api(path, body) {
  const response = await fetch(path, {
    method: body ? "POST" : "GET",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Request failed");
  return data;
}

function showNote(message, bad) {
  note.textContent = message || "";
  note.classList.toggle("bad", Boolean(bad));
}

function visible(profile) {
  const query = findInput.value.trim().toLowerCase();
  if (query && !profile.name.toLowerCase().includes(query)) return false;
  if (filter === "unmarked") return !profile.mark;
  if (filter === "alive" || filter === "no" || filter === "reserve") return profile.mark === filter;
  if (filter === "running") return profile.status !== "stopped";
  return true;
}

function paint() {
  const profiles = board.profiles || [];
  const alive = profiles.filter((row) => row.mark === "alive").length;
  const no = profiles.filter((row) => row.mark === "no").length;
  const reserve = profiles.filter((row) => row.mark === "reserve").length;
  const open = profiles.filter((row) => row.status !== "stopped").length;
  counts.innerHTML = `<span><strong>${profiles.length}</strong> profiles</span><span><strong>${alive}</strong> alive</span><span><strong>${no}</strong> no</span><span><strong>${reserve}</strong> reserve</span><span><strong>${open}</strong> open</span>`;
  const rows = profiles.filter(visible);
  list.replaceChildren();
  if (!rows.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = profiles.length ? "Nothing matches." : "No profiles on this desktop.";
    list.append(empty);
    return;
  }
  for (const profile of rows) {
    const row = document.createElement("div");
    row.className = "profile-row";
    const copy = document.createElement("div");
    const name = document.createElement("p");
    name.className = "profile-name";
    name.textContent = profile.name;
    const meta = document.createElement("p");
    meta.className = "profile-meta" + (profile.status !== "stopped" ? " running" : "");
    meta.textContent = profile.status === "stopped" ? "Stopped" : "Open";
    copy.append(name, meta);
    const actions = document.createElement("div");
    actions.className = "profile-actions";
    actions.append(
      markButton(profile, "alive", "Alive"),
      markButton(profile, "no", "No"),
      markButton(profile, "reserve", "Reserve"),
      openButton(profile),
    );
    row.append(copy, actions);
    list.append(row);
  }
}

function markButton(profile, value, label) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "ghost";
  button.dataset.mark = value;
  button.textContent = label;
  button.setAttribute("aria-pressed", profile.mark === value ? "true" : "false");
  button.addEventListener("click", () => setMark(profile, profile.mark === value ? "" : value));
  return button;
}

function openButton(profile) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "solid";
  button.textContent = opening === profile.uuid ? "Opening" : "Open";
  button.disabled = Boolean(opening);
  button.addEventListener("click", () => openProfile(profile));
  return button;
}

async function setMark(profile, value) {
  profile.mark = value;
  paint();
  try {
    const data = await api("/api/profiles/mark", { uuid: profile.uuid, mark: value });
    board = data.board || board;
    paint();
  } catch (error) {
    showNote(error.message, true);
    load();
  }
}

async function openProfile(profile) {
  opening = profile.uuid;
  showNote(`Opening ${profile.name}`);
  paint();
  try {
    const data = await api("/api/profiles/open", { uuid: profile.uuid });
    board = data.board || board;
    showNote(`${profile.name} is open`);
  } catch (error) {
    showNote(error.message, true);
  } finally {
    opening = "";
    paint();
  }
}

async function load() {
  showNote("Loading the SNAPCHAT desktop");
  try {
    board = await api("/api/profiles");
    showNote("");
    paint();
  } catch (error) {
    board = { profiles: [] };
    paint();
    showNote(error.message, true);
  }
}

document.querySelectorAll(".filters button").forEach((button) => {
  button.addEventListener("click", () => {
    filter = button.dataset.filter;
    document.querySelectorAll(".filters button").forEach((item) => {
      item.setAttribute("aria-pressed", item === button ? "true" : "false");
    });
    paint();
  });
});
findInput.addEventListener("input", paint);
document.querySelector("#reload").addEventListener("click", load);
load();

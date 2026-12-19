"use strict";
const STATUS = {
  idle: "Скажи «Джарвис…»",
  listening: "Слушаю",
  thinking: "Думаю…",
  speaking: "Говорю",
  working: "Делаю на компьютере…",
};
const orb = document.getElementById("orb");

for (const b of document.querySelectorAll("nav button")) {
  b.addEventListener("click", () => {
    for (const x of document.querySelectorAll("nav button, .tab")) x.classList.remove("on");
    b.classList.add("on");
    document.getElementById(b.dataset.tab).classList.add("on");
    if (b.dataset.tab === "diary") loadDiary();
    if (b.dataset.tab === "graph") loadGraph();
  });
}

const events = new EventSource("/events");
events.onmessage = (e) => {
  const s = JSON.parse(e.data);
  orb.dataset.state = s.state;
  document.getElementById("status").textContent = STATUS[s.state] || "";
  if (s.line) document.getElementById("line").textContent = s.line;
};

// A blink now and then, only while idle (no animation runs between blinks).
setInterval(() => {
  if (orb.dataset.state !== "idle" || document.hidden) return;
  orb.classList.add("blink");
  setTimeout(() => orb.classList.remove("blink"), 140);
}, 5200);

async function loadDiary(day) {
  const r = await fetch("/api/diary" + (day ? "?day=" + day : ""));
  const d = await r.json();
  const sel = document.getElementById("days");
  sel.innerHTML = "";
  for (const x of d.days.length ? d.days : [d.day]) {
    const o = document.createElement("option");
    o.value = o.textContent = x;
    o.selected = x === d.day;
    sel.append(o);
  }
  sel.onchange = () => loadDiary(sel.value);
  const list = document.getElementById("entries");
  list.innerHTML = "";
  if (!d.entries.length) list.innerHTML = "<li>Пока пусто.</li>";
  for (const e of d.entries) {
    const li = document.createElement("li");
    li.className = e.who;
    const t = document.createElement("time");
    t.textContent = e.t.slice(11, 16) + " · " + ({ owner: "ты", jarvis: "Jarvis", event: "событие" }[e.who] || e.who);
    li.append(t, document.createTextNode(e.text));
    list.append(li);
  }
  list.scrollTop = list.scrollHeight;
}

async function loadGraph() {
  const g = await (await fetch("/api/graph")).json();
  const svg = document.getElementById("map");
  svg.innerHTML = "";
  const ns = "http://www.w3.org/2000/svg";
  const pos = { me: [0, 0] };
  const topics = g.nodes.filter((n) => n.group === "topic");
  topics.forEach((t, i) => {
    const a = (i / Math.max(topics.length, 1)) * Math.PI * 2;
    pos[t.id] = [Math.cos(a) * 85, Math.sin(a) * 85];
  });
  const kids = {};
  for (const l of g.links) if (l.source !== "me") (kids[l.source] ||= []).push(l.target);
  for (const [topic, list] of Object.entries(kids)) {
    const [tx, ty] = pos[topic];
    const base = Math.atan2(ty, tx);
    list.forEach((id, j) => {
      const a = base + (j - (list.length - 1) / 2) * 0.32;
      pos[id] = [tx + Math.cos(a) * 80, ty + Math.sin(a) * 80];
    });
  }
  for (const l of g.links) {
    const [x1, y1] = pos[l.source], [x2, y2] = pos[l.target];
    const line = document.createElementNS(ns, "line");
    Object.entries({ x1, y1, x2, y2 }).forEach(([k, v]) => line.setAttribute(k, v));
    svg.append(line);
  }
  const color = { me: "#ffffff", topic: "#6aa8ff", fact: "rgba(255,255,255,.7)" };
  const size = { me: 12, topic: 7, fact: 4 };
  for (const n of g.nodes) {
    const [x, y] = pos[n.id] || [0, 0];
    const c = document.createElementNS(ns, "circle");
    c.setAttribute("cx", x); c.setAttribute("cy", y); c.setAttribute("r", size[n.group]);
    c.setAttribute("fill", color[n.group]);
    c.addEventListener("click", () => {
      document.getElementById("fact").textContent = n.text ? `${n.label}: ${n.text}` : n.label;
    });
    svg.append(c);
    if (n.group !== "fact") {
      const t = document.createElementNS(ns, "text");
      t.setAttribute("x", x + size[n.group] + 3); t.setAttribute("y", y + 3);
      t.textContent = n.label;
      svg.append(t);
    }
  }
  if (g.nodes.length === 1) document.getElementById("fact").textContent = "moloko пока ничего не передал: подключи токен.";
}

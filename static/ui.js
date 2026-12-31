// The interface. Everything about documents and answers goes through backend.js.
import backend from "./backend.js";

const $ = id => document.getElementById(id);
const STARTERS = [
  "What is this document about?",
  "What are the important dates or deadlines?",
  "What rules or requirements does it mention?"
];

let status = { documents: [], llm: false };
let chats = [];
let current = null;
let busy = false;
let agentOn = true;
const uploading = new Map();   // file name > progress text

try {
  chats = JSON.parse(sessionStorage.getItem("chats")) || [];
} catch { /* start with no chats */ }

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

let toastTimer;
function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 4000);
}

function saveChats() {
  const kept = chats.map(c => ({ ...c, messages: c.messages.filter(m => !m.pending) }));
  try {
    sessionStorage.setItem("chats", JSON.stringify(kept));
  } catch { /* storage is full or blocked; the chat still works */ }
}

// Text: paragraphs, lists, bold, code and citations. Built as DOM nodes, so
// nothing from a document or a model is ever treated as HTML.
function inline(text, message) {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`|\[\d+\]|【\d+[^】]*】)/).map(part => {
    if (/^\*\*.+\*\*$/.test(part)) return el("strong", {}, ...inline(part.slice(2, -2), message));
    if (/^`.+`$/.test(part)) return el("code", { textContent: part.slice(1, -1) });
    const cited = part.match(/^[[【](\d+)/);
    const source = cited && message.sources?.[cited[1] - 1];
    if (!source) return part;
    return el("button", {
      type: "button", className: "cite", textContent: cited[1],
      title: `${source.source}, page ${source.page}`,
      onclick: () => showSources(message, cited[1] - 1)
    });
  });
}

function richText(message) {
  const blocks = [];
  let list = null;
  let paragraph = null;
  for (const line of message.text.split("\n")) {
    const item = line.match(/^\s*(?:([*•-])|\d+[.)])\s+(.*)/);
    if (!line.trim()) {
      paragraph = null;
    } else if (item) {
      const tag = item[1] ? "ul" : "ol";
      if (list?.localName !== tag) blocks.push(list = el(tag));
      list.append(el("li", {}, ...inline(item[2], message)));
      paragraph = null;
      continue;
    } else {
      list = null;
      if (paragraph) paragraph.append(el("br"));
      else blocks.push(paragraph = el("p"));
      const heading = line.match(/^#{1,6}\s+(.*)/);
      paragraph.append(...(heading ? [el("strong", {}, ...inline(heading[1], message))] : inline(line, message)));
    }
  }
  return blocks;
}

function actions(message, chat) {
  const row = el("div", { className: "actions" });
  if (message.failed) {
    row.append(el("button", { type: "button", textContent: "Try again", onclick: () => retry(chat, message) }));
    return row;
  }
  row.append(el("button", {
    type: "button", textContent: "Copy",
    onclick: () => navigator.clipboard.writeText(message.text)
      .then(() => toast("Copied"), () => toast("Could not copy"))
  }));
  if (message.sources?.length) {
    row.append(el("button", {
      type: "button", textContent: `Sources (${message.sources.length})`,
      onclick: () => showSources(message)
    }));
  }
  for (const step of message.steps || []) {
    row.append(el("span", { textContent: `${step.tool === "count_phrase" ? "Counted" : "Searched"} “${step.input}”` }));
  }
  row.append(el("span", { textContent: `${message.seconds} s` }));
  if (message.tokens) row.append(el("span", { textContent: `${message.tokens} tokens` }));
  return row;
}

function messageNode(message, chat) {
  if (message.role === "user") return el("div", { className: "question", textContent: message.text });
  if (message.pending) {
    return el("div", { className: "reply" }, el("div", { className: "waiting", role: "img", ariaLabel: "Working" }));
  }
  const node = el("div", { className: "reply" }, ...richText(message));
  if (message.failed) node.classList.add("failed");
  if (message.note) node.append(el("p", { className: "quiet", textContent: message.note }));
  node.append(actions(message, chat));
  return node;
}

function renderChat() {
  const messages = current?.messages || [];
  $("empty").hidden = messages.length > 0;
  $("thread").hidden = !messages.length;
  $("thread").replaceChildren(...messages.map(m => messageNode(m, current)));
  $("scroll").scrollTop = $("scroll").scrollHeight;

  $("chatGroup").hidden = !chats.length;
  $("chats").replaceChildren(...chats.map(chat => el("button", {
    type: "button", className: chat === current ? "item active" : "item",
    onclick: () => openChat(chat)
  }, el("span", { textContent: chat.title }))));
}

function renderDocuments() {
  const rows = status.documents.map(doc => el("div", { className: "item", title: doc.source },
    el("span", { textContent: doc.source }),
    el("small", { textContent: doc.pages ? `${doc.pages} p` : "upload again" }),
    el("button", {
      type: "button", className: "remove", textContent: "×", ariaLabel: `Remove ${doc.source}`,
      onclick: () => run(async () => { await backend.remove(doc.id); await refresh(); })
    })));
  for (const [name, progress] of uploading) {
    rows.push(el("div", { className: "item", title: name },
      el("span", { textContent: name }), el("small", { textContent: progress })));
  }
  if (!rows.length) rows.push(el("p", { className: "quiet", textContent: "No documents yet" }));
  $("documents").replaceChildren(...rows);

  const ready = status.documents.length > 0;
  const progress = [...uploading.values()][0];
  $("intro").textContent = progress ? `Preparing your document: ${progress}`
    : ready ? "Ask in English or Bangla. Answers cite the page they come from."
    : "Upload a PDF, then ask about it in English or Bangla.";
  const buttons = ready
    ? STARTERS.map(text => el("button", { type: "button", className: "outline", textContent: text, onclick: () => send(text) }))
    : [el("button", { type: "button", className: "solid", textContent: "Upload PDF", onclick: () => $("file").click() })];
  if (!ready && backend.sample) {
    buttons.push(el("button", { type: "button", className: "outline", textContent: "Use a sample document", onclick: addSample }));
  }
  $("starters").replaceChildren(...(progress && !ready ? [] : buttons));
}

function renderControls() {
  $("agent").setAttribute("aria-pressed", String(agentOn && status.llm));
  $("agent").title = status.llm
    ? "Chooses between searching and counting, and remembers this chat"
    : "Agent mode needs a language model";
  $("send").disabled = busy || !$("question").value.trim();
}

async function refresh() {
  status = await backend.status();
  renderDocuments();
  renderControls();
}

async function run(task) {
  try {
    await task();
  } catch (err) {
    toast(err.message);
  }
}

async function upload(files) {
  for (const file of files) {
    const progress = text => { uploading.set(file.name, text); renderDocuments(); };
    progress("reading");
    try {
      await backend.upload(file, progress);
      toast(`${file.name} is ready`);
    } catch (err) {
      toast(`${file.name}: ${err.message}`);
    }
    uploading.delete(file.name);
    await run(refresh);
  }
}

function addSample() {
  run(async () => {
    const response = await fetch(backend.sample);
    if (!response.ok) throw new Error("The sample document could not be loaded");
    await upload([new File([await response.blob()], backend.sample, { type: "application/pdf" })]);
  });
}

function openChat(chat) {
  current = chat;
  $("panel").hidden = true;
  closeSidebar();
  renderChat();
  $("question").focus();
}

async function send(text) {
  if (busy || !text.trim()) return;
  if (!status.documents.length) {
    toast(uploading.size ? "Your document is still being prepared" : "Upload a PDF first");
    return;
  }
  if (!current) {
    current = { title: text, messages: [] };
    chats.unshift(current);
  }
  $("question").value = "";
  resizeQuestion();
  current.messages.push({ role: "user", text });
  await reply(current, text);
}

async function retry(chat, failed) {
  if (busy) return;
  const at = chat.messages.indexOf(failed);
  const question = chat.messages[at - 1].text;
  chat.messages.splice(at, 1);
  await reply(chat, question, at - 1);
}

async function reply(chat, question, at = chat.messages.length - 1) {
  const history = chat.messages.slice(0, at)
    .filter(m => !m.failed && !m.pending)
    .slice(-8)
    .map(m => ({ role: m.role, content: m.text.slice(0, 4000) }));
  const message = { role: "assistant", text: "", pending: true };
  chat.messages.splice(at + 1, 0, message);
  busy = true;
  renderControls();
  renderChat();

  const start = performance.now();
  try {
    const data = await backend.ask(question, { agent: agentOn && status.llm, history });
    Object.assign(message, {
      text: data.answer, sources: data.sources, steps: data.steps, tokens: data.tokens, note: data.note,
      seconds: ((performance.now() - start) / 1000).toFixed(1)
    });
  } catch (err) {
    Object.assign(message, { text: err.message, failed: true });
  }
  message.pending = false;
  busy = false;
  saveChats();
  renderControls();
  if (current === chat) renderChat();
}

function showSources(message, selected = -1) {
  $("sources").replaceChildren(...message.sources.map((s, i) =>
    el("article", { className: i === selected ? "source selected" : "source" },
      el("h3", { textContent: `${i + 1}. ${s.source}, page ${s.page}` }),
      el("p", { textContent: s.text }))));
  $("panel").hidden = false;
  $("sources").children[selected]?.scrollIntoView({ block: "nearest" });
}

function resizeQuestion() {
  $("question").style.height = "auto";
  $("question").style.height = `${$("question").scrollHeight}px`;
  renderControls();
}

function closeSidebar() {
  $("sidebar").classList.remove("open");
  $("shade").hidden = true;
}

$("ask").onsubmit = e => {
  e.preventDefault();
  send($("question").value.trim());
};
$("question").oninput = resizeQuestion;
$("question").onkeydown = e => {
  // isComposing: Enter may only be accepting a suggestion from a Bangla keyboard.
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    send($("question").value.trim());
  }
};

$("agent").onclick = () => {
  if (!status.llm) {
    if (backend.setKey) $("keyDialog").showModal();
    else toast("Agent mode needs a language model. See .env.example.");
    return;
  }
  agentOn = !agentOn;
  renderControls();
};

$("countForm").onsubmit = e => {
  e.preventDefault();
  run(async () => {
    const { files, missing } = await backend.count($("phrase").value);
    const rows = files.flatMap(f => {
      const most = Math.max(...f.pages.map(p => p.count), 1);
      return [
        el("p", { textContent: `${f.source}: ${f.total} ${f.total === 1 ? "match" : "matches"}` }),
        ...f.pages.map(p => {
          const fill = el("i");
          fill.style.width = `${(p.count / most) * 100}%`;
          return el("div", { className: "bar" },
            el("span", { textContent: `Page ${p.page}` }), el("span", {}, fill), el("b", { textContent: p.count }));
        })
      ];
    });
    for (const name of missing) rows.push(el("p", { textContent: `${name}: upload it again to count` }));
    $("counts").replaceChildren(...(rows.length ? rows : [el("p", { textContent: "Upload a PDF first" })]));
  });
};

$("newChat").onclick = () => openChat(null);
$("closePanel").onclick = () => { $("panel").hidden = true; };
$("menu").onclick = () => {
  $("sidebar").classList.add("open");
  $("shade").hidden = false;
};
$("shade").onclick = closeSidebar;
for (const button of document.querySelectorAll(".attach")) button.onclick = () => $("file").click();
$("file").onchange = () => {
  const files = [...$("file").files];
  $("file").value = "";
  closeSidebar();
  upload(files);
};

let dragDepth = 0;
addEventListener("dragenter", () => { dragDepth += 1; $("dropzone").hidden = false; });
addEventListener("dragleave", () => { dragDepth -= 1; if (dragDepth <= 0) $("dropzone").hidden = true; });
addEventListener("dragover", e => e.preventDefault());
addEventListener("drop", e => {
  e.preventDefault();
  dragDepth = 0;
  $("dropzone").hidden = true;
  upload([...e.dataTransfer.files]);
});

const root = document.documentElement;
try { root.style.colorScheme = localStorage.getItem("theme") || ""; } catch { /* use the system theme */ }
$("theme").onclick = () => {
  const dark = root.style.colorScheme
    ? root.style.colorScheme === "dark"
    : matchMedia("(prefers-color-scheme: dark)").matches;
  root.style.colorScheme = dark ? "light" : "dark";
  try { localStorage.setItem("theme", root.style.colorScheme); } catch { /* lasts for this visit */ }
};

if (backend.notice) $("notice").append(` ${backend.notice}`);
$("settings").hidden = !backend.setKey;
$("settings").onclick = () => $("keyDialog").showModal();
$("cancelKey").onclick = () => $("keyDialog").close();
$("keyForm").onsubmit = () => {
  backend.setKey($("key").value.trim());
  run(refresh);
};

renderChat();
renderDocuments();
run(refresh);

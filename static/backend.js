// Talks to the Python server (app.py). docs/backend.js offers the same functions
// without a server.

// Keeps visitors of a public demo apart; lasts until the tab is closed.
let sessionId = sessionStorage.getItem("sessionId");
if (!sessionId) {
  sessionId = Array.from(crypto.getRandomValues(new Uint8Array(16)),
    b => b.toString(16).padStart(2, "0")).join("");
  sessionStorage.setItem("sessionId", sessionId);
}

async function call(url, options = {}) {
  let response;
  try {
    response = await fetch(url, { ...options, headers: { ...options.headers, "X-Session-Id": sessionId } });
  } catch {
    throw new Error("The server cannot be reached");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : `Request failed (${response.status})`);
  }
  return data;
}

const post = (url, body) => call(url, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body)
});

export default {
  status: () => call("documents"),
  remove: id => call(`documents/${id}`, { method: "DELETE" }),
  count: phrase => post("count", { phrase }),
  ask: (question, { agent, history }) => agent ? post("agent", { question, history }) : post("ask", { question }),
  upload(file, progress) {
    progress("indexing");
    const body = new FormData();
    body.append("file", file);
    return call("upload", { method: "POST", body });
  }
};

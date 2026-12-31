// Run with: node tests/proxy_test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import worker, { DailyLimits } from "../proxy/worker.js";

const ORIGIN = "https://page.example";
let sent = [];
let groq = () => Response.json({ id: "x", choices: [{ message: { role: "assistant", content: "hi" } }], usage: { total_tokens: 5 } });
globalThis.fetch = async (url, options) => { sent.push({ url, ...options }); return groq(); };
console.error = () => {};

function newEnv() {
  const data = new Map();
  const storage = {
    get: async key => data.get(key), put: async (key, value) => data.set(key, value), deleteAll: async () => data.clear()
  };
  const limits = new DailyLimits({ storage });
  return {
    ORIGIN, GROQ_API_KEY: "secret", data,
    LIMITS: { idFromName: name => name, get: () => ({ fetch: url => limits.fetch(new Request(url)) }) }
  };
}

const question = { agent: true, messages: [{ role: "user", content: "q" }] };
const call = (env, { method = "POST", origin = ORIGIN, ip = "1.1.1.1", body = JSON.stringify(question) } = {}) =>
  worker.fetch(new Request("https://proxy.example/", {
    method, headers: { Origin: origin, "CF-Connecting-IP": ip }, body: method === "POST" ? body : undefined
  }), env);

test("adds the key, model and instructions itself", async () => {
  sent = [];
  const body = JSON.stringify({ ...question, model: "other", max_completion_tokens: 99999 });
  const response = await call(newEnv(), { body });
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("Access-Control-Allow-Origin"), ORIGIN);
  assert.deepEqual(await response.json(), { choices: [{ message: { role: "assistant", content: "hi" } }], usage: { total_tokens: 5 } });
  const request = JSON.parse(sent[0].body);
  assert.equal(sent[0].headers.Authorization, "Bearer secret");
  assert.equal(request.model, "openai/gpt-oss-20b");
  assert.equal(request.max_completion_tokens, 2000);
  assert.deepEqual(request.messages.map(m => m.role), ["system", "user"]);
  assert.equal(request.tool_choice, "auto");
});

test("refuses other pages and other kinds of request", async () => {
  sent = [];
  const env = newEnv();
  assert.equal((await call(env, { origin: "https://evil.example" })).status, 403);
  assert.equal((await call(env, { method: "GET" })).status, 405);
  assert.equal((await call(env, { method: "OPTIONS" })).status, 204);
  for (const body of ["no json", "null", "{}", '{"messages":[]}', '{"messages":[{"role":"system","content":"x"}]}',
    '{"messages":[{"role":"user","content":[]}]}', JSON.stringify({ messages: [{ role: "user", content: "x".repeat(60001) }] })]) {
    assert.equal((await call(env, { body })).status, 400, body.slice(0, 40));
  }
  assert.equal(sent.length, 0);
});

test("limits each visitor per day and stores no address", async () => {
  const env = newEnv();
  for (let i = 0; i < 30; i += 1) assert.equal((await call(env)).status, 200);
  assert.equal((await call(env)).status, 429);
  assert.equal((await call(env, { ip: "2.2.2.2" })).status, 200);
  assert.ok(![...env.data.keys()].some(key => key.includes("1.1.1.1")));
  env.data.set("day", "2000-01-01");
  assert.equal((await call(env)).status, 200);
});

test("does not pass on error details", async () => {
  const original = groq;
  groq = () => Response.json({ error: { message: "limit for organization org_123" } }, { status: 429 });
  const response = await call(newEnv());
  assert.equal(response.status, 429);
  assert.ok(!(await response.text()).includes("org_123"));
  groq = () => new Response("bad key", { status: 401 });
  assert.equal((await call(newEnv())).status, 502);
  groq = original;
});

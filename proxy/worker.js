// A small Cloudflare Worker that lets visitors of the page in docs/ get written
// answers without a key. It keeps the Groq key secret, only accepts this app's own
// kind of request, and limits how much one visitor can use per day.
import { llmRequest } from "../docs/llm.js";

const GROQ_URL = "https://api.groq.com/openai/v1/chat/completions";
const DAILY_LIMIT = 30;     // requests per visitor; one agent answer usually takes two
const MAX_LENGTH = 60000;   // characters in one request
const ROLES = ["user", "assistant", "tool"];

function validMessages(messages) {
  return Array.isArray(messages) && messages.length > 0 && messages.length <= 40
    && messages.every(m => ROLES.includes(m?.role) && typeof m.content === "string");
}

// The address is only stored as a hash that changes every day.
async function visitorId(request, day) {
  const address = request.headers.get("CF-Connecting-IP") || "unknown";
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${day} ${address}`));
  return [...new Uint8Array(hash)].map(b => b.toString(16).padStart(2, "0")).join("");
}

async function withinLimit(request, env) {
  const day = new Date().toISOString().slice(0, 10);
  const url = `https://limits/?day=${day}&visitor=${await visitorId(request, day)}`;
  const response = await env.LIMITS.get(env.LIMITS.idFromName("daily")).fetch(url);
  return response.ok;
}

// Counts the requests of each visitor for the current day.
export class DailyLimits {
  constructor(state) {
    this.storage = state.storage;
  }

  async fetch(request) {
    const { searchParams } = new URL(request.url);
    const day = searchParams.get("day");
    const visitor = searchParams.get("visitor");
    if (await this.storage.get("day") !== day) {
      await this.storage.deleteAll();
      await this.storage.put("day", day);
    }
    const used = await this.storage.get(visitor) || 0;
    if (used >= DAILY_LIMIT) return new Response(null, { status: 429 });
    await this.storage.put(visitor, used + 1);
    return new Response(null, { status: 204 });
  }
}

export default {
  async fetch(request, env) {
    const headers = {
      "Access-Control-Allow-Origin": env.ORIGIN,
      "Access-Control-Allow-Headers": "Content-Type",
      "Access-Control-Max-Age": "86400",
      Vary: "Origin"
    };
    const refuse = (status, error) => Response.json({ error }, { status, headers });

    if (request.headers.get("Origin") !== env.ORIGIN) return refuse(403, "This service only works from its own page");
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers });
    if (request.method !== "POST") return refuse(405, "Use POST");

    const text = await request.text();
    let body;
    try {
      body = JSON.parse(text);
    } catch { /* refused below */ }
    if (text.length > MAX_LENGTH || !validMessages(body?.messages)) return refuse(400, "Bad request");
    if (!await withinLimit(request, env)) return refuse(429, "The daily limit for written answers is reached.");

    let response;
    try {
      response = await fetch(GROQ_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${env.GROQ_API_KEY}` },
        body: JSON.stringify(llmRequest(body))
      });
    } catch {
      return refuse(502, "Written answers are not available right now.");
    }
    // Error details from Groq name the account, so they are logged and not passed on.
    if (!response.ok) {
      console.error("Groq", response.status, (await response.text()).slice(0, 300));
      return response.status === 429
        ? refuse(429, "Written answers are busy right now.")
        : refuse(502, "Written answers are not available right now.");
    }
    const { choices, usage } = await response.json();
    return Response.json({ choices: [{ message: choices[0].message }], usage }, { headers });
  }
};

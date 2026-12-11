// Optional, explicitly requested use of the local Google AI Mode service bundled with ImageGen.
import { randomUUID } from "node:crypto";

const endpoint = "http://127.0.0.1:15551";
const conversations = new Map();

async function request(path, timeout) {
  const response = await fetch(endpoint + path, { signal: AbortSignal.timeout(timeout),
    credentials: "omit", redirect: "error", headers: { Accept: "application/json" } });
  if (!response.ok) {
    await response.body?.cancel();
    return { status: response.status };
  }
  let size = 0;
  const bytes = [];
  for await (const chunk of response.body) {
    size += chunk.length;
    if (size > 512000) throw Error("oversize");
    bytes.push(chunk);
  }
  return { status:response.status, data:JSON.parse(Buffer.concat(bytes).toString("utf8")) };
}

export async function imageGenReady() {
  try {
    const { data } = await request("/health", 1300);
    return data?.status === "ok" && data.extension_connected === true &&
      /^\d+\.\d+\.\d+$/u.test(data.imagegen_extension_revision ?? "") && Number.isInteger(data.pending_images);
  } catch { return false; }
}

export function googleAIOutput(reply, limit) {
  if (reply?.error || typeof reply?.markdown !== "string") {
    const error = String(reply?.error ?? "");
    const status = /captcha|unusual traffic/iu.test(error) ? "blocked" :
      /thread|resume/iu.test(error) ? "conversation_unavailable" :
      /login|sign.?in/iu.test(error) ? "sign_in_required" : "ai_answer_unavailable";
    return {status, results:[]};
  }
  const sources = new Map();
  const add = value => {
    if (typeof value !== "string" || value.length > 2400 || sources.size >= limit) return;
    try {
      const url = new URL(value);
      if (!/^https?:$/u.test(url.protocol) || url.username || url.password ||
        /^(?:(?:www|accounts|policies|consent|support|myaccount|myactivity|feedback)\.)?google\.[a-z.]+$/iu.test(url.hostname)) return;
      url.hash = url.hash.slice(1).split(":~:")[0];
      sources.set(url.href, {title:url.hostname, url:url.href});
    } catch { /* An incomplete citation cannot be attributed. */ }
  };
  if (Array.isArray(reply.citations)) for (const citation of reply.citations) {
    add(typeof citation === "string" ? citation : citation?.url);
  }
  const answer = reply.markdown.replace(/\\([\[\]])/gu, "$1")
    .replace(/\s*\[(?:Начало выделения|Start of highlight)\]\s*/giu, "")
    .replace(/\s*\[(?:Конец выделения|End of highlight)\]/giu, "")
    .replace(/\[([^\]\n]*)\]\((https?:\/\/[^\s)]+)\)/gu, (_, label, url) => { add(url); return label; })
    .replace(/[ \t]+([.,!?])/gu, "$1").replace(/\n{3,}/gu, "\n\n").trim().slice(0, 10000);
  if (!answer) return { status:"ai_answer_unavailable", results:[] };
  return {status:"ok",answer,results:[...sources.values()]};
}

export async function askImageGen(args, bridge) {
  const fail = status => ({status, results:[]});
  if (bridge.status !== "ready" || bridge.connected_profiles !== 1) return fail("extension_disconnected");
  if (bridge.default_visibility !== "auto") return fail("imagegen_visibility_required");
  const account = args.google_account ?? bridge.google_account;
  if (account !== undefined && !bridge.google_accounts?.includes(account)) return fail("google_account_unavailable");
  for (const [key, state] of conversations) if (state.until <= Date.now()) conversations.delete(key);
  const old = conversations.get(args.conversation_id);
  if (args.conversation_id && (!old || old.account !== account)) return fail("conversation_unavailable");
  if (!await imageGenReady()) return fail("imagegen_unavailable");
  const params = new URLSearchParams({ q:args.query, mode:"fast", close_thread:"true" });
  if (account !== undefined) params.set("authuser",String(account));
  if (args.language) params.set("hl",args.language);
  if (args.country) params.set("gl",args.country);
  if (old) params.set("thread_id",old.thread);
  let response;
  try { response = await request("/ask?" + params, 59000); }
  catch { return fail("imagegen_unconfirmed"); }
  if (response.status === 404 && old) return fail("conversation_unavailable");
  if (response.status === 409) return fail("bridge_busy");
  if (response.status !== 200) return fail("imagegen_unconfirmed");
  const value = googleAIOutput(response.data, args.limit);
  if (value.status !== "ok") return value;
  const thread = response.data.thread_id;
  if (old && old.thread !== thread) return fail("conversation_unavailable");
  if (/^[a-f0-9]{12}$/iu.test(thread ?? "")) {
    const id = args.conversation_id ?? randomUUID();
    conversations.set(id, {thread,account,until:Date.now()+30*60*1000});
    value.conversation_id = id;
  }
  return { ...value, ...(account === undefined ? {} : {requested_google_account:account}) };
}

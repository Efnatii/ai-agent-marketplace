// Chat URLs stay in the extension. The caller only receives a short-lived, profile-bound handle.
export async function chatTarget(job, account) {
  const url = new URL(job.url);
  if (!job.conversation_id) return url;
  const key = "chat:" + job.conversation_id;
  const saved = (await chrome.storage.session.get(key))[key];
  if (!saved || saved.provider !== job.provider || saved.account !== account || saved.expires < Date.now()) return null;
  const previous = new URL(saved.url);
  return previous.origin === url.origin ? previous : null;
}

export async function saveConversation(job, account, address) {
  const url = new URL(address);
  if (url.origin !== new URL(job.url).origin || url.pathname === "/" || /^\/(?:u\/\d+\/)?app\/?$/u.test(url.pathname)) {
    return;
  }
  const id = job.conversation_id ?? crypto.randomUUID();
  await chrome.storage.session.set({
    ["chat:" + id]: { url: url.origin + url.pathname, provider: job.provider, account, expires: Date.now() + 3600000 },
  });
  return id;
}

// Serialized by scripting.executeScript. Only operate on the provider's chat composer.
export async function askAssistant(prompt, limit, continuing, frameId) {
  const document = frameId ? globalThis.document.getElementById(frameId)?.contentDocument : globalThis.document;
  if (!document) return { status: "hidden_render_unavailable", results: [] };
  const location = document.location;
  const google = location.hostname === "gemini.google.com";
  if (!google && location.hostname !== "alice.yandex.ru") return { status: "unavailable", results: [] };
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
  const visible = node => node.getClientRects().length > 0;
  const find = selector => [...document.querySelectorAll(selector)].find(visible);
  const inputSelector = google
    ? "rich-textarea [contenteditable=true], .ql-editor[contenteditable=true], [role=textbox][contenteditable=true]"
    : "main textarea, [class*='Composer'] textarea, textarea[placeholder], [contenteditable=true][role=textbox]";
  const responseSelector = google
    ? "model-response message-content, model-response .markdown, [data-test-id='model-response-text']"
    : "[data-message-author-role=assistant], [data-testid='assistant-message'], [class*='Message_assistant']," +
      "[class*='Message-Text'] [class*='Markdown'], [class*='AssistantMessage'], [class*='Message_role_assistant'], " +
      "[class*='Message-Bot'], [class*='Markdown'], .assistant-message";
  const answer = () => [...document.querySelectorAll(responseSelector)].filter(visible).at(-1);
  let input;
  for (let attempt = 0; attempt < 30; attempt++) {
    if (find("#captcha-form, [class*='CaptchaCheckbox']")) return { status: "blocked", results: [] };
    input = find(inputSelector);
    if (input && (!continuing || answer())) break;
    await wait(300);
  }
  if (continuing && !answer()) return { status: "conversation_unavailable", results: [] };
  if (!input) {
    const signIn = /войдите в аккаунт|sign in to (?:continue|use)|войти с яндекс id/iu.test(document.body.innerText);
    return { status: signIn ? "sign_in_required" : "chat_input_unavailable", results: [] };
  }
  const previous = answer()?.innerText;
  if (!continuing && previous) return { status: "conversation_unavailable", results: [] };
  if ((input.value ?? input.innerText).trim()) return { status: "chat_input_unavailable", results: [] };
  input.focus();
  if (input.tagName === "TEXTAREA") {
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(input, prompt);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  } else {
    document.execCommand("insertText", false, prompt);
  }
  await wait(450);
  if ((input.value ?? input.innerText).trim() !== prompt.trim()) return { status: "chat_input_unavailable", results: [] };
  const send = find("button.send-button, button[aria-label*='Отправить'], button[aria-label*='Send message' i]," +
    "button[data-testid*='send'], button[class*='SendButton'], button[class*='SubmitButton']") ??
    input.closest("form")?.querySelector("button[type=submit]");
  if (!send || send.disabled || send.getAttribute("aria-disabled") === "true") {
    return { status: "chat_input_unavailable", results: [] };
  }
  send.click();
  let last = "";
  let stable = 0;
  const deadline = Date.now() + 34500;
  while (Date.now() < deadline) {
    await wait(550);
    const node = answer();
    const text = node?.innerText?.trim();
    if (!text || text === previous || text === prompt || find("button[aria-label*='Stop response' i], " +
        "button[aria-label*='Остановить'], button[aria-label*='Stop generating' i]")) continue;
    stable = text === last ? stable + 1 : 0;
    last = text;
    if (stable < 4) continue;
    const results = [];
    for (const link of node.querySelectorAll("a[href]")) {
      if (/^https?:$/u.test(link.protocol) && link.hostname !== location.hostname &&
          !results.some(row => row.url === link.href)) {
        results.push({ title: (link.innerText || link.hostname).slice(0, 250), url: link.href });
      }
      if (results.length >= limit) break;
    }
    return { status: "ok", answer: text.slice(0, 10000), results, location: location.href };
  }
  return { status: "chat_response_timeout", results: [] };
}

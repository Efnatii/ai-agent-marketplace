// Chat URLs stay in the extension. The caller only receives a short-lived, profile-bound handle.
export async function chatTarget(job, account, profile) {
  const url = new URL(job.url);
  if (!job.conversation_id) return url;
  const key = "chat:" + job.conversation_id;
  const saved = (await chrome.storage.session.get(key))[key];
  if (!saved || saved.provider !== job.provider || (saved.mode ?? "chat") !== (job.mode ?? "chat") || saved.account !== account ||
      saved.profile !== profile || saved.expires < Date.now()) return null;
  const previous = new URL(saved.url);
  if (previous.origin !== url.origin) return null;
  if (job.mode === "ai_mode" && !validThread(previous)) return null;
  return previous;
}

function validThread(url) {
  return url.origin === "https://www.google.com" && url.pathname === "/search" &&
    !url.username && !url.password && url.searchParams.get("udm") === "50" &&
    Boolean(url.searchParams.get("mstk") && url.searchParams.get("mtid"));
}

export async function saveConversation(job, account, address, profile) {
  const url = new URL(address);
  if (url.origin !== new URL(job.url).origin || url.pathname === "/" || /^\/(?:u\/\d+\/)?app\/?$/u.test(url.pathname)) {
    return;
  }
  if (job.mode === "ai_mode" && !validThread(url)) return;
  const id = job.conversation_id ?? crypto.randomUUID();
  await chrome.storage.session.set({
    ["chat:" + id]: { url: job.mode === "ai_mode" ? url.href : url.origin + url.pathname,
      mode: job.mode ?? "chat", provider: job.provider, account, profile, expires: Date.now() + 3600000 },
  });
  return id;
}

// Serialized by scripting.executeScript. Only operate on the provider's chat composer.
export async function askAssistant(prompt, limit = 5, continuing = false, frameId, offscreen = false) {
  const document = frameId ? globalThis.document.getElementById(frameId)?.contentDocument : globalThis.document;
  if (!document) return { status: "hidden_render_unavailable", results: [] };
  const location = document.location;
  const google = location.hostname === "gemini.google.com";
  if (!google && location.hostname !== "alice.yandex.ru") return { status: "unavailable", results: [] };
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
  const fail = status => ({ status, results: [] });
  // An active browser tab can belong to a collapsed Codex panel.
  const collapsed = () => !google && !frameId && !offscreen && document.visibilityState === "hidden";
  if (collapsed()) {
    for (let n=0; n<12 && collapsed(); n++) await wait(200);
    if (collapsed()) return fail("chat_input_unavailable");
  }
  // Chromium may not lay out an extension offscreen document (0 × 0).
  // Only there, check the control and each ancestor instead of box dimensions.
  const visible = el => {
    if (el.closest("[hidden],[aria-hidden=true],[inert]")) return false;
    const w = el.ownerDocument.defaultView;
    if (w.getComputedStyle(el).visibility !== "visible") return false;
    if (el.getClientRects().length) return true;
    if (!offscreen || w.innerWidth || w.innerHeight) return false;
    for (let node=el; node; node=node.parentElement) {
      const css = w.getComputedStyle(node);
      if (css.display === "none" || css.opacity === "0") return false;
    }
    return true;
  };
  const find = selector => [...document.querySelectorAll(selector)].find(visible);
  const gate = () => {
    if (/gemini.{0,55}(?:недоступ|не поддержива|не работает).{0,45}(?:регион|стран)|gemini.{0,50}(?:not|isn't|isn’t) (?:currently )?(?:available|supported).{0,35}(?:country|region)/iu.test(
      document.body?.innerText ?? "")) return "region_unavailable";
    if (find("#captcha-form, [class*='CaptchaCheckbox'], form[action*='/captcha']")) return "blocked";
    if (/войдите в аккаунт, чтобы|sign in to (?:continue|use)|войти с яндекс id|войдите, чтобы продолжить|вам необходимо авторизоваться/iu.test(
      document.body?.innerText ?? "")) return "sign_in_required";
    return null;
  };
  const editor = () => google
    ? find("rich-textarea .ql-editor[contenteditable=true], .ql-editor[role=textbox][contenteditable=true]") ??
      find("rich-textarea [contenteditable=true], [role=textbox][contenteditable=true], textarea[aria-label*='Gemini'], " +
        ".ql-editor[contenteditable=plaintext-only], [contenteditable][aria-label*='Gemini']:not([contenteditable=false])")
    : find("textarea.AliceInput-Textarea") ??
      find("main textarea, [class*='Composer'] textarea, textarea[placeholder], [contenteditable=true][role=textbox]");
  const responseSelector = google
    ? "model-response message-content, model-response .markdown, [data-test-id='model-response-text']"
    : ".MessageBubble-Container_type_text [data-testid='markdown-text'], [data-message-author-role=assistant], " +
      "[data-testid='assistant-message'], [class*='Message_assistant'], [class*='AssistantMessage'], " +
      "[class*='Message_role_assistant'], [class*='Message-Bot'], .assistant-message, .FuturisMarkdown";
  const normalize = value => String(value ?? "").replace(/[\u200b\ufeff]/gu, "").replace(/\s+/gu, " ").trim();
  const answers = () => [...document.querySelectorAll(responseSelector)].filter(node =>
    visible(node) && !node.closest("[data-message-author-role=user], [class*='_author_user'], [class*='_type_user'], user-query") &&
    !node.closest(".Message_from_user, .MessageBubble-Container_from-user, .AliceTextBubble_from_user") &&
    normalize(node.innerText) && normalize(node.innerText) !== normalize(prompt));
  const busy = () => find("button[aria-label*='Stop response' i], button[aria-label*='Остановить ответ'], " +
    "button[aria-label='Остановить'], button[aria-label='Алиса, стоп'], button[aria-label*='Stop generating' i]");
  let input;
  let ready = false;
  let stableSince, signature;
  for (let attempt = 0; attempt < 40; attempt++) {
    const next = editor();
    const prior = answers();
    const state = [location.pathname, prior.length, normalize(prior.at(-1)?.innerText)].join("\n");
    if (next !== input || state !== signature || busy()) stableSince = undefined;
    signature = state;
    input = next;
    if (input && !input.disabled && !input.readOnly && !busy() && (!continuing || prior.length)) {
      if (normalize(input.value ?? input.innerText)) return fail("chat_draft_present");
      stableSince ??= Date.now();
      // Alice first paints a usable-looking composer before the restored thread
      // and its send handler are ready. Wait for the same editor and last answer.
      if (Date.now() - stableSince >= (google ? 300 : continuing ? 1800 : 900)) {
        ready = true;
        break;
      }
    } else stableSince = undefined;
    await wait(300);
  }
  const gateStatus = gate();
  if (gateStatus) return fail(gateStatus);
  const previous = answers();
  if (continuing !== Boolean(previous.length)) return fail("conversation_unavailable");
  if (!ready || !input || input.disabled || input.readOnly) {
    if (google && find("a[href*='accounts.google.com/ServiceLogin'], a[href*='accounts.google.com/AccountChooser']")) {
      return fail("sign_in_required");
    }
    return fail("chat_input_unavailable");
  }
  const read = () => normalize(input.value ?? input.innerText);
  if (read()) return fail("chat_draft_present");
  if (collapsed()) return fail("chat_input_unavailable");
  input.focus({ preventScroll: true });
  const view = document.defaultView;
  if (input.tagName === "TEXTAREA") {
    // Let the active editor deliver its normal editing events. A page may
    // update its draft before the handler that sends messages has mounted.
    if (!google && !offscreen && document.activeElement === input && input.matches(".AliceInput-Textarea")) {
      document.execCommand("insertText", false, prompt);
    }
    if (!read()) {
      Object.getOwnPropertyDescriptor(view.HTMLTextAreaElement.prototype, "value").set.call(input, prompt);
      input.dispatchEvent(new view.InputEvent("input", { bubbles: true, composed: true, inputType: "insertText", data: prompt }));
    }
  } else {
    document.execCommand("insertText", false, prompt);
    if (!read()) {
      input.textContent = prompt;
      input.dispatchEvent(new view.InputEvent("input", { bubbles: true, inputType: "insertText", data: prompt }));
    }
  }
  const enabled = button => visible(button) && !button.disabled && button.getAttribute("aria-disabled") !== "true";
  const settle = !google && input.matches("textarea.AliceInput-Textarea") ? 1350 : 0;
  let send, candidate, enabledSince;
  for (let attempt = 0; attempt < 28; attempt++) {
    await wait(170);
    if (input !== editor() || read() !== normalize(prompt) || busy()) return fail("chat_write_failed");
    send = undefined;
    const selectors = google
      ? ["button[aria-label='Отправить сообщение'], button[aria-label='Send message' i], button[aria-label='Отправить']", "button.send-button"]
      : ["button[data-testid=oknyx][aria-label='Отправить'], button.StandaloneOknyx_arrow", "button[aria-label='Отправить']"];
    for (const selector of [...selectors, "button[data-testid='send'], button[class*='SendButton']"]) {
      send = [...document.querySelectorAll(selector)].find(enabled);
      if (send) break;
    }
    send ??= [...input.closest("form")?.querySelectorAll("button[type=submit]") ?? []].find(enabled);
    if (send && send === candidate && Date.now() - enabledSince >= settle) break;
    if (send !== candidate) enabledSince = Date.now();
    candidate = send;
    send = undefined;
  }
  if (read() !== normalize(prompt) || input !== editor() || !input.isConnected) return fail("chat_write_failed");
  if (!send) return fail(gate() ?? "chat_send_unavailable");
  if (gate()) return fail(gate());
  if ([location.pathname, answers().length, normalize(answers().at(-1)?.innerText)].join("\n") !== signature) {
    return fail("conversation_unavailable");
  }
  const oldText = normalize(previous.at(-1)?.innerText);
  // The Alice composer, including in an embedded page, can keep the draft after a scripted
  // button click. Use its Enter handler once. Never try a second submit method
  // if the first one has an ambiguous outcome.
  const aliceEditor = !google && !offscreen && input.matches("textarea.AliceInput-Textarea") &&
    send.matches("button.StandaloneOknyx_arrow[data-testid=oknyx][aria-label='Отправить']");
  if (aliceEditor) {
    if (document.activeElement !== input || normalize(input.value) !== normalize(prompt)) return fail("chat_write_failed");
    const key = { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true, composed: true };
    input.dispatchEvent(new view.KeyboardEvent("keydown", key));
    input.dispatchEvent(new view.KeyboardEvent("keyup", key));
  } else {
    send.click();
  }
  let last = "";
  let stable = 0;
  let received = false;
  const deadline = Date.now() + 31500;
  while (Date.now() < deadline) {
    await wait(550);
    if (gate()) return fail(gate());
    const nodes = answers();
    const node = nodes.at(-1);
    const text = node?.innerText?.trim();
    if (!text || (nodes.length <= previous.length && normalize(text) === oldText)) continue;
    received = true;
    if (busy()) {
      stable = 0;
      continue;
    }
    stable = text === last ? stable + 1 : 0;
    last = text;
    if (stable < 4) continue;
    const results = [];
    for (const link of node.querySelectorAll("a[href]")) {
      if (/^https?:$/u.test(link.protocol) && link.hostname !== location.hostname && !link.username && !link.password &&
          !results.some(row => row.url === link.href)) {
        results.push({ title: (link.innerText || link.hostname).slice(0, 250), url: link.href });
      }
      if (results.length >= limit) break;
    }
    return { status: "ok", answer: text.slice(0, 10000), results, location: location.href };
  }
  if (!received && read() === normalize(prompt)) {
    // Undo only the text we inserted into this previously empty editor.
    // Never submit again when the delivery outcome is uncertain.
    if (!google && input === editor() && input.isConnected && input.tagName === "TEXTAREA" &&
        input.value === prompt && location.pathname === signature.split("\n")[0] && !busy() && !gate() &&
        answers().length===previous.length) {
      Object.getOwnPropertyDescriptor(view.HTMLTextAreaElement.prototype,"value").set.call(input,"");
      input.dispatchEvent(new view.InputEvent("input",{bubbles:true,composed:true,inputType:"deleteContentBackward"}));
      await wait(350);
    }
    return fail("chat_send_unconfirmed");
  }
  return fail("chat_response_timeout");
}

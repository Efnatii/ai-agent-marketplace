import { extractResults } from "./serp-dom.mjs?v=1.8.0";
import { askAssistant } from "./assistant.mjs?v=1.8.0";

// All DOM operations below run in the actual page, or its dedicated child frame.
// Never re-submit when a navigation or a transport failure makes delivery uncertain.
async function continueMode(prompt, thread, profile, frameId, offscreen) {
  const doc = frameId ? document.getElementById(frameId)?.contentDocument : document;
  const fail = status => ({status, results:[]});
  if (!doc) return fail("hidden_render_unavailable");
  const win = doc.defaultView;
  const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
  // Chromium may not lay out an extension offscreen document (0 × 0).
  // Only there, check the control and each ancestor instead of box dimensions.
  const shown = el => {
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
  const editor = () => [...doc.querySelectorAll("textarea.ITIRGe, textarea[placeholder='Задайте вопрос'], " +
    "textarea[placeholder='Ask anything' i], textarea[placeholder*='follow-up' i]")].find(shown);
  const responses = () => [...doc.querySelectorAll("[data-subtree=aimc] [data-container-id=main-col]")];
  const check = () => {
    const url = new URL(doc.location.href);
    if (url.origin !== "https://www.google.com" || url.pathname !== "/search" ||
        url.searchParams.get("udm") !== "50" || url.searchParams.get("mtid") !== thread ||
        !url.searchParams.get("mstk")) return "conversation_unavailable";
    if (doc.querySelector("#captcha-form, form[action*='/captcha']")) return "blocked";
    if (profile) {
      const account = [...doc.querySelectorAll("a[aria-label],button[aria-label]")]
        .map(n => n.getAttribute("aria-label")).find(t => /^(?:Google Account|Аккаунт Google)\s*:/iu.test(t));
      const email = account?.match(/[\w.+-]+@[\w.-]+\.[a-z]{2,}/iu)?.[0].toLowerCase();
      if (email !== profile) return "google_account_mismatch";
    }
  };
  let input, last, since;
  for (let i=0; i<36; i++) {
    const current = editor(), answer = responses().at(-1);
    if (input !== current || last !== answer) since = undefined;
    input = current;
    last = answer;
    if (input && !input.disabled && !input.readOnly && last?.querySelector("[data-snt]") && !check()) {
      if (input.value.trim()) return fail("chat_draft_present");
      since ??= Date.now();
      if (Date.now() - since >= 750) break;
    } else since = undefined;
    await delay(240);
  }
  if (check()) return fail(check());
  if (!since || Date.now()-since < 750 || !input || !last) return fail("chat_input_unavailable");
  if (input.value.trim()) return fail("chat_draft_present");
  const before = responses().length;
  input.focus({preventScroll:true});
  Object.getOwnPropertyDescriptor(win.HTMLTextAreaElement.prototype,"value").set.call(input,prompt);
  input.dispatchEvent(new win.InputEvent("input",{bubbles:true,inputType:"insertText",data:prompt}));
  for (let i=0; i<12; i++) {
    await delay(150);
    if (check()) return fail(check());
    if (input !== editor() || !input.isConnected || input.value !== prompt || last !== responses().at(-1))
      return fail("chat_write_failed");
    // The compact embedded composer can omit the send button. Enter is
    // scoped to its exact empty-before-write textarea. Never click afterwards.
    if (frameId && input.matches("textarea.ITIRGe") && !input.disabled && !input.readOnly &&
        !input.closest("[aria-disabled=true]") && doc.activeElement === input && i >= 2) {
      const key = {key:"Enter",code:"Enter",keyCode:13,which:13,bubbles:true,cancelable:true,composed:true};
      input.dispatchEvent(new win.KeyboardEvent("keydown",key));
      input.dispatchEvent(new win.KeyboardEvent("keyup",key));
      return {before};
    }
    const buttons = [...doc.querySelectorAll("button[aria-label='Отправить'], button[aria-label='Send' i], " +
      "button[aria-label='Submit' i]")].filter(el=>shown(el) && !el.disabled && el.getAttribute("aria-disabled") !== "true");
    if (buttons.length !== 1 || (frameId && i < 2)) continue;
    buttons[0].click();
    return {before};
  }
  return fail("chat_send_unavailable");
}

// Open only a Google product viewer, never an outbound link, cart or checkout.
// The panel can contain several shops and can retain the previous product.
export async function resolveOffers(rows, frameId, offscreen) {
  const doc = frameId ? document.getElementById(frameId)?.contentDocument : document;
  if (!doc || doc.location.origin !== "https://www.google.com" || doc.location.pathname !== "/search" ||
      new URL(doc.location.href).searchParams.get("udm") !== "28") return rows;
  const delay = ms => new Promise(resolve => setTimeout(resolve,ms));
  const end = Date.now()+8500;
  const norm = s => String(s ?? "").normalize("NFKC").toLowerCase().replace(/\s+/gu," ").trim();
  // Chromium may not lay out an extension offscreen document (0 × 0).
  // Only there, check the control and each ancestor instead of box dimensions.
  const shown = el => {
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
  const dialogs = () => [...doc.querySelectorAll("[role=dialog][aria-label]")].filter(shown);
  for (const row of rows) {
    if (Date.now() >= end || dialogs().length) break;
    if (row.url || !row.source_url || !row.merchant || !row.price || !row.title) continue;
    const matches = [...doc.querySelectorAll("[data-pid][data-cid]")].filter(card =>
      norm(card.querySelector("h3,h4,[role=heading],.gkQHve,.tAxDx")?.innerText) === norm(row.title) &&
      norm(card.querySelector(".WJMUdc,[itemprop=seller]")?.innerText) === norm(row.merchant) &&
      norm(card.querySelector(".DzWaXc,[itemprop=price]")?.innerText) === norm(row.price));
    if (matches.length !== 1) continue;
    const open = [...matches[0].querySelectorAll("product-viewer-entrypoint [role=button][aria-label]")].find(el=>
      shown(el) && !el.closest("a,form") && norm(el.getAttribute("aria-label")).includes(norm(row.title)));
    if (!open) continue;
    open.click();
    let panel;
    for (let i=0; i<20 && Date.now()<end; i++) {
      await delay(120);
      panel = dialogs().find(el=>norm(el.getAttribute("aria-label")) === norm(row.title));
      if (!panel) continue;
      const urls = new Set();
      for (const a of panel.querySelectorAll("a[href], [data-product-url]")) {
        if (!shown(a)) continue;
        let url;
        try {
          url = new URL(a.getAttribute("data-product-url") || a.href,doc.location.href);
          if (url.origin===doc.location.origin && ["/url","/goto"].includes(url.pathname)) {
            url = new URL(url.searchParams.get("url") || url.searchParams.get("q") || url.searchParams.get("u"));
          }
        } catch { continue; }
        const shop = norm(row.merchant);
        const shopHost=shop.replace(/^www\./u,"");
        const domainMatch=/^[a-z0-9][a-z0-9.-]*\.[a-z]{2,}$/u.test(shopHost) &&
          (url.hostname===shopHost || url.hostname.endsWith("."+shopHost));
        const labels=[a.innerText,a.getAttribute("aria-label"),a.querySelector("img[alt]")?.alt].map(norm);
        const sellerMatch=labels.some(label=>label===shop ||
          (label.startsWith(shop+" ") && label.includes(norm(row.price))));
        if (!sellerMatch && !(domainMatch && labels.some(label=>
            /(?:перейти|в магазин|на сайт|visit|shop|купить)/iu.test(label) || label.includes(shop)))) continue;
        if (url.protocol !== "https:" || url.port || url.username || url.password || url.pathname === "/" ||
            /(^|\.)(google\.[a-z.]+|googleadservices\.com|doubleclick\.net)$/iu.test(url.hostname) ||
            /^\/(?:aclk|pagead|search|cart|checkout|basket|login|account|auth)(?:\/|$)/iu.test(url.pathname)) continue;
        url.searchParams.delete("srsltid");
        urls.add(url.href);
      }
      if (urls.size === 1) { row.url = [...urls][0]; break; }
    }
    const close = panel?.querySelector("button[aria-label='Закрыть'],button[aria-label='Close' i],[role=button][aria-label='Закрыть']");
    if (!close || close.closest("a,form")) break;
    close.click();
    for(let i=0; i<8 && dialogs().length; i++) await delay(100);
  }
  return rows;
}

export async function runRendered(execute, job, url, key = null, offscreen = false) {
  if (job.mode === "chat") return execute(askAssistant,[job.prompt,job.limit,Boolean(job.conversation_id),key,offscreen]);
  const ai = job.mode === "ai_mode";
  const follow = ai && job.conversation_id;
  const until = Date.now() + (ai ? 39500 : job.mode === "ai_overview" ? 31500 : 10500);
  let before = 0, prior, since, firstTiles;
  if (follow) {
    const sent = await execute(continueMode,[new URL(job.url).searchParams.get("q"),
      new URL(url).searchParams.get("mtid"),job.expectedProfile ?? null,key,offscreen]);
    if (sent?.status) return sent;
    if (!sent?.before) return {status:"chat_send_unconfirmed",results:[]};
    before = sent.before;
  }
  while (Date.now() < until) {
    const view = await execute(extractResults,[job.mode,job.limit,null,url,key,before]);
    if (view?.status && view.status !== "loading") {
      if (view.status !== "ok") return view;
      if (ai) {
        if (view.answer !== prior) since = Date.now();
        prior = view.answer;
        if (Date.now()-since >= 1000) return view;
      } else if (job.mode === "shopping") {
        view.results = await execute(resolveOffers,[view.results,key,offscreen]).catch(()=>null) ?? view.results;
        return view;
      } else if (job.provider === "google-search" && job.mode === "images" &&
                 view.results.some(row=>!row.image_url && !row.thumbnail_url)) {
        firstTiles ??= Date.now();
        if (Date.now()-firstTiles >= 3200 || until-Date.now() < 700) return view;
      } else return view;
    }
    await new Promise(resolve=>setTimeout(resolve,450));
  }
  return { status:follow ? "chat_response_timeout" : ai || job.mode === "ai_overview" ?
    "ai_answer_unavailable" : "layout_unrecognized", results:[] };
}

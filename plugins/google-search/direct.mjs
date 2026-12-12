import { DOMParser } from "./extension/vendor/linkedom.mjs";
import { allowedPage } from "./bridge-contract.mjs";
import { extractResults } from "./serp-dom.mjs";
import { parsePatents, patentRequest } from "./extension/patents.mjs";

export async function suggestions(provider, query, limit) {
  const google = provider === "google-search";
  const url = new URL(google ? "https://www.google.com/complete/search?client=firefox" :
    "https://suggest.yandex.ru/suggest-ya.cgi?v=4");
  url.searchParams.set(google ? "q" : "part", query);
  try {
    const response = await fetch(url, { signal: AbortSignal.timeout(8000), redirect: "error", credentials: "omit" });
    if (!response.ok) return { status: [403, 429].includes(response.status) ? "blocked" : "direct_unavailable", results: [] };
    const data = await response.json();
    if (!Array.isArray(data?.[1])) return { status: "layout_unrecognized", results: [] };
    const items = data[1].filter(item => typeof item === "string" && item.trim() && item.length <= 1500);
    const results = [...new Set(items)].slice(0, limit).map(title => {
      const search = new URL(google ? "https://www.google.com/search" : "https://yandex.ru/search/");
      search.searchParams.set(google ? "q" : "text", title);
      return { title, url: search.href };
    });
    return { status: results.length ? "ok" : "no_results", results };
  } catch {
    return { status: "direct_unavailable", results: [] };
  }
}

export function parsePage(mode, limit, html, address) {
  const format = new URL(address).pathname === "/rss/search" ? "text/xml" : "text/html";
  const page = new DOMParser().parseFromString(html, format);
  const { location, localProfile, ...result } = extractResults(mode, limit, page, address);
  if (result.status === "loading") result.status = mode === "ai_overview" ? "ai_answer_unavailable" : "layout_unrecognized";
  return result;
}

export async function directSearch(provider, address, args) {
  if (args.mode!=="news") return requestPage(provider,address,args,14000);
  const feed=await requestPage(provider,address,args,7200);
  // Keep the search anonymous and within the original time budget. Never
  // try another endpoint after a challenge, login or consent page.
  if (!["direct_timeout","direct_unavailable","layout_unrecognized"].includes(feed.status)) return feed;
  const page=await requestPage(provider,address,args,6300,true);
  return {...page, news_fallback:feed.status};
}

async function requestPage(provider,address,args,timeout,htmlNews=false) {
  const failure = status => ({ status, results: [] });
  const signal = AbortSignal.timeout(timeout);
  let target = new URL(address);
  if (args.mode === "patents") target = new URL(patentRequest(address));
  if (args.mode === "news" && !htmlNews) {
    const locale = new Intl.Locale(args.language || Intl.DateTimeFormat().resolvedOptions().locale);
    const lang = locale.language;
    const region = (args.country || locale.maximize().region || "US").toUpperCase();
    const query=target.searchParams.get("q") || args.query;
    target = new URL("https://news.google.com/rss/search");
    target.search = new URLSearchParams({ q:query, hl: lang + "-" + region, gl: region, ceid: region + ":" + lang });
  }
  try {
    for (let redirects = 0; redirects < 5; redirects++) {
      if (!allowedPage(provider, target.href)) return failure("direct_unavailable");
      if (target.hostname === "consent.google.com") return failure("consent_required");
      if (/^(accounts|passport)\./u.test(target.hostname)) return failure("sign_in_required");
      const options = { signal, redirect: "manual", credentials: "omit" };
      let response;
      try {
        response = await fetch(target, options);
      } catch (error) {
        // A public RSS GET can fail before connecting. Keep the original overall
        // deadline and never retry an HTTP response or a provider challenge.
        if (redirects || args.mode !== "news" || htmlNews || signal.aborted ||
            !["UND_ERR_CONNECT_TIMEOUT", "ETIMEDOUT"].includes(error.cause?.code)) throw error;
        response = await fetch(target, options);
      }
      if (response.status >= 300 && response.status < 400 && response.headers.has("location")) {
        await response.body?.cancel();
        target = new URL(response.headers.get("location"), target);
        continue;
      }
      if (response.status === 503 && /(^|\.)google\.com$/u.test(target.hostname) &&
          /text\/html/iu.test(response.headers.get("content-type") ?? "")) {
        const reader = response.body?.getReader();
        const chunk = await reader?.read();
        await reader?.cancel();
        const intro = new TextDecoder().decode(chunk?.value?.subarray(0, 4096));
        return failure(/<title>\s*Sorry\.{3}|unusual traffic|id=["']captcha-form/iu.test(intro) ? "blocked" : "direct_unavailable");
      }
      if (!response.ok || !response.body) {
        await response.body?.cancel();
        return failure([403, 429].includes(response.status) ? "blocked" : "direct_unavailable");
      }
      const chunks = [];
      let size = 0;
      for await (const chunk of response.body) {
        size += chunk.length;
        if (size > 8_000_000) return failure("layout_unrecognized");
        chunks.push(chunk);
      }
      const body = Buffer.concat(chunks).toString("utf8");
      if (args.mode === "patents") return parsePatents(body, args.limit, (args.page ?? 1) - 1);
      return parsePage(args.mode, args.limit, body, target.href);
    }
  } catch (error) {
    const timedOut = signal.aborted || ["UND_ERR_CONNECT_TIMEOUT", "ETIMEDOUT"].includes(error.cause?.code);
    return failure(timedOut ? "direct_timeout" : "direct_unavailable");
  }
  return failure("direct_unavailable");
}

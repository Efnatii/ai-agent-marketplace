// Runs in the fresh search tab. Captures visible search cards and known image metadata.
export function extractResults(mode, limit, document = globalThis.document, address = globalThis.location.href) {
  const location = new URL(address);
  const provider = location.hostname.includes("google.") ? "google" : "yandex";
  const root = document.querySelector("main, [role=main]") ?? document.body;
  const flatten = (value, size) => String(value ?? "").replace(/\s+/gu, " ").trim().slice(0, size);
  const text = (element, size = 800) => flatten(element?.innerText ?? element?.textContent, size);
  const safeUrl = (value, direct = true) => {
    if (!value || value.length > 2400) return null;
    try {
      const link = new URL(value, location.href);
      if (!["http:", "https:"].includes(link.protocol) || link.username || link.password) return null;
      if (direct && /(^|\.)google\.[a-z.]+$/i.test(link.hostname) && ["/url", "/goto"].includes(link.pathname)) {
        const target = link.searchParams.get("q") || link.searchParams.get("url");
        return /^https?:\/\//u.test(target ?? "") ? safeUrl(target, false) : null;
      }
      return link.href;
    } catch { return null; }
  };
  const media = element => safeUrl(element?.currentSrc || element?.getAttribute("src"));
  const rows = [];
  const seen = new Set();
  function add(row) {
    const key = row.image_url ?? row.url ?? row.thumbnail_url ??
      (row.source_url ? `${row.source_url}\n${row.title}` : null);
    if (key && !seen.has(key) && rows.length < limit) {
      seen.add(key);
      rows.push(Object.fromEntries(Object.entries(row).filter(([, value]) => value)));
    }
  }
  const inspect = (status, extra) => ({ status, location: location.href, results: rows, ...extra });
  const heading = document.title;
  if (/^\/(sorry|showcaptcha)(\/|$)/i.test(location.pathname) ||
      /^(вы не робот|are you not a robot|unusual traffic)/i.test(heading) ||
      document.querySelector("form[action*='/captcha'], #captcha-form, input[name='rep']")) {
    return inspect("blocked");
  }
  if (location.hostname === "consent.google.com" ||
      /before you continue to google|прежде чем продолжить работу с google/i.test(heading)) {
    return inspect("consent_required");
  }
  if (/^(accounts\.google\.com|passport\.yandex\.(ru|com))$/.test(location.hostname)) {
    return inspect("sign_in_required");
  }

  if (provider === "google" && mode === "images") {
    for (const node of document.querySelectorAll("a[href*='imgurl='], [data-iurl], img.YQ4gaf")) {
      const tile = node.closest("a, [data-iurl], [data-docid]") ?? node;
      const img = tile.matches("img") ? tile : tile.querySelector("img");
      const href = safeUrl(tile.closest("a")?.getAttribute("href"), false);
      const link = href ? new URL(href) : null;
      const thumbnail = media(img);
      const original = safeUrl(link?.searchParams.get("imgurl") || tile.getAttribute("data-iurl"));
      if (!(original || thumbnail)) continue;
      add({
        title: flatten(img?.alt || tile.getAttribute("aria-label") || text(tile), 250),
        url: safeUrl(link?.searchParams.get("imgrefurl")),
        image_url: original,
        thumbnail_url: thumbnail,
      });
    }
  } else if (provider === "yandex" && mode === "images") {
    for (const tile of document.querySelectorAll("a.ImagesContentImage-Cover, a[href*='img_url='][href*='rpt=simage']")) {
      const container = tile.closest("[class*='ImagesContentImage-Root'], [class*='ImagesContentImage-Item']") ??
        tile.parentElement;
      const img = tile.querySelector("img") ?? container?.querySelector("img");
      const preview = new URL(tile.getAttribute("href"), location.href);
      const source = container?.querySelector("a[class*='Source'], a[class*='Domain']");
      add({ title: flatten(img?.alt || tile.getAttribute("aria-label") || source?.title, 250),
        url: safeUrl(source?.getAttribute("href")), preview_url: safeUrl(preview.href),
        image_url: safeUrl(preview.searchParams.get("img_url")), thumbnail_url: media(img) });
    }
  } else if (provider === "yandex" && mode === "videos") {
    for (const tile of document.querySelectorAll("a.VideoSnippet-Title")) {
      const card = tile.closest(".VideoSnippet") ?? tile.parentElement?.parentElement;
      const source = card?.querySelector("a.VideoHostExtended-Host");
      add({ title: flatten(tile.title || text(tile), 250),
        url: safeUrl(source?.getAttribute("href")) || safeUrl(tile.getAttribute("href")),
        thumbnail_url: media(card?.querySelector("img")), preview_url: safeUrl(tile.getAttribute("href")) });
    }
  } else if (provider === "google" && mode === "news") {
    for (const article of document.querySelectorAll("article")) {
      const link = [...article.querySelectorAll("a[href]")].find(anchor => text(anchor).length >= 15);
      if (link) add({ title: text(link, 250), url: safeUrl(link.getAttribute("href")),
        date: article.querySelector("time")?.dateTime });
    }
  } else if (provider === "google" && mode === "ai_mode") {
    const answer = document.querySelector("[data-subtree='mfc'], [data-aim-response], main [role='article']");
    if (answer && text(answer).length >= 100) {
      for (const anchor of answer.querySelectorAll("a[href]")) {
        if (text(anchor)) add({ title: text(anchor, 250), url: safeUrl(anchor.getAttribute("href")) });
      }
      return inspect("ok", { answer: text(answer, 10000) });
    }
  } else {
    const locator = provider === "google"
      ? "#search h3, #rso h3, main h3"
      : ".serp-item h2, [data-fast-name] h2, .OrganicTitle";
    for (const title of document.querySelectorAll(locator)) {
      const anchor = title.closest("a[href]") ?? title.querySelector("a[href]");
      if (!anchor) continue;
      const card = title.closest("[data-snhf], .MjjYud, .serp-item, [data-fast-name]") ??
        anchor.parentElement?.parentElement;
      const snippet = card?.querySelector(".VwiC3b, [data-sncf], .OrganicTextContentSpan, .TextContainer");
      const resultUrl = safeUrl(anchor.getAttribute("href"));
      if (!resultUrl && provider === "google") {
        const displayed = (anchor.querySelector("cite") ?? card?.querySelector("cite"))?.firstChild?.textContent?.trim();
        const source = /^https?:\/\//u.test(displayed ?? "") ? safeUrl(displayed) : null;
        if (source) add({ title: text(title, 250), source_url: source, snippet: text(snippet) });
      } else if (resultUrl) {
        const link = new URL(resultUrl);
        if (link.hostname === location.hostname && link.pathname.replace(/\/$/u, "") === "/search") continue;
        add({ title: text(title, 250), url: resultUrl, snippet: text(snippet) });
      }
    }
  }
  const bodyText = text(root, 5500);
  if (!rows.length && /did not match any (documents|results)|no results found for|ничего не нашло[сьс]|по вашему запросу ничего не найдено/iu.test(bodyText)) {
    return inspect("no_results");
  }
  return inspect(rows.length ? "ok" : "loading");
}

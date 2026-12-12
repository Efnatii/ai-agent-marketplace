// Runs against a rendered search page or a response parsed without a tab.
export function extractResults(mode, limit, document = globalThis.document, address = globalThis.location.href, frameId, priorTurns = 0) {
  if (document === null && !frameId) {
    document = globalThis.document;
    address = globalThis.location.href;
  }
  if (frameId) {
    document = globalThis.document.getElementById(frameId)?.contentDocument;
    if (!document) return { status: "hidden_render_unavailable", results: [] };
    address = document.location.href;
  }
  const location = new URL(address);
  const parsedPage = !frameId && document !== globalThis.document;
  const provider = location.hostname.includes("google.") ? "google" : "yandex";
  const isNewsFeed = location.hostname === "news.google.com" && location.pathname === "/rss/search";
  if (typeof document === "string") {
    document = new DOMParser().parseFromString(document, isNewsFeed ? "text/xml" : "text/html");
  }
  const root = document.querySelector("main, [role=main]") ?? document.body ?? document.documentElement;
  const flatten = (value, size) => String(value ?? "").replace(/\s+/gu, " ").trim().slice(0, size);
  const text = (element, size = 800) => flatten(element?.innerText ?? element?.textContent, size);
  const safeUrl = (value, direct = true) => {
    if (!value || value.length > 2400) return null;
    try {
      const link = new URL(value, location.href);
      if (!["http:", "https:"].includes(link.protocol) || link.username || link.password) return null;
      if (direct && /(^|\.)google\.[a-z.]+$/i.test(link.hostname) && ["/url", "/goto"].includes(link.pathname)) {
        const target = link.searchParams.get("q") || link.searchParams.get("url") || link.searchParams.get("u");
        if (/^https?:\/\//u.test(target ?? "")) return safeUrl(target, false);
        if (mode !== "news" || link.pathname !== "/goto" || link.hostname !== location.hostname) return null;
      }
      return link.href;
    } catch { return null; }
  };
  const media = element => safeUrl(element?.currentSrc) ?? safeUrl(element?.getAttribute("src")) ??
    safeUrl(element?.getAttribute("data-src"));
  function videoDuration(title) {
    // A card can also contain chapter timestamps, dates or a preview of the next
    // result. Only use the label of the player belonging to this heading.
    const heading = text(title, 250);
    if (!heading) return;
    for (let box = title.parentElement, i = 0; box && i < 10; box = box.parentElement, i++) {
      if (box.querySelectorAll("h3").length !== 1) return;
      const times = new Set();
      for (const control of box.querySelectorAll("[role=button][aria-label],button[aria-label]")) {
        const label = flatten(control.getAttribute("aria-label"));
        if (!label.includes(heading)) continue;
        const match = label.match(/(?:^|\s)((?:\d{1,3}:[0-5]\d|\d{1,2}):[0-5]\d)\s*$/u);
        if (match) times.add(match[1]);
      }
      if (times.size) return times.size === 1 ? [...times][0] : undefined;
    }
  }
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
  // Only the extension compares this local marker. Never pass it through the relay or the direct parser.
  function profileMarker() {
    if (mode !== "web" && mode !== "ai_mode") return;
    if (provider === "google") {
      for (const element of document.querySelectorAll("a[aria-label], button[aria-label]")) {
        const label = element.getAttribute("aria-label");
        if (/^(?:Google Account|Аккаунт Google)\s*:/iu.test(label)) {
          return label.match(/[\w.+-]+@[\w.-]+\.[a-z]{2,}/iu)?.[0].toLowerCase();
        }
      }
    } else {
      const current = document.querySelector("header [data-login], header [data-user-login], .legouser__current-account, " +
        ".headline__personal-menu, header [aria-label*='Яндекс ID'], header [aria-label*='Yandex ID']");
      const label = current?.getAttribute("aria-label") ?? "";
      const login = (current?.getAttribute("data-login") || current?.getAttribute("data-user-login") ||
        label.match(/([\w.+-]+)@[\w.-]+\.[a-z]{2,}/iu)?.[1] ||
        label.match(/(?:Яндекс ID|Yandex ID)[:\s]+([a-z0-9._-]+)/iu)?.[1])?.toLowerCase();
      if (login) return login;
      // The signed-in desktop header also uses the picture displayed by
      // Yandex ID. The last part of the URL only selects its render size.
      const pic = document.querySelector(".HeaderUser_loggedIn .HeaderUser-Avatar img.UserPic-Image");
      const address = safeUrl(pic?.getAttribute("src") || pic?.getAttribute("data-src"));
      if (address) {
        const url = new URL(address);
        const ref = url.pathname.match(/^\/get-yapic\/([1-9]\d*\/[a-z0-9_-]+)\//iu)?.[1];
        if (ref && url.origin === "https://avatars.mds.yandex.net") return "@yapic:" + ref;
      }
    }
  }
  const inspect = (status, extra) => ({ status, location: location.href, results: rows,
    ...(status === "ok" && ["web","ai_mode"].includes(mode) ? { localProfile: profileMarker() } : {}), ...extra });
  function answerText(element) {
    const clean = element.cloneNode(true);
    clean.querySelectorAll("button, script, style, form, [hidden], [aria-hidden=true], [role=toolbar], " +
      "[data-subtree='user-query'], .visually-hidden, .a11y-hidden").forEach(node => node.remove());
    if (mode === "ai_mode") clean.querySelectorAll("[data-snt]").forEach(node => node.remove());
    for (const block of clean.querySelectorAll("br, p, li, div, section, h1, h2, h3, h4, [role=heading]")) {
      block.before(" ");
      block.after(" ");
    }
    return flatten(clean.textContent?.replace(/\s*\[Начало выделения\]\s*/giu, "")
      .replace(/\[Конец выделения\]/giu, "")
      .replace(/^\s*(?:Чат в режиме ИИ\s*)?(?:Вы сказали:[\s\S]*?)?Обзор от ИИ\s*(?:Ответ режима ИИ:\s*)?/iu, "")
      .replace(/^\s*Быстрый ответ ИИ\s*(?:Содержимое ответа\s*)?/iu, "")
      .replace(/\s+([,.:;!?])/gu, "$1"), 10000);
  }
  function sources(element) {
    for (const link of element.querySelectorAll("a[href]")) {
      if (link.closest("footer, nav, [role=navigation], [role=toolbar]")) continue;
      const href = safeUrl(link.getAttribute("href"));
      if (!href) continue;
      const site = new URL(href);
      if (site.hostname === location.hostname ||
          /^(?:(?:www|accounts|support|policies|consent|myaccount|myactivity|feedback|adssettings)\.)?google\.[a-z.]+$/iu.test(site.hostname) ||
          /^(?:passport|id|yabs|legal|feedback)\.yandex\.(?:ru|com)$/iu.test(site.hostname)) continue;
      site.hash = site.hash.slice(1).split(":~:")[0];
      add({ title: text(link, 250) || flatten(link.getAttribute("aria-label"), 250) || site.hostname, url: site.href });
    }
  }
  if (mode === "news" && isNewsFeed) {
    if (!document.querySelector("rss > channel") || document.querySelector("parsererror")) {
      return inspect("layout_unrecognized");
    }
    for (const item of document.querySelectorAll("channel > item")) {
      const title = text(item.querySelector("title"), 250);
      const url = safeUrl(text(item.querySelector("link"), 2400), false);
      if (title && url) add({ title, url, date: text(item.querySelector("pubDate"), 80),
        publisher: text(item.querySelector("source"), 150) });
    }
    return inspect(rows.length ? "ok" : "no_results", { news_format: "rss" });
  }
  const heading = document.title;
  if (/^\/(sorry|showcaptcha|sgsync)(\/|$)/i.test(location.pathname) ||
      (provider === "google" && /^sorry\.{3}/iu.test(heading) &&
        /automated queries|unusual traffic|автоматическ.{1,5} запрос/iu.test(text(document.body,1000))) ||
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

  if (mode === "ai_overview") {
    const selector = provider === "google"
      ? "[data-attrid='AIOverview'], [data-attrid='wa:/description'][data-sgrd], [data-subtree='mfc'], .Y3BBE, .wDYxhc[data-md='61'] [data-snt]"
      : ".GenerativeSearch, [data-fast-name='generative_search'], [data-fast-name='neuro'], .NeuroAnswer, .FuturisSearch, .GenerativeSnippet";
    const response = document.querySelector(selector);
    if (!response) return inspect("loading");
    const answer = answerText(response);
    if (answer.length < 60) return inspect("loading");
    sources(response);
    return inspect("ok", { answer });
  } else if (mode === "maps") {
    if (provider === "google") {
      const title = text(document.querySelector("h1.DUwDvf, [role=main] h1"), 250);
      const addressNode = document.querySelector("[data-item-id=address]");
      const address = text(addressNode) || flatten(addressNode?.getAttribute("aria-label"), 300);
      const canonical = document.querySelector("link[rel=canonical]")?.getAttribute("href");
      const url = [location.href, safeUrl(canonical)].find(candidate =>
        candidate && /^https:\/\/(?:www\.)?google\.com\/maps\/place\/[^/?#]/u.test(candidate));
      if (title && address && url) add({ title, url, snippet: address });
    }
    const selector = provider === "google" ? "a[href*='/maps/place/']" :
      "a[href*='/maps/org/'], .search-business-snippet-view__title a[href]";
    for (const link of document.querySelectorAll(selector)) {
      const title = flatten(link.getAttribute("aria-label") || text(link), 250);
      if (title) add({ title, url: safeUrl(link.getAttribute("href")) });
    }
  } else if (mode === "scholar") {
    for (const card of document.querySelectorAll(".gs_r")) {
      const link = card.querySelector(".gs_rt a[href]");
      if (link) add({ title: text(link, 250), url: safeUrl(link.getAttribute("href")),
        snippet: text(card.querySelector(".gs_rs")), authors: text(card.querySelector(".gs_a"), 350) });
    }
  } else if (mode === "patents") {
    for (const item of document.querySelectorAll("search-result-item, article[itemprop='result']")) {
      const anchor = item.querySelector("a[href*='/patent/']");
      const path = item.querySelector("[data-result^='patent/']")?.getAttribute("data-result");
      const title = text(item.querySelector("h3, h4, [itemprop=title]") ?? anchor, 250);
      const url = safeUrl(anchor?.getAttribute("href")) ||
        (/^patent\/[a-z0-9._-]+(?:\/[a-z-]+)?$/iu.test(path ?? "") ? safeUrl("/" + path) : null);
      if (title && url && /^https:\/\/patents\.google\.com\/patent\//u.test(url)) {
        const number = new URL(url).pathname.match(/^\/patent\/([A-Z]{2}[A-Z0-9._-]*\d[A-Z0-9._-]*)(?:\/|$)/iu)?.[1];
        add({ title, url, publication_number:number, snippet: text(item.querySelector("[itemprop=abstract], .snippet, .abstract")) });
      }
    }
  } else if (mode === "shopping") {
    const cards = "[data-sh-pr], [data-product-id], .sh-dgr__grid-result, [data-docid][data-offer-id], " +
      "[data-gpcid], [data-pid][data-cid], [data-product-url], [data-product-catalogid]";
    const links = "a[href], [data-product-url], [data-href]";
    for (const item of document.querySelectorAll(cards + ", a[href*='/shopping/product/']")) {
      if (item.matches("a") && item.parentElement?.closest(cards)) continue;
      const heading = item.querySelector("h3, h4, [role=heading], .tAxDx, .gkQHve, [itemprop=name]");
      const price = text(item.querySelector(".DzWaXc") ?? item.querySelector("[itemprop=price], .a8Pemb, .T14wmb"), 70);
      const merchant = text(item.querySelector(".WJMUdc, [itemprop=seller]"), 120);
      let linked = false;
      const anchors = [...(item.matches(links) ? [item] : []), ...item.querySelectorAll(links)];
      for (const anchor of anchors) {
        const url = safeUrl(anchor.getAttribute("data-product-url") || anchor.getAttribute("href") || anchor.getAttribute("data-href"));
        if (!url || url === location.href) continue;
        const target = new URL(url);
        if (/(^|\.)google\.[a-z.]+$/iu.test(target.hostname) &&
            (!/^(?:www\.)?google\.[a-z.]+$/iu.test(target.hostname) || !/^\/shopping\/product\/\d+/u.test(target.pathname))) continue;
        if (/^\/(?:aclk|pagead|search)(?:\/|$)/iu.test(target.pathname)) continue;
        const title = text(heading ?? anchor,250) || flatten(anchor.getAttribute("aria-label") ?? item.querySelector("img")?.alt,250);
        if (!title) continue;
        add({ title, url, price, merchant, snippet: text(item, 450) });
        linked = true;
        break;
      }
      // The product viewer can show an offer with only help links. Its catalog
      // number is not a reliable public product URL. Keep the actual source.
      if (!linked && item.matches("[data-pid][data-cid]") && item.querySelector("product-viewer-entrypoint") &&
          text(heading, 250) && merchant && /\d/u.test(price) && location.searchParams.get("udm") === "28" &&
          location.searchParams.get("q") && location.pathname === "/search" && location.hostname === "www.google.com") {
        const source = new URL("https://www.google.com/search");
        for (const key of ["q","udm","hl","gl","start"]) {
          const value = location.searchParams.get(key);
          if (value) source.searchParams.set(key, value);
        }
        add({ title: text(heading, 250), price, merchant, source_url: source.href });
      }
    }
  } else if (provider === "google" && ["images", "lens"].includes(mode)) {
    if (mode === "lens") {
      for (const tile of document.querySelectorAll("[data-lpage], .Vd9M6, a[href][data-ved]:has(img)")) {
        const anchor = tile.closest("a[href]") ?? tile.querySelector("a[href]");
        const url = safeUrl(tile.getAttribute("data-lpage") || anchor?.getAttribute("href"));
        if (!url || /(^|\.)google\.[a-z.]+$/iu.test(new URL(url).hostname)) continue;
        const img = tile.querySelector("img");
        // DOMParser has no layout. Preserve boundaries between the site and
        // heading without inserting spaces inside highlighted inline words.
        const titleNode = tile.querySelector("h3, [role=heading]") ?? tile;
        let label;
        if (parsedPage) {
          const copy = titleNode.cloneNode(true);
          for (const tag of copy.querySelectorAll("script, style, [hidden], [aria-hidden=true]")) tag.remove();
          for (const block of copy.querySelectorAll("div, p, br, h3, [role=heading]")) {
            block.before(" ");
            block.after(" ");
          }
          label = flatten(copy.textContent, 250);
        } else label = text(titleNode, 250);
        const title = label || flatten(img?.alt ?? anchor?.getAttribute("aria-label"), 250);
        if (title && (img || tile.hasAttribute("data-lpage"))) add({ title, url, thumbnail_url: media(img) });
      }
    }
    for (const node of document.querySelectorAll("a[href*='/imgres?'], [data-iurl], [data-docid][data-lpage], img.YQ4gaf, img.rg_i")) {
      const tile = node.closest("[data-docid], [data-iurl], a[href*='/imgres?']") ?? node;
      const img = tile.matches("img") ? tile :
        tile.querySelector("img[alt][src*='gstatic.com/images'],img[alt][data-src*='gstatic.com/images']") ??
        tile.querySelector("img[alt]") ?? tile.querySelector("img");
      const anchor = node.closest("a[href*='/imgres?']") ?? tile.querySelector("a[href*='/imgres?']");
      const href = safeUrl(anchor?.getAttribute("href"), false);
      const link = href ? new URL(href) : null;
      const thumbnail = media(img);
      const original = safeUrl(link?.searchParams.get("imgurl") || tile.getAttribute("data-iurl") ||
        img?.getAttribute("data-iurl"));
      const source = safeUrl(link?.searchParams.get("imgrefurl") || tile.getAttribute("data-lpage"));
      if (!(original || thumbnail || source)) continue;
      add({
        title: flatten(img?.alt || tile.getAttribute("aria-label") || text(tile), 250),
        url: source,
        image_url: original,
        thumbnail_url: thumbnail,
        preview_url: href,
      });
    }
  } else if (provider === "yandex" && ["images", "reverse_image"].includes(mode)) {
    if (mode === "reverse_image") {
      for (const link of document.querySelectorAll("a.CbirObjectResponse-Thumb, a.CbirSimilarList-ThumbImage, a.CbirSites-ItemThumb")) {
        const href = safeUrl(link.getAttribute("href"));
        if (!href) continue;
        const target = new URL(href);
        const img = link.querySelector("img");
        const title = img?.alt || link.closest("[class*='CbirObjectResponse']")?.querySelector("h2")?.textContent;
        const thumbnail = media(img) || safeUrl(img?.getAttribute("data-src"));
        const image = safeUrl(target.searchParams.get("img_url"));
        if (target.hostname === location.hostname && !image && !thumbnail) continue;
        add({ title: flatten(title, 250), url: target.hostname === location.hostname ? undefined : href,
          image_url: image, preview_url: href, thumbnail_url: thumbnail });
      }
    }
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
    if (rows.length < limit && mode === "images") {
      for (const root of document.querySelectorAll("[id^='ImagesApp-'][data-state]")) {
        let items;
        try { items = JSON.parse(root.getAttribute("data-state"))?.initialState?.serpList?.items?.entities; }
        catch { continue; }
        for (const item of Object.values(items ?? {})) {
          if (!item || item.censored || !item.origUrl) continue;
          const image = safeUrl(item.origUrl);
          if (!image) continue;
          const preview = safeUrl(item.url);
          const matches = preview && new URL(preview).searchParams.get("img_url") === image;
          const dimensions = Number.isSafeInteger(item.origWidth) && item.origWidth > 0 &&
            Number.isSafeInteger(item.origHeight) && item.origHeight > 0
            ? { width: item.origWidth, height: item.origHeight } : {};
          add({ title: flatten(item.alt || item.snippet?.title, 250), url: safeUrl(item.snippet?.url),
            image_url: image, preview_url: matches ? preview : undefined, ...dimensions });
          if (rows.length === limit) break;
        }
      }
    }
  } else if (provider === "yandex" && mode === "videos") {
    for (const tile of document.querySelectorAll("a.VideoSnippet-Title")) {
      const card = tile.closest(".VideoSnippet") ?? tile.parentElement?.parentElement;
      const source = card?.querySelector("a.VideoHostExtended-Host");
      const duration = text(card?.querySelector(".VideoThumb3Meta-Duration, [data-testid='duration']"), 12);
      add({ title: flatten(tile.title || text(tile), 250),
        url: safeUrl(source?.getAttribute("href")) || safeUrl(tile.getAttribute("href")),
        duration: /^(?:\d{1,3}:)?\d{1,2}:\d{2}$/u.test(duration) ? duration : undefined,
        thumbnail_url: media(card?.querySelector("img")), preview_url: safeUrl(tile.getAttribute("href")) });
    }
  } else if (provider === "google" && mode === "news") {
    for (const tile of document.querySelectorAll(".SoaBEf, .dbsr, a.WlydOe")) {
      const headline = tile.querySelector(".mCBkyc, [role=heading], h3, .JheGif");
      const link = tile.closest("a[href]") ?? headline?.closest("a[href]") ?? tile.querySelector("a[href]");
      if (headline && link) add({ title: text(headline, 250), url: safeUrl(link.getAttribute("href")),
        date: tile.querySelector("time")?.dateTime || text(tile.querySelector(".OSrXXb"), 60) });
    }
    if (location.searchParams.get("tbm") === "nws") {
      for (const headline of document.querySelectorAll("#search [role=heading], #search h3")) {
        const link = headline.closest("a[href]") ?? headline.querySelector("a[href]");
        if (link) add({ title: text(headline, 250), url: safeUrl(link.getAttribute("href")) });
      }
    }
    for (const article of document.querySelectorAll("article")) {
      const link = [...article.querySelectorAll("a[href]")].find(anchor => text(anchor).length >= 15);
      if (link) add({ title: text(link, 250), url: safeUrl(link.getAttribute("href")),
        date: article.querySelector("time")?.dateTime });
    }
  } else if (provider === "google" && mode === "ai_mode") {
    const turns = [...document.querySelectorAll("[data-subtree='aimc'] [data-container-id='main-col']")];
    if (priorTurns && turns.length <= priorTurns) return inspect("loading");
    const main = turns.at(-1);
    const answer = main ?? document.querySelector("[data-aim-response], [data-subtree='mfc'], main [role='article']");
    if (main && !main.querySelector("[data-snt]")) return inspect("loading");
    if (answer) {
      const value = answerText(answer).replace(/\s*(?:Попробовать без персонализации|Try without personalization)\s*$/iu,"").trim();
      if (value && (value.length >= 100 || main || answer.hasAttribute("data-aim-response"))) {
        sources(answer.closest("[data-subtree='aimc']") ?? answer);
        return inspect("ok", { answer: value });
      }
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
      const duration = provider === "google" && mode === "videos" ? videoDuration(title) : undefined;
      if (!resultUrl && provider === "google") {
        const displayed = (anchor.querySelector("cite") ?? card?.querySelector("cite"))?.firstChild?.textContent?.trim();
        const source = /^https?:\/\//u.test(displayed ?? "") ? safeUrl(displayed) : null;
        if (source) add({ title: text(title, 250), source_url: source, snippet: text(snippet), duration });
      } else if (resultUrl) {
        const link = new URL(resultUrl);
        if (/^yabs\.yandex\./iu.test(link.hostname) && link.pathname.startsWith("/count/")) continue;
        if (link.hostname === location.hostname && link.pathname.replace(/\/$/u, "") === "/search") continue;
        add({ title: text(title, 250), url: resultUrl, snippet: text(snippet), duration });
      }
    }
  }
  const bodyText = text(root, 5500);
  if (!rows.length && provider === "google" && parsedPage && document.querySelector("noscript") &&
      (/отключили javascript|enable javascript|javascript is disabled/iu.test(text(document.querySelector("noscript"))) ||
      document.querySelector("noscript meta[http-equiv='refresh'], a[href*='/httpservice/retry/enablejs']"))) {
    return inspect("javascript_required");
  }
  if (!rows.length && /did not match any (documents|results)|no results found for|ничего не нашло[сьс]|по вашему запросу ничего не найдено/iu.test(bodyText)) {
    return inspect("no_results");
  }
  return inspect(rows.length ? "ok" : "loading");
}

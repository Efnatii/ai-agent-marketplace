import { execFile } from "node:child_process";
import { promisify } from "node:util";

const curl = promisify(execFile);

function plain(value) {
  const entities = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'" };
  return value.trim().replace(/^<!\[CDATA\[([\s\S]*)\]\]>$/u, "$1")
    .replace(/&(#x[\da-f]+|#\d+|amp|lt|gt|quot|apos);/giu, (original, entity) => {
      if (entity[0] !== "#") return entities[entity.toLowerCase()] ?? original;
      const hex = entity[1].toLowerCase() === "x";
      const code = Number.parseInt(entity.slice(hex ? 2 : 1), hex ? 16 : 10);
      return code <= 0x10ffff ? String.fromCodePoint(code) : original;
    }).replace(/\s+/gu, " ");
}

function tag(item, name) {
  return plain(item.match(new RegExp(`<${name}(?: [^>]*)?>([\\s\\S]*?)</${name}>`, "u"))?.[1] ?? "");
}

export async function searchNews({ query, language, country, limit }) {
  const locale = new Intl.Locale(Intl.DateTimeFormat().resolvedOptions().locale);
  const lang = language || locale.language;
  const region = (country || locale.region || "US").toUpperCase();
  const feed = new URL("https://news.google.com/rss/search");
  feed.search = new URLSearchParams({ q: query, hl: `${lang}-${region}`, gl: region, ceid: `${region}:${lang}` });
  let download;
  try {
    download = await curl(process.platform === "win32" ? "curl.exe" : "curl", [
      "--disable", "--silent", "--show-error", "--max-time", "12", "--max-filesize", "3000000",
      "--proto", "=https", "--write-out", "\n%{http_code}", feed.href,
    ], { windowsHide: true, timeout: 14000, maxBuffer: 3010000 });
  } catch (error) {
    return { status: error.code === "ENOENT" ? "client_missing" : "unavailable", results: [] };
  }
  const status = Number(download.stdout.slice(-3));
  if ([403, 429].includes(status)) return { status: "blocked", results: [] };
  if (status !== 200 || !download.stdout.endsWith("\n200")) return { status: "unavailable", results: [] };
  const xml = download.stdout.slice(0, -4);
  if (!/<rss[\s>]/u.test(xml) || !/<\/channel>\s*<\/rss>\s*$/u.test(xml)) {
    return { status: "layout_unrecognized", results: [] };
  }
  const results = [];
  for (const [, item] of xml.matchAll(/<item>([\s\S]*?)<\/item>/gu)) {
    const title = tag(item, "title").slice(0, 250);
    const url = tag(item, "link");
    if (title && url.startsWith("https://news.google.com/") && !results.some(row => row.url === url)) {
      results.push({ title, url, date: tag(item, "pubDate"), source: tag(item, "source") });
      if (results.length === limit) break;
    }
  }
  return { status: results.length ? "ok" : xml.includes("<item>") ? "layout_unrecognized" : "no_results",
    results, source: "Google News RSS" };
}

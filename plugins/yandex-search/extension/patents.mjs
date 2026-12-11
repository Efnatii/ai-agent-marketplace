// Public search data behind the Google Patents results page. Keep all URLs on the provider.
export function patentRequest(address) {
  const page = new URL(address);
  if (page.origin !== "https://patents.google.com" || page.pathname !== "/" || !page.searchParams.get("q")) {
    throw new TypeError("Ожидалась страница поиска Google Патентов.");
  }
  const params = new URLSearchParams();
  for (const key of ["q", "page", "inventor", "assignee", "country", "language", "status", "type", "before", "after"]) {
    if (page.searchParams.has(key)) params.set(key, page.searchParams.get(key));
  }
  params.set("num", "20");
  const url = new URL("/xhr/query", page.origin);
  url.searchParams.set("url", params.toString());
  if (page.searchParams.has("authuser")) url.searchParams.set("authuser", page.searchParams.get("authuser"));
  return url.href;
}

function plain(value, max) {
  if (typeof value !== "string") return "";
  const named = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " ", hellip: "…", hyphen: "-" };
  return value.replace(/<[^>]*>/gu, "").replace(/&(#x[a-f0-9]+|#[0-9]+|[a-z]+);/giu, (code, key) => {
    if (Object.hasOwn(named, key)) return named[key];
    if (key[0] !== "#") return code;
    const n = key[1].toLowerCase() === "x" ? parseInt(key.slice(2), 16) : Number(key.slice(1));
    return n >= 32 && n <= 0x10ffff && !(n >= 0xd800 && n <= 0xdfff) ? String.fromCodePoint(n) : " ";
  }).replace(/\s+/gu, " ").trim().slice(0, max);
}

export function parsePatents(text, limit, pageIndex) {
  const invalid = { status: "layout_unrecognized", results: [] };
  let data;
  try { data = JSON.parse(text)?.results; } catch { return invalid; }
  if (!data || !Number.isSafeInteger(data.total_num_results) || data.total_num_results < 0) return invalid;
  if (!data.total_num_results || (data.total_num_pages > 0 && pageIndex >= data.total_num_pages)) {
    return { status: "no_results", results: [] };
  }
  if (data.num_page !== pageIndex || !Array.isArray(data.cluster)) return invalid;
  const found = new Map();
  for (const group of data.cluster) {
    if (!Array.isArray(group?.result)) continue;
    for (const row of group.result) {
      const match = /^patent\/([a-z0-9._-]+)\/[a-z-]+$/iu.exec(row?.id ?? "");
      const patent = row?.patent;
      const title = plain(patent?.title, 250);
      if (!title || !match || !/^[a-z]{2}\d/iu.test(match[1]) || patent.publication_number !== match[1] ||
          found.has(match[1])) continue;
      const card = { title, url: "https://patents.google.com/" + row.id, publication_number: match[1] };
      for (const key of ["snippet", "inventor", "assignee", "publication_date", "filing_date", "priority_date"]) {
        const value = plain(patent[key], key === "snippet" ? 800 : 260);
        if (value) card[key] = value;
      }
      found.set(match[1], card);
      if (found.size >= limit) break;
    }
    if (found.size >= limit) break;
  }
  return found.size ? { status: "ok", results: [...found.values()] } : invalid;
}

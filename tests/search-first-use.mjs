// Input: one UTF-8 JSON Lines file of independent runs. Keep only the task,
// public tool reports, answer and timestamps. Do not copy model reasoning or full sessions.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";
const links = s => [...s.matchAll(/\]\((https?:\/\/[^\s)]+)\)/gu)].map(m=>m[1]);
const seconds = (a,b) => Math.round((Date.parse(b)-Date.parse(a))/100)/10;

export function assess({kind,start,calls,answer,finish}) {
  const count = calls.length;
  if (!count || !answer) return {status:"interrupted",count};
  const found = new Map();
  let first;
  for (const {report,received} of calls) {
    const access = ["maps","docs"].includes(kind) ? "Без открытия вкладки" : "Напрямую";
    if (!report.split("\n")[0]?.includes(access)) continue;
    if (access === "Без открытия вкладки" && !report.includes("Новых вкладок не было.")) continue;
    for (const row of report.split(/^\d+\. /gmu).slice(1)) {
      const url = links(row.split("\n")[0])[0];
      if (!url) continue;
      const link = new URL(url);
      if (kind === "docs" && (link.hostname !== "docs.python.org" || !link.pathname.endsWith(".html"))) continue;
      if (kind === "maps" && (link.hostname !== "yandex.ru" || !/^\/maps\/org\/[^/]+\/\d+/.test(link.pathname))) continue;
      if (kind === "news" && (link.hostname!=="news.google.com" || !link.pathname.includes("/articles/"))) continue;
      const duration = row.match(/\b(?:\d+:)?\d{1,2}:[0-5]\d\b/u)?.[0];
      if (kind === "videos" && !duration) continue;
      found.set(url,duration);
    }
    if (found.size >= 2 && !first) first = received;
  }
  const supplied = [...new Set(links(answer))];
  const matched = supplied.filter(url=>found.has(url) && (kind!=="videos" ||
    answer.split("\n").some(l=>l.includes(url) && l.includes(found.get(url)))));
  const requested = supplied.filter(url=>!found.has(url) && !/^https:\/\/www\.google\.com\/search\?/.test(url));
  const ok = matched.length>=2 && !requested.length;
  return {status:ok?(count===1?"first":"multiple"):requested.length?"unsupported":"insufficient",
    count,matched:matched.length,unconfirmed:requested.length,
    callSeconds:seconds(start,calls[0].at),resultSeconds:first?seconds(start,first):null,totalSeconds:seconds(start,finish)};
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) {
  const source=(await readFile(process.argv[2],"utf8")).trim().split(/\r?\n/u).map(s=>JSON.parse(s));
  assert.equal(new Set(source.map(r=>r.id)).size,source.length,"Duplicate agent session");
  for (const r of source) {
    assert.ok(["docs","maps","videos","news"].includes(r.kind));
    const a=assess(r);
    console.log(r.kind,r.version,a.status,a.count,a.matched??0,a.resultSeconds??"—",a.totalSeconds??"—");
    if (a.status!=="first") process.exitCode=2;
    if (a.status==="first") {
      // Reusing the same report link twice or a guessed address must fail.
      const link=links(r.answer)[0];
      assert.notEqual(assess({...r,answer:"[A]("+link+") [B]("+link+")"}).status,"first");
      assert.notEqual(assess({...r,answer:r.answer+"\n[C](https://example.org/guessed)"}).status,"first");
    }
  }
}

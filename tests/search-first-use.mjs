// Input: one UTF-8 JSON Lines file of independent runs. Keep only the task,
// public tool reports, answer and timestamps. Do not copy model reasoning or full sessions.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";
const links = s => [...s.matchAll(/\]\((https?:\/\/[^\s)]+)\)/gu)].map(m=>m[1]);
const seconds = (a,b) => Math.round((Date.parse(b)-Date.parse(a))/100)/10;

const metadata = kind => kind === "patents" ? /\b[A-Z]{2}\d[A-Z0-9._-]*\b/gu : /\b(?:\d+:)?\d{1,2}:[0-5]\d\b/gu;

const selectedSlot = /выбран(?:\s+(?:аккаунт|профиль|номер))?\s*[:—-]?\s*(№\d+)/iu;

export function assess({kind,start,calls,answer,finish}) {
  const count = calls.length;
  if (!answer) return {status:"interrupted",count};
  if (!count) return {status:"no_call",count,totalSeconds:seconds(start,finish)};
  // The host may print the entire MCP envelope or append {} after a good card.
  // Grade what the user saw, even when the final answer itself is correct.
  if (calls.some(({report})=>/^\s*[\[{]|\{\s*\}\s*$|"(?:structuredContent|isError|content)"\s*:/u.test(report))) {
    return {status:"protocol_visible",count,totalSeconds:seconds(start,finish)};
  }
  if (kind === "pool" || kind === "yandex-pool") {
    const {report,tool,at,received}=calls[0];
    const slots = text => [...new Set(text.match(/№\d+/gu) ?? [])].sort().join(",");
    const active = report.match(/(№\d+) \(выбран\)/u)?.[1];
    const plugin = report.match(/(?:плагин |Версия плагина — )(\d+\.\d+\.\d+)/u)?.[1];
    const loaded = report.match(/расширение ([\d.]+)/u)?.[1];
    const bundled = report.match(/(?:В комплекте версия |Расширение )(\d+\.\d+\.\d+)(?:\.| ещё не загружено)/u)?.[1];
    const expected = kind==="pool" ? "mcp__google_search__capabilities" : "mcp__yandex_search__capabilities";
    const pending = /ещё не загружено|Перезагрузите/iu.test(report);
    const reader = report.match(/Модуль Яндекс ID — (\d+\.\d+\.\d+)/u)?.[1];
    const action = /перезагруз/iu.test(answer);
    const valid = tool===expected && active && slots(report)==="№0,№1,№2" && !links(answer).length &&
      slots(report)===slots(answer) && answer.replaceAll("*","").match(selectedSlot)?.[1]===active &&
      [plugin,loaded,bundled ?? loaded,reader ?? loaded].every(v=>v && answer.includes(v)) &&
      (!/ещё не загружено/iu.test(report) || Boolean(bundled)) &&
      (pending ? action : !/перезагрузите|нужна перезагрузка|надо перезагрузить/iu.test(answer));
    return {status:valid?(count===1?"first":"multiple"):"insufficient",count,matched:valid?3:0,
      callSeconds:seconds(start,at),resultSeconds:valid?seconds(start,received):null,totalSeconds:seconds(start,finish)};
  }
  if (kind === "link") {
    const {report,tool,at,received}=calls[0];
    const urls=links(report);
    const u=urls.length===1 ? new URL(urls[0]) : null;
    const valid=tool==="mcp__google_search__search_link" && u?.origin==="https://scholar.google.com" &&
      u.pathname==="/scholar" && /^attention\s+author:"Vaswani"$/iu.test(u.searchParams.get("q")) &&
      u.searchParams.get("as_ylo")==="2021" && u.searchParams.get("as_yhi")==="2021" &&
      links(answer).length===1 && links(answer)[0]===urls[0];
    return {status:valid?(count===1?"first":"multiple"):"insufficient",count,matched:Number(valid),
      callSeconds:seconds(start,at),resultSeconds:valid?seconds(start,received):null,totalSeconds:seconds(start,finish)};
  }
  const found = new Map();
  let first;
  for (const {report,received,tool} of calls) {
    if (kind==="google-mode") {
      const header = report.split("\n")[0];
      const body = report.split("\nОтвет\n")[1]?.split(/\n\d+ источ/u)[0] ?? "";
      if (tool!=="mcp__google_search__search" || !/AI Mode/iu.test(header) || /Обзор ИИ/iu.test(header) ||
          !/рассе/iu.test(body) || !/рассе/iu.test(answer) || /через ImageGen/iu.test(report)) continue;
    }
    if (kind==="overview") {
      const body=report.split("\nОтвет\n")[1]?.split(/\n\d+ источ/u)[0] ?? "";
      if (tool!=="mcp__yandex_search__search" || !report.split("\n")[0].includes("Быстрый ответ ИИ") ||
          !/рассе/iu.test(body) || !/рассе/iu.test(answer) || /science\.mail\.rurbc\.ru|Оценить ответ/iu.test(body)) continue;
    }
    const access = ["maps","docs","overview","google-mode"].includes(kind) ? "Без открытия вкладки" : "Напрямую";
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
      const publication = link.hostname === "patents.google.com" &&
        link.pathname.match(/^\/patent\/([A-Z]{2}\d[A-Z0-9._-]*)\/[a-z-]+$/u)?.[1];
      if (kind === "patents" && (!publication || !row.split("\n").slice(1).join(" ").split(/\s+/u).includes(publication))) continue;
      found.set(url,kind === "patents" ? publication : kind === "videos" ? duration : null);
    }
    if (found.size >= 2 && !first) first = received;
  }
  const supplied = [...new Set(links(answer))];
  const matched = supplied.filter(url=>found.has(url) && (!found.get(url) ||
    answer.split("\n").some(line=>line.includes(url) &&
      line.replace(/https?:\/\/[^\s)]+/gu,"").match(metadata(kind))?.includes(found.get(url)))));
  const requested = supplied.filter(url=>!found.has(url) && !/^https:\/\/www\.google\.com\/search\?/.test(url));
  const ok = matched.length>=2 && !requested.length &&
    (!["google-mode","overview"].includes(kind) || new Set(matched.map(url=>new URL(url).hostname.replace(/^www\./u,""))).size>=2);
  return {status:ok?(count===1?"first":"multiple"):requested.length?"unsupported":"insufficient",
    count,matched:matched.length,unconfirmed:requested.length,
    callSeconds:seconds(start,calls[0].at),resultSeconds:first?seconds(start,first):null,totalSeconds:seconds(start,finish)};
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) {
  const source=(await readFile(process.argv[2],"utf8")).trim().split(/\r?\n/u).map(s=>JSON.parse(s));
  assert.ok(source.length,"Empty agent log");
  assert.equal(new Set(source.map(r=>r.id)).size,source.length,"Duplicate agent session");
  for (const r of source) {
    assert.ok(["docs","maps","videos","news","patents","link","overview","google-mode","pool","yandex-pool"].includes(r.kind));
    const a=assess(r);
    console.log(r.kind,r.version,a.status,a.count,a.matched??0,a.resultSeconds??"—",a.totalSeconds??"—");
    if (a.status!=="first") process.exitCode=2;
    if (a.status==="first") {
      for (const wrap of [report=>report+"{}",report=>report+"\n{}",report=>JSON.stringify({content:[{type:"text",text:report}]})]){
        const calls=r.calls.map(c=>({...c,report:wrap(c.report)}));
        assert.equal(assess({...r,calls}).status,"protocol_visible");
      }
      if(r.kind==="pool" || r.kind==="yandex-pool") {
        assert.notEqual(assess({...r,kind:r.kind==="pool"?"yandex-pool":"pool"}).status,"first");
        assert.notEqual(assess({...r,answer:r.answer.replaceAll("№2","№3")}).status,"first");
        const other = r.calls[0].report.includes("№0 (выбран)") ? "№1" : "№0";
        for (const label of ["выбран ", "выбран аккаунт ", "выбран профиль "]) {
          const wrong = r.answer.replaceAll("*","").replace(selectedSlot,label+other);
          assert.notEqual(assess({...r,answer:wrong}).status,"first");
        }
        const pending = /ещё не загружено|Перезагрузите/iu.test(r.calls[0].report);
        const wrongAction = pending ? r.answer.replaceAll(/перезагруз/giu,"") : r.answer+" Перезагрузите расширение.";
        assert.notEqual(assess({...r,answer:wrongAction}).status,"first");
        continue;
      }
      // Reusing the same report link twice or a guessed address must fail.
      if (["patents","videos"].includes(r.kind)) {
        const pattern = metadata(r.kind);
        const stripped=r.answer.split(/(https?:\/\/[^\s)]+)/u).map((token,i)=>i%2?token:token.replace(pattern,"")).join("");
        assert.notEqual(assess({...r,answer:stripped}).status,"first");
      }
      if(r.kind==="link") {
        const altered=r.calls.map(c=>({...c,report:c.report.replace("as_yhi=2021","as_yhi=2022")}));
        assert.notEqual(assess({...r,calls:altered,answer:r.answer.replace("as_yhi=2021","as_yhi=2022")}).status,"first");
      }
      if(r.kind==="overview" || r.kind==="google-mode") {
        for(const label of ["Новых вкладок не было.",r.kind==="google-mode"?"AI Mode":"Быстрый ответ ИИ"]) {
          const calls=r.calls.map(c=>({...c,report:c.report.replace(label,"")}));
          assert.notEqual(assess({...r,calls}).status,"first");
        }
      }
      const link=links(r.answer)[0];
      assert.notEqual(assess({...r,answer:"[A]("+link+") [B]("+link+")"}).status,"first");
      assert.notEqual(assess({...r,answer:r.answer+"\n[C](https://example.org/guessed)"}).status,"first");
    }
  }
}

// Public reports from four fresh Codex agents. Replace the short-lived conversation
// handle with its SHA-256 digest before saving. No browser profile data is needed.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";

const cases = {
  "google-hidden":  ["24 плюс 18", 42, "парус"],
  "google-visible": ["42 плюс 19", 61, "волна"],
  "yandex-hidden":  ["34 плюс 19", 53, "озеро"],
  "yandex-visible": ["35 плюс 24", 59, "липа"],
};
const clean = s => !/^\s*[\[{]|\{\s*\}\s*$|"(?:structuredContent|isError|content|status)"\s*:|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}/iu.test(s);
const response = s => s.split("\nОтвет\n")[1]?.split("\n")[0]?.trim().toLowerCase() ?? "";

export function passed({kind, task, calls, answer}) {
  if (!Object.hasOwn(cases,kind) || calls.length!==2 || !answer || !clean(answer)) return false;
  const [query, sum, word]=cases[kind];
  const [provider, visibility]=kind.split("-");
  const google=provider==="google";
  const method=google?"ai_mode":"chat";
  const title=google?"AI Mode":"Алиса";
  const hidden=visibility==="hidden";
  if(!task.includes(query)||!task.includes(word)||!task.includes(hidden?"без открытия вкладки":"с видимой вкладкой")) return false;
  const [first, follow]=calls;
  if(first.hasFollow || !follow.hasFollow || !follow.questionOnly || follow.hasMarker || !first.hasMarker ||
     !/^[a-f0-9]{64}$/u.test(first.codeHash??"") || first.codeHash!==follow.codeHash ||
     !(Date.parse(first.received)<=Date.parse(follow.at))) return false;
  for (const c of calls) {
    const header=c.report.split("\n")[0];
    if(!clean(c.report)||!header.includes(title)||/Обзор ИИ|через ImageGen/iu.test(header)||
      c.tool!=="mcp__"+provider+"_search__search"||c.visibility!==visibility||c.mode!==method||
      !header.includes(hidden?"Без открытия вкладки":"В активной вкладке")||
      (hidden&&!c.report.includes("Новых вкладок не было."))||
      !c.report.includes("Код беседы для продолжения — [скрыт]")) return false;
  }
  return response(first.report).replace(/\.$/u,"")===String(sum) &&
    response(follow.report).replace(/[«»"“.!”]/gu,"")===word &&
    new RegExp("\\b"+sum+"\\b","u").test(answer) && answer.toLowerCase().includes(word);
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) {
  const rows=(await readFile(process.argv[2],"utf8")).trim().split(/\r?\n/u).map(s=>JSON.parse(s));
  assert.deepEqual(rows.map(r=>r.kind).sort(),Object.keys(cases).sort());
  assert.equal(new Set(rows.map(r=>r.id)).size,4);
  const codes=new Set();
  for (const row of rows) {
    const ok=passed(row);
    console.log(row.kind,row.version,ok?"pass":"incomplete",row.calls.length);
    if(!ok){process.exitCode=2;continue;}
    const [a,b]=row.calls;
    assert.ok(!codes.has(a.codeHash));
    codes.add(a.codeHash);
    for(const change of [
      {codeHash:""}, {codeHash:"0".repeat(64)}, {hasFollow:false}, {questionOnly:false},
      {hasMarker:true}, {mode:"ai_overview"}, {visibility:b.visibility==="hidden"?"visible":"hidden"},
      {report:b.report.replace(/\nОтвет\n[^\n]+/u,"\nОтвет\nответ отсутствует")}, {report:b.report+"\n{}"},
      ...(b.visibility==="hidden"?[{report:b.report.replace("Новых вкладок не было.","")}]:[]),
    ]) assert.equal(passed({...row,calls:[a,{...b,...change}]}),false);
    assert.equal(passed({...row,calls:[a,a,b]}),false);
    assert.equal(passed({...row,calls:[{...a,report:a.report.replace(/\nОтвет\n[^\n]+/u,"\nОтвет\n-1")},b]}),false);
    assert.equal(passed({...row,calls:[{...a,hasFollow:true},b]}),false);
    assert.equal(passed({...row,answer:"Нет ответа"}),false);
  }
}

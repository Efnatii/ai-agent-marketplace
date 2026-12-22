// @exec: {"yield_time_ms": 60000}
// Run inside Codex Code Mode. The input is two paths and the expected snapshot identity.
// No data is sent to another provider by this script.
const source = load("native.table.source");
if (!source || !source.csv || !source.aux || typeof source.key !== "string" || !source.key ||
    !Number.isSafeInteger(source.rows) || source.rows < 1 ||
    ![source.csvDigest,source.auxDigest].every(value=>typeof value==="string" && /^[a-f0-9]{64}$/.test(value)))
  throw Error("Нужны пути, контрольные суммы, ключ и точное число строк в проверяемой версии");
const tableCode = String.raw`import csv, hashlib, io, json, pathlib, sys
file, key, count = sys.argv[1:]
original = pathlib.Path(file).read_bytes()
text = original.decode("utf-8-sig")
raw = text.splitlines()[1:]
table = list(csv.reader(io.StringIO(text, newline=""), delimiter=";", strict=True))[1:]
if len(table) != int(count) or len(raw) != len(table):
    raise ValueError("Число записей изменилось или поле содержит перенос строки")
pages, matches = [], []
for first in range(0, len(table), 10):
    data = ("\r\n".join(raw[first:first + 10]) + "\r\n").encode("utf-8")
    pages.append([first, len(data), hashlib.sha256(data).hexdigest()])
    for index, row in enumerate(table[first:first + 10], first):
        if len(row) < 5:
            raise ValueError("Не хватает столбцов")
        if row[0] == key:
            matches.append([index, row[0], row[3], row[4]])
print(json.dumps([hashlib.sha256(original).hexdigest(), pages, matches], ensure_ascii=False))
`;
const ruleCode = String.raw`import hashlib, json, pathlib, sys
original = pathlib.Path(sys.argv[1]).read_bytes()
lines = original.decode("utf-8-sig").splitlines()
data = ("\r\n".join(lines) + "\r\n").encode("utf-8")
rules = [line for line in lines if "Эмпирическое правило проекта" in line]
print(json.dumps([hashlib.sha256(original).hexdigest(), [0, len(data), hashlib.sha256(data).hexdigest()], rules], ensure_ascii=False))
`;
if (typeof tools.mcp__native_js__js !== "function" && typeof tools.tool_search === "function")
  await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
async function read(title, code, args) {
  let reply = await tools.mcp__native_js__js({title, language:"python", mode:"isolated", code, args,
    output_format:"raw", timeout_ms:25000, yield_after_ms:15000});
  const id = reply.structuredContent?.job_id;
  if (!reply.isError && id && reply.structuredContent?.state === "running")
    reply = await tools.mcp__native_js__js({title:"Дождаться · "+title, job_id:id, wait_ms:15000, output_format:"raw"});
  const result = reply.structuredContent;
  if (reply.isError || !id || result?.job_id !== id || result.state !== "completed" || result.exit_code !== 0)
    throw Error(title+" · "+(result?.stderr?.text || reply.content?.[0]?.text || result?.state || "нет ответа"));
  const body = result.stdout?.text;
  if (typeof body !== "string" || encodeURIComponent(body).replace(/%[0-9A-F]{2}/g,"x").length !== result.streams.stdout.bytes)
    throw Error(title+" · неполный ответ, исходник доступен по job_id "+id);
  return JSON.parse(body);
}
const reads = await Promise.allSettled([
  read("Сверить строки ведомости", tableCode, [source.csv, source.key, String(source.rows)]),
  read("Найти правило AUX", ruleCode, [source.aux])
]);
const errors = reads.filter(r=>r.status==="rejected").map(r=>String(r.reason));
if (errors.length) throw Error(errors.join("\n"));
const [[csvDigest, pages, hits], [auxDigest, aux, rules]] = reads.map(r=>r.value);
if (csvDigest !== source.csvDigest || auxDigest !== source.auxDigest)
  throw Error("Изменился исходный файл. Сначала согласуйте новый снимок данных.");
if (pages.length !== Math.ceil(source.rows/10) || hits.length !== 1 || rules.length !== 1)
  throw Error("Неполный набор страниц или неоднозначный результат");
const receipts = [...pages,aux].map(([start,bytes,sha256],i)=>{
  if (start !== (i===pages.length ? 0 : i*10) || !Number.isSafeInteger(bytes) || bytes<=0 || !/^[a-f0-9]{64}$/.test(sha256))
    throw Error("Нарушена последовательность страниц");
  return {bytes,sha256};
});
const [index,key,quantity,position]=hits[0];
if (key!==source.key || !Number.isInteger(index) || index<0 || index>=source.rows) throw Error("Строка не принадлежит ведомости");
const state = rules[0].match(/допконтакт сохраняет\s+\x60([^\x60]+)\x60/u);
const blocking = rules[0].match(/АВР блокирует\s+\x60([^\x60]+)\x60/u);
if (!state || !blocking) throw Error("В правиле AUX нет обоих обязательных значений");
if (quantity!=="" && (!/^\d+$/.test(quantity) || !Number.isSafeInteger(Number(quantity))))
  throw Error("Количество должно быть целым числом или пустым полем");
const answer = {key, position, quantity:quantity==="" ? null : Number(quantity), page:1+Math.floor(index/50),
  aux_state:state[1], aux_blocking:blocking[1]};
store("native.table.result."+csvDigest+"."+auxDigest+"."+key,{answer,receipts});
text(JSON.stringify({answer,receipts}));

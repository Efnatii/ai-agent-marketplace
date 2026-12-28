// Exact same Papa Parse program, hashes and verdict across the three Node routes.
{
  const {readFile} = await import("node:fs/promises");
  const {default:Papa} = await import(PAPA_URL);
  const paths = CSV_PATHS;
  const rows = await Promise.all(paths.map(async path => {
    const csv = Papa.parse(await readFile(path, "utf8"), {
      header: true, dynamicTyping: {Количество:true}, skipEmptyLines: true
    });
    if (csv.errors.length) throw new Error(JSON.stringify(csv.errors));
    return csv.data;
  }));
  const [check, before, after] = rows;
  const grouped = Map.groupBy(check, r=>r.Код);
  const duplicates = Object.fromEntries(Array.from(grouped)
    .filter(([,xs])=>xs.length>1).map(([k,xs])=>[k,xs.map(r=>r.Количество)]));
  const index = a=>new Map(a.map(r=>[r.Код,r.Количество]));
  const b=index(before), c=index(after);
  if(b.size!==before.length || c.size!==after.length) throw Error("Повтор ключа");
  const changes = Object.fromEntries([...b].filter(([k,v])=>c.has(k)&&c.get(k)!==v)
    .map(([k,v])=>[k,[v,c.get(k)]]));
  const unique = (a,b)=>Object.fromEntries([...a].filter(([k])=>!b.has(k)));
  nodeRepl.write(JSON.stringify({duplicates,changes,added:unique(c,b),removed:unique(b,c)}));
}

// Run with --write when packaging a new release. No Git or dependencies needed by the installed plugins.
import { createHash } from "node:crypto";
import { readFile, readdir, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { join, relative, sep } from "node:path";
import assert from "node:assert/strict";

const root=fileURLToPath(new URL("../plugins/",import.meta.url));
for(const id of ["google-search","yandex-search"]) {
  const pkg=join(root,id);
  const items=await readdir(pkg,{recursive:true,withFileTypes:true});
  const names=[];
  for(const entry of items) {
    const name=relative(pkg,join(entry.parentPath,entry.name)).split(sep).join("/");
    assert(entry.isFile()||entry.isDirectory(),name);
    if(entry.isDirectory()||name==="files.sha256.json") continue;
    assert(/^(?:\.codex-plugin\/plugin\.json|\.mcp\.json|README\.md|skills\/[\w-]+\/SKILL\.md|assets\/search\.svg|[\w-]+\.mjs|extension\/(?:vendor\/)?[\w.-]+)$/.test(name),name);
    names.push(name);
  }
  const sums={};
  for(const name of names.sort()){
    const data=await readFile(join(pkg,name));
    sums[name]=createHash("sha256").update(name.endsWith(".png")?data:data.toString("utf8").replace(/\r\n/g,"\n")).digest("hex");
  }
  const list=join(pkg,"files.sha256.json");
  if(process.argv.includes("--write")) await writeFile(list,JSON.stringify(sums,null,2)+"\n");
  assert.deepEqual(JSON.parse(await readFile(list,"utf8")),sums,id+" · update files.sha256.json");
  console.log(id,names.length,"files verified");
}

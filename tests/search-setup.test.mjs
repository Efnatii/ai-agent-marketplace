import test from "node:test";
import assert from "node:assert/strict";
import { cp, mkdtemp, readdir, readFile, mkdir, rename, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const ids=["google-search","yandex-search"];
const source=id=>fileURLToPath(new URL("../plugins/"+id+"/",import.meta.url));
async function sandbox(t) {
  const home=await mkdtemp(join(tmpdir(),"Поиск Codex "));
  t.after(()=>rm(home,{force:true,recursive:true}));
  const pkg=join(home,"отдельный плагин");
  const ext=join(home,"search-bridge","extension");
  const env={...process.env,CODEX_HOME:home};
  for (const key of ["CODEX_SEARCH_PORT","NODE_PATH","CODEX_SEARCH_TEST_PROTOCOL","NODE_OPTIONS"]) delete env[key];
  const run=(arg,exit=0,extra={})=>{
    const result=spawnSync(process.execPath,[join(pkg,"setup.mjs"),arg],{
      cwd:home,env:{...env,...extra},encoding:"utf8",timeout:18000,windowsHide:true
    });
    assert.equal(result.status,exit,result.error?.message||result.stderr||result.stdout);
    return result.stdout+result.stderr;
  };
  return {home,pkg,ext,run};
}

for (const id of ids) {
  test(id+" works alone and shares the same persistent extension after a cache change",async t=>{
    const {pkg,ext,run}=await sandbox(t);
    await cp(source(id),pkg,{recursive:true});
    assert.match(run("--check"),/Команд — 6/u);
    await assert.rejects(readdir(ext),{code:"ENOENT"});
    assert.ok(run("--install").includes(ext));
    const files=await readdir(join(pkg,"extension"),{recursive:true,withFileTypes:true});
    for(const entry of files.filter(e=>e.isFile())){
      const src=join(entry.parentPath,entry.name);
      const dst=join(ext,src.slice(join(pkg,"extension").length));
      assert.deepEqual(await readFile(dst),await readFile(src));
    }
    const before=await readFile(join(ext,"codex-search-install.json"));
    await rename(pkg,pkg+"-previous");
    await cp(source(ids.find(n=>n!==id)),pkg,{recursive:true});
    assert.match(run("--install"),/уже установлена/u);
    assert.deepEqual(await readFile(join(ext,"codex-search-install.json")),before);
    await writeFile(join(ext,"popup.html"),"local changes");
    assert.match(run("--install",1),/изменённый файл/u);
    assert.equal(await readFile(join(ext,"popup.html"),"utf8"),"local changes");
  });
}

test("detects missing or changed files, invalid port and foreign target before writing",async t=>{
  const {pkg,ext,run}=await sandbox(t);
  await cp(source(ids[0]),pkg,{recursive:true});
  assert.match(run("--check",1,{CODEX_SEARCH_PORT:"65536"}),/CODEX_SEARCH_PORT/u);
  const inventory=join(pkg,"files.sha256.json");
  await rename(inventory,inventory+".disabled");
  assert.match(run("--install",1),/Список файлов/u);
  await rename(inventory+".disabled",inventory);
  await mkdir(ext,{recursive:true});
  await writeFile(join(ext,"owner.txt"),"preserve me");
  assert.match(run("--install",1),/другая папка/u);
  const component=join(pkg,"extension","vendor","linkedom.mjs");
  await rename(component,component+".disabled");
  assert.match(run("--install",1),/Нет файла extension\/vendor\/linkedom.mjs/u);
  await rename(component+".disabled",component);
  await writeFile(join(pkg,"relay.mjs"),"\n");
  assert.match(run("--check",1),/Изменён файл relay.mjs/u);
  assert.deepEqual(await readdir(ext),["owner.txt"]);
  assert.equal(await readFile(join(ext,"owner.txt"),"utf8"),"preserve me");
});

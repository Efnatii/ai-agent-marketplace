// Release test only. Run from a directory with Playwright and its Chromium installed.
// node /path/to/tests/search-install-ui.mjs /path/to/codex [--public]
import assert from "node:assert/strict";
import { once } from "node:events";
import { execFileSync, spawn } from "node:child_process";
import { mkdtemp, readdir, readFile, rm } from "node:fs/promises";
import { createRequire } from "node:module";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const { chromium }=createRequire(join(process.cwd(),"package.json"))("playwright");
const cli=process.argv[2]||"codex";
const market="efnatii-ai-agent-marketplace";
const source=process.argv.includes("--public")?"Efnatii/ai-agent-marketplace":fileURLToPath(new URL("../",import.meta.url));
const readJSON=async path=>JSON.parse(await readFile(path,"utf8"));

for (const id of ["google-search","yandex-search"]) {
  const home=await mkdtemp(join(tmpdir(),"Чистый профиль Codex "));
  const reserve=createServer().listen(0,"127.0.0.1");
  await once(reserve,"listening");
  const port=String(reserve.address().port);
  assert.notEqual(port,"15552");
  const env={...process.env,CODEX_HOME:home,CODEX_SEARCH_PORT:port};
  for (const key of ["CODEX_SEARCH_TEST_PROTOCOL","NODE_PATH","NODE_OPTIONS","CODEX_SEARCH_BROWSER"]) delete env[key];
  const run=(command,args,input)=>execFileSync(command,args,{
    input,cwd:home,env,windowsHide:true,stdio:"pipe",encoding:"utf8",timeout:85000,maxBuffer:1600000
  });
  const plugin=(...args)=>JSON.parse(run(cli,["plugin",...args,"--json"]));
  let relay, context;
  try {
    assert.equal(plugin("marketplace","add",source).marketplaceName,market);
    const pkg=plugin("add",id+"@"+market);
    const cache=join(home,"plugins","cache",market);
    assert.deepEqual(await readdir(cache),[id]);
    const root=join(cache,id,pkg.version);
    assert.equal(resolve(pkg.installedPath.replace(/^\\\\\?\\/,"")),resolve(root));
    const cfg=await readJSON(join(root,".mcp.json"));
    const [{command,args}]=Object.values(cfg.mcpServers);
    assert.equal(command,"node");
    const invoke=(name,options={})=>{
      const packet={id:1,jsonrpc:"2.0",method:"tools/call",params:{name,arguments:options}};
      const init={id:0,jsonrpc:"2.0",method:"initialize",params:{protocolVersion:"2025-06-18",capabilities:{},clientInfo:{name:"install-check",version:"1"}}};
      const response=run(command,[resolve(root,args[0])],[init,packet].map(p=>JSON.stringify(p)).join("\n")+"\n");
      const [hello,answer]=response.trim().split("\n").map(line=>JSON.parse(line).result);
      assert.equal(hello.serverInfo.version,pkg.version);
      assert.equal(answer.structuredContent,undefined);
      assert.equal(answer.content.length,1);
      return answer.content[0].text;
    };
    const setup=arg=>run(command,[join(root,"setup.mjs"),arg]);
    const extension=join(home,"search-bridge","extension");
    assert.ok(setup("--check").includes("Команд — 6"));
    assert.ok(setup("--install").includes(extension));
    assert.ok(setup("--install").includes("уже установлена"));
    assert.match(invoke("search_link",{query:"Python"}),/https:\/\/(www\.google\.com|yandex\.ru)\/search/u);
    const manifest=await readJSON(join(extension,"manifest.json"));
    console.log(id,pkg.version,"isolated install, offline check, standalone extension",manifest.version);
    await new Promise(resolve=>reserve.close(resolve));
    const help=invoke("capabilities",{setup:true});
    assert.ok(help.includes(root)&&help.includes("node setup.mjs --install"));
    assert.ok(!invoke("capabilities").includes(root));
    relay=spawn(command,[join(root,"relay.mjs")],{env,cwd:home,windowsHide:true,stdio:["ignore","pipe","pipe"]});
    await once(relay.stdout,"data",{signal:AbortSignal.timeout(7000)});
    assert.match(invoke("capabilities"),/расширение отключено/iu);
    // Keep the extension away from the user's default relay. Only the private test port is reachable.
    context=await chromium.launchPersistentContext(join(home,"browser"),{
      headless:true,channel:"chromium",args:["--disable-extensions-except="+extension,"--load-extension="+extension,
        "--disable-background-networking","--proxy-server=http://127.0.0.1:1",
        "--proxy-bypass-list=<-loopback>;127.0.0.1:"+port]
    });
    const worker=context.serviceWorkers()[0]||await context.waitForEvent("serviceworker",{timeout:12000});
    assert.equal(new URL(worker.url()).pathname,"/"+manifest.background.service_worker);
    const panel=await context.newPage();
    await panel.goto(new URL("popup.html",worker.url()).href);
    await panel.locator("#settings").click();
    await panel.locator("#endpoint").fill("http://127.0.0.1:"+port);
    await panel.locator("button[type=submit]").click();
    await panel.waitForSelector("#dot[data-state=ready]",{timeout:17000});
    await panel.reload();
    await panel.waitForSelector("#dot[data-state=ready]",{timeout:12000});
    assert.match(await panel.locator("#connection-text").innerText(),/Подключено к Codex/u);
    assert.ok(setup("--connect").includes("Подключён один профиль"));
    const connected=invoke("capabilities");
    assert.match(connected,/Мост — подключён/u);
    assert.ok(connected.includes("расширение "+manifest.version));
    const files=await readdir(join(root,"extension"),{recursive:true,withFileTypes:true});
    for(const entry of files.filter(e=>e.isFile())){
      const src=join(entry.parentPath,entry.name);
      const dst=join(extension,relative(join(root,"extension"),src));
      assert.deepEqual(await readFile(dst),await readFile(src));
    }
    console.log(id,"live extension, saved endpoint, one profile, setup --connect and MCP passed");
  } finally {
    if(reserve.listening)reserve.close();
    if(context)await context.close();
    if(relay&&relay.exitCode===null){const end=once(relay,"close");relay.kill();await end;}
    await rm(home,{recursive:true,force:true,maxRetries:3});
  }
}

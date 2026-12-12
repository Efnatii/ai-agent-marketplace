import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

for (const id of ["google-search", "yandex-search"]) {
  for (const automation of [false, true]) {
    test(id + (automation ? " keeps data in an isolated test process" : " returns one text block even for a cached raw argument"), () => {
      const env = { ...process.env, CODEX_SEARCH_PORT: "1" };
      delete env.CODEX_SEARCH_TEST_PROTOCOL;
      if (automation) env.CODEX_SEARCH_TEST_PROTOCOL = "1";
      const requests = [
        ["initialize", { protocolVersion:"2025-11-25" }],
        ["tools/list", {}],
      ];
      for (const [name,args] of Object.entries({
        capabilities:{}, search_link:{query:"Python"}, suggest:{query:""},
        search:{query:"test",after:"2025-02-31"}, refresh_accounts:{},
        read_saved_page:{query:"test",html_path:"invalid"},
      })) for (const extra of [{},{output_format:"raw"}]) {
        requests.push(["tools/call", {name,arguments:{...args,...extra,
          report_title:"Проверка карточки",comment:"Сверяю версии расширения и модуля Яндекс ID."}}]);
      }
      const input = requests.map(([method,params],i)=>JSON.stringify({jsonrpc:"2.0",id:i+1,method,params})).join("\n")+"\n";
      const run = spawnSync(process.execPath, ["server.mjs"], {
        cwd:fileURLToPath(new URL("../plugins/"+id+"/",import.meta.url)),
        env, input, encoding:"utf8", windowsHide:true, timeout:18000,
      });
      assert.equal(run.status,0,run.stderr);
      const replies=run.stdout.trim().split("\n").map(line=>JSON.parse(line).result);
      assert.equal(replies.length,requests.length);
      assert.doesNotMatch(replies[0].instructions,/output_format|raw/u);
      assert.equal(replies[1].tools.length,6);
      for(const tool of replies[1].tools)assert.equal("output_format" in tool.inputSchema.properties,automation);
      for(const [index,reply] of replies.slice(2).entries()){
        assert.equal("structuredContent" in reply,automation && index%2===1);
        assert.equal(reply.content.length,1);
        assert.equal(reply.content[0].type,"text");
        const text=reply.content[0].text;
        assert.match(text,/^Проверка карточки/u);
        assert.match(text,/Сверяю версии расширения и модуля Яндекс ID/u);
        assert.doesNotMatch(text,/structuredContent|browser_extension|output_format|"status"\s*:/u);
        if(index%2===1)assert.equal(text,replies[index+1].content[0].text);
      }
    });
  }
}

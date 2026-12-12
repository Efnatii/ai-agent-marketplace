import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { readFileSync } from "node:fs";

for (const id of ["google-search", "yandex-search"]) {
  const packageDir = new URL("../plugins/"+id+"/",import.meta.url);
  const manifest = file => JSON.parse(readFileSync(new URL(file,packageDir),"utf8"));
  const packageVersion = manifest(".codex-plugin/plugin.json").version;
  const bundled = manifest("extension/manifest.json").version;
  test(id + " only recommends a reload for a stale connected extension or reader", async () => {
    const {searchReport} = await import(new URL("report.mjs",packageDir));
    const show = (loaded, reader=loaded, status="ready", expected=bundled) => searchReport("capabilities",id,{},{
      plugin_version:packageVersion, bundled_extension_version:expected,
      search_modes:["web"], browser_optional_modes:["web"],
      bridge:{extension_version:loaded,profile_reader_version:reader,status},
    });
    const text=show("1.7.0");
    assert.ok(text.includes("Версия плагина — "+packageVersion));
    assert.ok(text.includes("расширение 1.7.0"));
    assert.ok(text.includes("Расширение "+bundled+" ещё не загружено."));
    assert.equal(text.match(/Перезагрузите/gu)?.length,1);
    assert.doesNotMatch(show(bundled),/Перезагрузите/u);
    assert.doesNotMatch(show("1.12.0"),/Перезагрузите/u);
    assert.doesNotMatch(show("1.7.1.0", "1.7.1.0","ready","1.7.1"),/Перезагрузите/u);
    assert.doesNotMatch(show("1.7.0","1.7.0","extension_disconnected"),/Перезагрузите/u);
    assert.doesNotMatch(show(undefined),/Перезагрузите/u);
    if(id==="yandex-search")assert.match(show(bundled,"1.7.0"),/Модуль Яндекс ID — 1.7.0[\s\S]+Перезагрузите/u);
  });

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
      const view=replies[1].tools.find(t=>t.name==="capabilities");
      assert.match(view.description,/номера аккаунтов, выбранный профиль, версии плагина/u);
      assert.match(view.description,/без поиска, открытия вкладки, переключения и обновления списка/u);
      assert.match(replies[1].tools.find(t=>t.name==="refresh_accounts").description,/без обновления используйте capabilities/u);
      const search = replies[1].tools.find(t=>t.name==="search");
      assert.match(search.description,/visibility=hidden/u);
      if(id==="google-search"){
        assert.match(search.description,/Режима ИИ.*AI Mode.*mode=ai_mode\..*Обзора ИИ.*mode=ai_overview.*Gemini.*mode=chat/u);
        assert.match(search.inputSchema.properties.mode.description,/ai_mode — Режим ИИ Google/u);
      } else {
        assert.match(search.description,/быстрого ответа ИИ.*mode=ai_overview.*Алисы.*mode=chat/u);
      }
      assert.match(replies[1].tools.find(t=>t.name==="search_link").description,/без запроса к сайту/u);
      assert.ok(replies[2].content[0].text.includes("Версия плагина — "+packageVersion));
      if (automation) assert.equal(replies[3].structuredContent.bundled_extension_version,bundled);
      for(const tool of replies[1].tools){
        assert.equal("output_format" in tool.inputSchema.properties,automation);
        assert.ok(tool.description.includes("только text(r.content[0].text) один раз"));
      }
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

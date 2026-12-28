// Render every UI entry point with the plugin's client in an isolated page.
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import { join } from 'node:path';
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';

const [engine, browserApi, executablePath, folder] = process.argv.slice(2);
const api = await import(pathToFileURL(join(engine, 'native-raw-view.mjs')));
const { chromium } = createRequire(import.meta.url)(browserApi);
const html = await api.nativeViewPage('raw', 'javascript');
const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const cases = [
  ['node', 'const config={a:1,b:2};const y=config.a;console.log(y);'],
  ['bun', 'const items=[1,2,3];const sum=items.reduce((a,b)=>a+b);console.log(sum);'],
  ['typescript', 'const v:number=2;const n:number=4;console.log(v*n);'],
  ['python', 'def total(values):\n subtotal=sum(values);n=len(values)\n if n:print(subtotal)\ntotal([1,2,3])'],
  ['powershell', '$a=4;$items=@(1,2,3);Write-Output ($a+$items.Count)'],
  ['sql', 'SELECT a,b FROM orders WHERE n=2 ORDER BY a;'],
  ['javascript', 'const [a,b]=await Promise.all([readA(),readB()]);text({a,b});'],
  ['json', '{"a":1,"name":"QF1","items":[2,3]}'],
  ['xml', '<order><name>QF1</name><n>2</n></order>'],
  ['jsonl', '{"a":1,"item":"A"}\n{"a":2,"item":"B"}'],
  ['auto', '{"status":"Valid","signedByGoogle":true,"path":"C:\\\\test"}\n1.5.28'],
  ['http', 'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{"a":1,"b":[1,2]}'],
  ['diff', '@@ -1 +1 @@\n-qty=1\n+qty=4'],
  ['toml', '[case]\nquantity = 2\nlabel = "QF1"'],
  ['markdown', '# Щит\n\n* QF1\n* QF2'],
  ['ansi', '\x1b[32m6 passed\x1b[0m 18 deselected'],
  ['error', 'Traceback (most recent call last):\n  File "run.py", line 10\nValueError: нет позиции QF5'],
];
await mkdir(folder);
const browser = await chromium.launch({ executablePath, headless: true, chromiumSandbox: true,
  args: ['--disable-background-networking', '--no-default-browser-check', '--disable-sync'] });
const errors = [], checks = [];
try {
  const page = await browser.newPage({ viewport: {width: 752, height: 760} });
  page.on('pageerror', e => errors.push(String(e)));
  await page.route('**/*', r => r.abort());
  const hook = 'Object.assign(window, {archiveText, archiveTextViews, foldCode, outputPanel, appendRecordedSource});';
  assert.ok(html.includes('connectRawView(); // NATIVE_APP'));
  await page.setContent(html.replace('connectRawView(); // NATIVE_APP', hook));
  assert.equal(await page.evaluate(() => typeof archiveText), 'function');
  for (const [language, source] of cases) {
    const lang = ['ansi', 'error', 'auto'].includes(language) ? '' : language;
    const code = cases.findIndex(a => a[0] === language) < 7;
    const row = await page.evaluate(async ({language, lang, source, code}) => {
      const main = document.querySelector('main');
      main.replaceChildren();
      const report = {};
      function add(key, part) {
        if (!main.contains(part)) main.append(part);
        const field = part.querySelector('.source-rows,pre') || part;
        const text = field.innerText || field.textContent;
        const tokens = [...field.querySelectorAll('[class*="hljs-"]')];
        report[key] = {
          lines: text.split(/\r?\n/).length, chars: text.length, tokens: tokens.length,
          colors: new Set(tokens.map(t => getComputedStyle(t).color)).size,
          changed: text.trim() !== source.trim(), clean: !text.includes('\x1b'),
          sample: text.substring(0, 143)
        };
      }
      if (code) {
        add('code', foldCode(source, language === 'javascript' ? 'Код ячейки' : 'Код', lang));
        add('archiveCode', archiveText(source, 'Код', lang));
      }
      add('output', outputPanel(source, language === 'error' ? 'Ошибка' : 'Вывод', lang));
      add('archive', archiveText(source, 'Дочитать', lang));
      add('extra', outputPanel(source, 'Дополнительно', lang, false, 'detail'));
      await new Promise(requestAnimationFrame);
      return report;
    }, {language, lang, source, code});
    const png = await page.locator('main').screenshot({path: join(folder, language + '.png')});
    checks.push({language, hash: digest(png), source, result: row});
    console.log(language, ...Object.entries(row).map(([k, f]) =>
      k + ':' + (f.changed ? '+' : '=') + f.lines + '/' + f.tokens));
  }
  for (const item of cases.slice(0, 7)) {
    const [language, source] = item;
    const report = checks.find(r => r.language === language).result;
    for (const key of ['code', 'archiveCode', 'archive', 'extra', 'output']) {
      assert.equal(report[key].clean, true, language + ' ' + key);
      assert.equal(report[key].changed, true, language + ' ' + key);
      assert.equal(report[key].lines, report.code.lines, language + ' ' + key);
      assert.ok(report[key].tokens > 0, language + ' ' + key);
    }
    const lines = Math.min(Math.floor(40512 / (source.length + 2)), Math.floor(1720 / (report.code.lines || 1)));
    const comment = language === 'sql' ? '--' : ['python','powershell'].includes(language) ? '#' : '//';
    const long = source.replace(/\r?\n/g, '\r\n') + '  ' + comment + ' Секция QF1 · ЩА 🔎 12 А';
    const raw = Array.from({length:Math.min(lines,Math.floor(39900/(long.length+2)))}, () => long).join('\r\n');
    const one = api.layoutSource(raw, language);
    assert.ok(raw.length > 24576 && raw.length <= 49152 && one.rows, language + ' over budget');
    const proof = await page.evaluate(({raw, language, expected}) => {
      const main = document.querySelector('main');
      const read = part => {
        const field = part.querySelector('.output-lines');
        const sel = window.getSelection();
        sel.selectAllChildren(field);
        const dt = new DataTransfer();
        const evt = new ClipboardEvent('copy', {bubbles:true, cancelable:true, clipboardData:dt});
        field.dispatchEvent(evt);
        const copy = evt.defaultPrevented ? dt.getData('text/plain') : sel.toString();
        sel.removeAllRanges();
        return {copy, text:field.textContent, tokens:field.querySelectorAll('[class*="hljs-"]').length};
      };
      const pieces = [];
      const archive = archiveText(raw, 'Код', language);
      main.replaceChildren(archive);
      const next = main.querySelector('.archive-pages button:last-child');
      do {
        const v = read(archive);
        const ctl = archiveTextViews.get(archive);
        ctl.detach();
        ctl.restore();
        if (read(archive).copy !== v.copy) throw Error('restored page bytes');
        pieces.push(v);
        if (!next || next.disabled) break;
        next.click();
      } while (pieces.length < 20);
      const prefix = raw.slice(0,8192);
      const target = document.createElement('div');
      main.replaceChildren(target);
      appendRecordedSource(target, {language,code:prefix,invocation:3,nextOffset:8192}, 'item-0');
      const clipped = read(target);
      return {
        pages:pieces.length, chars:raw.length,
        copy:pieces.map(v => v.copy).join('') === raw,
        layout:pieces.map(v => v.text).join('') === expected,
        highlighted:pieces.every(v => v.tokens > 0), previewCopy:clipped.copy === prefix,
        previewLines:clipped.text.split('\n').length, firstLines:prefix.split('\n').length,
        maxChars:Math.max(...pieces.map(v => v.text.length)),
        controls:target.querySelectorAll('.output-disclosure').length
      };
    }, {raw, language, expected:one.text});
    checks.find(c => c.language === language).long = proof;
    console.log(language, JSON.stringify(proof));
    assert.ok(proof.layout && proof.copy && proof.highlighted && proof.previewCopy, language);
    assert.ok(proof.pages >= 2 && proof.maxChars <= 24576 && proof.controls === 1, language);
  }
  for (const {language, result} of checks.slice(7)) {
    for (const key of ['output','archive','extra']) {
      assert.equal(result[key].clean,true);
      if (['json','jsonl','auto','http','xml'].includes(language)) {
        assert.ok(result[key].changed && result[key].lines > 2, language);
      }
      if (language !== 'ansi') assert.ok(result[key].tokens > 0,language);
    }
  }
  const {formatResultText} = await import(pathToFileURL(join(engine, 'native-repl-presentation.mjs')));
  for (const [language, value] of cases.slice(0,7)) {
    const displayed = formatResultText(value);
    assert.equal(displayed, api.layoutSource(value, language).text, language + ' in Report');
  }
  assert.equal(api.outputLanguage('const [a,b] = await Promise.all([x(),y()])'), 'javascript');
  assert.equal(api.outputLanguage("import json,sys;args=sys.argv;print(args)"), 'python');
  assert.equal(api.outputLanguage("{'topic': 'КНС', 'qty': 27}"), 'python');
  for (const log of ['[14:20] exit 1', 'operation 0.2 {} 0', 'Код завершения 1.', 'Кабель, петля, схема']) {
    assert.equal(api.outputLanguage(log),'text');
  }
} finally {
  await browser.close();
}
await writeFile(join(folder, 'data.json'), JSON.stringify({html: digest(html), errors, checks}), {flag: 'wx'});
assert.deepEqual(errors, []);

import { positive, controls } from "./range-input-139.mjs"
import { pathToFileURL } from "node:url"
import path from "node:path"
import assert from "node:assert/strict"

const [engine, root, mode] = process.argv.slice(2)
assert(path.isAbsolute(root) && path.isAbsolute(engine))
const { workbench } = await import(pathToFileURL(path.join(engine, "native-workbench.mjs")))
const input = positive.concat(controls.map(text => [text]))
const records = []
async function execute(inputs) {
  const { result } = await workbench({
    op: "help",
    title: "Найти инструмент для проверки версии",
    inputs, output_format:"raw"
  }, { packages: { root } })
  return result.structuredContent
}
for (let start=0; start<input.length; start+=10) {
  const group = input.slice(start, start+10)
  const queries = group.map(([query,,language]) => language ? {query, language} : query)
  const items = (await execute({ queries })).results
  assert.equal(items.length, queries.length)
  for (const [i, response] of items.entries()) {
    const id = start + i
    const [query, runtime, language] = group[i]
    const asOne = await execute({ query, ...(language && { language }) })
    const pick = response.selection
    assert.deepEqual(asOne.selection, pick)
    assert.deepEqual(asOne.proposal, response.proposal)
    const ok = runtime ?
      !!(pick?.name==="semver" && pick?.language===runtime && pick.version && pick.usage) :
      (pick?.name!=="semver" && response.proposal?.name!=="semver")
    records.push({ id, ok, actual:pick?.name ?? pick?.op ?? response.proposal?.name ?? null,
      lang:pick?.language, version:pick?.version, kind:pick?.kind ?? null })
  }
}
const wanted = positive.length
const hits = records.slice(0,wanted).filter(x=>x.ok).length
const adverse = records.slice(wanted).filter(x=>!x.ok).length
console.log(JSON.stringify({ wanted, hits, controls:controls.length, adverse, records }))
if (mode==="strict") {
  assert.equal(hits,wanted)
  assert.equal(adverse,0)
}

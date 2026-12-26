const result = await tools.mcp__native_js__js({
  title: "Подобрать библиотеки по задачам",
  catalog: {queries: ["вытащи таблицы из PDF","распознать скан на русском языке","формулы в Excel"], limit: 3},
  output_format: "raw"
})
if (result.isError) throw Error(result.content?.[0]?.text)
for (const {query, items, total} of result.structuredContent.results) {
  text([query, total, items.map(({name, version, language, mode}) => [name, version, language, mode])])
}
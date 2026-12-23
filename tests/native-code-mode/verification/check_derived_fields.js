// Narrow example for a verified ten-page export and its attached switching rule.
// The caller has already checked each source page against the input manifest.
function deriveFields(parts) {
  if (parts.length !== 11 || parts.some((p, i) => p.i !== i || p.complete !== true)) {
    throw new Error("Неполный набор страниц")
  }
  const matches = parts.slice(0, 10).filter(p => p.row != null)
  if (matches.length !== 1) throw new Error("Не найдена единственная строка")
  const {row, i} = matches[0]
  if (!Number.isInteger(row.index) || row.index < 1 || Math.ceil(row.index / 10) !== i + 1) {
    throw new Error("Номер строки не соответствует странице")
  }
  if (typeof row.quantity !== "string" || !/^(?:0|[1-9]\d*)?$/.test(row.quantity) ||
      typeof row.key !== "string" || !row.key || typeof row.position !== "string" || !row.position) {
    throw new Error("Неполные поля записи")
  }
  const quantity = row.quantity === "" ? null : Number(row.quantity)
  if (quantity !== null && !Number.isSafeInteger(quantity)) throw new Error("Недопустимое количество")
  const rule = parts[10].rule
  const phrase = /При механической сварке любого силового контакта допконтакт сохраняет (ON|OFF), сигнал (ON|OFF) не появляется, АВР блокирует (QF[0-9]+ (?:CLOSE|OPEN))\./gu
  const hits = typeof rule === "string" ? Array.from(rule.replace(/\x60/g, "").matchAll(phrase)) : []
  if (hits.length !== 1 || hits[0][1] === hits[0][2]) throw new Error("Правило не распознано однозначно")
  const [,aux,,blocked] = hits[0]
  return {page:i+1, key:row.key, position:row.position, quantity, aux, blocked}
}

function compareAnswer(fields, answer) {
  if (!answer || typeof answer !== "object" || Array.isArray(answer)) return ["нет ответа"]
  return [...new Set([...Object.keys(fields), ...Object.keys(answer)])].filter(k =>
    !Object.hasOwn(fields, k) || !Object.hasOwn(answer, k) || fields[k] !== answer[k])
}

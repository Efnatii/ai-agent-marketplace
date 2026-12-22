function simulate([program, input, limit]) {
  const rules = programs[program];
  const left = [], right = Array.from(input).slice(1).reverse();
  let symbol = input[0] ?? '_', pc = 'a', position = 0, steps = 0;
  let row;
  for (;;) {
    row = rules.find(r => r[0] === pc && r[1] === symbol);
    if (!row || steps === limit) break;
    const [, , digit, dir, next] = row;
    if (dir === 1) {
      left.push(digit);
      symbol = right.pop() ?? '_';
    } else {
      right.push(digit);
      symbol = left.pop() ?? '_';
    }
    pc = next;
    position += dir;
    ++steps;
  }
  const tape = [...left, symbol, ...right.reverse()];
  const used = tape.flatMap((s, i) => s === '_' ? [] : [String(position-left.length+i)+s]);
  return [pc, position, steps, row ? 'limit' : 'halt', ...used].join(',');
}
const answer = corpus.map(simulate).join('\n');

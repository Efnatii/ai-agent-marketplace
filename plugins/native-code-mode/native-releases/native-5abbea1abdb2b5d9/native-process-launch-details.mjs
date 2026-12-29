import path from "node:path";

export const maxCountedOmissions = 64;
const safeArguments = {
  rg: new Set([
    "--files", "--version", "--line-number", "--fixed-strings", "--hidden",
    "--no-ignore", "--no-config", "--only-matching", "--count", "--smart-case",
    "--ignore-case", "--files-with-matches", "-c", "-n", "-F", "-l", "-o", "-S", "-i",
  ]),
  git: new Set(["--version","--","--porcelain","--short","--show-toplevel","--is-inside-work-tree","status","diff","rev-parse","log"]),
  node: new Set(["--version","-v","-e","--eval","--"]),
  python: new Set(["--version","-V","-c","-m","--"]),
};
const ellipsis = "…";
const rgIntegerOptions = new Set(["--threads", "-j", "--max-count", "-m", "--max-columns", "-M"]);
const rgPrivateOptions = new Set(["-e", "--regexp", "-f", "--file", "-g", "--glob", "--iglob"]);
const powerShellSwitches = new Set(["-nologo", "-noprofile", "-noninteractive", "-noexit"]);
const powerShellSourceOptions = new Set(["-command", "-encodedcommand", "-file"]);
function rgOperand(option, value) {
  const pattern = option === "--max-filesize" ? /^[0-9]{1,7}[KMG]?$/i : /^[0-9]{1,7}$/;
  return !rgPrivateOptions.has(option) && typeof value === "string" && pattern.test(value) ? value : ellipsis;
}

function describeRgArguments(tokens) {
  let operand = null;
  let afterSeparator = false;
  return tokens.map(token => {
    if (afterSeparator) return ellipsis;
    if (operand !== null) {
      const displayed = rgOperand(operand, token);
      operand = null;
      return displayed;
    }
    if (typeof token !== "string") return ellipsis;
    if (token === "--") {
      afterSeparator = true;
      return token;
    }
    const equal = token.startsWith("--") ? token.indexOf("=") : -1;
    const option = equal < 0 ? token : token.slice(0, equal);
    if (rgIntegerOptions.has(option) || option === "--max-filesize" || rgPrivateOptions.has(option)) {
      if (equal >= 0) return option+"="+rgOperand(option, token.slice(equal+1));
      operand = option;
      return option;
    }
    if (safeArguments.rg.has(token)) return token;
    if (/^-[jmM][0-9]{1,7}$/.test(token)) return token;
    // Unknown option arity makes subsequent flag-shaped values ambiguous.
    if (token.startsWith("-") && equal < 0 && !/^-[efg].+/.test(token)) afterSeparator = true;
    return ellipsis;
  });
}

function describePowerShellArguments(tokens) {
  let readingOptions = true;
  return tokens.map(token => {
    if (!readingOptions || typeof token !== "string") {
      readingOptions = false;
      return ellipsis;
    }
    const option = token.toLowerCase();
    if (powerShellSwitches.has(option)) return token;
    // Code, script arguments, and operands of unknown options are opaque.
    readingOptions = false;
    return powerShellSourceOptions.has(option) ? token : ellipsis;
  });
}
const clean = value => String(value).replace(/[\p{C}\u0060]/gu,"·").slice(0,300);

export function describeLaunchArguments(executable, argv) {
  const name = executable.replace(/\.exe$/i,"").toLowerCase();
  const flags = safeArguments[name];
  const tokens = argv.slice(1,13);
  let args;
  if (name === "rg") args = describeRgArguments(tokens);
  else if (name === "powershell" || name === "pwsh") args = describePowerShellArguments(tokens);
  else args = tokens.map(arg=>flags?.has?.(arg) ? arg : ellipsis);
  if (argv.length > 13) args.push(ellipsis);
  return args;
}

export function describeLaunch(file, argv, cwd) {
  const executable = clean(path.basename(file));
  const target = file.length <= 300 ? clean(file) : executable;
  const folder = typeof cwd === "string" || cwd == null ? clean(path.resolve(cwd ?? ".")) : null;
  return {executable,...(target!==executable&&{target}),args:describeLaunchArguments(executable, argv),cwd:folder};
}

export function renderObservedProcesses(receipt, {plain = false, sampled = false} = {}) {
  if (!receipt) return "";
  const literal = value => plain ? value : "\u0060"+value+"\u0060";
  const folders = new Set(receipt.records.map(row=>row.cwd));
  const sharedFolder = receipt.records.length > 1 && folders.size === 1 && receipt.records[0].cwd;
  const someSampled = sampled && receipt.records.some(row => row.cwd);
  const firstTarget = receipt.records[0]?.target;
  const sharedTarget = firstTarget && receipt.records.length > 1 && receipt.records.every(row=>row.target===firstTarget);
  const lines = receipt.records.map(row=>{
    const target = (!sharedTarget && row.target) || row.executable;
    const command = [/\s/u.test(target) ? '"'+target+'"' : target,...row.args].join(" ");
    const state = row.state === "launch_failed" ? (row.error ? "не запустился ("+row.error+")" : "не запустился") :
      row.state === "exited" ? (row.exitCode !== null ? "код "+row.exitCode : (row.signal ?? "завершился")) :
      row.state === "running" ? "работает" : row.state === "exit_pending" ? "ожидается код завершения" : row.state === "started" ?
        "запущен, код завершения недоступен" : "запуск ещё не подтверждён";
    const issue = row.state === "exited" && row.error ? " · "+row.error : "";
    const activity = row.activeBeforeClose ? "был активен перед закрытием задания · " : "";
    const folder = sharedFolder ? "" : row.cwd
      ? (sampled ? "папка при наблюдении " : "")+literal(row.cwd)+" · "
      : someSampled ? "папка неизвестна · " : "";
    return literal(command)+" · "+folder+activity+state+issue;
  });
  if(sharedTarget)lines.push("Файл запуска: "+literal(firstTarget));
  if(sharedFolder)lines.push((sampled ? "Папка при наблюдении: " : "Папка: ")+literal(sharedFolder));
  if(receipt.targetsOmitted)lines.push("Полные пути не поместились в запись запуска.");
  if (receipt.omitted) {
    const count = receipt.omitted === maxCountedOmissions ? receipt.omitted+" или больше" : receipt.omitted;
    lines.push((lines.length ? "Ещё запусков: " : "Запусков вне отчёта: ")+count);
  }
  return lines.join("\n");
}

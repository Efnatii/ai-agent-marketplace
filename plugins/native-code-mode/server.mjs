// Public stdio entry. Codex holds the policy and the lifetime of this connection.
const tag = 'native-3f971d8e03e79ddf';
const release = new URL('./native-releases/' + tag + '/', import.meta.url);
if (process.platform !== 'win32' || process.arch !== 'x64' || Number(process.versions.node.split('.')[0]) < 22) {
  throw Error('Для этого выпуска Native требуется Windows x64 и Node.js 22 или новее.');
}
if (process.argv.length !== 2) throw Error('Native не принимает подмену профиля в аргументах MCP.');
await import(new URL('native-startup.mjs', release));
await import(new URL('native-repl-bridge.mjs', release));

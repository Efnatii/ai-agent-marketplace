// Public stdio entry. Codex holds the policy and the lifetime of this connection.
const tag = 'native-53b679f7fd3638bf';
const release = new URL('./native-releases/' + tag + '/', import.meta.url);
if (process.platform !== 'win32' || process.arch !== 'x64' || Number(process.versions.node.split('.')[0]) < 22) {
  throw Error('Для этого выпуска Native требуется Windows x64 и Node.js 22 или новее.');
}
if (process.argv.length !== 2) throw Error('Native не принимает подмену профиля в аргументах MCP.');
const {connectPrimary}=await import(new URL('native-startup.mjs', release));
const primary=await connectPrimary();
try {
  await import(new URL('native-repl-bridge.mjs', release));
} catch (error) {
  // An interrupted install or a broken module must not leave a waiting REPL.
  await primary.native.close().catch(()=>{});
  await primary.assets.release?.().catch(()=>{});
  throw error;
}

// Public stdio entry. Codex holds the policy and the lifetime of this connection.
const tag = 'native-af35c62890dd2983';
const release = new URL('./native-releases/' + tag + '/', import.meta.url);
if (process.platform !== 'win32' || process.arch !== 'x64' || Number(process.versions.node.split('.')[0]) < 22) {
  throw Error('Для этого выпуска Native требуется Windows x64 и Node.js 22 или новее.');
}
if (process.argv.length !== 2) throw Error('Native не принимает подмену профиля в аргументах MCP.');
const {connectPrimary}=await import(new URL('native-startup.mjs', release));
// Resolve the registered runtime in parallel with loading the bridge graph.
// The bridge awaits this same promise before it handles the first packet.
const startup=connectPrimary();
startup.catch(()=>{});
try {
  await import(new URL('native-repl-bridge.mjs', release));
} catch (error) {
  // An interrupted install or a broken module must not leave a waiting REPL.
  const primary=await startup.catch(()=>null);
  if(primary){
    await primary.native.close().catch(()=>{});
    await primary.assets.release?.().catch(()=>{});
  }
  throw error;
}

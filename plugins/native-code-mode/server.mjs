// Codex supplies the authority for every call. The transport never constructs a policy.
const tag = 'native-cc1906a1c51a7413';
const {serve}=await import(new URL('./native-releases/'+tag+'/native-transport.mjs',import.meta.url));
await serve('native-worker.mjs');

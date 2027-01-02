// Codex supplies the authority for every call. The transport never constructs a policy.
const tag = 'native-692b17e01bdfeec8';
const {serve}=await import(new URL('./native-releases/'+tag+'/native-transport.mjs',import.meta.url));
await serve('native-worker.mjs');

// The read-only worker validates its fixed workspace and removes inherited credentials on every boot.
import {serve} from './native-releases/native-cc1906a1c51a7413/native-transport.mjs';
await serve('native-agent-worker.mjs');

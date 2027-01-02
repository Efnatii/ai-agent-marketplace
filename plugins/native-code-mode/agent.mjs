// The read-only worker validates its fixed workspace and removes inherited credentials on every boot.
import {serve} from './native-releases/native-713901f68924c602/native-transport.mjs';
await serve('native-agent-worker.mjs');

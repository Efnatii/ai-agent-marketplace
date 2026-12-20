# FL Studio Live

Native Codex tools for one already-open FL Studio instance. The plugin uses one
bidirectional loopMIDI/WinMM port called **FL Studio MCP**. It sends addressed
SysEx requests and receives framed JSON replies from the installed controller.

The controller lives in FL Studio's user Hardware folder. It does not read or
write command files, use a mouse or keyboard, or trigger another application.
Read-only calls do not edit. Every write includes a project and pattern context,
rejects stale state, validates ranges, checks `general.safeToEdit`, and reads
back changed steps.

The transport is adapted from the MIT-licensed
[fl-studio-mcp](https://github.com/karl-andres/fl-studio-mcp) project.
The controller depends on Image-Line's MIDI scripting API. FL Studio 2026 can
deny file I/O from a MIDI controller script, so this release avoids files in
the host.

## Install

```sh
codex plugin marketplace add Efnatii/ai-agent-marketplace
codex plugin add flstudio@efnatii-ai-agent-marketplace
```

Enable the **FL Studio MCP** MIDI input with controller type **FL Studio MCP
Controller**, output port **FL Studio MCP**, and matching port number. Use one
FL Studio process and one dedicated virtual port. Run `fl_connection_status`
before any write.

The controller is tested against FL Studio 26.2.2 and Python API version 45.
Use a copy of the project for a first run. A live `Preview` is read-only.

## Melody and Piano Roll boundary

`fl_write_step_melody` writes step-sequencer notes in the active pattern and
verifies them by reading the pattern back. The public release was tested with
three notes C4, E4, and G4 and returned `verified: true`.

Direct Piano Roll note editing is intentionally reported as unavailable from
the MIDI-controller context. FL Studio exposes the `flpianoroll` API to a
Piano Roll `.pyscript` context, while this controller runs as a MIDI device
script. `fl_open_piano_roll` can open the editor, but `fl_send_notes` returns an
explicit capability error instead of claiming that a note was written.

`fl_record_notes` is the supported direct-recording route. It starts a managed
FL Studio transport take, sends timed MIDI note-on and note-off events to the
selected channel, stops the take, and returns the exact event sequence. Notes
use `midi` (0..127), `duration` in seconds, optional `at` in seconds from the
take start, and normalized `velocity` (0..1). The route is bounded to 128 notes
and 8 seconds per request, refuses to take over an already-running transport,
and reports `verified: false` because a MIDI controller script cannot enumerate
the resulting `flpianoroll` score. Open the active Piano Roll to inspect the
host readback.

## Extension

Add a tool module under `fl_studio_mcp/tools`, register it in `server.py`, add
its controller action to `dispatch_command`, and add a focused protocol test.
Do not add file transport, global input, or an automatic second FL Studio
instance.

## Verification

`tests/test_transport.py` covers framing, stale packets, replays, duplicate
ports, context changes, collision preflight, readback, and the managed
Piano-Roll recording sequence. The package was tested with Python 3.14.3 and
the live port loop.

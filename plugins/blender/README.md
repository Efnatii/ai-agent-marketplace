# Blender Live

Blender Live connects Codex to one already-open Blender process through the
Blender MCP add-on. It checks the add-on and scene before editing, runs small
verifiable `bpy` steps, and checks the result with a live viewport or camera
preview. It never starts a second Blender process.

## Install

```sh
codex plugin marketplace add Efnatii/ai-agent-marketplace
codex plugin add blender@efnatii-ai-agent-marketplace
```

Enable the Blender MCP add-on and its local server in the Blender instance you
want to use. In a new chat, call `@blender` and ask for a scene status or a
specific edit. The first calls are `get_addon_status`, `get_scene_info`, and a
live `look` after the edit.

## Safety and scope

- The plugin works with the current Blender process only.
- Unsaved work is not restarted or closed.
- A preview is checked in the same live window after a change.
- Cloud or paid rendering is not requested by the plugin.

The release was checked against Blender 5.3.1 with MCP for Blender protocol 22.

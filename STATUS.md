# Release status

Release target: Win+Tab Visual Tests 0.46.0, Blender Live 1.1.0, and FL Studio Live 1.1.0.

- Win+Tab was checked with the counter release series, including foreground,
  desktop, capture, and process-tree checks.
- Blender Live was checked in Blender 5.3.1 with the add-on connected and the
  low-poly elephant scene visible in the live viewport.
- FL Studio Live was checked in FL Studio 26.2.2 with controller protocol 2.
  `fl_write_step_melody` wrote C4, E4, and G4 in the active pattern and verified
  the readback.
- Direct Piano Roll writes remain unavailable from the MIDI-controller context.
  FL Studio exposes `flpianoroll` to Piano Roll `.pyscript` scripts. The plugin
  reports that capability boundary explicitly.

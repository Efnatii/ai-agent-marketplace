"""Persistent piano-roll tools through FL Studio's native Python controller.

The transport is addressed SysEx to one dedicated FL Studio device port. The
controller uses the documented ``flpianoroll`` API and does not write command
files or synthesize keyboard, mouse, or MIDI-trigger events.
"""

from __future__ import annotations

import platform
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fl_studio_mcp.utils.connection import get_connection

if TYPE_CHECKING:
    from fastmcp import FastMCP


def _get_fl_scripts_dir() -> Path:
    if platform.system() in ("Darwin", "Windows"):
        base = Path.home() / "Documents" / "Image-Line" / "FL Studio" / "Settings"
    else:
        base = Path.home() / ".fl-studio" / "Settings"
    return base / "Hardware" / "FLStudioMCP"


def _midi_to_note_name(midi: int) -> str:
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    return f"{names[midi % 12]}{(midi // 12) - 1}"


def _normalise_note(note: dict[str, Any]) -> dict[str, Any]:
    if "midi" not in note:
        raise ValueError("missing 'midi' field")
    if "duration" not in note:
        raise ValueError("missing 'duration' field")
    return {
        "midi": int(note["midi"]),
        "time": float(note.get("time", 0)),
        "duration": float(note["duration"]),
        "velocity": float(note.get("velocity", 0.8)),
    }


def _send(
    action: str,
    params: dict[str, Any] | None = None,
    timeout: float = 5.0,
) -> dict[str, Any]:
    result = get_connection().send_command(action, params or {}, timeout=timeout)
    if result.get("success") is False or result.get("error"):
        raise RuntimeError(result.get("error") or "FL Studio command failed")
    return result


def _state_notes() -> list[dict[str, Any]]:
    result = _send("pianoRoll.getState")
    return list(result.get("notes", []))


def _replace(notes: list[dict[str, Any]]) -> dict[str, Any]:
    return _send("pianoRoll.replaceNotes", {"notes": notes})


def register_piano_roll_tools(mcp: FastMCP) -> None:
    @mcp.tool()
    def fl_open_piano_roll() -> str:
        """Open the active Piano Roll with FL Studio's native UI API."""
        try:
            result = _send("pianoRoll.open")
            return f"Opened Piano Roll via FL Studio UI API: {result.get('window', 'Piano Roll')}."
        except RuntimeError as exc:
            return f"Error: {exc}"

    @mcp.tool()
    def fl_send_notes(
        notes: list[dict], mode: str = "add", auto_trigger: bool = True
    ) -> str:
        """Add or replace persistent notes in the active piano roll."""
        if not notes:
            return "Error: No notes provided"
        try:
            normalised = [_normalise_note(note) for note in notes]
            if mode == "replace":
                final_notes = normalised
            elif mode == "add":
                final_notes = _state_notes() + normalised
            else:
                return "Error: mode must be 'add' or 'replace'"
            result = _replace(final_notes)
        except (ValueError, RuntimeError) as exc:
            return f"Error: {exc}"
        summary = ", ".join(
            f"{_midi_to_note_name(n['midi'])}@{n.get('time', 0)}" for n in normalised[:5]
        )
        if len(normalised) > 5:
            summary += f", ... ({len(normalised) - 5} more)"
        return (
            f"Wrote {len(normalised)} note(s) via FL Studio Python API: {summary}. "
            f"Piano roll now contains {result.get('noteCount', len(final_notes))} note(s)."
        )

    @mcp.tool()
    def fl_send_chord(
        midi_notes: list[int], time: float = 0, duration: float = 1.0,
        velocity: float = 0.8, auto_trigger: bool = True
    ) -> str:
        """Add a chord through the native piano-roll API."""
        if not midi_notes:
            return "Error: No MIDI notes provided"
        notes = [
            {"midi": int(midi), "time": time, "duration": duration, "velocity": velocity}
            for midi in midi_notes
        ]
        return fl_send_notes(notes, mode="add", auto_trigger=auto_trigger)

    @mcp.tool()
    def fl_record_notes(notes: list[dict], channel: int = 0, start_delay: float = 0.15) -> dict:
        """Record timed notes into the active Piano Roll through FL transport.

        Each note uses ``midi`` (0..127), ``duration`` in seconds, optional
        ``at`` in seconds from the take start, and normalized ``velocity``
        (0..1). This is the native MIDI-controller route that persists notes
        while recording. It returns the sent event sequence and never claims a
        direct flpianoroll readback from a MIDI context.
        """
        if not notes:
            return {"error": "No notes provided"}
        try:
            return _send("pianoRoll.recordNotes", {
                "notes": notes,
                "channel": channel,
                "start_delay": start_delay,
            }, timeout=12.0)
        except (ValueError, RuntimeError) as exc:
            return {"error": str(exc)}

    @mcp.tool()
    def fl_delete_notes(notes: list[dict], auto_trigger: bool = True) -> str:
        """Delete notes matching MIDI number and start time."""
        if not notes:
            return "Error: No notes specified for deletion"
        try:
            targets = {(int(n["midi"]), float(n["time"])) for n in notes}
            current = _state_notes()
            kept = [
                n for n in current
                if not any(
                    int(n.get("midi", -1)) == midi
                    and abs(float(n.get("time", 0)) - start) < 1e-6
                    for midi, start in targets
                )
            ]
            result = _replace(kept)
            return f"Deleted {len(current) - len(kept)} note(s). Piano roll now contains {result.get('noteCount', len(kept))} note(s)."
        except (KeyError, ValueError, RuntimeError) as exc:
            return f"Error: {exc}"

    @mcp.tool()
    def fl_clear_piano_roll(auto_trigger: bool = True) -> str:
        """Clear all notes through the native piano-roll API."""
        try:
            result = _replace([])
            return f"Cleared piano roll. Piano roll now contains {result.get('noteCount', 0)} note(s)."
        except RuntimeError as exc:
            return f"Error: {exc}"

    @mcp.tool()
    def fl_get_piano_roll_state() -> dict:
        """Read the active piano-roll state from FL Studio."""
        try:
            state = _send("pianoRoll.getState")
            for note in state.get("notes", []):
                if "midi" in note:
                    note["note_name"] = _midi_to_note_name(int(note["midi"]))
            return state
        except RuntimeError as exc:
            return {"error": str(exc)}

    @mcp.tool()
    def fl_clear_request_queue() -> str:
        """Remove obsolete queue files from the old keyboard-based protocol."""
        for name in ("mcp_request.json", "mcp_response.json"):
            path = Path.home() / "Documents" / "Image-Line" / "FL Studio" / "Settings" / "Piano roll scripts" / name
            path.unlink(missing_ok=True)
        return "Legacy piano-roll request queue cleared."

    @mcp.tool()
    def fl_trigger_script() -> str:
        """Report that no manual trigger is needed with the native controller."""
        try:
            get_connection().ensure_connected()
            return "No manual trigger required. FL Studio controller polls commands through OnIdle."
        except RuntimeError as exc:
            return f"Error: {exc}"

    @mcp.tool()
    def fl_get_piano_roll_info() -> dict:
        """Get capabilities for the native piano-roll integration."""
        hardware = _get_fl_scripts_dir()
        return {
            "platform": platform.system(),
            "native_api": True,
            "keyboard_trigger": False,
            "midi_trigger": False,
            "controller_version": "1.2.0",
            "transport": "addressed SysEx",
            "file_io": False,
            "hardware_dir": str(hardware),
        }

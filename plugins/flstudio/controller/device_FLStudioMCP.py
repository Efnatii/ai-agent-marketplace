# name=FL Studio MCP Controller
# supportedDevices=FL Studio MCP
# url=https://github.com/Efnatii/ai-agent-marketplace
"""FL Studio Live. One dedicated bidirectional virtual port, no files or key events.

Command handlers adapted from karl-andres/fl-studio-mcp (MIT, see LICENSE).
"""
import json
import time

import channels
import device
import general
import midi
import mixer
import patterns
import playlist
import plugins
import transport

# Development/non-commercial SysEx, only for the dedicated local loop.
HEADER = b"\xf0\x7dEFN\x02"
VERSION = "1.2.0"
CHUNK = 448
LIMIT = 96
PARTIAL = {}
SEEN = {}
SESSION = ""
PROJECT = 0


def OnInit():
    global SESSION
    PARTIAL.clear()
    SEEN.clear()
    SESSION = str(time.time_ns())


def OnProjectLoad(status):
    global PROJECT
    PROJECT += 1
    PARTIAL.clear()


def _pack(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _respond(nonce, data):
    try:
        payload = _pack(data)
    except Exception:
        payload = _pack({"error": "The host reply is not serializable. Check state before retrying."})
    if len(payload) > CHUNK * LIMIT:
        payload = _pack({"error": "Reply too large. Request a smaller range or one item."})
    count = (len(payload) + CHUNK - 1) // CHUNK
    for index in range(count):
        block = payload[index * CHUNK:(index + 1) * CHUNK]
        device.midiOutSysex(HEADER + b"R" + nonce + bytes((index, count)) + block + b"\xf7")


def _snapshot():
    return [SESSION, PROJECT, patterns.patternNumber(), channels.channelCount(True)]


def _status():
    return {
        "version": VERSION,
        "protocol": 2,
        "device": device.getName(),
        "port": device.getPortNumber(),
        "assigned": bool(device.isAssigned()),
        "api": general.getVersion(),
        "ppq": general.getRecPPQ(),
        "context": _snapshot(),
        "pattern": patterns.patternNumber(),
        "pattern_count": patterns.patternCount(),
        "pattern_max": patterns.patternMax() if hasattr(patterns, "patternMax") else None,
        "pattern_ensure_api": hasattr(patterns, "ensureValidNoteRecord"),
        "channel_count": channels.channelCount(True),
        "pattern_ticks": patterns.getPatternLength(patterns.patternNumber()),
        "safe_to_edit": bool(general.safeToEdit()),
        "midi_step_api": all(hasattr(channels, name) for name in
                             ("getGridBit", "setGridBit", "getCurrentStepParam", "setStepParameterByIndex")),
    }


def _handle(packet):
    # Direction, random 12-character request id, ordered fragment index/count.
    # Ignore looped replies, incomplete messages and replays (also for toggles).
    if not (22 <= len(packet) <= CHUNK + 22 and packet[6] == 81 and packet[-1] == 247):
        return
    nonce = packet[7:19]
    index, count = packet[19:21]
    if (nonce in SEEN or not 0 <= index < count <= LIMIT or
            any(ch not in b"0123456789abcdef" for ch in nonce)):
        return
    now = time.monotonic()
    for key in list(PARTIAL):
        if now - PARTIAL[key][0] > 2:
            del PARTIAL[key]
    if index == 0 and nonce not in PARTIAL:
        if len(PARTIAL) >= 8:
            return
        PARTIAL[nonce] = (now, count, [])
    parts = PARTIAL.get(nonce)
    if not parts or parts[1] != count or len(parts[2]) != index:
        return
    parts[2].append(packet[21:-1])
    if index + 1 != count:
        return
    del PARTIAL[nonce]
    if len(SEEN) >= 256:
        del SEEN[next(iter(SEEN))]
    SEEN[nonce] = True
    try:
        req = json.loads(b"".join(parts[2]).decode("ascii"))
        action = req["action"]
        params = req.get("params", {})
        if not isinstance(params, dict) or not isinstance(action, str):
            raise ValueError("Expected a named action and object parameters.")
        if action == "status":
            result = _status()
        else:
            readonly = action.partition(".")[2].startswith(("get", "is"))
            if not readonly:
                if req.get("context") != _snapshot():
                    raise ValueError("Project or pattern changed. Re-read state first.")
                if not general.safeToEdit():
                    raise ValueError("FL Studio is busy. Inspect the project before editing.")
            _validate(action, params)
            result = dispatch_command(action, params)
        _respond(nonce, {"success": "error" not in result, **result})
    except Exception as exc:
        _respond(nonce, {"success": False, "error": str(exc)[:400]})


def OnMidiIn(event):
    if event.status == 240 and event.sysex:
        packet = bytes(event.sysex)
        if packet.startswith(HEADER):
            event.handled = True
            _handle(packet)


def OnSysEx(event):
    OnMidiIn(event)


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} must be an integer in [{low}, {high}]")
    return value


def _validate(action, p):
    section = action.partition(".")[0]
    if section == "channels":
        for key in ("channel", "index", "channel_index"):
            if key in p:
                _integer(p[key], 0, channels.channelCount(p.get("use_global", True)) - 1, key)
        if "position" in p:
            _integer(p["position"], 0, 1023, "position")
        if "steps" in p:
            _integer(p["steps"], 1, 1024, "steps")
        if "pattern" in p:
            pat = p["pattern"]
            if not isinstance(pat, list) or not 1 <= len(pat) <= 1024 or any(type(x) is not bool for x in pat):
                raise ValueError("Expected 1 to 1024 boolean steps.")
    if section == "mixer" and "track" in p:
        _integer(p["track"], 0, mixer.trackCount() - 1, "track")
    if section == "patterns" and "index" in p:
        _integer(p["index"], 1, patterns.patternCount(), "pattern")
    if section == "playlist" and "index" in p:
        _integer(p["index"], 1, playlist.trackCount(), "track")
    for key in ("r", "g", "b"):
        if key in p:
            _integer(p[key], 0, 255, key)
    if "name" in p and (not isinstance(p["name"], str) or len(p["name"]) > 128 or "\x00" in p["name"]):
        raise ValueError("Invalid name.")


def _read_steps(channel, steps):
    notes = []
    for step in range(steps):
        if channels.getGridBit(channel, step, True):
            notes.append([step, channels.getCurrentStepParam(channel, step, 0, True),
                          channels.getCurrentStepParam(channel, step, 1, True)])
    return {"pattern": patterns.patternNumber(), "channel": channel, "steps": steps, "notes": notes,
            "source": "channel_rack", "ppq": general.getRecPPQ()}


def _place_steps(p):
    channel = p["channel"]
    notes = p["notes"]
    if not isinstance(notes, list) or not 1 <= len(notes) <= 256:
        raise ValueError("Expected 1 to 256 steps.")
    # Empty projects have no modified pattern records yet.  Materialise the
    # active pattern through Image-Line's documented MIDI API before editing.
    if patterns.patternCount() == 0 and hasattr(patterns, "ensureValidNoteRecord"):
        patterns.ensureValidNoteRecord(patterns.patternNumber(), 0)
    # patternCount() excludes a pristine active pattern.  The active pattern
    # number is still a valid edit target and becomes materialised by the first
    # step write.
    available = max(patterns.patternCount(), patterns.patternNumber())
    pattern = _integer(p["target_pattern"], 1, available, "target pattern")
    if patterns.patternNumber() != pattern or transport.isRecording() or transport.isPlaying():
        raise ValueError("Select the requested pattern and stop playback before editing steps.")
    occupied = set()
    for step, pitch, velocity in notes:
        _integer(step, 0, 1023, "step")
        _integer(pitch, 0, 127, "MIDI pitch")
        _integer(velocity, 1, 127, "velocity")
        if step in occupied or channels.getGridBit(channel, step, True):
            raise ValueError(f"Step {step} overlaps another note. No steps were changed.")
        occupied.add(step)
    for step, pitch, velocity in notes:
        channels.setGridBit(channel, step, 1, True)
        channels.setStepParameterByIndex(channel, pattern, step, 0, pitch, True)
        channels.setStepParameterByIndex(channel, pattern, step, 1, velocity, True)
    readback = _read_steps(channel, max(occupied) + 1)
    actual = [note for note in readback["notes"] if note[0] in occupied]
    if actual != sorted(notes):
        return {"error": "FL Studio readback differs. Do not retry or clear the pattern.", "actual": actual}
    return {**readback, "written": len(actual), "verified": True}


def dispatch_command(action: str, params: dict) -> dict:
    """Route command to appropriate handler and return result."""

    if action == "channels.getPitches":
        return _read_steps(params["channel"], params["steps"])
    if action == "channels.addPitches":
        return _place_steps(params)

    # Piano-roll commands use FL Studio's native flpianoroll API.  They are
    # deliberately lazy-loaded because the device script is also imported in
    # contexts where the piano-roll module is not exposed by the host.
    if action == "pianoRoll.getState":
        return handle_pianoroll_get_state()
    if action == "pianoRoll.replaceNotes":
        return handle_pianoroll_replace_notes(params)
    if action == "pianoRoll.recordNotes":
        return handle_pianoroll_record_notes(params)
    if action == "pianoRoll.open":
        return handle_pianoroll_open()

    # Transport commands
    if action == "transport.start":
        return handle_transport_start()
    elif action == "transport.stop":
        return handle_transport_stop()
    elif action == "transport.record":
        return handle_transport_record()
    elif action == "transport.getStatus":
        return handle_transport_get_status()
    elif action == "transport.setPosition":
        return handle_transport_set_position(params)
    elif action == "transport.getLength":
        return handle_transport_get_length()
    elif action == "transport.setLoopMode":
        return handle_transport_set_loop_mode(params)
    elif action == "transport.setPlaybackSpeed":
        return handle_transport_set_playback_speed(params)

    # Mixer commands
    elif action == "mixer.getTrackCount":
        return handle_mixer_get_track_count()
    elif action == "mixer.getTrackInfo":
        return handle_mixer_get_track_info(params)
    elif action == "mixer.getAllTracks":
        return handle_mixer_get_all_tracks(params)
    elif action == "mixer.setTrackVolume":
        return handle_mixer_set_track_volume(params)
    elif action == "mixer.setTrackPan":
        return handle_mixer_set_track_pan(params)
    elif action == "mixer.muteTrack":
        return handle_mixer_mute_track(params)
    elif action == "mixer.soloTrack":
        return handle_mixer_solo_track(params)
    elif action == "mixer.armTrack":
        return handle_mixer_arm_track(params)
    elif action == "mixer.setTrackName":
        return handle_mixer_set_track_name(params)
    elif action == "mixer.setTrackColor":
        return handle_mixer_set_track_color(params)
    elif action == "mixer.setStereoSep":
        return handle_mixer_set_stereo_sep(params)

    # Channel commands
    elif action == "channels.getCount":
        return handle_channels_get_count(params)
    elif action == "channels.getInfo":
        return handle_channels_get_info(params)
    elif action == "channels.getAll":
        return handle_channels_get_all()
    elif action == "channels.getSelected":
        return handle_channels_get_selected()
    elif action == "channels.select":
        return handle_channels_select(params)
    elif action == "channels.selectOne":
        return handle_channels_select_one(params)
    elif action == "channels.triggerNote":
        return handle_channels_trigger_note(params)
    elif action == "channels.setVolume":
        return handle_channels_set_volume(params)
    elif action == "channels.setPan":
        return handle_channels_set_pan(params)
    elif action == "channels.mute":
        return handle_channels_mute(params)
    elif action == "channels.solo":
        return handle_channels_solo(params)
    elif action == "channels.setName":
        return handle_channels_set_name(params)
    elif action == "channels.setColor":
        return handle_channels_set_color(params)
    elif action == "channels.routeToMixer":
        return handle_channels_route_to_mixer(params)

    # Step sequencer commands
    elif action == "channels.getGridBit":
        return handle_channels_get_grid_bit(params)
    elif action == "channels.setGridBit":
        return handle_channels_set_grid_bit(params)
    elif action == "channels.getStepSequence":
        return handle_channels_get_step_sequence(params)
    elif action == "channels.setStepSequence":
        return handle_channels_set_step_sequence(params)

    # Plugin commands
    elif action == "plugins.isValid":
        return handle_plugins_is_valid(params)
    elif action == "plugins.getName":
        return handle_plugins_get_name(params)
    elif action == "plugins.getParamCount":
        return handle_plugins_get_param_count(params)
    elif action == "plugins.getParams":
        return handle_plugins_get_params(params)
    elif action == "plugins.getParamValue":
        return handle_plugins_get_param_value(params)
    elif action == "plugins.setParamValue":
        return handle_plugins_set_param_value(params)
    elif action == "plugins.getPresetCount":
        return handle_plugins_get_preset_count(params)
    elif action == "plugins.nextPreset":
        return handle_plugins_next_preset(params)
    elif action == "plugins.prevPreset":
        return handle_plugins_prev_preset(params)
    elif action == "plugins.getColor":
        return handle_plugins_get_color(params)

    # Pattern and playlist commands
    elif action == "patterns.getAll":
        return handle_patterns_get_all()
    elif action == "patterns.set":
        return handle_patterns_set(params)
    elif action == "playlist.getTracks":
        return handle_playlist_get_tracks()
    elif action == "playlist.setTrack":
        return handle_playlist_set_track(params)

    else:
        return {"error": f"Unknown action: {action}"}


# =============================================================================
# Transport Handlers
# =============================================================================


def _get_pianoroll_score():
    try:
        import flpianoroll
    except Exception as exc:
        raise RuntimeError("FL Studio did not expose flpianoroll in the active Piano Roll") from exc
    return flpianoroll, flpianoroll.score


def handle_pianoroll_open() -> dict:
    """Open the Piano Roll through FL Studio's UI API on the private test desktop."""
    try:
        import ui
    except Exception as exc:
        raise RuntimeError("FL Studio did not expose its UI API") from exc
    ui.showWindow(midi.widPianoRoll)
    return {"opened": True, "window": "Piano Roll", "api": "ui.showWindow"}


def _note_to_dict(note) -> dict:
    return {
        "midi": int(note.number),
        "time": float(note.time),
        "duration": float(note.length),
        "velocity": float(note.velocity),
    }


def handle_pianoroll_get_state() -> dict:
    """Read the active Piano Roll through the documented native API."""
    flp, score = _get_pianoroll_score()
    return {
        "notes": [_note_to_dict(score.getNote(i)) for i in range(score.noteCount)],
        "noteCount": int(score.noteCount),
        "ppq": int(score.PPQ),
        "api": "flpianoroll",
        "controller_version": VERSION,
    }


def handle_pianoroll_replace_notes(params: dict) -> dict:
    """Replace notes without keyboard, mouse, file, or MIDI-trigger side effects."""
    flp, score = _get_pianoroll_score()
    notes = params.get("notes", [])
    if not isinstance(notes, list) or len(notes) > 2048:
        raise ValueError("notes must be a list with at most 2048 items")
    prepared = []
    for item in notes:
        if not isinstance(item, dict):
            raise ValueError("each note must be an object")
        number = int(item.get("midi", item.get("number", -1)))
        time_value = int(round(float(item.get("time", 0))))
        length = int(round(float(item.get("duration", item.get("length", 0)))))
        velocity = float(item.get("velocity", 0.8))
        if not 0 <= number < 132:
            raise ValueError("MIDI note must be in range 0..131")
        if time_value < 0 or length <= 0 or not 0.0 <= velocity <= 1.0:
            raise ValueError("note time, duration, or velocity is outside the FL Studio range")
        prepared.append((number, time_value, length, velocity))
    score.clearNotes(True)
    for number, time_value, length, velocity in prepared:
        note = flp.Note()
        note.number = number
        note.time = time_value
        note.length = length
        note.velocity = velocity
        score.addNote(note)
    return {
        "notes": [_note_to_dict(score.getNote(i)) for i in range(score.noteCount)],
        "noteCount": int(score.noteCount),
        "ppq": int(score.PPQ),
        "api": "flpianoroll",
        "controller_version": VERSION,
        "verified": True,
    }


def handle_pianoroll_record_notes(params: dict) -> dict:
    """Record timed MIDI notes into the active pattern through FL Studio.

    MIDI-controller scripts cannot import ``flpianoroll``. FL Studio does,
    however, persist MIDI input while transport recording is active. This
    route uses only the documented controller APIs and returns the exact event
    sequence it sent. It refuses to take over an already-running transport so
    an unrelated performance cannot be interrupted.
    """
    notes = params.get("notes", [])
    if not isinstance(notes, list) or not 1 <= len(notes) <= 128:
        raise ValueError("notes must be a list with 1 to 128 items")
    channel = params.get("channel", 0)
    if type(channel) is not int or not 0 <= channel < channels.channelCount(True):
        raise ValueError("channel is outside the active FL Studio channel range")
    start_delay = float(params.get("start_delay", 0.15))
    if not 0.0 <= start_delay <= 2.0:
        raise ValueError("start_delay must be in range 0..2 seconds")

    prepared = []
    cursor = 0.0
    for item in notes:
        if not isinstance(item, dict):
            raise ValueError("each note must be an object")
        number = item.get("midi", item.get("note", -1))
        if type(number) is not int or not 0 <= number <= 127:
            raise ValueError("MIDI note must be an integer in range 0..127")
        duration = float(item.get("duration", 0.25))
        if not 0.03 <= duration <= 4.0:
            raise ValueError("note duration must be in range 0.03..4 seconds")
        at = float(item.get("at", cursor))
        if at < cursor or at > 7.0:
            raise ValueError("note 'at' must be ordered and within 0..7 seconds")
        velocity = float(item.get("velocity", 0.8))
        if not 0.0 < velocity <= 1.0:
            raise ValueError("velocity must be in range (0, 1]")
        prepared.append({
            "midi": number,
            "at": at,
            "duration": duration,
            "velocity": max(1, min(127, int(round(velocity * 127)))),
        })
        cursor = max(cursor, at + duration)
    total = start_delay + cursor
    if total > 8.0:
        raise ValueError("recording is limited to 8 seconds per request")
    if not general.safeToEdit():
        raise ValueError("FL Studio is busy. Stop playback before recording Piano Roll notes.")
    if transport.isPlaying() or transport.isRecording():
        raise ValueError("stop playback and recording before starting a managed Piano Roll take")

    events = []
    active = set()
    recording_started = False
    playback_started = False
    started = time.monotonic()
    try:
        transport.record()
        recording_started = bool(transport.isRecording())
        if not recording_started:
            raise RuntimeError("FL Studio did not enter recording mode")
        transport.start()
        playback_started = bool(transport.isPlaying())
        if not playback_started:
            raise RuntimeError("FL Studio did not start transport playback")
        time.sleep(start_delay)
        for item in prepared:
            wait = item["at"] - (time.monotonic() - started - start_delay)
            if wait > 0:
                time.sleep(wait)
            channels.midiNoteOn(channel, item["midi"], item["velocity"], -1)
            active.add(item["midi"])
            events.append({"type": "note_on", **item, "elapsed": round(time.monotonic() - started, 4)})
            time.sleep(item["duration"])
            channels.midiNoteOn(channel, item["midi"], 0, -1)
            active.discard(item["midi"])
            events.append({"type": "note_off", "midi": item["midi"],
                           "elapsed": round(time.monotonic() - started, 4)})
    finally:
        for number in sorted(active):
            try:
                channels.midiNoteOn(channel, number, 0, -1)
            except Exception:
                pass
        if playback_started and transport.isPlaying():
            transport.stop()
        if recording_started and transport.isRecording():
            transport.record()
    return {
        "recorded": len(prepared),
        "channel": channel,
        "events": events,
        "transport_recording": True,
        "persistence": "active_pattern_piano_roll",
        "readback": "event_sequence",
        "verified": False,
        "verification_note": "MIDI-controller context cannot enumerate flpianoroll notes; inspect the active Piano Roll for host readback.",
    }


def handle_transport_start() -> dict:
    """Toggle play/pause."""
    transport.start()
    return {"is_playing": transport.isPlaying() == 1}


def handle_transport_stop() -> dict:
    """Stop playback."""
    transport.stop()
    return {"stopped": True}


def handle_transport_record() -> dict:
    """Toggle recording."""
    transport.record()
    return {"is_recording": transport.isRecording() == 1}


def handle_transport_get_status() -> dict:
    """Get transport status."""
    loop_mode = transport.getLoopMode()
    return {
        "is_playing": transport.isPlaying() == 1,
        "is_recording": transport.isRecording() == 1,
        "position": transport.getSongPosHint(),
        "loop_mode": "song" if loop_mode == 1 else "pattern",
        "tempo": mixer.getCurrentTempo() / 1000,
    }


def handle_transport_set_position(params: dict) -> dict:
    """Set playback position."""
    position = params.get("position", 0)
    mode = params.get("mode", 2)  # Default: seconds
    transport.setSongPos(position, mode)
    return {"position": transport.getSongPosHint()}


def handle_transport_get_length() -> dict:
    """Get song length."""
    return {
        "ticks": transport.getSongLength(2),
        "seconds": transport.getSongLength(1),
        "milliseconds": transport.getSongLength(0),
    }


def handle_transport_set_loop_mode(params: dict) -> dict:
    """Set loop mode."""
    mode = params.get("mode", "pattern")
    current_mode = transport.getLoopMode()
    target_mode = 1 if mode.lower() == "song" else 0

    if current_mode != target_mode:
        transport.setLoopMode()

    return {"mode": mode}


def handle_transport_set_playback_speed(params: dict) -> dict:
    """Set playback speed."""
    speed = params.get("speed", 1.0)
    transport.setPlaybackSpeed(speed)
    return {"speed": speed}


# =============================================================================
# Mixer Handlers
# =============================================================================


def handle_mixer_get_track_count() -> dict:
    """Get number of mixer tracks."""
    return {"count": mixer.trackCount()}


def handle_mixer_get_track_info(params: dict) -> dict:
    """Get info about a mixer track."""
    track = params.get("track", 0)
    return {
        "index": track,
        "name": mixer.getTrackName(track),
        "volume": mixer.getTrackVolume(track),
        "volume_db": mixer.getTrackVolume(track, 1),
        "pan": mixer.getTrackPan(track),
        "stereo_separation": mixer.getTrackStereoSep(track),
        "is_muted": mixer.isTrackMuted(track) == 1,
        "is_solo": mixer.isTrackSolo(track) == 1,
        "is_armed": mixer.isTrackArmed(track) == 1,
        "color": hex(mixer.getTrackColor(track)),
    }


def handle_mixer_get_all_tracks(params: dict) -> dict:
    """Get info about all mixer tracks."""
    include_empty = params.get("include_empty", False)
    tracks = []
    track_count = mixer.trackCount()

    for i in range(track_count):
        name = mixer.getTrackName(i)

        # Skip empty tracks if requested
        if not include_empty and (not name or name.startswith("Insert ")):
            if i != 0:  # Always include master
                continue

        tracks.append({
            "index": i,
            "name": name if name else ("Master" if i == 0 else f"Insert {i}"),
            "volume": mixer.getTrackVolume(i),
            "pan": mixer.getTrackPan(i),
            "is_muted": mixer.isTrackMuted(i) == 1,
            "is_solo": mixer.isTrackSolo(i) == 1,
        })

    return {"tracks": tracks}


def handle_mixer_set_track_volume(params: dict) -> dict:
    """Set mixer track volume."""
    track = params.get("track", 0)
    volume = params.get("volume", 0.8)
    mixer.setTrackVolume(track, volume)
    return {
        "volume": mixer.getTrackVolume(track),
        "volume_db": mixer.getTrackVolume(track, 1),
    }


def handle_mixer_set_track_pan(params: dict) -> dict:
    """Set mixer track pan."""
    track = params.get("track", 0)
    pan = params.get("pan", 0.0)
    mixer.setTrackPan(track, pan)
    return {"pan": mixer.getTrackPan(track)}


def handle_mixer_mute_track(params: dict) -> dict:
    """Mute/unmute mixer track."""
    track = params.get("track", 0)
    muted = params.get("muted")  # None = toggle

    if muted is None:
        mixer.muteTrack(track, -1)
    else:
        mixer.muteTrack(track, 1 if muted else 0)

    return {
        "is_muted": mixer.isTrackMuted(track) == 1,
        "track_name": mixer.getTrackName(track),
    }


def handle_mixer_solo_track(params: dict) -> dict:
    """Solo/unsolo mixer track."""
    track = params.get("track", 0)
    solo = params.get("solo")  # None = toggle
    mode = params.get("mode", 3)

    if solo is None:
        mixer.soloTrack(track, -1, mode)
    else:
        mixer.soloTrack(track, 1 if solo else 0, mode)

    return {
        "is_solo": mixer.isTrackSolo(track) == 1,
        "track_name": mixer.getTrackName(track),
    }


def handle_mixer_arm_track(params: dict) -> dict:
    """Toggle arm state of mixer track."""
    track = params.get("track", 0)
    mixer.armTrack(track)
    return {
        "is_armed": mixer.isTrackArmed(track) == 1,
        "track_name": mixer.getTrackName(track),
    }


def handle_mixer_set_track_name(params: dict) -> dict:
    """Set mixer track name."""
    track = params.get("track", 0)
    name = params.get("name", "")
    mixer.setTrackName(track, name)
    return {"name": name}


def handle_mixer_set_track_color(params: dict) -> dict:
    """Set mixer track color."""
    track = params.get("track", 0)
    r = params.get("r", 0)
    g = params.get("g", 0)
    b = params.get("b", 0)
    # FL Studio's scripting API takes 0xRRGGBB
    color = (r << 16) | (g << 8) | b
    mixer.setTrackColor(track, color)
    return {"color": f"RGB({r}, {g}, {b})"}


def _hex(color: int) -> str:
    return f"#{color & 0xFFFFFF:06x}"


def _rgb(params: dict) -> int:
    return (params["r"] << 16) | (params["g"] << 8) | params["b"]


def handle_patterns_get_all() -> dict:
    """List all patterns (1-based) with name and color."""
    return {"patterns": [
        {"index": i, "name": patterns.getPatternName(i), "color": _hex(patterns.getPatternColor(i))}
        for i in range(1, patterns.patternCount() + 1)
    ]}


def handle_patterns_set(params: dict) -> dict:
    """Set a pattern's name and color."""
    patterns.setPatternName(params["index"], params["name"])
    patterns.setPatternColor(params["index"], _rgb(params))
    return {}


def handle_playlist_get_tracks() -> dict:
    """List playlist tracks (1-based) that have a custom name."""
    return {"tracks": [
        {"index": i, "name": playlist.getTrackName(i), "color": _hex(playlist.getTrackColor(i))}
        for i in range(1, playlist.trackCount() + 1)
        if playlist.getTrackName(i) != f"Track {i}"
    ]}


def handle_playlist_set_track(params: dict) -> dict:
    """Set a playlist track's name and color."""
    playlist.setTrackName(params["index"], params["name"])
    playlist.setTrackColor(params["index"], _rgb(params))
    return {}


def handle_mixer_set_stereo_sep(params: dict) -> dict:
    """Set mixer track stereo separation."""
    track = params.get("track", 0)
    separation = params.get("separation", 0.0)
    mixer.setTrackStereoSep(track, separation)
    return {"separation": separation}


# =============================================================================
# Channel Handlers
# =============================================================================


def handle_channels_get_count(params: dict) -> dict:
    """Get number of channels."""
    global_count = params.get("global_count", True)
    return {"count": channels.channelCount(global_count)}


def handle_channels_get_info(params: dict) -> dict:
    """Get info about a channel."""
    index = params.get("index", 0)
    use_global = params.get("use_global", True)

    return {
        "index": index,
        "name": channels.getChannelName(index, use_global),
        "color": hex(channels.getChannelColor(index, use_global)),
        # getChannelVolume's 2nd argument is mode (True returns dB), NOT useGlobalIndex:
        # getChannelVolume(index, mode, useGlobalIndex).
        "volume": channels.getChannelVolume(index, False, use_global),
        "pan": channels.getChannelPan(index, use_global),
        "pitch": channels.getChannelPitch(index, useGlobalIndex=use_global),
        "is_muted": channels.isChannelMuted(index, use_global) == 1,
        "is_solo": channels.isChannelSolo(index, use_global) == 1,
        "is_selected": channels.isChannelSelected(index, use_global) == 1,
        "target_fx_track": channels.getTargetFxTrack(index, use_global),
    }


def handle_channels_get_all() -> dict:
    """Get info about all channels."""
    channels_list = []
    count = channels.channelCount(True)

    for i in range(count):
        channels_list.append({
            "index": i,
            "name": channels.getChannelName(i, True),
            "is_muted": channels.isChannelMuted(i, True) == 1,
            "is_selected": channels.isChannelSelected(i, True) == 1,
            "target_fx_track": channels.getTargetFxTrack(i, True),
        })

    return {"channels": channels_list}


def handle_channels_get_selected() -> dict:
    """Get currently selected channel."""
    index = channels.selectedChannel(canBeNone=True, indexGlobal=True)

    if index is None or index < 0:
        return {"channel": None}

    return {
        "channel": {
            "index": index,
            "name": channels.getChannelName(index, True),
            "volume": channels.getChannelVolume(index, False, True),
            "pan": channels.getChannelPan(index, True),
            "is_muted": channels.isChannelMuted(index, True) == 1,
            "is_solo": channels.isChannelSolo(index, True) == 1,
        }
    }


def handle_channels_select(params: dict) -> dict:
    """Select/deselect a channel."""
    index = params.get("index", 0)
    select = params.get("select", True)
    channels.selectChannel(index, 1 if select else 0, True)
    return {
        "selected": select,
        "channel_name": channels.getChannelName(index, True),
    }


def handle_channels_select_one(params: dict) -> dict:
    """Select only one channel, deselecting others."""
    index = params.get("index", 0)
    channels.selectOneChannel(index, True)
    return {"channel_name": channels.getChannelName(index, True)}


def handle_channels_trigger_note(params: dict) -> dict:
    """Trigger a MIDI note on a channel."""
    channel = params.get("channel", 0)
    note = params.get("note", 60)
    velocity = params.get("velocity", 100)
    midi_channel = params.get("midi_channel", -1)
    channels.midiNoteOn(channel, note, velocity, midi_channel)
    return {"triggered": True, "note": note, "velocity": velocity}


def handle_channels_set_volume(params: dict) -> dict:
    """Set channel volume."""
    index = params.get("index", 0)
    volume = params.get("volume", 0.8)
    # setChannelVolume's 3rd argument is pickupMode, NOT useGlobalIndex:
    # setChannelVolume(index, volume, pickupMode, useGlobalIndex).
    channels.setChannelVolume(index, volume, midi.PIM_None, True)
    return {
        "volume": channels.getChannelVolume(index, False, True),
        "channel_name": channels.getChannelName(index, True),
    }


def handle_channels_set_pan(params: dict) -> dict:
    """Set channel pan."""
    index = params.get("index", 0)
    pan = params.get("pan", 0.0)
    # Same argument order as setChannelVolume: (index, pan, pickupMode, useGlobalIndex).
    channels.setChannelPan(index, pan, midi.PIM_None, True)
    return {
        "pan": channels.getChannelPan(index, True),
        "channel_name": channels.getChannelName(index, True),
    }


def handle_channels_mute(params: dict) -> dict:
    """Mute/unmute channel."""
    index = params.get("index", 0)
    muted = params.get("muted")  # None = toggle

    if muted is None:
        channels.muteChannel(index, -1, True)
    else:
        channels.muteChannel(index, 1 if muted else 0, True)

    return {
        "is_muted": channels.isChannelMuted(index, True) == 1,
        "channel_name": channels.getChannelName(index, True),
    }


def handle_channels_solo(params: dict) -> dict:
    """Solo/unsolo channel."""
    index = params.get("index", 0)
    solo = params.get("solo")  # None = toggle

    if solo is None:
        channels.soloChannel(index, -1, True)
    else:
        channels.soloChannel(index, 1 if solo else 0, True)

    return {
        "is_solo": channels.isChannelSolo(index, True) == 1,
        "channel_name": channels.getChannelName(index, True),
    }


def handle_channels_set_name(params: dict) -> dict:
    """Set channel name."""
    index = params.get("index", 0)
    name = params.get("name", "")
    channels.setChannelName(index, name, True)
    return {"name": name}


def handle_channels_set_color(params: dict) -> dict:
    """Set channel color."""
    index = params.get("index", 0)
    r = params.get("r", 0)
    g = params.get("g", 0)
    b = params.get("b", 0)
    # FL Studio's scripting API takes 0xRRGGBB
    color = (r << 16) | (g << 8) | b
    channels.setChannelColor(index, color, True)
    return {"color": f"RGB({r}, {g}, {b})"}


def handle_channels_route_to_mixer(params: dict) -> dict:
    """Route channel to mixer track."""
    channel_index = params.get("channel_index", 0)
    mixer_track = params.get("mixer_track", 0)
    channels.setTargetFxTrack(channel_index, mixer_track, True)
    return {
        "channel_name": channels.getChannelName(channel_index, True),
        "mixer_track": mixer_track,
    }


# =============================================================================
# Step Sequencer Handlers
# =============================================================================


def handle_channels_get_grid_bit(params: dict) -> dict:
    """Get whether a step is active."""
    channel = params.get("channel", 0)
    position = params.get("position", 0)
    return {"value": channels.getGridBit(channel, position, True) == 1}


def handle_channels_set_grid_bit(params: dict) -> dict:
    """Set a step on or off."""
    channel = params.get("channel", 0)
    position = params.get("position", 0)
    value = params.get("value", False)
    channels.setGridBit(channel, position, 1 if value else 0, True)
    return {
        "value": value,
        "channel_name": channels.getChannelName(channel, True),
    }


def handle_channels_get_step_sequence(params: dict) -> dict:
    """Get step sequence for a channel."""
    channel = params.get("channel", 0)
    steps = params.get("steps", 16)
    sequence = []

    for i in range(steps):
        sequence.append(channels.getGridBit(channel, i, True) == 1)

    return {"sequence": sequence}


def handle_channels_set_step_sequence(params: dict) -> dict:
    """Set complete step sequence for a channel."""
    channel = params.get("channel", 0)
    pattern = params.get("pattern", [])

    for i, value in enumerate(pattern):
        channels.setGridBit(channel, i, 1 if value else 0, True)

    active_steps = sum(pattern)
    return {
        "active_steps": active_steps,
        "total_steps": len(pattern),
        "channel_name": channels.getChannelName(channel, True),
    }


# =============================================================================
# Plugin Handlers
# =============================================================================


def handle_plugins_is_valid(params: dict) -> dict:
    """Check if plugin exists at location."""
    index = params.get("index", 0)
    slot_index = params.get("slot_index", -1)
    use_global = params.get("use_global", True)

    if slot_index >= 0:
        valid = plugins.isValid(index, slot_index, True)
    else:
        valid = plugins.isValid(index, -1, use_global)

    return {"valid": valid == 1}


def handle_plugins_get_name(params: dict) -> dict:
    """Get plugin name."""
    index = params.get("index", 0)
    slot_index = params.get("slot_index", -1)
    use_global = params.get("use_global", True)

    # getPluginName's 3rd argument is userName, NOT useGlobalIndex:
    # getPluginName(index, slotIndex, userName, useGlobalIndex).
    # userName=True returns the name the user gave the channel/slot instead.
    if slot_index >= 0:
        name = plugins.getPluginName(index, slot_index, False, True)
    else:
        name = plugins.getPluginName(index, -1, False, use_global)

    return {"name": name}


def handle_plugins_get_param_count(params: dict) -> dict:
    """Get number of plugin parameters."""
    index = params.get("index", 0)
    slot_index = params.get("slot_index", -1)
    use_global = params.get("use_global", True)

    if slot_index >= 0:
        count = plugins.getParamCount(index, slot_index, True)
    else:
        count = plugins.getParamCount(index, -1, use_global)

    return {"count": count}


def handle_plugins_get_params(params: dict) -> dict:
    """Get all plugin parameters."""
    index = params.get("index", 0)
    slot_index = params.get("slot_index", -1)
    use_global = params.get("use_global", True)
    max_params = params.get("max_params", 50)

    if slot_index >= 0:
        param_count = plugins.getParamCount(index, slot_index, True)
    else:
        param_count = plugins.getParamCount(index, -1, use_global)

    param_list = []
    for i in range(min(param_count, max_params)):
        try:
            if slot_index >= 0:
                name = plugins.getParamName(i, index, slot_index, True)
                value = plugins.getParamValue(i, index, slot_index, True)
                value_str = plugins.getParamValueString(i, index, slot_index, True)
            else:
                name = plugins.getParamName(i, index, -1, use_global)
                value = plugins.getParamValue(i, index, -1, use_global)
                value_str = plugins.getParamValueString(i, index, -1, use_global)

            param_list.append({
                "index": i,
                "name": name,
                "value": value,
                "value_string": value_str,
            })
        except Exception as e:
            print(f"Warning: could not read param {i}: {e}")
            continue

    return {"params": param_list}


def handle_plugins_get_param_value(params: dict) -> dict:
    """Get specific parameter value."""
    param_index = params.get("param_index", 0)
    plugin_index = params.get("plugin_index", 0)
    slot_index = params.get("slot_index", -1)
    use_global = params.get("use_global", True)

    if slot_index >= 0:
        name = plugins.getParamName(param_index, plugin_index, slot_index, True)
        value = plugins.getParamValue(param_index, plugin_index, slot_index, True)
        value_str = plugins.getParamValueString(param_index, plugin_index, slot_index, True)
    else:
        name = plugins.getParamName(param_index, plugin_index, -1, use_global)
        value = plugins.getParamValue(param_index, plugin_index, -1, use_global)
        value_str = plugins.getParamValueString(param_index, plugin_index, -1, use_global)

    return {
        "index": param_index,
        "name": name,
        "value": value,
        "value_string": value_str,
    }


def handle_plugins_set_param_value(params: dict) -> dict:
    """Set plugin parameter value."""
    param_index = params.get("param_index", 0)
    value = params.get("value", 0.0)
    plugin_index = params.get("plugin_index", 0)
    slot_index = params.get("slot_index", -1)
    use_global = params.get("use_global", True)

    # setParamValue's 5th argument is pickupMode, NOT useGlobalIndex:
    # setParamValue(value, paramIndex, index, slotIndex, pickupMode, useGlobalIndex).
    # Passing True there enables pickup mode and the value is silently ignored.
    pim_none = midi.PIM_None
    if slot_index >= 0:
        name = plugins.getParamName(param_index, plugin_index, slot_index, True)
        plugins.setParamValue(value, param_index, plugin_index, slot_index, pim_none, True)
        new_value = plugins.getParamValue(param_index, plugin_index, slot_index, True)
        value_str = plugins.getParamValueString(param_index, plugin_index, slot_index, True)
    else:
        name = plugins.getParamName(param_index, plugin_index, -1, use_global)
        plugins.setParamValue(value, param_index, plugin_index, -1, pim_none, use_global)
        new_value = plugins.getParamValue(param_index, plugin_index, -1, use_global)
        value_str = plugins.getParamValueString(param_index, plugin_index, -1, use_global)

    return {
        "name": name,
        "value": new_value,
        "value_string": value_str,
    }


def handle_plugins_get_preset_count(params: dict) -> dict:
    """Get number of plugin presets."""
    index = params.get("index", 0)
    slot_index = params.get("slot_index", -1)
    use_global = params.get("use_global", True)

    if slot_index >= 0:
        count = plugins.getPresetCount(index, slot_index, True)
    else:
        count = plugins.getPresetCount(index, -1, use_global)

    return {"count": count}


def handle_plugins_next_preset(params: dict) -> dict:
    """Switch to next preset."""
    index = params.get("index", 0)
    slot_index = params.get("slot_index", -1)
    use_global = params.get("use_global", True)

    if slot_index >= 0:
        plugin_name = plugins.getPluginName(index, slot_index, False, True)
        plugins.nextPreset(index, slot_index, True)
    else:
        plugin_name = plugins.getPluginName(index, -1, False, use_global)
        plugins.nextPreset(index, -1, use_global)

    return {"plugin_name": plugin_name}


def handle_plugins_prev_preset(params: dict) -> dict:
    """Switch to previous preset."""
    index = params.get("index", 0)
    slot_index = params.get("slot_index", -1)
    use_global = params.get("use_global", True)

    if slot_index >= 0:
        plugin_name = plugins.getPluginName(index, slot_index, False, True)
        plugins.prevPreset(index, slot_index, True)
    else:
        plugin_name = plugins.getPluginName(index, -1, False, use_global)
        plugins.prevPreset(index, -1, use_global)

    return {"plugin_name": plugin_name}


def handle_plugins_get_color(params: dict) -> dict:
    """Get plugin color."""
    index = params.get("index", 0)
    slot_index = params.get("slot_index", -1)
    use_global = params.get("use_global", True)

    # getColor's 3rd argument is the colour flag and its 4th is paramIndex
    # (the stubs leave paramIndex out), NOT useGlobalIndex:
    # getColor(index, slotIndex, flag, paramIndex, useGlobalIndex).
    # useGlobalIndex is passed by name so it cannot land in paramIndex.
    if slot_index >= 0:
        color = plugins.getColor(index, slot_index, midi.GC_BackgroundColor, useGlobalIndex=True)
    else:
        color = plugins.getColor(index, -1, midi.GC_BackgroundColor, useGlobalIndex=use_global)

    return {"color": hex(color)}

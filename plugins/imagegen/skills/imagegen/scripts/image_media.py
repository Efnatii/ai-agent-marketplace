"""Use the configured FFmpeg installation for local audio and video steps."""

import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from image_run_state import atomic_json, file_hash, publish_file


AUDIO = {".wav": "pcm_s16le", ".mp3": "libmp3lame", ".flac": "flac", ".m4a": "aac", ".opus": "libopus"}
VIDEO = {".mp4": ("libx264", "aac"), ".mkv": ("libx264", "aac"), ".webm": ("libvpx-vp9", "libopus")}
FRAMES = {".png", ".jpg", ".jpeg"}
OPERATIONS = {
    "inspect": "Probe local streams and duration as JSON.",
    "transcode": "Convert, trim or resize audio or video. Audio output extracts the first audio stream.",
    "frame": "Extract one video frame as PNG or JPEG.",
    "mux": "Combine the first video stream from --input with the first audio stream from --audio.",
}
LOCAL_FORMATS = ",".join((
    "avi", "flac", "matroska", "mov", "m4v", "mp3", "mpeg", "mpegts", "ogg",
    "wav", "aac", "aiff", "asf", "flv", "gif", "webm", "image2", "png_pipe",
    "jpeg_pipe", "webp_pipe", "w64", "caf",
))
LOCAL_INPUT = ["-protocol_whitelist", "file", "-format_whitelist", LOCAL_FORMATS]


def seconds(value):
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError("Expected finite nonnegative seconds.")
    return number


def local_path(value):
    if "://" in value:
        raise argparse.ArgumentTypeError("Use a local file. Retrieve remote media in a separate request step.")
    return Path(value)


def add_arguments(commands):
    media = commands.add_parser("media", help="Inspect, transcode, trim and combine local audio or video")
    media.set_defaults(previews=None, config=None)
    operations = media.add_subparsers(dest="operation", required=True)
    for op, help_text in OPERATIONS.items():
        parser = operations.add_parser(op, help=help_text, description=help_text)
        parser.add_argument("--input", type=local_path, required=True)
        parser.add_argument("--timeout", type=int, default=120, help="Local processing deadline in seconds.")
        if op == "inspect":
            parser.add_argument("--response", type=Path, required=True, help="New JSON report.")
            parser.set_defaults(out=None, audio=None)
            continue
        parser.add_argument("--out", type=Path, required=True, help="New output filename with the target format.")
        parser.set_defaults(response=None, width=None, height=None, duration=None, audio=None)
        parser.add_argument("--start", type=seconds, help="Start position in seconds.")
        if op in {"transcode", "mux"}:
            parser.add_argument("--duration", type=seconds, help="Maximum output duration in seconds.")
        parser.add_argument("--width", type=int, help="Output width in pixels.")
        parser.add_argument("--height", type=int, help="Output height in pixels.")
        if op == "mux":
            parser.add_argument("--audio", type=local_path, required=True)


def program_for(args):
    name = "ffprobe" if args.operation == "inspect" else "ffmpeg"
    root = os.environ.get("IMAGEGEN_FFMPEG_DIR")
    if not root:
        if program := shutil.which(name):
            return Path(program).resolve()
        raise ValueError(f"Install {name} on PATH or set IMAGEGEN_FFMPEG_DIR to its absolute bin directory.")
    if not Path(root).is_absolute():
        raise ValueError("IMAGEGEN_FFMPEG_DIR must be an absolute bin directory.")
    program = Path(root) / (name + ".exe" if os.name == "nt" else name)
    if not program.is_file():
        raise ValueError(f"Media backend does not exist: {program}.")
    return program


def validate(args, deferred=frozenset()):
    for source in (args.input, args.audio):
        if source and source not in deferred and not source.is_file():
            raise ValueError(f"Media file does not exist: {source}.")
    if not 1 <= args.timeout <= 1700:
        raise ValueError("Media --timeout must be between 1 and 1700 seconds.")
    if args.operation == "inspect":
        if args.response.suffix.lower() != ".json":
            raise ValueError("Media inspect writes a .json response.")
    else:
        suffix = args.out.suffix.lower()
        formats = {"frame": FRAMES, "mux": VIDEO, "transcode": AUDIO.keys() | VIDEO.keys()}
        if suffix not in formats[args.operation]:
            raise ValueError(f"Use one of these output formats for {args.operation}: {', '.join(sorted(formats[args.operation]))}.")
        for value in (args.width, args.height):
            if value is not None and (not 2 <= value <= 8192 or (suffix in VIDEO and value % 2)):
                raise ValueError("Media dimensions must be from 2 to 8192 and even for video.")
        if suffix in AUDIO and (args.width or args.height):
            raise ValueError("Audio outputs do not have a width or height.")
        if args.duration is not None and args.duration <= 0:
            raise ValueError("Media --duration must be greater than zero.")
    return {"profile": "local-media", "dependencies": [str(program_for(args))]}


def process(program, flags, timeout):
    try:
        result = subprocess.run(
            [program, "-v", "error", *flags], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"{program.stem} exceeded the {timeout}s deadline.") from exc
    if result.returncode:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise ValueError(f"{program.stem} exited with status {result.returncode}. {detail[-1500:]}")
    return result.stdout


def encoding_flags(args, suffix):
    if suffix in AUDIO:
        return ["-map", "0:a:0", "-vn", "-c:a", AUDIO[suffix]]
    scaling = []
    if args.width or args.height:
        scaling = ["-vf", f"scale={args.width or -2}:{args.height or -2}"]
    if args.operation == "frame":
        return ["-map", "0:v:0", "-an", "-frames:v", "1", *scaling, "-update", "1"]
    if not scaling:
        scaling = ["-vf", "scale=ceil(iw/2)*2:ceil(ih/2)*2"]
    video, audio = VIDEO[suffix]
    streams = ["-map", "0:v:0", "-map", "1:a:0", "-shortest"] if args.audio else ["-map", "0:v:0", "-map", "0:a:0?"]
    codecs = ["-c:v", video, "-pix_fmt", "yuv420p", "-c:a", audio]
    if video == "libx264":
        codecs += ["-preset", "veryfast"]
    if suffix == ".mp4":
        codecs += ["-movflags", "+faststart"]
    return [*streams, *scaling, *codecs]


def execute(args):
    validate(args)
    program = program_for(args)
    if args.operation == "inspect":
        data = process(program, [*LOCAL_INPUT, "-show_format", "-show_streams", "-of", "json", str(args.input)], args.timeout)
        atomic_json(args.response, json.loads(data), replace=False)
        return [args.response.resolve()]
    inputs = []
    if args.start is not None:
        inputs += ["-ss", str(args.start)]
    inputs += [*LOCAL_INPUT, "-i", str(args.input)]
    if args.audio:
        inputs += [*LOCAL_INPUT, "-i", str(args.audio)]
    duration = ["-t", str(args.duration)] if args.duration is not None else []
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="imagegen-media-", dir=args.out.parent) as scratch:
        staged = Path(scratch) / args.out.name
        flags = ["-nostdin", "-n", *inputs, *duration, *encoding_flags(args, args.out.suffix.lower()), str(staged)]
        process(program, flags, args.timeout)
        if not staged.is_file() or staged.stat().st_size == 0:
            raise ValueError("FFmpeg produced no media at the requested position.")
        publish_file(staged, args.out, file_hash(staged))
    return [args.out.resolve()]

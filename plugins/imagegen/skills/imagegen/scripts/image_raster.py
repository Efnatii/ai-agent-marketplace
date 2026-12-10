"""Deterministic file-to-file raster operations, shared by CLI and pipelines."""

from io import BytesIO
import json
from pathlib import Path

OPERATIONS = {
    "inspect": (1, 1, ()),
    "convert": (1, 1, ("background", "quality", "frame")),
    "resize": (1, 1, ("width", "height", "fit", "background", "quality", "frame")),
    "crop": (1, 1, ("box", "background", "quality", "frame")),
    "pad": (1, 1, ("width", "height", "background", "quality", "frame")),
    "mask": (1, 1, ("box", "invert", "frame")),
    "overlay": (2, 2, ("at", "background", "quality", "frame")),
    "sheet": (1, 32, ("width", "height", "columns", "background", "quality", "frame")),
    "compare": (2, 2, ("frame",)),
}
OPTIONS = set().union(*(row[2] for row in OPERATIONS.values()))
FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}
PIXELS = 32_000_000


def rectangle(value):
    numbers = tuple(int(part) for part in value.split(","))
    if len(numbers) != 4 or min(numbers[:2]) < 0 or min(numbers[2:]) < 1:
        raise ValueError("Use x,y,width,height with a nonnegative origin and positive size.")
    return numbers


def point(value):
    numbers = tuple(int(part) for part in value.split(","))
    if len(numbers) != 2 or min(numbers) < 0:
        raise ValueError("Use a nonnegative x,y origin.")
    return numbers


def add_arguments(commands):
    raster = commands.add_parser("raster", help="Inspect, transform and compare local raster files")
    raster.add_argument("operation", choices=OPERATIONS)
    raster.add_argument("--image", type=Path, action="append", required=True, help="Local input image, repeat in order")
    raster.add_argument("--out", type=Path, help="Output PNG, JPEG or WebP")
    raster.add_argument("--response", type=Path, help="JSON report for inspect or compare")
    raster.add_argument("--width", type=int)
    raster.add_argument("--height", type=int)
    raster.add_argument("--fit", choices=("contain", "cover", "stretch"))
    raster.add_argument("--box", type=rectangle, metavar="X,Y,WIDTH,HEIGHT")
    raster.add_argument("--at", type=point, metavar="X,Y")
    raster.add_argument("--background", help="CSS color or transparent")
    raster.add_argument("--quality", type=int, help="JPEG or WebP quality")
    raster.add_argument("--frame", type=int, help="Zero-based frame for animated inputs")
    raster.add_argument("--columns", type=int)
    raster.add_argument("--invert", action="store_true", default=None, help="Invert the mask")
    raster.set_defaults(config=None, previews=None)


def validate(args, deferred=frozenset()):
    minimum, maximum, options = OPERATIONS[args.operation]
    if not minimum <= len(args.image) <= maximum:
        raise ValueError(f"{args.operation} needs {minimum}–{maximum} input images.")
    if unused := sorted(name for name in OPTIONS - set(options) if getattr(args, name) is not None):
        raise ValueError(f"{args.operation} does not use " + ", ".join("--" + name for name in unused) + ".")
    if args.operation in {"inspect", "compare"}:
        if not args.response or args.out:
            raise ValueError(f"{args.operation} needs --response and writes JSON.")
    elif not args.out or args.response or args.out.suffix.lower() not in FORMATS:
        raise ValueError(f"{args.operation} needs --out with a PNG, JPEG or WebP filename.")
    if args.operation == "mask" and args.out.suffix.lower() != ".png":
        raise ValueError("Save the alpha mask as PNG.")
    if args.operation in {"crop", "mask"} and args.box is None:
        raise ValueError(f"{args.operation} requires --box.")
    if args.operation == "resize" and args.width is None and args.height is None:
        raise ValueError("Resize requires --width or --height.")
    if args.operation == "pad" or args.fit in {"cover", "stretch"}:
        if args.width is None or args.height is None:
            raise ValueError("Set both --width and --height for this operation.")
    for name in ("width", "height", "columns"):
        if (value := getattr(args, name)) is not None and not 1 <= value <= 32768:
            raise ValueError(f"--{name} must be between 1 and 32768.")
    if args.quality is not None:
        if not 0 <= args.quality <= 100 or args.out.suffix.lower() == ".png":
            raise ValueError("--quality needs a value from 0 to 100 and a JPEG or WebP output.")
    if args.frame is not None and args.frame < 0:
        raise ValueError("--frame must be a nonnegative index.")
    if args.background is not None:
        background = color(args.background)
        if args.out.suffix.lower() in {".jpg", ".jpeg"} and background[-1] != 255:
            raise ValueError("JPEG requires an opaque background.")
    if args.operation == "pad":
        size_check((args.width, args.height))
    if args.operation == "sheet":
        size_check(sheet_size(args)[2])
    missing = [path for path in args.image if path not in deferred and not path.is_file()]
    if missing:
        raise ValueError(f"Image file does not exist: {missing[0]}.")
    return {"profile": "local-raster"}


def color(value):
    from PIL import ImageColor

    return (0, 0, 0, 0) if value == "transparent" else ImageColor.getcolor(value, "RGBA")


def size_check(size):
    if min(size) < 1 or max(size) > 32768 or size[0] * size[1] > PIXELS:
        raise ValueError("Raster dimensions exceed the supported local pixel limit.")
    return size


def open_raster(path, frame):
    from PIL import Image, ImageOps

    with Image.open(path) as original:
        size_check(original.size)
        if frame is None and getattr(original, "n_frames", 1) != 1:
            label = getattr(path, "name", "The raster image")
            raise ValueError(f"{label} is animated. Select a frame with --frame.")
        if frame is not None:
            try:
                original.seek(frame)
            except EOFError as exc:
                raise ValueError(f"{path.name} does not contain frame {frame}.") from exc
        return ImageOps.exif_transpose(original).convert("RGBA")


def load_mask_pair(source_path, mask_path):
    from PIL import Image, ImageOps

    source = open_raster(Path(source_path), None)
    with Image.open(mask_path) as original:
        size_check(original.size)
        if (original.format != "PNG" or getattr(original, "n_frames", 1) != 1
                or ("A" not in original.getbands() and "transparency" not in original.info)):
            raise ValueError("Mask preservation requires a single PNG frame with an alpha channel.")
        alpha = ImageOps.exif_transpose(original).convert("RGBA").getchannel("A")
    if source.size != alpha.size:
        raise ValueError("The mask and first reference must have the same oriented dimensions.")
    if alpha.getextrema()[0] == 255:
        raise ValueError("The mask has no editable pixels. Make the edit area transparent.")
    return source, alpha


def composite_masked_output(data, source, alpha):
    from io import BytesIO
    from PIL import Image

    edited = open_raster(BytesIO(data), None)
    if edited.size != source.size:
        if edited.width * source.height != source.width * edited.height:
            raise ValueError("The provider changed the aspect ratio. A protected edit cannot be aligned to the first reference.")
        edited = edited.resize(source.size, Image.Resampling.LANCZOS)
    result = Image.composite(source, edited, alpha)
    output = BytesIO()
    result.save(output, format="PNG")
    return output.getvalue()


def inspection(path):
    from PIL import Image

    with Image.open(path) as original:
        size_check(original.size)
        orientation = original.getexif().get(274)
        width, height = original.size
        if orientation in {5, 6, 7, 8}:
            width, height = height, width
        return {"format": original.format, "width": width, "height": height,
                "mode": original.mode, "frames": getattr(original, "n_frames", 1),
                "alpha": "A" in original.getbands() or "transparency" in original.info,
                "bytes": path.stat().st_size}


def scaled(image, width, height, fit):
    from PIL import Image, ImageOps

    resample = Image.Resampling.LANCZOS
    if width is None:
        width = max(1, round(image.width * height / image.height))
    if height is None:
        height = max(1, round(image.height * width / image.width))
    bounds = size_check((width, height))
    if fit == "cover":
        return ImageOps.fit(image, bounds, resample)
    if fit == "stretch":
        return image.resize(bounds, resample)
    ratio = min(width / image.width, height / image.height)
    return image.resize(tuple(max(1, round(dimension * ratio)) for dimension in image.size), resample)


def region(image, box):
    x, y, width, height = box
    if x + width > image.width or y + height > image.height:
        raise ValueError("--box must fit inside the oriented input image.")
    return x, y, x + width, y + height


def place(image, canvas, x=0, y=0):
    canvas.alpha_composite(image, (x, y))
    return canvas


def sheet_size(args):
    width, height = args.width or 320, args.height or 320
    columns = min(args.columns or 3, len(args.image))
    rows = (len(args.image) + columns - 1) // columns
    return (width, height), columns, (width * columns, height * rows)


def render(args):
    from PIL import Image

    op = args.operation
    if op == "sheet":
        (width, height), columns, size = sheet_size(args)
        canvas = Image.new("RGBA", size, (0, 0, 0, 0))
        for index, path in enumerate(args.image):
            tile = scaled(open_raster(path, args.frame), width, height, "contain")
            x = index % columns * width + (width - tile.width) // 2
            y = index // columns * height + (height - tile.height) // 2
            place(tile, canvas, x, y)
        return canvas
    image = open_raster(args.image[0], args.frame)
    if op == "resize":
        return scaled(image, args.width, args.height, args.fit)
    if op == "crop":
        return image.crop(region(image, args.box))
    if op == "pad":
        canvas = Image.new("RGBA", (args.width, args.height), (0, 0, 0, 0))
        fitted = scaled(image, *canvas.size, "contain")
        return place(fitted, canvas, (canvas.width - fitted.width) // 2, (canvas.height - fitted.height) // 2)
    if op == "mask":
        alpha = Image.new("L", image.size, 0 if args.invert else 255)
        alpha.paste(255 if args.invert else 0, region(image, args.box))
        mask = Image.new("RGBA", image.size, "white")
        mask.putalpha(alpha)
        return mask
    if op == "overlay":
        x, y = args.at or (0, 0)
        if x >= image.width or y >= image.height:
            raise ValueError("Overlay origin must be inside the base image.")
        return place(open_raster(args.image[1], args.frame), image, x, y)
    return image


def comparison(args):
    from PIL import ImageChops, ImageStat

    first, second = [open_raster(path, args.frame) for path in args.image]
    if first.size != second.size:
        raise ValueError("Compare requires two images with identical oriented dimensions.")
    difference = ImageChops.difference(first, second)
    return {"width": first.width, "height": first.height, "equal": difference.getbbox(alpha_only=False) is None,
            "mean_absolute_rgba": ImageStat.Stat(difference).mean}


def execute(args, save_bytes, announce):
    from PIL import Image

    validate(args)
    try:
        if args.operation in {"inspect", "compare"}:
            result = inspection(args.image[0]) if args.operation == "inspect" else comparison(args)
            save_bytes(args.response, json.dumps(result, indent=2).encode("utf-8") + b"\n", announce)
            return [args.response.resolve()]
        image = render(args)
        fmt = FORMATS[args.out.suffix.lower()]
        if args.operation != "mask" and (fmt == "JPEG" or args.background is not None):
            backdrop = color(args.background or "white")
            image = place(image, Image.new("RGBA", image.size, backdrop))
        if fmt == "JPEG":
            image = image.convert("RGB")
        image.info.clear()
        encoded = BytesIO()
        options = {"quality": args.quality if args.quality is not None else 90} if fmt in {"JPEG", "WEBP"} else {}
        image.save(encoded, fmt, **options)
        save_bytes(args.out, encoded.getvalue(), announce)
        return [args.out.resolve()]
    except Image.DecompressionBombError as exc:
        raise ValueError("Input image exceeds the decoder pixel limit.") from exc

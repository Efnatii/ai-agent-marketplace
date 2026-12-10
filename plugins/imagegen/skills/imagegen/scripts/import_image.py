"""Verify and publish a raster file without re-encoding it."""

import os
from pathlib import Path
from shutil import copyfile
import sys

from PIL import Image


def main():
    source = Path(sys.argv[1])
    output = Path(os.environ["IMAGEGEN_OUT"])
    expected_format = Image.registered_extensions().get(output.suffix.lower())
    with Image.open(source) as image:
        if image.format != expected_format:
            raise ValueError(f"{output.suffix} does not match the detected {image.format} format.")
        image.verify()
    copyfile(source, output)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Validate a PPTX package and report its editable content metrics."""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

SLIDE_RE = re.compile(r"^ppt/slides/slide(\d+)\.xml$")
NAMESPACES = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}
REQUIRED_PARTS = {"[Content_Types].xml", "ppt/presentation.xml"}


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check PPTX integrity, slide count, and editable objects."
    )
    parser.add_argument("pptx", type=Path, help="Path to the PPTX file")
    parser.add_argument(
        "--slides",
        type=positive_int,
        help="Expected slide count (optional)",
    )
    return parser.parse_args()


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)


def main() -> int:
    args = parse_args()
    path = args.pptx.expanduser().resolve()

    if not path.is_file():
        fail(f"File not found: {path}")
        return 1

    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            corrupt_part = archive.testzip()
            if corrupt_part:
                fail(f"Corrupt ZIP member: {corrupt_part}")
                return 1

            missing_parts = sorted(REQUIRED_PARTS - names)
            if missing_parts:
                fail("Missing OOXML parts: " + ", ".join(missing_parts))
                return 1

            slide_parts: list[tuple[int, str]] = []
            for name in names:
                match = SLIDE_RE.fullmatch(name)
                if match:
                    slide_parts.append((int(match.group(1)), name))
            slide_parts.sort()

            slide_count = len(slide_parts)
            shape_count = 0
            picture_count = 0
            graphic_frame_count = 0
            text_fragment_count = 0

            for _, part in slide_parts:
                root = ET.fromstring(archive.read(part))
                shape_count += len(root.findall(".//p:sp", NAMESPACES))
                picture_count += len(root.findall(".//p:pic", NAMESPACES))
                graphic_frame_count += len(
                    root.findall(".//p:graphicFrame", NAMESPACES)
                )
                text_fragment_count += len(root.findall(".//a:t", NAMESPACES))
    except (OSError, zipfile.BadZipFile, ET.ParseError) as exc:
        fail(f"Cannot validate {path}: {exc}")
        return 1

    errors: list[str] = []
    if slide_count == 0:
        errors.append("No slides found")
    else:
        slide_numbers = [number for number, _ in slide_parts]
        expected_numbers = list(range(1, slide_count + 1))
        if slide_numbers != expected_numbers:
            errors.append(
                "Slide files are not numbered contiguously from 1: "
                + ", ".join(map(str, slide_numbers))
            )

    if args.slides is not None and slide_count != args.slides:
        errors.append(f"Expected {args.slides} slides, found {slide_count}")

    editable_object_count = shape_count + picture_count + graphic_frame_count
    if editable_object_count == 0:
        errors.append("No editable shapes, pictures, or graphic frames found")

    print(f"PPTX: {path}")
    print("ZIP/OOXML: OK")
    print(f"Slides: {slide_count}")
    if args.slides is not None:
        print(f"Expected slides: {args.slides}")
    print(f"Editable shapes: {shape_count}")
    print(f"Graphic frames: {graphic_frame_count}")
    print(f"Pictures: {picture_count}")
    print(f"Text fragments: {text_fragment_count}")
    print(f"Editable objects total: {editable_object_count}")

    if errors:
        for error in errors:
            fail(error)
        print("Result: FAIL")
        return 1

    print("Result: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())

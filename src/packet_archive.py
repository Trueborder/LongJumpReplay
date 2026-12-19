"""Store immutable JPEG frame packets in a standard indexed MJPEG AVI file."""
from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
import os
from pathlib import Path
import struct
from typing import Sequence

import cv2
import numpy as np

from .exporter import ExportResult, estimate_fps, normalise_video_fps
from .models import FramePacket


def _chunk(tag: bytes, data: bytes) -> bytes:
    return tag + struct.pack("<I", len(data)) + data + (b"\0" if len(data) % 2 else b"")


def _list(kind: bytes, data: bytes) -> bytes:
    return _chunk(b"LIST", kind + data)


def can_store_packets(packets: Sequence[FramePacket]) -> bool:
    if not packets:
        return False
    first = packets[0]
    # Classic AVI indexes use 32-bit offsets. Keep a conservative interoperable
    # size bound; oversized/mixed-resolution clips use the established encoder.
    return (
        all(p.width == first.width and p.height == first.height for p in packets)
        and sum(len(p.jpeg) + 25 for p in packets) < 2 * 1024**3 - 4096
    )


def store_packets(packets: Sequence[FramePacket], directory: Path, base_name: str) -> ExportResult:
    if not can_store_packets(packets):
        raise ValueError("Packets cannot be stored in a single indexed AVI")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (base_name + ".avi")
    temporary = path.with_suffix(".avi.tmp")
    width, height = packets[0].width, packets[0].height
    fps = normalise_video_fps(estimate_fps(packets))
    rate = Fraction(fps).limit_denominator(1001)
    count = len(packets)
    biggest = max(len(p.jpeg) for p in packets)
    avih = struct.pack("<14I", round(1e6 / fps), round(biggest * fps), 0, 0x10,
                       count, 0, 1, biggest, width, height, 0, 0, 0, 0)
    strh = struct.pack("<4s4sIHH8I4h", b"vids", b"MJPG", 0, 0, 0, 0,
                       rate.denominator, rate.numerator, 0, count, biggest,
                       0xffffffff, 0, 0, 0, width, height)
    strf = struct.pack("<IiiHH4sIiiII", 40, width, height, 1, 24, b"MJPG",
                       width * height * 3, 0, 0, 0, 0)
    header = _list(b"hdrl", _chunk(b"avih", avih) + _list(b"strl", _chunk(b"strh", strh) + _chunk(b"strf", strf)))
    # idx1 offsets are relative to the 'movi' list type.
    index = bytearray()
    try:
        with temporary.open("wb") as stream:
            stream.write(b"RIFF\0\0\0\0AVI ")
            stream.write(header)
            list_start = stream.tell()
            stream.write(b"LIST\0\0\0\0movi")
            movi = list_start + 8
            for packet in packets:
                length = len(packet.jpeg)
                index.extend(struct.pack("<4sIII", b"00dc", 0x10, stream.tell() - movi, length))
                stream.write(struct.pack("<4sI", b"00dc", length))
                stream.write(packet.jpeg)
                if length % 2:
                    stream.write(b"\0")
            end_movi = stream.tell()
            stream.write(_chunk(b"idx1", bytes(index)))
            end = stream.tell()
            stream.seek(list_start + 4)
            stream.write(struct.pack("<I", end_movi - movi))
            stream.seek(4)
            stream.write(struct.pack("<I", end - 8))
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    duration = max(0.0, (packets[-1].timestamp_ns - packets[0].timestamp_ns) / 1e9)
    return ExportResult(path, None, count, fps, duration, "MJPG")

def read_packet_image(path: Path, index: int):
    """Read an original JPEG from a classic AVI index, or return None for other media."""
    try:
        stat = path.stat()
        offsets = _avi_offsets(path, stat.st_mtime_ns, stat.st_size)
        if not offsets or not 0 <= index < len(offsets):
            return None
        offset, length = offsets[index]
        with path.open("rb") as stream:
            stream.seek(offset)
            data = stream.read(length)
        if len(data) != length or not data.startswith(b"\xff\xd8"):
            return None
        return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    except (OSError, ValueError, struct.error):
        return None


@lru_cache(maxsize=32)
def _avi_offsets(path: Path, modified_ns: int, size: int) -> tuple[tuple[int, int], ...]:
    with path.open("rb") as stream:
        header = stream.read(12)
        if header[:4] != b"RIFF" or header[8:12] != b"AVI ":
            return ()
        movi = None
        end_movi = None
        while stream.tell() + 8 <= size:
            tag, length = struct.unpack("<4sI", stream.read(8))
            start = stream.tell()
            end = start + length
            if end > size:
                return ()
            if tag == b"LIST" and length >= 4 and stream.read(4) == b"movi":
                movi, end_movi = start, end
            elif tag == b"idx1" and movi is not None and length % 16 == 0:
                # Reject unreasonably large/corrupt indexes.
                if length > 16 * 1_000_000:
                    return ()
                offsets = []
                for item, flags, relative, nbytes in struct.iter_unpack("<4sIII", stream.read(length)):
                    offset = movi + relative
                    if item != b"00dc" or offset < movi + 4 or offset + 8 + nbytes > end_movi:
                        return ()
                    offsets.append((offset + 8, nbytes))
                if offsets:
                    return tuple(offsets)
            stream.seek(end + (length & 1))
    return ()

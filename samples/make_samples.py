"""Generate the small sample PNGs used by the guide and tests.

Usage: python3 make_samples.py [OUTDIR]   (default: the folder of this script)
Standard library only. Output is deterministic.
"""
import os
import struct
import sys
import zlib

SIG = b"\x89PNG\r\n\x1a\n"


def chunk(ctype, data):
    crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)


def ihdr(w, h, depth, ctype):
    return chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, depth, ctype, 0, 0, 0))


def idat(rows, bpp):
    """rows: list of bytes (unfiltered). Uses filter 0 (None) on every row."""
    raw = b"".join(b"\x00" + r for r in rows)
    return chunk(b"IDAT", zlib.compress(raw, 9))


def red_2x2():
    rows = [bytes([255, 0, 0] * 2)] * 2
    return SIG + ihdr(2, 2, 8, 2) + idat(rows, 3) + chunk(b"IEND", b"")


def gray_ramp_4x4():
    rows = [bytes(range(r * 16, r * 16 + 64, 16)) for r in range(4)]
    return SIG + ihdr(4, 4, 8, 0) + idat(rows, 1) + chunk(b"IEND", b"")


def palette_with_text():
    plte = chunk(b"PLTE", bytes([0, 0, 0, 255, 255, 255, 200, 30, 30]))
    rows = [bytes([0, 1, 2, 1]), bytes([1, 2, 1, 0]),
            bytes([2, 1, 0, 1]), bytes([1, 0, 1, 2])]
    text = chunk(b"tEXt", b"Comment\x00tiny palette sample")
    return (SIG + ihdr(4, 4, 8, 3) + plte + text + idat(rows, 1)
            + chunk(b"IEND", b""))


def corrupt_crc():
    data = bytearray(red_2x2())
    # IHDR CRC occupies bytes 29..32; flip one bit of it
    data[29] ^= 0x01
    return bytes(data)


def truncated():
    return gray_ramp_4x4()[:-20]


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
    files = {
        "red_2x2.png": red_2x2(),
        "gray_ramp_4x4.png": gray_ramp_4x4(),
        "palette_text_4x4.png": palette_with_text(),
        "corrupt_crc.png": corrupt_crc(),
        "truncated.png": truncated(),
    }
    for name, data in files.items():
        with open(os.path.join(out, name), "wb") as f:
            f.write(data)
    print("wrote", len(files), "files")


if __name__ == "__main__":
    main()

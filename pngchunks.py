#!/usr/bin/env python3
"""List the chunks of PNG files and check their CRCs.

Read-only, standard library only, no network.
Exit status: 0 all CRCs good, 1 at least one CRC or structure problem found (including truncation),
2 bad input (not a PNG, unreadable, too large, bad usage).
"""
import argparse
import struct
import sys
import zlib

SIG = b"\x89PNG\r\n\x1a\n"
DEFAULT_MAX = 50 * 1024 * 1024


def esc(s):
    """Make text taken from a file name or file content safe to print on one line.

    Printable ASCII (space to tilde, backslash included) is kept as is. Every other
    character becomes a backslash escape: \\xNN for code points below 256 (and for the
    bytes Python smuggles into a name as lone surrogates), \\uNNNN above that, \\UNNNNNNNN
    beyond the BMP. Newline, CR, ESC and BEL can no longer start a fake output line or
    drive a terminal. A literal backslash is not doubled, so the mapping is not reversible."""
    out = []
    for ch in str(s):
        o = ord(ch)
        if 0x20 <= o <= 0x7E:
            out.append(ch)
        elif o < 0x100:
            out.append("\\x%02x" % o)
        elif 0xDC80 <= o <= 0xDCFF:
            out.append("\\x%02x" % (o - 0xDC00))
        elif o < 0x10000:
            out.append("\\u%04x" % o)
        else:
            out.append("\\U%08x" % o)
    return "".join(out)


class BadInput(Exception):
    pass


def read_limited(path, max_bytes):
    try:
        with open(path, "rb") as f:
            data = f.read(max_bytes + 1)
    except OSError as e:
        raise BadInput("cannot read %s: %s" % (path, e.strerror or e))
    if len(data) > max_bytes:
        raise BadInput("%s: larger than --max-bytes (%d)" % (path, max_bytes))
    return data


def parse(data):
    """Return (chunks, notes). chunks: (offset, type, length, crc_ok).
    Raises BadInput if the signature is wrong."""
    if data[:8] != SIG:
        raise BadInput("not a PNG (bad signature)")
    pos, chunks, notes = 8, [], []
    while pos < len(data):
        if len(data) - pos < 12:
            notes.append("truncated: %d stray byte(s) at offset %d" % (len(data) - pos, pos))
            break
        length, = struct.unpack(">I", data[pos:pos + 4])
        ctype = data[pos + 4:pos + 8]
        end = pos + 12 + length
        if length > 0x7FFFFFFF or end > len(data):
            notes.append("truncated: chunk %s at offset %d claims %d data bytes, file ends first"
                         % (ctype.decode("latin-1"), pos, length))
            break
        body = data[pos + 8:pos + 8 + length]
        stored, = struct.unpack(">I", data[end - 4:end])
        ok = (zlib.crc32(ctype + body) & 0xFFFFFFFF) == stored
        chunks.append((pos, ctype, length, ok))
        pos = end
        if ctype == b"IEND":
            if pos < len(data):
                notes.append("%d byte(s) after IEND" % (len(data) - pos))
            return chunks, notes
    if not chunks or chunks[-1][1] != b"IEND":
        notes.append("no IEND chunk")
    return chunks, notes


def report(path, data):
    """Print a listing; return 0 if clean, 1 on CRC/structure problems."""
    chunks, notes = parse(data)
    print("%s (%d bytes)" % (esc(path), len(data)))
    bad = 0
    for off, ctype, length, ok in chunks:
        name = ctype.decode("latin-1")
        if not (name.isascii() and name.isalpha()):
            name = esc(repr(ctype))
        print("  offset %6d  %-6s %8d data bytes  CRC %s" % (off, name, length, "ok" if ok else "BAD"))
        bad += not ok
    for n in notes:
        print("  note: " + esc(n))
    return 1 if (bad or notes) else 0


class _Parser(argparse.ArgumentParser):
    """ArgumentParser whose usage errors print the message through esc(), so an odd
    command-line argument cannot put raw control characters on stderr."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, "%s: error: %s\n" % (self.prog, esc(message)))


def main(argv=None):
    p = _Parser(description="List PNG chunks and check CRCs (read-only).")
    p.add_argument("files", nargs="+")
    p.add_argument("--max-bytes", type=int, default=DEFAULT_MAX,
                   help="refuse files larger than this (default 52428800)")
    try:
        args = p.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    status = 0
    for path in args.files:
        try:
            status = max(status, report(path, read_limited(path, args.max_bytes)))
        except BadInput as e:
            print(esc("error: %s: %s" % (path, e) if path not in str(e) else "error: %s" % e),
                  file=sys.stderr)
            status = 2
    return status


if __name__ == "__main__":
    sys.exit(main())

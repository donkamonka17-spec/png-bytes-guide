# Reading a PNG's bytes

A PNG file looks opaque, but its structure is simple: a fixed 8-byte signature followed by a list of self-describing chunks. This guide walks through that structure and includes a small read-only tool, `pngchunks.py`, that lists the chunks of a file and checks their checksums. Everything uses only the Python standard library.

## The signature

Every PNG starts with these eight bytes:

    89 50 4E 47 0D 0A 1A 0A

The first byte is not ASCII, so text-oriented tools do not mistake the file for text. `50 4E 47` spells "PNG". The `0D 0A` / `1A` / `0A` tail is a line-ending and end-of-file pattern that makes common newline conversions visible as damage. If these bytes are wrong, the file is not a PNG, or it was mangled in transit.

## Chunk layout

After the signature, the file is a sequence of chunks. Each one has the same shape:

| field  | size     | meaning                                   |
|--------|----------|-------------------------------------------|
| length | 4 bytes  | number of data bytes (big-endian)         |
| type   | 4 bytes  | four ASCII letters                        |
| data   | `length` | the payload (may be empty)                |
| CRC    | 4 bytes  | CRC-32 of the type and data, not length   |

All multi-byte integers in PNG are big-endian. A chunk therefore occupies `length + 12` bytes. A reader can skip any chunk it does not care about by jumping ahead that far, which is why the format is easy to extend.

The case of the type letters carries meaning. An uppercase first letter means the chunk is critical (a decoder that does not understand it must give up); lowercase means ancillary (safe to ignore). So `IHDR` is critical and `tEXt` is optional. A valid file begins with `IHDR` and ends with an empty `IEND`.

## IHDR: the header

`IHDR` always comes first and has 13 data bytes:

- width (4 bytes) and height (4 bytes)
- bit depth (1 byte): bits per sample
- colour type (1 byte): 0 grey, 2 RGB, 3 palette, 4 grey plus alpha, 6 RGB plus alpha
- compression method (1 byte): always 0
- filter method (1 byte): always 0
- interlace method (1 byte): 0 none, 1 Adam7

## IDAT: pixels, zlib and filters

The pixel data lives in one or more `IDAT` chunks. Concatenate their data in order and you get a single zlib stream (a two-byte header, deflate-compressed data, and a four-byte Adler-32 checksum). Splitting it across several chunks is only a packaging choice.

Decompress the stream and you get the raw scanlines. Each row is one filter-type byte followed by the row's pixel bytes. The filter is a reversible trick that makes rows compress better by storing differences:

- 0 None: bytes are stored as they are
- 1 Sub: each byte minus the corresponding byte of the pixel to the left (the same channel)
- 2 Up: each byte minus the byte directly above
- 3 Average: minus the mean of left and above
- 4 Paeth: minus whichever of left, above, upper-left is closest to their linear estimate

To decode, a reader reverses the filter row by row. The width of one "pixel" in bytes is the number of samples times the bit depth, rounded up to whole bytes (for filtering purposes).

## Ancillary chunks

Beyond the essentials, a file may carry extra information. Some common ones: `PLTE` (the palette for colour type 3; critical for such images), `tRNS` (transparency), `gAMA` and `sRGB` (colour interpretation), `pHYs` (intended physical size), and the text chunks `tEXt`, `zTXt` and `iTXt`. Text chunks are a convenient place to look when you wonder what software wrote a file, and a convenient place for stray metadata you did not mean to share.

## The CRC

Each chunk's CRC is the standard CRC-32 (the same one as zlib's `crc32`) over the type bytes and data bytes. A mismatch means the chunk was damaged or edited without updating the checksum. The tool recomputes it with `zlib.crc32` and compares.

## An annotated example

`samples/red_2x2.png` is a 2x2 all-red RGB image, 73 bytes long. Its full contents:

    offset  bytes
    0       89 50 4E 47 0D 0A 1A 0A          signature
    8       00 00 00 0D                      length 13
    12      49 48 44 52                      "IHDR"
    16      00 00 00 02  00 00 00 02         width 2, height 2
    24      08 02 00 00 00                   depth 8, colour type 2 (RGB), methods 0, no interlace
    29      FD D4 9A 73                      CRC of type + data
    33      00 00 00 10                      length 16
    37      49 44 41 54                      "IDAT"
    41      78 DA 63 F8 CF C0 00 44          zlib header (78 DA), deflate data
    49      0C 10 0A 00 1F EE 03 FD          rest of deflate data, Adler-32
    57      63 5E BB 5B                      CRC
    61      00 00 00 00                      length 0
    65      49 45 4E 44                      "IEND"
    69      AE 42 60 82                      CRC

Decompressed, the IDAT payload is 14 bytes: for each of two rows, a filter byte `00` (None) and then `FF 00 00 FF 00 00`, two red pixels.

## The tool

    python3 pngchunks.py samples/red_2x2.png
    python3 pngchunks.py --max-bytes 1000000 some.png other.png

It prints each chunk's offset, type, data size and whether its CRC checks out, plus notes about truncation, a missing `IEND` or trailing bytes. It never writes anything and does not decompress pixel data. Exit status: 0 if every file is clean, 1 if any CRC or structural problem was found, 2 if an input could not be used (missing, not a PNG, larger than `--max-bytes`, bad usage). `--max-bytes` defaults to 50 MB (52428800).

Text taken from the files you scan is printed escaped so that a crafted name cannot fake an output line or drive a terminal: file names in listings and messages have control characters and non-ASCII characters shown as `\xNN` (`\uNNNN` and `\UNNNNNNNN` for higher code points), and printable ASCII, including the backslash, is unchanged. A chunk type that is not four ASCII letters is listed as a Python bytes literal such as `b'\x1b[2J'` (printable bytes stay as they are inside the `b'...'`); in a truncation note it is escaped as text. Ordinary names print exactly as before; the escape is not reversible (a literal backslash is not doubled). Command-line usage errors that quote an argument go through the same escape.

## Samples

`samples/make_samples.py` regenerates five tiny files deterministically: a red RGB image, a grey ramp, a palette image with a `tEXt` chunk, a copy of the red image with one bit of the IHDR CRC flipped, and a grey ramp cut short. Run `python3 samples/make_samples.py`.

## Tests

    python3 -m unittest discover -s tests

## Limits

- It checks chunk framing and CRCs only. It does not validate IHDR values, chunk order, palette sizes, or whether the zlib stream decodes.
- A bad chunk length field is not detected as such. If the length runs past the end of the file, that chunk is reported as truncated and nothing after it is examined. If the length is wrong but lands inside the file, the chunk is read with the wrong size and normally shows CRC BAD; the bytes after that point are then read as if they were the next chunk header, so you may see a chunk with a garbage type (printed escaped, see above) and a size that runs past the end of the file, reported as truncated (or, when fewer than 12 bytes remain, a note about stray bytes), and the real chunks that follow are not listed.
- The whole file (up to the cap) is read into memory.
- Only the PNG signature is checked; APNG and other extensions are listed as ordinary chunks.
- Tested locally on Python 3.14 only (CI is configured for 3.14 but has not run yet); the lowest supported Python is untested.

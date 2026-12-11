import contextlib
import io
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "samples"))
import pngchunks  # noqa: E402
import make_samples  # noqa: E402


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = pngchunks.main(list(args))
    return code, out.getvalue(), err.getvalue()


def slurp(p):
    with open(p, "rb") as f:
        return f.read()


def sample(name):
    return os.path.join(ROOT, "samples", name)


class Tests(unittest.TestCase):
    def test_good_files(self):
        for n in ("red_2x2.png", "gray_ramp_4x4.png", "palette_text_4x4.png"):
            code, out, _ = run(sample(n))
            self.assertEqual(code, 0, n)
            self.assertIn("IHDR", out)
            self.assertIn("IEND", out)

    def test_text_chunk_listed(self):
        self.assertIn("tEXt", run(sample("palette_text_4x4.png"))[1])

    def test_corrupt_crc(self):
        code, out, _ = run(sample("corrupt_crc.png"))
        self.assertEqual(code, 1)
        self.assertIn("BAD", out)

    def test_truncated(self):
        code, out, _ = run(sample("truncated.png"))
        self.assertEqual(code, 1)
        self.assertIn("truncated", out)

    def test_not_png(self):
        code, _, err = run(os.path.join(ROOT, "README.md"))
        self.assertEqual(code, 2)
        self.assertIn("not a PNG", err)

    def test_missing_file(self):
        code, _, err = run(sample("nope.png"))
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)

    def test_size_cap(self):
        code, _, err = run("--max-bytes", "10", sample("red_2x2.png"))
        self.assertEqual(code, 2)
        self.assertIn("max-bytes", err)

    def test_bad_usage(self):
        self.assertEqual(run("--max-bytes", "x", "a")[0], 2)

    def test_empty_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "e.png")
            with open(p, "wb"):
                pass
            self.assertEqual(run(p)[0], 2)

    def test_read_only(self):
        p = sample("red_2x2.png")
        before = slurp(p)
        run(p)
        self.assertEqual(before, slurp(p))

    def test_samples_match_generator(self):
        self.assertEqual(slurp(sample("red_2x2.png")), make_samples.red_2x2())
        self.assertEqual(slurp(sample("truncated.png")), make_samples.truncated())


    def test_esc_helper(self):
        e = pngchunks.esc
        self.assertEqual(e("plain dir/a b-1.png \\ ~"), "plain dir/a b-1.png \\ ~")
        self.assertEqual(e("a\nb\rc\x1b[2J\x07\x7f"), "a\\x0ab\\x0dc\\x1b[2J\\x07\\x7f")
        self.assertEqual(e("\xe9\u202e\U0001f600"), "\\xe9\\u202e\\U0001f600")
        self.assertEqual(e(os.fsdecode(b"\xff")), "\\xff")

    def _write(self, name, data):
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        p = os.path.join(d, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def test_odd_file_names_cannot_forge_lines(self):
        good = slurp(sample("red_2x2.png"))
        for name in ("x\n  offset      8  IEND         0 data bytes  CRC ok", "x\ry.png",
                     "x\x1b[2J\x07.png", os.fsdecode(b"\xff\xfe.png"), "\u202e\xe9.png"):
            p = self._write(name, good)
            code, out, err = run(p)
            self.assertEqual((code, err), (0, ""), name)
            self.assertTrue(out.isascii())
            for ch in "\r\x1b\x07":
                self.assertNotIn(ch, out)
            self.assertEqual(len(out.splitlines()), len(run(sample("red_2x2.png"))[1].splitlines()))
            self.assertTrue(out.startswith(pngchunks.esc(p) + " ("))

    def test_odd_names_in_errors_escaped(self):
        code, out, err = run("nope\nerror: forged\x1b[2J")
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err.count("\n"), 1)
        self.assertTrue(err.startswith("error: cannot read nope\\x0aerror: forged\\x1b[2J"))
        p = self._write("bad\nerror: x\x07", b"not a png at all")
        code, out, err = run(p)
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err.count("\n"), 1)
        self.assertNotIn("\x07", err)

    def test_odd_chunk_types_cannot_forge_lines(self):
        for ctype in (b"\n\x1b[a", b"\xe9\xe9\xe9\xe9", b"ab\rc", b"\x00\x00\x00\x00"):
            body = make_samples.chunk(ctype, b"")
            data = make_samples.SIG + make_samples.ihdr(1, 1, 8, 0) + body + make_samples.chunk(b"IEND", b"")
            p = self._write("t.png", data)
            code, out, err = run(p)
            self.assertEqual(code, 0)
            self.assertTrue(out.isascii())
            for ch in "\r\x1b\x00":
                self.assertNotIn(ch, out)
            self.assertEqual(len(out.splitlines()), 4, repr(out))
        # truncated note quotes the chunk type bytes
        cut = make_samples.SIG + b"\x00\x00\x01\x00" + b"\n\x1b[2J"[:4] + b"\x00" * 8
        code, out, err = run(self._write("c.png", cut))
        self.assertEqual(code, 1)
        self.assertTrue(out.isascii())
        self.assertNotIn("\x1b", out)
        self.assertEqual(len(out.splitlines()), 3, repr(out))
        self.assertIn("chunk \\x0a\\x1b[2", out)


class ArgparseEscapeTests(unittest.TestCase):
    def test_usage_error_is_escaped(self):
        bad = "--x\x1b[2J\x07\nTOTAL_forged"
        code, out, err = run("a.png", bad)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.isascii())
        for ch in "\x1b\x07":
            self.assertNotIn(ch, err)
        self.assertIn("usage:", err)
        self.assertIn("error: ", err)
        self.assertIn("\\x1b[2J\\x07\\x0aTOTAL_forged", err)
        self.assertIn("unrecognized arguments", err)
        # one usage block plus exactly one error line; the LF did not start a line
        self.assertEqual(len([l for l in err.splitlines() if "TOTAL_forged" in l]), 1)


if __name__ == "__main__":
    unittest.main()

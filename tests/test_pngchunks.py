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


if __name__ == "__main__":
    unittest.main()

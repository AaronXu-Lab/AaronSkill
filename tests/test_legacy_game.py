"""Behavioral checks for the bundled, offline legacy game helpers. No game files or SDK."""

import hashlib
import importlib.util
import json
import lzma
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parents[1] / "convert-swf-to-h5" / "scripts"


def movie(kind=b"FWS", actions=True):
    """Signed RECT with a nonzero origin, fractional clock, long tag header and one frame."""
    rect = "".join(f"{v & 65535:016b}" for v in (-40, 6360, 80, 9680))
    body = int("10000" + rect + "000", 2).to_bytes(9, "big")
    body += struct.pack("<HH", 12 * 256 + 128, 1)
    if actions:
        body += struct.pack("<HI", 12 << 6 | 63, 65) + bytes(65)
    body += struct.pack("<HH", 1 << 6, 0)
    header = struct.pack("<3sBI", kind, 15, len(body) + 8)
    if kind == b"CWS":
        body = zlib.compress(body)
    if kind == b"ZWS":
        encoded = lzma.compress(body, format=lzma.FORMAT_ALONE)
        content = encoded[:5] + encoded[13:]
        body = struct.pack("<I", len(content)) + content
    return header + body


class GameSkillTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def cli(self, tool, *args, code=0):
        proc = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS / (tool + ".py")), *args],
            cwd=self.root,
            check=False,
            text=True,
            capture_output=True,
            timeout=20,
        )
        self.assertEqual(proc.returncode, code, (proc.stdout[:300], proc.stderr[:300]))
        self.assertNotIn("Traceback", proc.stderr)
        return json.loads(proc.stdout) if proc.stdout else None

    def test_movie_geometry_timing_and_action_evidence(self):
        paths = []
        for kind in (b"FWS", b"CWS", b"ZWS"):
            path = self.root / (kind.decode() + ".dat")
            path.write_bytes(movie(kind))
            paths.append(path)
        resource = self.root / "art.swf"
        resource.write_bytes(movie(actions=False))
        rows = self.cli("game_probe", *paths, resource)["files"]
        for row in rows:
            self.assertEqual(row["kind"], "swf")
            self.assertEqual(row["rect_twips"], [-40, 6360, 80, 9680])
            self.assertEqual(row["stage"], [320, 480])
            self.assertEqual((row["frameRate"], row["frameCount"]), (12.5, 1))
            self.assertFalse(row["review"])
        self.assertEqual([r["action_hints"] for r in rows], [["AVM1"]] * 3 + [[]])

    def test_android_wrapper_and_archive_have_different_routes(self):
        wrapper = self.root / "game.zip"
        with ZipFile(wrapper, "w") as z:
            z.writestr("AndroidManifest.xml", b"<manifest/>")
            z.writestr("assets/main.swf", movie())
        group = self.root / "game.apk"
        with ZipFile(group, "w") as z:
            z.writestr("base.apk", wrapper.read_bytes())
        first, second = self.cli("game_probe", wrapper, group)["files"]
        self.assertEqual((first["kind"], first["swf_entries"]), ("apk", ["assets/main.swf"]))
        self.assertEqual((second["kind"], second["packages"]), ("archive", ["base.apk"]))
        self.assertNotIn("inspected_swfs", first)
        selected = self.cli("game_probe", wrapper, "--swf-entry", "assets/main.swf")["files"][0]
        self.assertEqual(first["sha256"], selected["sha256"])
        movie_info = selected["inspected_swfs"]["assets/main.swf"]
        self.assertEqual(movie_info["sha256"], hashlib.sha256(movie()).hexdigest())
        self.assertEqual(movie_info["action_hints"], ["AVM1"])
        for bad in ("assets/other.swf", "AndroidManifest.xml", "../escape.swf"):
            self.cli("game_probe", wrapper, "--swf-entry", bad, code=2)
        self.assertEqual(sorted(self.root.iterdir()), [group, wrapper])

    def test_source_changes_and_missing_files(self):
        main = self.root / "main.swf"
        asset = self.root / "art" / "配图.swf"
        asset.parent.mkdir()
        main.write_bytes(movie())
        asset.write_bytes(movie(actions=False))
        manifest = self.root / "manifest.json"
        result = self.cli("game_probe", main, asset)
        result["files"][0]["role"] = "main"
        self.assertEqual(result["files"][1]["path"], "art/配图.swf")
        manifest.write_text(json.dumps(result), encoding="utf8")
        self.assertTrue(self.cli("game_probe", "--verify", manifest)["ok"])
        main.write_bytes(movie(b"CWS"))
        asset.unlink()
        result = self.cli("game_probe", "--verify", manifest, code=1)
        self.assertEqual(result["missing"], ["art/配图.swf"])
        self.assertEqual(result["changed"], ["main.swf"])

    def test_invalid_or_ambiguous_sources(self):
        source = self.root / "file"
        for raw in (
            b"FWS",
            movie()[:-1],
            movie(b"CWS")[:-2],
            movie(b"ZWS")[:-2],
            b"FWS\x09\xff\xff\xff\xff",
            movie()[:-2] + b"\xff\xff",
        ):
            source.write_bytes(raw)
            self.cli("game_probe", source, code=2)
        with ZipFile(source, "w") as z:
            z.writestr("../escape.swf", movie())
        self.cli("game_probe", source, code=2)
        link = self.root / "link"
        link.symlink_to(source)
        manifest = self.root / "manifest.json"
        for paths in (["../file"], ["link"], ["file", "file"], [str(source)], ["a/./b"]):
            data = {
                "files": [{"path": p, "sha256": hashlib.sha256(b"").hexdigest()} for p in paths]
            }
            manifest.write_text(json.dumps(data), encoding="utf8")
            self.cli("game_probe", "--verify", manifest, code=2)

    def test_action_order_and_sampling_holes(self):
        base = self.root / "original.jsonl"
        trial = self.root / "candidate.jsonl"
        rows = [
            {"tick": 0, "state": {"frame": 8}, "events": []},
            {"tick": 1, "state": {"frame": 1}, "events": [["jump"], ["hit"]]},
        ]

        def save(path):
            path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf8")

        save(base)
        save(trial)
        self.assertEqual(
            self.cli("compare_ticks", base, trial, "--expect", "2")["matched_events"], 2
        )
        rows[1]["events"].reverse()
        save(trial)
        diff = self.cli("compare_ticks", base, trial, code=1)["first_difference"]
        self.assertEqual((diff["tick"], diff["path"]), (1, ["events", 0, 0]))
        rows[1]["tick"] = 2
        save(trial)
        self.cli("compare_ticks", base, trial, code=2)

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "optional Pillow dependency")
    def test_atlas_detects_missing_index_and_one_pixel_shift(self):
        from PIL import Image

        before, after = self.root / "before.png", self.root / "after.png"
        # Tiny synthetic masks, independent of any actual game's artwork.
        image = Image.new("RGBA", (9, 3))
        for x in (2, 6):
            image.putpixel((x, 1), (255, 0, 0, 255))
        image.save(before)
        image.save(after)
        manifest = self.root / "sprites.json"
        old = {"a": [1, 1, 3, 1], "b": [5, 1, 3, 1]}
        new = {k: {"rect": v[:], "scale": 1, "exact": True} for k, v in old.items()}

        def check(code):
            manifest.write_text(json.dumps({"original": old, "candidate": new}), encoding="utf8")
            return self.cli(
                "atlas_audit", before, after, manifest, "--full-page", "--gutter", "1", code=code
            )

        self.assertTrue(check(0)["ok"])
        del new["b"]
        new["a"]["rect"][0] += 1
        report = check(1)
        self.assertEqual(report["missing"], ["b"])
        self.assertEqual(report["unmapped"]["bbox_xywh"], [6, 1, 1, 1])
        self.assertIn("dx=-1", str(report["issues"]["a"]))


if __name__ == "__main__":
    unittest.main()

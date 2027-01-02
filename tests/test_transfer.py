import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github"))


@unittest.skipUnless(os.name == "posix", "Linux runner")
class TransferTest(unittest.TestCase):
    def setUp(self):
        global t
        import transfer as t
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_routes(self):
        self.assertTrue(t.choose("auto", 10, True, {}))
        self.assertTrue(t.choose("auto", t.CHUNK, False, {}))
        self.assertTrue(t.choose("auto", t.CHUNK, True, dict(artifact=2, docker=2.1)))
        self.assertFalse(t.choose("auto", t.CHUNK, True, dict(artifact=2, docker=3)))
        self.assertFalse(t.choose("docker", 12, True, {}))
        self.assertTrue(t.choose("artifact", t.CHUNK, True, {}))
        with self.assertRaises(ValueError):
            t.choose("docker", t.CHUNK, False, {})

    def test_auto_fallback(self):
        (self.root / "inventory.json").write_text("{}")
        (self.root / "delta").mkdir()
        (self.root / "delta/delta.json").write_text("{}")
        outputs = self.root / "out"
        with patch.dict(os.environ, OWRT_DOCKER_TOKEN="test", OWRT_DOCKER_USERNAME="test", OWRT_ROUTE="auto",
                        GITHUB_OUTPUT=str(outputs), GITHUB_STEP_SUMMARY=""), \
                patch.object(t, "CHUNK", 1), patch.object(t, "push", side_effect=OSError):
            t.send(self.root)
        self.assertEqual(outputs.read_text(), "channel=artifact\n")

    @staticmethod
    def archive(name, kind=tarfile.REGTYPE):
        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode="w:gz") as tar:
            entry = tarfile.TarInfo(name)
            entry.type = kind
            entry.size = 2
            tar.addfile(entry, io.BytesIO(b"{}"))
        return raw.getvalue()

    def test_safe_paths(self):
        for name, kind in [("delta/../outside", tarfile.REGTYPE), ("delta/link", tarfile.SYMTYPE),
                           ("/delta/file", tarfile.REGTYPE)]:
            with self.assertRaises(ValueError):
                t.extract(io.BytesIO(self.archive(name, kind)), self.root)

    def test_stream_integrity_and_range_retry(self):
        data = self.archive("delta/delta.json")
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        layer = dict(size=len(data), digest=digest)
        offsets = []

        def fetch(url, token, start, n):
            offsets.append(start)
            if len(offsets) == 2:
                raise TimeoutError()
            return data[start:start+n]

        with patch("disk_budget.check"), patch.dict(os.environ, OWRT_DIGEST=digest, GITHUB_STEP_SUMMARY=""), patch.object(t, "CHUNK", 40), \
                patch.object(t, "fetch", fetch), patch.object(t, "anonymous", return_value=""), \
                patch.object(t, "manifest", return_value=[layer]), patch.object(t.time, "sleep"):
            layer["digest"] = "sha256:" + "0"*64
            with self.assertRaises(ValueError):
                t.pull(self.root)
            self.assertFalse((self.root / "delta").exists())
            self.assertEqual(offsets[:3], [0, 40, 40])
            layer["digest"] = digest
            t.pull(self.root)
            self.assertEqual(json.loads((self.root / "delta/delta.json").read_text()), {})

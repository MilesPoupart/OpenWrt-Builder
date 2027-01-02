import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import upstream


class Upstream(unittest.TestCase):
    @patch("upstream.read",return_value="PKG_SOURCE_VERSION:="+"a"*40)
    def test_fw4_requires_both_commits(self,read):
        for first,second,state in (("ahead","behind","跟踪中"),
                                   ("diverged","identical","跟踪中"),
                                   ("identical","ahead",upstream.MERGED)):
            with patch("upstream.api",side_effect=[dict(status=first),dict(status=second)]) as api:
                self.assertEqual(upstream.fw4("test")[0],state)
                self.assertEqual(api.call_count,2)

    def test_no_false_positive_on_network_error(self):
        with patch("upstream.read",side_effect=TimeoutError):
            row=upstream.probe(("两套源码","TUIC",upstream.tuic))
            self.assertEqual(row[2],upstream.UNKNOWN)
            self.assertNotIn("优先复核",upstream.summary([row]))
        with patch("upstream.read",side_effect=["PKG_VERSION:=2.1.0",None]):
            row=upstream.probe(("两套源码","TUIC",upstream.tuic))
            self.assertEqual(row[2],upstream.CANDIDATE)
            self.assertIn("优先复核",upstream.summary([row]))

    def test_scope_and_probes(self):
        checks=list(upstream.checks())
        self.assertEqual(len({(scope,name) for scope,name,_ in checks}),34)
        with patch("upstream.read",return_value="disable_usb_sg=1"):
            self.assertEqual(upstream.mt76("lede")[0],upstream.CANDIDATE)
        with patch("upstream.read",return_value="unrelated"):
            self.assertEqual(upstream.mt76("lede")[0],upstream.REVIEW)

    def test_reference_is_not_retirement(self):
        text=upstream.summary([("OpenWrt main","fw4",upstream.MERGED,"2/2"),
                               ("LEDE","fw4","跟踪中","0/2")])
        self.assertIn("已包含修复提交 0",text)
        self.assertNotIn("优先复核",text)
        self.assertIn("参考分支已有对应改动",text)

    def test_libssh_includes_patches(self):
        def entry(sha):
            return [{"name":"libssh","type":"dir","sha":sha}]
        for sha,state in (("old",upstream.ACTIVE),("current",upstream.CANDIDATE)):
            with patch("upstream.api",side_effect=[entry(sha),entry("current")]):
                self.assertEqual(upstream.libssh("owner/feed@branch")[0],state)

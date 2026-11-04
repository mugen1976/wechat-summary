from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wechat_summary.config import load_text_config  # noqa: E402
from wechat_summary.setup_env import (  # noqa: E402
    _key_file_ok,
    find_wechat_roots,
    newest_account,
    set_yaml_value,
    write_config,
)

SAMPLE = """timezone: Asia/Shanghai

source:
  type: decrypted_dir         # decrypted_dir | json
  path: "D:/old"
  paths: {}

me:
  ids: []                     # 你的 wxid
  names:
    - 我的群昵称
    - 旧昵称

render:
  themes: [claude]
"""


class YamlEditTests(unittest.TestCase):
    def test_replace_keeps_comment_and_other_keys(self):
        text = set_yaml_value(SAMPLE, "source", "path", "G:/new/decrypted")
        self.assertIn('  path: "G:/new/decrypted"', text)
        self.assertIn("# decrypted_dir | json", text)
        data = load_text_config(text, ".yaml")
        self.assertEqual(data["source"]["path"], "G:/new/decrypted")
        self.assertEqual(data["render"]["themes"], ["claude"])

    def test_replace_block_list_with_inline(self):
        text = set_yaml_value(SAMPLE, "me", "names", ["阿松"])
        data = load_text_config(text, ".yaml")
        self.assertEqual(data["me"]["names"], ["阿松"])
        self.assertNotIn("旧昵称", text)
        self.assertEqual(data["render"]["themes"], ["claude"])

    def test_insert_missing_key_and_section(self):
        text = set_yaml_value(SAMPLE, "source", "account", "wxid_abc_1234")
        text = set_yaml_value(text, "output", "root", "D:/reports")
        data = load_text_config(text, ".yaml")
        self.assertEqual(data["source"]["account"], "wxid_abc_1234")
        self.assertEqual(data["source"]["type"], "decrypted_dir")
        self.assertEqual(data["output"]["root"], "D:/reports")

    def test_list_command_with_spaces_and_quotes(self):
        cmd = ["C:/Program Files/x/python.exe", "scripts/windows/decrypt_all.py"]
        text = set_yaml_value(SAMPLE, "refresh", "command", cmd)
        self.assertEqual(load_text_config(text, ".yaml")["refresh"]["command"], cmd)

    def test_write_config_backs_up_and_reports_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.yaml"
            path.write_text(SAMPLE, encoding="utf-8")
            self.assertTrue(write_config(path, [("source", "path", "X:/a")]))
            self.assertTrue(path.with_suffix(".yaml.bak").is_file())
            self.assertFalse(write_config(path, [("source", "path", "X:/a")]))

    def test_write_config_creates_from_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "config.yaml"
            write_config(path, [("source", "path", "X:/a"), ("me", "names", ["我"])])
            data = load_text_config(path.read_text(encoding="utf-8"), ".yaml")
            self.assertEqual(data["source"]["path"], "X:/a")
            self.assertEqual(data["me"]["names"], ["我"])
            self.assertIn("group_sets", data)


class DiscoveryTests(unittest.TestCase):
    def _make_account(self, base: Path, name: str) -> Path:
        db = base / "xwechat_files" / name / "db_storage" / "message" / "message_0.db"
        db.parent.mkdir(parents=True)
        db.write_bytes(b"x")
        return db

    def test_ini_custom_location_and_priority(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            custom, home, appdata = tmp / "D_WeChat", tmp / "home", tmp / "appdata"
            self._make_account(custom, "wxid_a_0001")
            (home / "Documents").mkdir(parents=True)
            ini_dir = appdata / "Tencent" / "xwechat" / "config"
            ini_dir.mkdir(parents=True)
            (ini_dir / "abc.ini").write_text(str(custom), encoding="utf-8")
            roots = find_wechat_roots(env={"APPDATA": str(appdata)}, home=home)
            self.assertEqual(roots, [custom / "xwechat_files"])
            self.assertEqual(newest_account(roots[0]).name, "wxid_a_0001")

    def test_explicit_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            self._make_account(tmp / "x", "wxid_b_0002")
            self.assertEqual(find_wechat_roots(env={}, home=tmp / "nohome"), [])
            roots = find_wechat_roots(str(tmp / "x" / "xwechat_files"), env={}, home=tmp / "nohome")
            self.assertEqual(len(roots), 1)

    def test_key_file_format_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp) / "k.txt"
            self.assertFalse(_key_file_ok(key))
            key.write_text("zz\n", encoding="ascii")
            self.assertFalse(_key_file_ok(key))
            key.write_text("ab" * 32 + "\n", encoding="ascii")
            self.assertTrue(_key_file_ok(key))


if __name__ == "__main__":
    unittest.main()

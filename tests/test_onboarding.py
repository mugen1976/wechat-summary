from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wechat_summary import install, onboarding as ob, schedule  # noqa: E402
from wechat_summary.config import load_text_config  # noqa: E402
from wechat_summary.errors import WSError  # noqa: E402
from wechat_summary.setup_env import set_yaml_value  # noqa: E402

CONFIG = """timezone: Asia/Shanghai

group_sets:
  ai-groups:
    - "AI 产品交流群"
    - "12345678901@chatroom"
  work:
    - "1@chatroom"

render:
  themes: [newspaper]
"""


class YamlTests(unittest.TestCase):
    def test_remove_key_with_block(self):
        text = ob.remove_yaml_key(CONFIG, "group_sets", "ai-groups")
        data = load_text_config(text, ".yaml")
        self.assertEqual(data["group_sets"], {"work": ["1@chatroom"]})
        self.assertEqual(data["render"]["themes"], ["newspaper"])

    def test_remove_missing_key_is_noop(self):
        self.assertEqual(ob.remove_yaml_key(CONFIG, "group_sets", "nope"), CONFIG)
        self.assertEqual(ob.remove_yaml_key(CONFIG, "nosection", "x"), CONFIG)

    def test_quoted_key_roundtrip(self):
        text = set_yaml_value(CONFIG, "group_sets", "647", ["48605947148@chatroom"])
        self.assertIn('"647":', text)
        self.assertEqual(load_text_config(text, ".yaml")["group_sets"]["647"], ["48605947148@chatroom"])
        text = ob.remove_yaml_key(text, "group_sets", "647")
        self.assertNotIn("647", load_text_config(text, ".yaml")["group_sets"])

    def test_set_into_empty_inline_mapping(self):
        text = set_yaml_value("group_sets: {}\n", "group_sets", "工作群", ["a@chatroom"])
        self.assertEqual(load_text_config(text, ".yaml")["group_sets"], {"工作群": ["a@chatroom"]})


class PrefTests(unittest.TestCase):
    def test_sample_group_set_ignored(self):
        cfg = load_text_config(CONFIG, ".yaml")
        self.assertEqual(ob.real_group_sets(cfg), {"work": ["1@chatroom"]})

    def test_group_set_key_rejects_bad_chars(self):
        self.assertEqual(ob.group_set_key(" 工作群 "), "工作群")
        with self.assertRaises(WSError):
            ob.group_set_key("a:b")

    def test_render_prefs_normalize(self):
        themes, fmts = ob.check_render_prefs(["newspaper"], ["png"])
        self.assertEqual(themes, ["newspaper"])
        self.assertEqual(fmts, ["md", "png", "html"])
        with self.assertRaises(WSError):
            ob.check_render_prefs([], ["pdf"])


class OnboardingTests(unittest.TestCase):
    def _run(self, cfg, state, schedules=()):
        with mock.patch.object(schedule, "list_schedules", return_value=list(schedules)), \
                mock.patch.object(ob, "chat_names", side_effect=lambda c, ids: ids):
            return ob.onboarding(cfg, state, with_candidates=False)

    def test_order_and_next(self):
        cfg = {"group_sets": {"ai-groups": ["AI 产品交流群", "12345678901@chatroom"]}}
        res = self._run(cfg, {})
        self.assertFalse(res["complete"])
        self.assertEqual(res["pending"], ["groups", "theme", "schedule"])
        self.assertEqual(res["next"]["step"], "groups")

    def test_declined_counts_as_done(self):
        cfg = {"group_sets": {"work": ["1@chatroom"]}}
        state = {"theme_confirmed": True}
        res = self._run(cfg, state)
        self.assertEqual(res["next"]["step"], "schedule")
        res = self._run(cfg, {**state, "schedule": "declined"})
        self.assertTrue(res["complete"])
        self.assertIsNone(res["next"])

    def test_existing_schedule_done(self):
        cfg = {"group_sets": {"work": ["1@chatroom"]}}
        res = self._run(cfg, {"theme_confirmed": True}, schedules=[{"name": "work-daily"}])
        self.assertTrue(res["complete"])


class ScheduleTests(unittest.TestCase):
    def _args(self, **kw):
        base = dict(name="work-daily", group_set="work", chats=None, period="daily", time="9:05", weekday=None,
                    monthday=None, mode="merged", runner="stats", theme=None, format=None, dry_run=True)
        base.update(kw)
        return SimpleNamespace(**base)

    def test_dry_run_script(self):
        cfg = {"group_sets": {"work": ["1@chatroom"]}, "_path": "C:/x/config.yaml"}
        res, code = schedule.add_schedule(cfg, self._args())
        self.assertEqual(code, 0)
        self.assertEqual(res["schedule"]["time"], "09:05")
        script = res["task_script"]
        self.assertIn("Register-ScheduledTask", script)
        self.assertIn("schedule run --name work-daily", script)
        self.assertIn("-Daily", script)

    def test_validation(self):
        cfg = {"group_sets": {"work": ["1@chatroom"]}}
        for kw in ({"group_set": "nope"}, {"time": "25:00"}, {"name": "bad name"},
                   {"period": "monthly", "monthday": 31}, {"group_set": None}):
            with self.assertRaises(WSError, msg=str(kw)):
                schedule.add_schedule(cfg, self._args(**kw))

    def test_prompt_is_unattended(self):
        spec = {"name": "w", "group_set": "work", "chats": [], "period": "daily", "mode": "merged", "themes": [], "formats": []}
        prompt = schedule.build_prompt(spec, {"render": {"themes": ["ink"], "formats": ["md", "html"]}})
        self.assertIn("사용자에게 질문하거나 응답을 기다리지 마세요", prompt)
        self.assertIn("semantic.json", prompt)
        self.assertNotIn("sync", prompt)
        self.assertNotIn("render --run", prompt)


class InstallTests(unittest.TestCase):
    def test_link_and_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "skills"
            self.assertEqual(install.link_skill(base)["status"], "linked")
            self.assertTrue((base / install.SKILL_NAME / "SKILL.md").is_file())
            self.assertEqual(install.link_skill(base)["status"], "ok")
            other = Path(tmp) / "other"
            other.mkdir()
            (other / install.SKILL_NAME).mkdir()
            with self.assertRaises(WSError):
                install.link_skill(other)
            self.assertEqual(install.link_skill(other, force=True)["status"], "linked")
            self.assertTrue((other / (install.SKILL_NAME + ".bak")).is_dir())
            for d in (base, other):
                link = d / install.SKILL_NAME
                os.rmdir(link) if os.name == "nt" else link.unlink()

    def test_preflight_shape(self):
        res = install.preflight()
        names = {c["name"] for c in res["checks"]}
        self.assertIn("python", " ".join(names).lower())
        self.assertIsInstance(res["ok"], bool)

    def _home(self, tmp, *dirs):
        home = Path(tmp) / "home"
        for d in dirs:
            (home / d).mkdir(parents=True)
        env = {"USERPROFILE": str(home), "HOME": str(home)}
        return home, mock.patch.dict(os.environ, env)

    def test_resolve_agents_auto(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, env = self._home(tmp, ".claude")
            with env:
                agents, explicit = install.resolve_agents(["auto"])
                self.assertEqual(agents, ["codex", "claude"])
                self.assertEqual(explicit, set())
                agents, explicit = install.resolve_agents(["auto,with"])
                self.assertEqual(agents, ["codex", "claude", "with"])
                self.assertEqual(explicit, {"with"})
                self.assertEqual(install.resolve_agents(None)[0], ["codex"])
                self.assertEqual(install.resolve_agents(["all"])[0], ["codex", "claude", "with"])
                with self.assertRaises(WSError):
                    install.resolve_agents(["cursor"])

    def test_auto_skips_conflict_but_explicit_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, env = self._home(tmp, ".claude/skills/" + install.SKILL_NAME)
            with env, mock.patch.object(install, "preflight",
                                        return_value={"ok": True, "checks": []}):
                res, code = install.run_install(SimpleNamespace(agent=["auto"], force=False))
                self.assertEqual(code, 0)
                self.assertIn("codex", res["links"])
                self.assertIn("claude", res["skipped"])
                self.assertIn("재시작할 필요가 없습니다", res["next"])
                with self.assertRaises(WSError):
                    install.run_install(SimpleNamespace(agent=["claude"], force=False))
                link = home / ".agents" / "skills" / install.SKILL_NAME
                os.rmdir(link) if os.name == "nt" else link.unlink()


class BootstrapScriptTests(unittest.TestCase):
    SCRIPT = Path(__file__).resolve().parents[1] / "install.ps1"

    def test_ascii_only_and_no_exit(self):
        data = self.SCRIPT.read_bytes()
        self.assertTrue(all(b < 128 for b in data), "install.ps1 必须是纯 ASCII，PS 5.1 无 BOM 时才能正确读取")
        text = data.decode("ascii")
        # irm | iex 时 exit 会关掉 Agent 的 PowerShell 会话
        self.assertNotRegex(text, r"(?im)^\s*exit\b")
        self.assertIn("'install', '--json'", text)

    @unittest.skipUnless(os.name == "nt" and shutil.which("powershell"), "需要 Windows PowerShell")
    def test_parses(self):
        cmd = ("$e=$null;[void][System.Management.Automation.Language.Parser]::ParseFile("
               f"'{self.SCRIPT}',[ref]$null,[ref]$e);$e.Count")
        out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "0", out.stdout + out.stderr)


if __name__ == "__main__":
    unittest.main()

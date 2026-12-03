"""定时任务：时段计算（补跑 / 滚动窗口）、提示词、Agent 命令、宿主收尾与降级。"""
from __future__ import annotations

import json
import re
import shutil
import sys
import unittest
import uuid
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_e2e import config as e2e_config, stub_semantic  # noqa: E402
from wechat_summary import schedule  # noqa: E402
from wechat_summary.demo_data import build  # noqa: E402
from wechat_summary.semantic import finalize_run  # noqa: E402

TZ = ZoneInfo("Asia/Shanghai")
CFG = {"timezone": "Asia/Shanghai", "week_start": "monday"}


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=TZ)


def spec(**kw):
    base = {"name": "t", "group_set": "demo", "chats": [], "period": "daily", "mode": "merged", "time": "09:00",
            "weekday": "monday", "monthday": 1, "runner": "codex", "themes": [], "formats": ["md"]}
    base.update(kw)
    return base


class PendingWindowTests(unittest.TestCase):
    def test_morning_daily_first_run_is_yesterday(self):
        ws = schedule.pending_windows(spec(), CFG, {}, at("2026-10-21 09:00"))
        self.assertEqual([w["date"] for w in ws], ["2026-10-20"])

    def test_already_covered_skips(self):
        state = {"covered_until": "2026-10-21T00:00:00+08:00"}
        self.assertEqual(schedule.pending_windows(spec(), CFG, state, at("2026-10-21 15:00")), [])
        forced = schedule.pending_windows(spec(), CFG, state, at("2026-10-21 15:00"), force=True)
        self.assertEqual([w["date"] for w in forced], ["2026-10-20"])

    def test_missed_days_are_caught_up_in_order(self):
        state = {"covered_until": "2026-10-18T00:00:00+08:00"}  # 17 号已出，关机两天
        ws = schedule.pending_windows(spec(), CFG, state, at("2026-10-21 10:30"))
        self.assertEqual([w["date"] for w in ws], ["2026-10-18", "2026-10-19", "2026-10-20"])
        ws = schedule.pending_windows(spec(), {**CFG, "schedule": {"max_catchup": 2}}, state, at("2026-10-21 10:30"))
        self.assertEqual([w["date"] for w in ws], ["2026-10-19", "2026-10-20"])

    def test_weekly_missed_week(self):
        state = {"covered_until": "2026-10-12T00:00:00+08:00"}  # 10-05 那周已出
        ws = schedule.pending_windows(spec(period="weekly"), CFG, state, at("2026-10-27 08:00"))
        self.assertEqual([w["date"] for w in ws], ["2026-10-12", "2026-10-19"])

    def test_monthly_catch_up_after_missed_day(self):
        state = {"covered_until": "2026-09-01T00:00:00+08:00"}  # 8 月已出，10-01 关机
        ws = schedule.pending_windows(spec(period="monthly"), CFG, state, at("2026-10-02 09:00"))
        self.assertEqual([w["date"] for w in ws], ["2026-09-01"])

    def test_evening_rolling_window_has_no_gap(self):
        s = spec(time="21:00")
        first = schedule.pending_windows(s, CFG, {}, at("2026-10-20 21:00"))
        self.assertEqual(first[0]["since"], "2026-10-20T00:00:00+08:00")
        self.assertEqual(first[0]["until"], "2026-10-20T21:00:00+08:00")
        nxt = schedule.pending_windows(s, CFG, {"covered_until": first[0]["until"]}, at("2026-10-21 21:00:30"))
        self.assertEqual(nxt[0]["since"], "2026-10-20T21:00:00+08:00")   # 接上次，不漏 21 点之后的消息
        self.assertEqual(nxt[0]["until"], "2026-10-21T21:00:00+08:00")
        old = schedule.pending_windows(s, CFG, {"covered_until": "2026-10-01T21:00:00+08:00"}, at("2026-10-21 21:00"))
        self.assertEqual(old[0]["since"], "2026-10-19T00:00:00+08:00")    # 最多回溯 max_catchup 天

    def test_summary_labels(self):
        self.assertIn("전날 일간 보고서", schedule._summary(spec()))
        self.assertIn("직전 마감부터 현재까지", schedule._summary(spec(time="20:30")))


class TaskAndPromptTests(unittest.TestCase):
    def test_time_limit_covers_refresh_and_agent(self):
        hours = schedule.time_limit_hours({"refresh": {"timeout_seconds": 1800}, "schedule": {"agent_timeout_seconds": 5400}})
        self.assertGreaterEqual(hours * 3600, 1800 + 5400 + schedule.SAFETY_SECONDS)
        script = schedule.task_script({**spec(), "summary": "x", "time_limit_hours": hours})
        self.assertIn(f"New-TimeSpan -Hours {hours}", script)

    def test_prompt_only_semantic_and_absolute_python(self):
        reports = [{"dir": "C:/r/a", "empty": False}, {"dir": "C:/r/b", "empty": True}]
        prompt = schedule.build_prompt(spec(), {}, run_dir="C:/r", reports=reports, window_label="10-20")
        self.assertIn(str(Path("C:/r/a") / "semantic.json"), prompt)
        self.assertNotIn(str(Path("C:/r/b") / "semantic.json"), prompt)
        self.assertIn(schedule.python_console(), prompt)
        self.assertNotRegex(prompt, r"\brender --run")
        self.assertIn("사용자에게 질문하거나 응답을 기다리지 마세요", prompt)
        repair = schedule.build_prompt(spec(), {}, run_dir="C:/r", reports=reports, errors={"a": ["缺少顶层字段 one_liner"]})
        self.assertIn("缺少顶层字段 one_liner", repair)
        claude = schedule.build_prompt(spec(runner="claude"), {}, run_dir="C:/r", reports=reports)
        self.assertNotIn("validate --run", claude)

    def test_python_console_prefers_python_exe(self):
        with mock.patch.object(schedule.sys, "executable", str(ROOT / "pythonw.exe")), \
                mock.patch.object(Path, "is_file", return_value=True):
            self.assertTrue(schedule.python_console().lower().endswith("python.exe"))

    def test_commands_take_prompt_from_stdin(self):
        with mock.patch("wechat_summary.install.find_codex", return_value="codex.exe"):
            cmd = schedule._agent_command(spec(), {}, Path("C:/out"), Path("a.txt"), Path("s.json"))
        self.assertEqual(cmd[-1], "-")
        if schedule.os.name == "nt":
            self.assertIn('windows.sandbox="unelevated"', cmd)
        claude = schedule._agent_command(spec(runner="claude"), {}, Path("C:/out"), Path("a.txt"), Path("s.json"))
        self.assertNotIn("Bash", " ".join(claude))
        self.assertIn(str(schedule.REPO_ROOT), claude)

        seen = {}

        def fake_run(cmd, **kw):
            seen.update(cmd=cmd, input=kw.get("input"))
            return SimpleNamespace(returncode=0, stdout=b'{"status":"ok","run_dir":"X:/evil","files":[],"message":"m"}', stderr=b"")

        with mock.patch("wechat_summary.install.find_codex", return_value="codex.exe"), \
                mock.patch.object(schedule.subprocess, "run", side_effect=fake_run):
            res = schedule._invoke_agent(spec(), {}, "第一行\n第二行", Path("."), Path("no-such.txt"), Path("s.json"), 60,
                                         lambda m: None)
        self.assertEqual(seen["input"].decode("utf-8"), "第一行\n第二行")
        self.assertNotIn("第一行", " ".join(seen["cmd"]))
        self.assertNotIn("run_dir", res)          # Agent 回传的 run_dir 不被采信
        self.assertEqual(res["status"], "ok")

    def test_agent_errors_do_not_raise(self):
        with mock.patch("wechat_summary.install.find_codex", return_value="codex.exe"), \
                mock.patch.object(schedule.subprocess, "run",
                                  side_effect=schedule.subprocess.TimeoutExpired("codex", 1)):
            res = schedule._invoke_agent(spec(), {}, "p", Path("."), Path("a"), Path("s"), 1, lambda m: None)
        self.assertFalse(res["ok"])


class RunScheduleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = ROOT / "tests" / "_tmp" / ("sched_" + uuid.uuid4().hex[:8])
        cls.tmp.mkdir(parents=True)
        build(cls.tmp / "mirror", "2026-10-19")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.home = self.tmp / uuid.uuid4().hex[:6]
        self.patch = mock.patch.object(schedule, "HOME_DIR", self.home)
        self.patch.start()
        self.cfg = e2e_config(source={"path": str(self.tmp / "mirror")}, output={"root": str(self.home / "out")})

    def tearDown(self):
        self.patch.stop()

    def _register(self, **kw):
        s = spec(**kw)
        schedule.schedules_dir().mkdir(parents=True, exist_ok=True)
        schedule._spec_path(s["name"]).write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
        return s

    def _run(self, now, **kw):
        args = SimpleNamespace(name="t", force=False, dry_run=False, now=at(now))
        args.__dict__.update(kw)
        return schedule.run_schedule(self.cfg, args)

    @staticmethod
    def writer(semantic_for=None):
        """模拟 Agent：按提示词里列出的路径写 semantic.json。"""
        calls = []

        def fake(spec_, config, prompt, *rest):
            calls.append(prompt)
            for target in re.findall(r"-> `([^`]+semantic\.json)`", prompt):
                d = Path(target).parent
                material = json.loads((d / "material.json").read_text(encoding="utf-8"))
                sem = semantic_for(material, len(calls)) if semantic_for else stub_semantic(material, "daily")
                Path(target).write_text(json.dumps(sem, ensure_ascii=False), encoding="utf-8")
            return {"ok": True, "status": "ok", "message": "写好了"}

        fake.calls = calls
        return fake

    def test_complete_then_skip(self):
        self._register()
        fake = self.writer()
        with mock.patch.object(schedule, "_invoke_agent", side_effect=fake):
            res, code = self._run("2026-10-21 09:00")
        self.assertEqual(code, 0, res)
        self.assertEqual(res["status"], "complete")
        self.assertEqual(len(fake.calls), 1)
        self.assertTrue(any(f.endswith("report.md") for f in res["files"]))
        state = json.loads(schedule._side_path("t", "state").read_text(encoding="utf-8"))
        self.assertEqual(state["covered_until"], "2026-10-21T00:00:00+08:00")
        self.assertTrue(schedule._side_path("t", "last").is_file())
        res, code = self._run("2026-10-21 12:00")
        self.assertEqual(res["status"], "skipped")

    def test_repair_round_fixes_errors(self):
        self._register()
        fake = self.writer(lambda m, n: {"version": 1} if n == 1 else stub_semantic(m, "daily"))
        with mock.patch.object(schedule, "_invoke_agent", side_effect=fake):
            res, code = self._run("2026-10-21 09:00")
        self.assertEqual(res["status"], "complete", res)
        self.assertEqual(len(fake.calls), 2)
        self.assertIn("검증에 실패했습니다", fake.calls[1])

    def test_agent_wrote_nothing_degrades_to_stats(self):
        self._register()
        with mock.patch.object(schedule, "_invoke_agent", return_value={"ok": False, "error": "boom"}):
            res, code = self._run("2026-10-21 09:00")
        self.assertEqual(code, schedule.EXIT_PARTIAL, res)
        self.assertEqual(res["status"], "partial")
        self.assertTrue(res["runs"][0]["degraded"])
        self.assertTrue(any(f.endswith("report.md") for f in res["files"]))
        # 降级也算出过，不会每次重跑卡住
        self.assertTrue(schedule._side_path("t", "state").is_file())

    def test_catch_up_runs_each_missed_day(self):
        self._register(runner="stats")
        schedule._write_state("t", {"covered_until": "2026-10-20T00:00:00+08:00"})
        res, code = self._run("2026-10-22 09:00")
        self.assertEqual(code, 0, res)
        self.assertEqual(len(res["runs"]), 2)

    def test_monthly_before_day_skips_without_touching_last(self):
        self._register(period="monthly", monthday=5)
        res, code = self._run("2026-10-03 09:00")
        self.assertEqual(res["status"], "skipped")
        self.assertFalse(schedule._side_path("t", "last").exists())

    def test_crash_is_recorded(self):
        self._register()
        with mock.patch("wechat_summary.prepare.prepare", side_effect=RuntimeError("bad")):
            res, code = self._run("2026-10-21 09:00")
        self.assertEqual(code, schedule.EXIT_FAIL)
        self.assertIn("bad", json.dumps(res, ensure_ascii=False))
        self.assertTrue(schedule._side_path("t", "last").is_file())
        self.assertFalse(schedule._side_path("t", "state").exists())   # 失败的这一期下次重试

    def test_dry_run_uses_real_prompt(self):
        self._register()
        with mock.patch("wechat_summary.install.find_codex", return_value="codex.exe"):
            res, code = self._run("2026-10-21 09:00", dry_run=True)
        self.assertEqual(res["status"], "dry_run")
        self.assertIn("semantic.json 작성만 담당합니다", res["prompt"])
        self.assertEqual(res["command"][-1], "-")


class FinalizeRunTests(unittest.TestCase):
    def test_mixed_empty_and_invalid(self):
        tmp = ROOT / "tests" / "_tmp" / ("fin_" + uuid.uuid4().hex[:8])
        try:
            build(tmp / "mirror", "2026-10-19")
            from wechat_summary.prepare import prepare

            prep = prepare(e2e_config(), chats=[], group_set="demo", period="weekly", date="2026-10-19", since=None,
                           until=None, mode="separate", out_root=str(tmp / "out"), now=None,
                           source_overrides={"source_dir": str(tmp / "mirror")})
            first = Path(prep["reports"][0]["dir"])
            (first / "semantic.json").write_text('{"version": 1}', encoding="utf-8")
            res = finalize_run(prep["run_dir"], fallback_stats=False)
            self.assertFalse(res["ok"])
            self.assertIn(first.name, res["errors"])
            res = finalize_run(prep["run_dir"], fallback_stats=True)
            self.assertIn(first.name, res["degraded"])
            self.assertEqual(len(res["reports"]), len(prep["reports"]))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

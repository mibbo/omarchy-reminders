"""Run with: python3 -m unittest discover tests

Every desktop program is a stand-in that logs its arguments, so no test touches the real desktop."""

import json
import os
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "bin/remind-me"


class RemindMe(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.state = self.home / "state"
        self.log = self.home / "log"
        stubs = self.home / "bin"
        stubs.mkdir()
        for name in ("systemctl", "systemd-run", "omarchy-launch-tui", "claude"):
            (stubs / name).write_text(f'#!/bin/bash\necho "{name} [$PWD] $*" >>"{self.log}"\n')
        # Prints the choice that starts with $PICK, or fails like a closed window. What is typed comes from $TYPE,
        # one line each time; when it runs out, the choice becomes "nothing".
        (stubs / "gum").write_text('#!/bin/bash\n'
            'n=$(cat "$HOME/typed" 2>/dev/null || echo 0)\n'
            'if [[ $1 == input ]]; then echo "$((++n))" >"$HOME/typed"; sed -n "${n}p" <<<"$TYPE"; exit; fi\n'
            '[[ -n $TYPE && $n -gt $(wc -l <<<"$TYPE") ]] && exit 1\nfor a; do [[ $a == "$PICK"* ]] && echo "$a" && exit; done; exit 1\n')
        for stub in stubs.iterdir():
            stub.chmod(0o755)
        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "PATH": f"{stubs}:/usr/bin",
            "REMIND_ME_STATE": str(self.state),
            "REMIND_ME_BOOT_ID": "boot-1",
            "REMIND_ME_PAUSE": "0.01",
            "XDG_RUNTIME_DIR": str(self.home),
        }
        self.env.pop("CLAUDE_CONFIG_DIR", None)

    def run_tool(self, *args, ok=True, **env):
        result = subprocess.run(
            [TOOL, *args], env={**self.env, **env}, cwd=self.home, capture_output=True, text=True, input="from stdin"
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result.stdout + result.stderr

    def calls(self, name):
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        return [line for line in lines if line.startswith(name + " ")]

    def reminders(self, **env):
        return json.loads(self.run_tool("list", "--json", **env))["reminders"]

    def make_due(self, rid):
        path = self.state / f"{rid}.json"
        data = json.loads(path.read_text())
        data["at"] = (datetime.now().astimezone() - timedelta(minutes=5)).isoformat()
        if data["every"]:
            data["series"] = data["at"]
        path.write_text(json.dumps(data))

    def assert_a_week_after(self, start):
        # Same time on the clock a week later, also when the clocks change in between.
        expected = datetime.fromisoformat(start).replace(tzinfo=None, microsecond=0) + timedelta(days=7)
        self.assertEqual(datetime.fromisoformat(self.reminders()[0]["at"]).replace(tzinfo=None), expected)

    def test_boot_reminder_opens_only_after_a_reboot(self):
        self.run_tool("add", "Lid test", "--boot", "--text", "-")
        self.assertEqual(self.reminders()[0]["text"], "from stdin")
        self.run_tool("boot")
        self.assertEqual(self.calls("omarchy-launch-tui"), [])
        self.run_tool("boot", REMIND_ME_BOOT_ID="boot-2")
        self.assertIn("window lid-test", self.calls("omarchy-launch-tui")[0])

    def test_time_reminder_sets_a_timer_again_after_boot(self):
        self.run_tool("add", "Call", "--at", "tomorrow 9:00")
        self.run_tool("boot", REMIND_ME_BOOT_ID="boot-2")
        timers = self.calls("systemd-run")
        self.assertEqual(len(timers), 2)
        self.assertIn("09:00:00", timers[1])
        self.assertEqual(self.calls("omarchy-launch-tui"), [])

    def test_missed_time_opens_at_boot(self):
        self.run_tool("add", "Call", "--at", "1 hour")
        self.make_due("call")
        self.assertTrue(self.reminders()[0]["due"])
        self.run_tool("boot")
        self.assertEqual(len(self.calls("omarchy-launch-tui")), 1)

    def test_closing_the_window_keeps_it(self):
        self.run_tool("add", "Lid test", "--boot")
        before = self.reminders()
        self.run_tool("window", "lid-test", PICK="nothing")
        self.assertEqual(self.reminders(), before)

    def test_after_the_next_reboot_waits_for_another_one(self):
        self.run_tool("add", "Lid test", "--boot")
        self.run_tool("window", "lid-test", PICK="After", REMIND_ME_BOOT_ID="boot-2")
        self.assertFalse(self.reminders(REMIND_ME_BOOT_ID="boot-2")[0]["due"])
        self.assertTrue(self.reminders(REMIND_ME_BOOT_ID="boot-3")[0]["due"])

    def test_in_an_hour_and_tomorrow(self):
        self.run_tool("add", "Call", "--at", "1 minute")
        for pick, hours in (("In an hour", 1), ("Tomorrow", 24)):
            self.make_due("call")
            self.run_tool("window", "call", PICK=pick)
            left = datetime.fromisoformat(self.reminders()[0]["at"]) - datetime.now().astimezone()
            self.assertAlmostEqual(left.total_seconds() / 3600, hours, delta=1.1 if hours == 24 else 0.05)

    def test_a_closed_one_comes_back_the_next_day_and_stays_due(self):
        self.run_tool("add", "Call", "--at", "1 hour")
        self.make_due("call")
        self.run_tool("window", "call", PICK="nothing")
        due = datetime.fromisoformat(self.reminders()[0]["at"])
        tomorrow = datetime.now() + timedelta(days=1)
        self.assertIn(f"--on-calendar={tomorrow:%Y-%m-%d} {due:%H:%M:%S}", self.calls("systemd-run")[-1])
        self.assertTrue(self.reminders()[0]["due"])

    def test_opening_one_early_or_a_reboot_one_sets_no_timer(self):
        self.run_tool("add", "Call", "--at", "1 hour")
        self.run_tool("add", "Lid test", "--boot")
        timers = self.calls("systemd-run")
        self.run_tool("window", "call", PICK="nothing")
        self.run_tool("window", "lid-test", PICK="nothing", REMIND_ME_BOOT_ID="boot-2")
        self.assertEqual(self.calls("systemd-run"), timers)

    def test_each_time_has_its_own_timer_name(self):
        # systemd refuses a second timer with the name of the one that opened the window.
        self.run_tool("add", "Call", "--at", "3 hours")
        self.make_due("call")
        self.run_tool("window", "call", PICK="In an hour")
        names = [word for call in self.calls("systemd-run") for word in call.split() if word.startswith("--unit=")]
        self.assertEqual(len(names), 3)
        self.assertEqual(len(set(names)), 3)

    def test_another_time(self):
        self.run_tool("add", "Call", "--at", "tomorrow 9:30")
        path = self.state / "call.json"
        before = path.read_text()
        tomorrow, later = (f"{datetime.now() + timedelta(days=n):%Y-%m-%d}" for n in (1, 5))
        for typed, expected in (
            ("tomorrow", f"{tomorrow}T09:30"),
            ("5 days", f"{later}T09:30"),
            ("2099-01-15", "2099-01-15T09:30"),
            ("tomorrow 18:15", f"{tomorrow}T18:15"),
            ("2099-01-15 6pm", "2099-01-15T18:00"),
            ("2099-01-15 12am", "2099-01-15T00:00"),
        ):
            with self.subTest(typed):
                path.write_text(before)
                (self.home / "typed").unlink(missing_ok=True)
                self.run_tool("window", "call", PICK="Another", TYPE=typed)
                self.assertEqual(self.reminders()[0]["at"][:16], expected)

    def test_another_time_asks_again_and_can_be_left(self):
        self.run_tool("add", "Lid test", "--boot")
        self.run_tool("window", "lid-test", PICK="Another", TYPE="whenever\nyesterday")
        self.assertIsNone(self.reminders()[0]["at"])
        (self.home / "typed").unlink()
        self.run_tool("window", "lid-test", PICK="Another", TYPE="whenever\n2099-01-15")
        self.assertEqual(self.reminders()[0]["at"][:16], "2099-01-15T09:00")
        self.assertIsNone(self.reminders()[0]["after_boot"])

    def test_done_and_drop_remove_it(self):
        for pick in ("Done", "Drop"):
            self.run_tool("add", "Call", "--at", "1 hour")
            self.run_tool("window", "call", PICK=pick)
            self.assertEqual(self.reminders(), [])

    def test_repeating_moves_on_when_done_and_goes_when_dropped(self):
        self.run_tool("add", "Clean", "--at", "1 hour", "--every", "1 week")
        self.make_due("clean")
        due = self.reminders()[0]["series"]
        self.run_tool("done", "clean")
        self.assert_a_week_after(due)
        self.run_tool("drop", "clean")
        self.assertEqual(self.reminders(), [])

    def test_snoozing_a_repeating_one_keeps_its_rhythm(self):
        self.run_tool("add", "Clean", "--at", "1 hour", "--every", "1 week")
        self.make_due("clean")
        series = self.reminders()[0]["series"]
        self.run_tool("window", "clean", PICK="Tomorrow")
        self.assertEqual(self.reminders()[0]["series"], series)
        self.run_tool("done", "clean")
        self.assert_a_week_after(series)

    def test_done_continues_the_claude_session_or_starts_a_fresh_one(self):
        work = self.home / "work"
        work.mkdir()
        add = ("add", "Check", "--boot", "--claude", "--look at it", "--session", "abc", "--dir", "work")
        self.run_tool(*add[:3], "--claude=--look at it", *add[5:])
        self.run_tool("window", "check", PICK="Done, open Claude")
        self.assertEqual(self.calls("claude")[-1], f"claude [{work}] -- --look at it")
        (self.home / ".claude/projects/p").mkdir(parents=True)
        (self.home / ".claude/projects/p/abc.jsonl").touch()
        self.run_tool(*add[:3], "--claude=--look at it", *add[5:])
        self.run_tool("window", "check", PICK="Done, open Claude")
        self.assertEqual(self.calls("claude")[-1], f"claude [{work}] --resume abc -- --look at it")
        self.assertEqual(self.reminders(), [])

    def test_done_runs_a_command(self):
        self.run_tool("add", "Check", "--boot", "--run", "echo ran >out", "--done", "I did it")
        self.run_tool("window", "check", PICK="I did it")
        self.assertEqual((self.home / "out").read_text(), "ran\n")

    def test_same_title_gets_its_own_id(self):
        self.run_tool("add", "Call", "--boot")
        self.run_tool("add", "Call", "--boot")
        self.assertEqual({r["id"] for r in self.reminders()}, {"call", "call-2"})

    def test_refusals(self):
        self.run_tool("add", "Call", ok=False)
        self.run_tool("add", "Call", "--at", "yesterday", ok=False)
        self.run_tool("add", "Call", "--at", "whenever", ok=False)
        self.run_tool("add", "Call", "--boot", "--every", "1 week", ok=False)
        self.run_tool("add", "Call", "--at", "1 hour", "--every", "0 days", ok=False)
        self.run_tool("drop", "../x", ok=False)
        self.run_tool("done", "missing", ok=False)
        self.assertEqual(self.reminders(), [])

    def test_a_broken_file_does_not_stop_the_others(self):
        self.run_tool("add", "Call", "--boot")
        (self.state / "bad.json").write_text("{")
        self.run_tool("boot", REMIND_ME_BOOT_ID="boot-2")
        self.assertEqual(len(self.calls("omarchy-launch-tui")), 1)


if __name__ == "__main__":
    unittest.main()

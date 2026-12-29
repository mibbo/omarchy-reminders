# omarchy-reminders

Reminders for an [Omarchy](https://omarchy.org) desktop that open a window with what to do, and stay until you
have done it. They survive a reboot, and one can be about the reboot itself: "test this first thing after I
restart".

Omarchy's own `omarchy reminder 15 "Check the oven"` is better for the next few minutes. It counts minutes,
shows a popup and forgets everything on a reboot.

## Kinds

| When | How |
|---|---|
| After the next reboot | `remind-me add "Test the lid" --boot` |
| At a time | `remind-me add "Call the bank" --at "tomorrow 9:00"` |
| Again and again | `remind-me add "Clean the keyboard" --at "sunday 12:00" --every "1 month"` |

`--text` adds the steps to follow. The Done choice can also continue the work:

| After Done | How |
|---|---|
| Claude opens with a prompt | `--claude "I did the test, check the logs"`, and `--session <id>` to continue that conversation |
| A command runs in the window | `--run "omarchy update"` |

The window offers to remind you again later, at another time that you type ("friday", "tomorrow 18:00"), to
finish, or to drop the reminder. Closing it keeps the reminder: it comes back the next day at the same time, and
after a reboot. One about a reboot waits for the next reboot. A time that passed while the laptop slept opens on
waking, and one that passed while it was off opens after the boot.

```sh
remind-me list          # what is active; --json for other programs
remind-me open <id>     # open its window now
remind-me done <id>     # finished; a repeating one moves to its next time
remind-me drop <id>     # delete it
```

In Claude Code, just ask: "remind me about this after I reboot". The `remind-me` skill writes the steps and the
prompt that brings the conversation back.

## Install

```sh
git clone git@github.com:mibbo/omarchy-reminders.git ~/sync/git/omarchy-reminders
~/sync/git/omarchy-reminders/scripts/install
```

This links the command to `~/.local/bin`, a hook to `~/.config/omarchy/hooks/post-boot.d` and the skill to
`~/.claude/skills`. No sudo. `scripts/uninstall` removes the links and keeps the reminders.

## How it works

Each reminder is a JSON file in `~/.local/state/omarchy-reminders/`. The post-boot hook opens what is due and
sets a systemd user timer for each reminder with a time. Nothing runs in between. A window
that opens for a due reminder sets the timer for the next day at once, so it comes back however the window ends.

Other programs should read `remind-me list --json`, which adds `due` and a readable `when` to each reminder. The
top-level `format` number changes if a field changes meaning or goes away.

## Tests

```sh
python3 -m unittest discover tests
```

## License

MIT

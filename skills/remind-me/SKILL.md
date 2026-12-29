---
name: remind-me
description: Reminders that survive a reboot and stay until done. Use when the user wants to be reminded after the next reboot, on a date, or repeatedly, or wants to see or drop such reminders. For "in 15 minutes", use `omarchy reminder`.
---

# Reminders

`remind-me` opens a window with what to do, after the next reboot or at a time. Closing the window keeps the
reminder, and it comes back the next day (one about a reboot: after the next one). Options:
`remind-me add --help`.

```sh
remind-me add "Lid and fingerprint test" --boot --text - --done "I did the test" \
  --claude "I did the lid test. Check the logs: did it sleep each time? Note the result in the lid entry in TWEAKS.md." --session "$CLAUDE_CODE_SESSION_ID" <<'TEXT'
Do this before you open Claude.

1. Unplug the charger and wait 15 seconds.
2. Close the lid for 2 minutes, open it, unlock with your finger.
TEXT
```

- **Write the text for someone who has forgotten this conversation:** what to do, in order, and what to look
  for. Keep lines under 75 characters.
- **`--claude`** when you have to check or continue something once it is done. Write the prompt as the user
  would say it, with what you must do next and **where the result goes**: the exact file, ticket or ledger entry
  to update. `--session` brings this conversation back; leave it out when the prompt is enough on its own.
- **`--dir`** is the folder that session was started in, or Claude can't find it. The default is the current one.
- **A repeating reminder** needs `--at` for its first time and `--every "1 week"`. Done moves it on, drop ends it.

Afterwards run `remind-me list` and tell the user when it opens. A reminder is not a tweak: leave it out of the
tweaks ledger.

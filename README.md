# grok-weekly-widget

A tiny Conky-style desktop widget that shows your Grok weekly usage, with
optional companion cards for Claude Code usage and Antigravity's Gemini
(Neon) session and weekly usage stacked right above it, plus a Grok Bot fleet
card that sits beside the Grok card: no title bar, pinned above the
taskbar, under everything else.

<!-- Add a screenshot: save it as screenshot.png in the repo root and uncomment the line below -->
<!-- ![Grok, Claude and Neon usage widgets](screenshot.png) -->

## What it does

- Reads your Grok CLI login (`~/.grok/auth.json`) and queries the same
  billing endpoint the CLI's `/usage` view uses
- Shows percent used plus the reset date, with a color bar
  (green → amber → red)
- **Claude usage (new):** `claude-usage-widget` reads your Claude Code login
  (`~/.claude/.credentials.json`) and shows both the 5-hour session window
  and the 7-day window, each with its own bar and reset time. It finds the
  Grok window and sits directly above it, same width and right edge, so
  the two read as one column.
- **Neon usage (new):** `neon-usage-widget` shows the Antigravity CLI's
  Gemini **5-hour session** quota (the bucket shared by Gemini 4 Neon and
  the other Gemini models) and, below it, the Gemini **weekly** quota,
  each with its own bar and reset time. It asks `agy`
  itself, via its read-only `/usage` command, and stacks directly above
  the Claude card (or above the Grok card if Claude isn't running).
- **Grok Bot fleet usage (new):** `grokbot-usage-widget` shows the weekly
  usage of a Grok Bot fleet, which is a separate pool from Grok CLI usage.
  There is no CLI and no public API for that number, so the card never
  touches the desktop app's credential store or its private API. Instead,
  something in the fleet publishes a tiny summary file (the keys
  `percent_used`, `captured_at` and `next_reset`), a pull step copies it to
  `~/grokbot-fleet/fleet-usage.json`, and the card displays it. The card
  also reads the Grok Bot desktop app's own plaintext usage cache when
  one exists, and shows whichever reading is newer. A reading older than
  a day keeps its percent but asks for a refresh. `grokbot-fleet-pull.py`
  is a reference pull step that fetches the file from Google Drive by
  file ID; any transport that lands the JSON in place works.
- Refreshes every 10 minutes; retries quickly on failure (and backs off
  on rate limits)
- `--once` prints the usage text and exits (handy for scripts)

## The look

The slim Grok card, the Claude card, the Neon card and the Grok Bot card share one design: a
dark, slightly translucent card with a hairline border, a small colored dot
and all-caps title (blue for Grok, orange for Claude, violet for Neon, a second blue for Grok Bot), a
"last updated" time in the corner, and thin rounded bars. Errors show inline in a soft red
in place of the bars. Nunito Sans is used if installed, otherwise
DejaVu Sans or your default font.

## Variants

| File | For |
|---|---|
| `grok-weekly-widget` | Full version. KDE/KWin aware: pins itself via KWin scripting, positions above the taskbar using EWMH struts, and auto-refreshes an expired OIDC token. |
| `grok-weekly-widget-pi` | Slim version, with the new look. Generic EWMH window hints, no KWin scripting. Auto-refreshes an expired token under the same lock the Grok CLI uses. Tested on Raspberry Pi OS. |
| `claude-usage-widget` | Claude Code usage card. Same generic EWMH approach and look as the slim version; stacks above whichever Grok widget is running (or reserves its spot if none is). |
| `neon-usage-widget` | Antigravity Gemini (Neon) session + weekly card. Same look and EWMH approach; stacks above the Claude card, else above the Grok card, else reserves both their spots. |
| `grokbot-usage-widget` | Grok Bot fleet weekly card. Same look and EWMH approach; sits left of the Grok card, bottoms aligned. Reads a published summary file and the desktop app's plaintext usage cache, never its credential store. |
| `grokbot-fleet-pull.py` | Reference pull step for the Grok Bot card: downloads the summary JSON from Google Drive by file ID, validates it, and replaces the local copy atomically. |

Pick the Grok variant that matches your setup, and add the Claude card if
you use Claude Code, the Neon card if you use the Antigravity CLI, and
the Grok Bot card if you run a Grok Bot fleet. All are single Python files with no dependencies
beyond the standard library and Tkinter.

## Requirements

- Python 3 (standard library only — no pip packages)
- Tkinter (`python3-tk` on Debian/Raspberry Pi OS, usually bundled elsewhere)
- Grok CLI installed and signed in (`grok` login)
- For the Claude card: Claude Code installed and signed in with a
  Claude.ai account (`claude` login)
- For the Neon card: the Antigravity CLI (`agy`) installed and signed in
  with a Google account that has Antigravity quota. The widget looks for
  `agy` on `PATH`, then in `~/.local/bin`; set `NEON_AGY_BIN` to point
  elsewhere (if set, it is used as-is, with no fallback, and a bad path
  is reported on the card).
- For the Grok Bot card: something in the fleet that publishes the
  three-field summary JSON on a schedule, plus a pull step (a cron job
  running `grokbot-fleet-pull.py`, or any equivalent). No Grok Bot login
  is needed on the machine that shows the card.
- X11 or XWayland. The full variant targets KDE/KWin; the slim variant,
  the Claude card, the Neon card and the Grok Bot card work on any
  EWMH-compliant window manager.

## Install

```sh
cp grok-weekly-widget ~/.local/bin/
chmod +x ~/.local/bin/grok-weekly-widget
cp grok-weekly-widget.desktop ~/.config/autostart/
```

Using the slim variant? Install it under the same name:
`cp grok-weekly-widget-pi ~/.local/bin/grok-weekly-widget`.

For the Claude card:

```sh
cp claude-usage-widget ~/.local/bin/
chmod +x ~/.local/bin/claude-usage-widget
cp claude-usage-widget.desktop ~/.config/autostart/
```

For the Neon card:

```sh
cp neon-usage-widget ~/.local/bin/
chmod +x ~/.local/bin/neon-usage-widget
cp neon-usage-widget.desktop ~/.config/autostart/
```

Check it first with `neon-usage-widget --once`, which should print
something like `Neon 14% — session 12:35pm | weekly 4.2% — Dec 8` (just
`Neon 14% — session 12:35pm` when `agy` reports no weekly bucket). Set
`NEON_DEBUG=1` to see why a refresh failed.

For the Grok Bot card:

```sh
cp grokbot-usage-widget ~/.local/bin/
chmod +x ~/.local/bin/grokbot-usage-widget
cp grokbot-usage-widget.desktop ~/.config/autostart/
mkdir -p ~/grokbot-fleet
cp grokbot-fleet-pull.py ~/grokbot-fleet/pull.py
echo YOUR_FILE_ID > ~/grokbot-fleet/drive-file-id
```

The file ID is the bare ID from the Drive file's link, and the file must
be shared as "anyone with the link" for the download to work. Run the
pull once by hand, then check the card:

```sh
python3 ~/grokbot-fleet/pull.py
grokbot-usage-widget --once
```

Then add a cron entry that runs the pull every 10 minutes:
`*/10 * * * * /usr/bin/python3 $HOME/grokbot-fleet/pull.py`.


To run the unit tests (stdlib only, no display needed):
`python3 -B -m unittest -v test_neon_usage_widget`.

Log out and back in, or just run `grok-weekly-widget` (and
`claude-usage-widget` / `neon-usage-widget` / `grokbot-usage-widget`)
to try it now. The Neon
entry waits a few seconds longer at login so the Claude card is placed
first; every card re-checks its position every 15 seconds anyway. On KDE, the optional
[KWin window rule](kwin-window-rule.md) makes KWin enforce the widget
behavior persistently.

## Security notes

- The Grok Bot card reads no credentials at all. Its inputs are a
  published summary file containing three values (a percent and two
  timestamps) and the desktop app's
  plaintext usage cache. It never decrypts the app's credential store,
  never calls its private API, and never refreshes a token.
- Your tokens never leave their login files (`~/.grok/auth.json`,
  `~/.claude/.credentials.json`, both mode `0600`). The widgets read
  them at runtime and never log or print them.
- The Neon card never touches Antigravity's login at all: it runs
  `agy -p /usage --output-format json --log-file /dev/null` (no shell,
  fixed arguments, no stdin) and parses the JSON. `agy` loads and
  refreshes its own keyring session. `/usage` is a read-only command and
  doesn't call a model, so checking costs no quota. `ANTIGRAVITY_*`
  variables are stripped from its environment so it never attaches to a
  running `agy` session.
- HTTP redirects are refused outright on the authenticated widgets, so
  a bearer token can't leak to a redirected host. The Grok Bot pull step
  is the one exception: it follows Google Drive's download redirect, and
  it sends no token.
- Token refreshes are done under the same lock the matching CLI uses (so
  a one-time refresh token is never spent twice) and written back
  atomically with `0600` permissions.
- The only network destinations are Grok's own API and auth endpoints,
  and Anthropic's (`api.anthropic.com`, `platform.claude.com`) for the
  Claude card. The Neon card makes no network requests itself; `agy`
  talks to Google as it normally does. The Grok Bot card makes no network
  requests itself either; its pull step downloads from `drive.google.com`.

## Caveat

This uses xAI's unofficial billing endpoint
(`cli-chat-proxy.grok.com/v1/billing`), and the Claude card uses the
undocumented usage endpoint Claude Code's `/usage` view calls
(`api.anthropic.com/api/oauth/usage`). If either changes, that widget
breaks until updated. Neither costs any usage itself — it's just a
handful of HTTPS requests.

The Neon card relies on the JSON shape of `agy -p /usage`, which is a
documented print-mode feature but not a stable API. It shows **only**
the Gemini group's 5-hour bucket (`gemini-5h`, the Session row) and the
Gemini group's weekly bucket (`gemini-weekly`, the Weekly row):

- The "Claude and GPT models" group (`3p-5h`, `3p-weekly`, anything
  named Claude/GPT/Anthropic/OpenAI) is never shown and never used as a
  fallback, even if it's the only group reported. Its buckets read 100%
  when unused, which would look like a real meter.
- No bucket stands in for another. Each row is drawn only from its own
  bucket, and a bucket whose `window` doesn't match (say `gemini-5h`
  marked weekly) is ignored.
- If the Gemini 5-hour bucket is missing, the card says so inline
  instead of drawing a bar, even if a weekly bucket is present. The
  Weekly row never appears without the Session row.
- If the weekly bucket is missing or malformed, the Weekly row is simply
  left out and the card looks exactly like the session-only card.

Both windows are shared by all Gemini models in Antigravity, not just
Neon. Each refresh starts a short-lived `agy` process (about 2 seconds).
A window that hasn't started shows "not started".

## License

MIT — see [LICENSE](LICENSE).

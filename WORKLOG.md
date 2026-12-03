# WORKLOG — grok-weekly-widget

Shared log for Claude sessions on **infinity** (desktop) and **forge** (ThinkPad). Read before starting work; append an entry before finishing. Newest entries at the bottom.

---

## 2026-10-16 08:53 EDT — infinity

**What this project is:** Small borderless desktop widgets showing usage quotas: `grok-weekly-widget` (full, KDE/KWin-aware), `grok-weekly-widget-pi` (slim, generic EWMH, tested on Raspberry Pi OS), and `claude-usage-widget` (Claude Code 5-hour/7-day usage card that stacks above the Grok widget). Includes .desktop autostart entries and a KWin window-rule guide.

**What I did:** Created this WORKLOG.md as part of the cross-machine setup. No code changes.

**Why:** Shared memory for Claude on both machines under the worklog protocol in ~/.claude/CLAUDE.md (synced via claudedot → Cyber-Oak/claude-sync).

**Current state (as found):** Freshly cloned to ~/Projects/grok-weekly-widget today; clean on `main`, in sync with origin; 8 commits. Latest: rename CUn() → split_scopes(). Not installed or run on infinity.

**Cross-machine setup today:** Repo syncs via GitHub. ~/Workbench syncs via Syncthing. Claude config via claude-sync; history via ccsync (being set up).

**Loose ends / next steps:** The widgets read local CLI login files; never commit credentials or sample auth files. Omarchy uses Hyprland, not KWin — the KWin-specific variant/positioning would need adapting if run on infinity or forge.

---

## 2026-11-30 14:56 EST — Raspberry Pi

**What I did:** Added `neon-usage-widget` and `neon-usage-widget.desktop` on branch `neon-tracker`: a Gemini (Neon) usage card for the Antigravity CLI (`agy`), in the same look as the Claude card (translucent dark card, violet dot + NEON title, last-updated time, thin rounded bar, inline errors, `--once`, single-instance lock, EWMH stacking, stdlib + Tkinter only). README documents the card, install, security notes and caveats.

**Data source:** `agy -p /usage --output-format json --log-file /dev/null`, the CLI's read-only print-mode `/usage` command (no model call, no quota cost, ~2 s). The widget never reads Antigravity's tokens; `agy` loads its own keyring session. `--log-file /dev/null` stops each check leaving a new CLI log behind. Also found: agy's in-process language server answers `RetrieveUserQuotaSummary` on a random loopback port, but it needs a per-session CSRF token that only agy's child processes get, so it's not usable from autostart.

**Quota rules (enforced in code):** Only the Gemini group's 5-hour bucket (`gemini-5h`) is shown. The "Claude and GPT models" group (`3p-*` buckets) is always excluded and never used as a fallback (it reads 100% when unused, which looked like a fake meter on another machine). Weekly buckets are never shown. If `gemini-5h` is missing, the card says so inline and draws no bar. Note: agy currently also reports a `gemini-weekly` bucket for this account; per the brief it is deliberately not displayed.

**Stacking:** Finds the `Claude usage` window (else `Grok usage`) by `_NET_WM_NAME` and sits directly above it, same 261 px width and right edge, 6 px gap. With neither running, it reserves both slots above the taskbar. Autostart waits 8 s (Claude waits 5 s), and it re-checks every 15 s.

**Tests:** `py_compile` OK; `--once` prints live data (e.g. `Neon 5.6% — session 7:40pm`); synthetic payloads confirm Claude/GPT-only, weekly-only and malformed data never produce a meter; brief on-screen run placed the card directly above the Claude card. One early GUI refresh returned "usage unavailable" once and then succeeded on every later run; `NEON_DEBUG=1` prints the reason to stderr if it recurs.

**Loose ends / next steps:** Not installed yet (no copy to `~/.local/bin` or autostart). Merge `neon-tracker` into `main` after review. The `/usage` JSON shape is a CLI feature, not a stable API.

---

## 2026-12-01 07:37 EST — Raspberry Pi

**What I did:** Review fix pass on `neon-usage-widget` (branch `neon-tracker`), from two independent reviews (no critical/high findings).

- `agy` output parsing: tries plain `json.loads`, then `raw_decode` over up to 64 `{` positions, preferring an object with `status`/`command`. Survives text or stray `{` before or after the JSON.
- Failure classification: signed-out now needs a specific phrase ("not logged in", "unauthenticated", "login required", ...); a login URL or failed refresh stays a 60 s retry. `429` only counts with HTTP/status/code context, not as a port, PID or timestamp.
- `agy` runs in its own session/process group; on timeout the whole group is killed and pipes are drained. `FileNotFoundError` means not installed; other `OSError`s show "usage unavailable".
- `NEON_AGY_BIN`, if set, is used as-is (no silent `PATH` fallback); a bad value shows "NEON_AGY_BIN is not an executable file".
- `null` snake_case keys no longer hide camelCase values (`0.0` still valid). `gemini-5h` is rejected if it carries an explicit non-5h `window`.
- Card shows "loading…" (no meter chrome) until the first real sample. A rate-limited refresh keeps the last reading and its time ("7:37am · retrying").
- `SIGNED_OUT_RETRY_MS` renamed `SLOW_RETRY_MS`. `_NET_CLIENT_LIST` read limit 256 → 1024.
- `.desktop` `Exec` now XDG-valid: `sh -c "sleep 8; exec ~/.local/bin/neon-usage-widget"`. Passes `desktop-file-validate` and launches via `gio launch`. `claude-usage-widget.desktop` still uses the single-quote form (fails validation, works here); not touched.
- README: "The look" and EWMH requirement lines now include the Neon card; documents `NEON_AGY_BIN` behavior.

**Tests:** `py_compile` OK; 44 synthetic checks pass (wrapped JSON, prefix `{`, login-URL text, port/PID/timestamp 429, null+camelCase, weekly-window `gemini-5h`, 3p never used, bad override, process-group kill on timeout); live `--once` prints `Neon 1.1% — session 12:35pm`; on-screen run shows loading then data, 6 px above the Claude card both times.

**Loose ends / next steps:** Autostart with the new `Exec` not yet tested through a real login (lxsession); still not installed to `~/.local/bin`. Consider giving `claude-usage-widget.desktop` the same XDG-valid `Exec`.

---

## 2026-12-01 08:11 EST — Raspberry Pi

**What I did:** Added the Gemini weekly bucket to `neon-usage-widget` (branch `neon-weekly`), per the owner's rule change: the card now shows a `Weekly` row under `Session` when `agy` reports a valid `gemini-weekly` bucket.

- Same row format as Session (percent used from `remaining_fraction`, color thresholds, thin bar, reset from the bucket's own `reset_time`/`resetTime`, "not started" for epoch/missing), `ROW_GAP` (8 px) between rows as in the Claude card.
- Shared `_is_bucket()` validation for both rows: excluded prefixes/words, Gemini group only, explicit `window` must match (`5h` / `weekly`), and neither canonical id ever matches the other's row. `null` snake_case still falls back to camelCase.
- `extract_weekly()` never raises: missing or malformed weekly just omits the row; the Session row is unaffected. Weekly-only and 3p-only payloads still give the inline "Gemini session quota not reported" with no meter.
- Rate-limited refresh keeps whichever rows the last good sample showed (Weekly only if that sample had real weekly data).
- `--once`: `Neon 14% — session 12:35pm | weekly 4.2% — Dec 8`; unchanged single-reading format when there's no weekly bucket.
- Added `test_neon_usage_widget.py` (stdlib `unittest`, no display needed) covering the existing parsing/classification/override/timeout logic plus the weekly cases. README and module docstring updated; the Claude/GPT exclusion and no-fallback rules are unchanged.

**Tests:** `py_compile` OK; 63 unit tests pass; live `--once` printed both readings.

**Loose ends / next steps:** Not installed, running widget not restarted, not merged or pushed. On-screen check of the two-row card still to do after install.

## 2026-12-03 — Grok Bot fleet card

**What I did:** Added `grokbot-usage-widget`, a fourth card showing Grok Bot fleet weekly usage, plus `grokbot-fleet-pull.py`, a reference pull step, and README coverage.

- No CLI or public API exists for fleet usage, and the desktop app private API was rejected as a data source (credential store decryption, an anti-abuse header to imitate, and a token lifecycle that strands a read-only card). The card merges two safe sources, newest reading wins: a three-field summary JSON published by the fleet itself, and the desktop app plaintext usage cache.
- Same look and EWMH approach as the other cards; sits left of the Grok card, bottoms aligned, and re-checks its position every 15 seconds.
- Readings older than 24 hours keep the percent and show an "open Grok Bot to refresh" prompt.
- The pull step validates the download (finite numeric percent, parseable timestamps) before atomically replacing the local copy, and reads the Drive file ID from a local config file, so no identifiers live in the code.

**Tests:** `py_compile` OK; `--once` verified against a live app cache reading and a published file; the card ran through a full publish, pull, display cycle on the desktop. Pre-publication review by Neon caught validation, placement, and README issues; all fixed before pushing.

**Loose ends / next steps:** A screenshot of the four-card column would suit the README screenshot placeholder.

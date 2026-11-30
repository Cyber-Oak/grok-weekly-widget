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

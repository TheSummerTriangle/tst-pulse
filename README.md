# TST Pulse

TST Pulse monitors the Codex, Claude Code and OpenCode Go subscriptions in use at TST Research. The Qt Quick desktop dashboard and Rich terminal dashboard share a user-local cache.

## Install

Run `./install.sh` on Linux with Python 3.10 or later. The installer uses a user-local virtual environment, reuses compatible system packages where available and installs missing dependencies without root. Launch **TST Pulse** from the KDE application menu or run `~/.local/bin/tst-pulse`. Add `~/.local/bin` to your shell PATH if needed.

Run `./uninstall.sh` or the installed `~/.local/share/tst-pulse/uninstall.sh` after closing the app. Add `--purge` to remove the dashboard's settings and cache.

| Command | Behavior |
| --- | --- |
| `tst-pulse` | Launch the desktop dashboard |
| `tst-pulse --tui` | Terminal dashboard. Press `r` to refresh or `q` to exit |
| `tst-pulse --once` | Print a single terminal snapshot |
| `tst-pulse --json` | Print a normalized snapshot with UTC timestamps and nulls for missing fields |
| `tst-pulse --refresh` | Request a refresh and print the snapshot. Also works with `--json` and `--tui` |
| `tst-pulse --doctor` | Report local executable paths, versions, connection codes and sanitized diagnostics |
| `tst-pulse --demo` | Show explicitly labeled sample data. Combine with `--tui`, `--once` or `--json` |

Desktop shortcuts are Ctrl+R to refresh, Ctrl+, for settings and Ctrl+Q to quit. The close button hides the window when a tray is available. Use **Pin** to keep the window above others. The default monthly prices are USD 20, 20 and 10. The app uses XWayland on KDE when available so it can restore absolute window position. With native Wayland, window placement follows the compositor.

## Provider setup

- **Codex** uses `codex app-server` over standard input and output. It selects first-party OpenAI routing for its own subprocess and verifies a ChatGPT account using `account/read` before reading `account/rateLimits/read`. Run `codex login status` or the CLI's `/status` to check your account. [App-server protocol](https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md)
- **Claude Code** checks `claude auth status` and invokes the built-in `/usage` in a bounded terminal session with customizations disabled. This requires a CLI with `--safe-mode`, a Claude subscription login and a working directory already trusted in Claude Code. If the default home directory prompts for trust, set `"claude_cwd": "/absolute/path/to/a/trusted-folder"` in the settings file. A trust prompt aborts the read. Claude supplies reset times to the precision shown in its UI and sometimes omits the reset for an inactive five-hour window. [Claude Code CLI commands](https://code.claude.com/docs/en/commands)
- **OpenCode Go** sends the local Go key to the documented HTTPS usage endpoint. It uses the existing `opencode-go` API entry in OpenCode's XDG data directory or the `OPENCODE_GO_API_KEY` environment variable if supplied. To configure an existing subscription, use OpenCode's provider connection flow. [Go usage endpoint](https://opencode.ai/docs/console/go/#usage)

The settings file is `${XDG_CONFIG_HOME:-~/.config}/tst-pulse/config.json`. It can also contain absolute `codex_executable`, `claude_executable` or `opencode_executable` overrides for CLI discovery. Missing CLIs are searched on PATH, then in common user-local and NVM locations. Restart TST Pulse after editing the settings file. Store subscription keys only in their existing credential store or supply them through the process environment.

## Refresh and storage

TST Pulse checks each provider independently every five minutes. Manual refresh has a 30-second cooldown and honors active backoff. Failures retry at increasing intervals up to an hour or at the server's later Retry-After time. Valid data becomes stale after a failed read, after the reported reset passes, or after five minutes and 30 seconds without an update. Stale rows carry an asterisk and show the last known percentage. A missing reading appears as an em dash.

The cache lives under `${XDG_CACHE_HOME:-~/.cache}/tst-pulse/`. It contains normalized measurements and diagnostics, with private directory and file permissions. Desktop, terminal and diagnostic processes coordinate per provider through local file locks. The app runs without telemetry, background services, listening ports or inference prompts. Demo mode uses in-memory data.

## Tests

With the dependencies installed, run `python -m unittest discover -s tests -v`.

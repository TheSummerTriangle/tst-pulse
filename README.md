# TST Pulse

A local AI subscription and usage dashboard for Linux. The Qt Quick desktop app and Rich terminal dashboard share a cache. Codex, Claude Code and OpenCode Go fit together in the default window. Add other providers from Settings.

![TST Pulse desktop in demo mode](docs/desktop-demo.png)

[Terminal demo](docs/terminal-demo.svg) · [Privacy](PRIVACY.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

## Install

Run `./install.sh` with Python 3.10 or later. It uses a user-local virtual environment and installs missing Python dependencies without root. Open **TST Pulse** in your desktop menu or run `~/.local/bin/tst-pulse`. Add `~/.local/bin` to your PATH if needed.

Run `./uninstall.sh` or the installed uninstall script after closing the app. Use `--purge` to remove settings, cache, and the local history database.

| Command | Behavior |
| --- | --- |
| `tst-pulse` | Desktop dashboard. Ctrl+R refreshes, Ctrl+H opens history, Ctrl+, opens settings |
| `tst-pulse --tui` | Terminal dashboard. Press `r` to refresh or `q` to quit |
| `tst-pulse --once` / `--json` | Print one snapshot. JSON preserves units and missing values |
| `tst-pulse --refresh` | Request a refresh subject to cooldown and backoff |
| `tst-pulse --doctor` | Check enabled provider connections with sanitized diagnostics |
| `tst-pulse --providers` | List adapters and discover CLIs without executing them |
| `tst-pulse --provider add openrouter` | Add a provider. Also accepts `remove`, `enable`, `disable`, `up`, and `down` |
| `tst-pulse --history 24h` | Graph local samples in the terminal. Other periods are `7d` and `30d` |
| `tst-pulse --clear-history` | Clear recorded samples |
| `tst-pulse --theme Latte` | Save a theme. Mocha is the default, with Macchiato, Frappé, and Latte available |
| `tst-pulse --demo` | Show deterministic synthetic values. Works with desktop, `--tui`, `--once`, and `--json` |

On desktop, **Pin** keeps the window above others. Closing it hides it to the tray when available. On KDE with XWayland, TST Pulse can restore absolute window position. Native Wayland placement follows the compositor.

## Providers

| Adapter | Data and authorization | Verification |
| --- | --- | --- |
| Codex | ChatGPT rate limits from the installed app-server | Live against native `/status` |
| Claude Code | Native `/usage` with a personal Pro, Max or Ultra login and a trusted directory | Live against native `/usage` |
| OpenCode Go | Subscription meters from the Go usage API and OpenCode's existing Go API entry, or `OPENCODE_GO_API_KEY` | Live against the Go endpoint |
| OpenRouter | Monthly USD usage and remaining budget for the key in `OPENROUTER_API_KEY` | Synthetic fixtures, live pending |
| OpenRouter Credits | Prepaid USD credit balance using the explicitly supplied `OPENROUTER_MANAGEMENT_KEY` | Synthetic fixtures, live pending |
| GitHub Copilot | Personal AI-credit usage and net monthly USD from `TST_PULSE_COPILOT_TOKEN` with **Plan: read**. Legacy premium requests are available with `"copilot_report": "premium"` | Synthetic fixtures, live pending |
| Local Inference | Aggregate input tokens, output tokens and requests from a local file | Synthetic fixtures |

OpenRouter key usage measures one key. Credit balance measures the account. GitHub personal billing measures usage billed directly to the individual. Organization and enterprise billing require different access and are outside this adapter. [OpenRouter key API](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-key) · [OpenRouter credits API](https://openrouter.ai/docs/api/api-reference/credits/get-remaining-credits) · [GitHub billing API](https://docs.github.com/en/rest/billing/usage)

Gemini CLI exposes `/stats model` interactively. Headless prompting and session-log scraping are outside TST Pulse, and unattended startup with hooks disabled has not been verified. The OpenCode Zen documentation exposes credit information in the console and cost in inference responses. Neither provides a verified read-only balance endpoint for Zen here. [Gemini CLI usage](https://geminicli.com/docs/resources/quota-and-pricing/) · [OpenCode billing](https://opencode.ai/docs/console/billing/)

For **Local Inference**, supply `local-usage.json` under `${XDG_STATE_HOME:-~/.local/state}/tst-pulse/`, with numeric `input_tokens`, `output_tokens`, or `requests` fields. Only aggregate counters are read. The app does not send local prompts to generate metrics. Output counters at a consistent scope, such as totals for one local server.

OpenCode Go's usage endpoint publishes paid-plan meters only. Some free models have separate limits. The Go card labels free-model quota as unavailable because OpenCode publishes no supported remaining-quota or reset feed for those models. Quota notifications apply to the reported Go windows. [Go usage API](https://opencode.ai/docs/console/go/#usage) · [Free model limits](https://opencode.ai/docs/console/models/)

### Claude Code setup

Run `tst-pulse --claude-workspace` to prepare an empty, private directory and print the native command. Open it yourself and decide whether to trust that directory in Claude Code, then exit Claude and refresh TST Pulse. TST Pulse never accepts the trust prompt. An existing v0.1.0 `claude_cwd` continues to work. Use `--use-claude-workspace` to select the dedicated directory instead.

Claude sometimes omits a reset for an inactive five-hour window and rounds displayed reset times. TST Pulse shows the precision provided by the native panel. Managed Claude deployments are kept out of automated PTY reads. [Claude Code commands](https://code.claude.com/docs/en/commands) · [Claude Code managed settings](https://code.claude.com/docs/en/managed-settings)

## History and costs

Snapshots refresh independently, usually every five minutes. Manual refresh has a 30-second cooldown. Failures back off and preserve last known values. A stale row carries an asterisk. An unknown reading appears as an em dash.

Open **Usage history** to see a provider's measurements across 24 hours, seven days, or thirty days. Graphs represent sampled readings. Changes in quota percentages are never converted into token counts. Desktop notifications report quota threshold crossings at 75%, 90%, and 100% and confirmed resets. They deduplicate across restarts. An initial observation establishes the notification baseline.

The footer totals configured monthly subscription prices. API spending and prepaid balances appear separately in their provider cards. Defaults and cached quota data from v0.1.0 migrate in place.

## Develop

Run `python -m unittest discover -s tests -v`. The settings file is `${XDG_CONFIG_HOME:-~/.config}/tst-pulse/config.json`. Absolute `codex_executable`, `claude_executable`, and `opencode_executable` overrides are available for local installs. See [the release checklist](CONTRIBUTING.md#release-review).

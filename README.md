<img src="tst_pulse/ui/tst-pulse.svg" width="54" height="54" alt="TST Pulse four-point star">

# TST Pulse

**Your AI usage. One glance.**

A lightweight, privacy-first AI usage monitor for your desktop, terminal, and KDE Plasma. The Qt Quick desktop app, Rich terminal dashboard, and optional Plasma 6 widget share the same usage data. Codex, Claude Code and OpenCode Go fit together in the default window. Add other providers from Settings.

![TST Pulse desktop in demo mode](docs/desktop-demo.png)

[Terminal demo](docs/terminal-demo.svg) · [Plasma widget demo](docs/widget-demo.png) · [Privacy](PRIVACY.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

## Quick start

Download and extract the Linux installation archive from [the releases page](https://github.com/TheSummerTriangle/tst-pulse/releases). From the extracted directory, run `./install.sh` with Python 3.10 or later. TST Pulse supports Linux, with KDE Plasma 6 for the optional widget. The desktop uses Qt 6 and a working X11 or Wayland session. The terminal dashboard also runs without a graphical session. It uses a user-local virtual environment and installs missing Python dependencies without root. Open **TST Pulse** in your desktop menu or run `~/.local/bin/tst-pulse`. Add `~/.local/bin` to your PATH if needed.

On first desktop launch, select the detected providers you want to monitor. Open Settings to add API-backed accounts, change the layout or reset display, enable start on login, or pause monitoring. Use the eye button or Ctrl+Shift+P to hide account aliases and plan labels. Ctrl+P pauses monitoring. Launch the separate synthetic presentation with `tst-pulse --demo`.

Run `./install.sh` again to upgrade. Run `./install.sh --rollback` to switch to the previous local runtime. Close and reopen the app after either operation. Both operations retain local settings.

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

On desktop, **Pin** keeps the window above others. Closing it hides it to the tray when available. On KDE with XWayland, TST Pulse can restore absolute window position. Native Wayland placement follows the compositor. In **Settings → Display → Dashboard title**, choose Full, Compact, or Hidden for the heading inside the app. The operating system supplies the window title and controls.

## Providers

| Adapter | Data and authorization | Verification |
| --- | --- | --- |
| Codex | ChatGPT rate limits from the installed app-server | Live against native `/status` |
| Claude Code | Manually enter a snapshot from the native `/usage` screen | Manual entry verified |
| OpenCode Go | Subscription meters from the Go usage API and OpenCode's existing Go API entry, or `OPENCODE_GO_API_KEY` | Live against the Go endpoint |
| Google Antigravity | Five-hour and weekly model-group quotas and reset times from `agy usage --json` | Weekly Gemini quota and reset verified live. Five-hour parsing verified with synthetic fixtures. |
| OpenRouter | Daily free requests and daily key spending when reported. Uses `OPENROUTER_API_KEY` or the key saved in OpenCode | Live against the key endpoint |
| OpenRouter Credits | Optional account credit balance in USD using `OPENROUTER_MANAGEMENT_KEY` | Synthetic fixtures, live pending |
| GitHub Copilot | Personal AI-credit usage and net monthly USD from `TST_PULSE_COPILOT_TOKEN` with **Plan: read**. Legacy premium requests are available with `"copilot_report": "premium"` | Synthetic fixtures, live pending |
| Local Inference | Aggregate input/output tokens, requests and an optional availability heartbeat | Synthetic fixtures |
| DeepSeek API | Balance and availability from the documented API, with USD and CNY kept separate | Synthetic fixtures, live pending |

OpenRouter shows **Daily** request usage in the desktop app and Plasma widget. Hover over the meter for the request allowance and daily key spending. With an optional management key, **Credits** shows how much of the purchased account credit remains. Hover over **Credits** for the balance, calculated as total credits purchased minus total usage. GitHub personal billing measures usage billed directly to the individual. Organization and enterprise billing require different access and are outside this adapter. [OpenRouter key API](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-api-key) · [OpenRouter credits API](https://openrouter.ai/docs/api/api-reference/credits/get-remaining-credits) · [GitHub billing API](https://docs.github.com/en/rest/billing/usage)

Gemini CLI exposes `/stats model` interactively. Headless prompting and session-log scraping are outside TST Pulse, and unattended startup with hooks disabled has not been verified. The OpenCode Zen documentation exposes credit information in the console and cost in inference responses. Neither provides a verified read-only balance endpoint for Zen here. [Gemini CLI usage](https://geminicli.com/docs/resources/quota-and-pricing/) · [OpenCode billing](https://opencode.ai/docs/console/billing/)

For **Local Inference**, supply `local-usage.json` under `${XDG_STATE_HOME:-~/.local/state}/tst-pulse/`, with numeric `input_tokens`, `output_tokens`, or `requests` fields. Only aggregate counters are read. The app does not send local prompts to generate metrics. Output counters at a consistent scope, such as totals for one local server.

OpenCode Go's usage endpoint publishes paid-plan meters only. Some free models have separate limits. Free-model quota is listed as unavailable in provider settings and diagnostics because OpenCode publishes no supported remaining-quota or reset feed for those models. Quota notifications apply to the reported Go windows. [Go usage API](https://opencode.ai/docs/console/go/#usage) · [Free model limits](https://opencode.ai/docs/console/models/)

### Accounts and authentication

API adapters support aliases through **Settings → Providers → Add account alias** or `tst-pulse --provider add openrouter:work`. Provide the credential through the adapter's usual environment variable with the alias appended in uppercase, such as `OPENROUTER_API_KEY_WORK`. A hyphen in an alias becomes an underscore. Native CLI accounts stay under their own application's login controls. TST Pulse never switches or rewrites them. [DeepSeek balance API](https://api-docs.deepseek.com/api/get-user-balance/)

OpenAI API and Anthropic API organization usage require administrator credentials. They are deferred to avoid asking for broad administrative access in the release candidate. Codex and Claude subscriptions have separate measurements. [OpenAI organization costs](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs) · [Anthropic Usage and Cost Analytics](https://platform.claude.com/docs/en/manage-claude/usage-cost-analytics-api)

### Google Antigravity setup

Install Antigravity CLI (`agy`) 1.5.22 or later and sign in through the CLI. In **Settings → Providers**, select **Add provider** on the Google Antigravity card, or run `tst-pulse --provider add antigravity`. The dashboard shows the quota windows your account reports for each model group. If `agy` is in a custom location, set `agy_executable` to its absolute path in `config.json`. [Antigravity CLI setup](https://antigravity.google/docs/cli-getting-started) · [Antigravity model quotas](https://antigravity.google/docs/cli/commands/usage/)

### Claude Code setup

Distribution builds default to **manual Claude snapshots**. Run `/usage` yourself in Claude Code, then enter the reported values in **Settings → Providers → Enter Claude /usage snapshot** or run `tst-pulse --manual-claude 25 40`. Replace the example percentages with your own readings. Optional ISO timestamps in Settings must include a time-zone offset.

TST Pulse does not run Claude Code or access its login. Automated Claude usage collection is outside this distribution. [Claude Code legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)

### Optional Plasma widget

Run `./plasma/install.sh` and add **TST Pulse** through Plasma's widget picker. In a panel it shows a small usage bar for each provider. Open it to see all reported windows, or place it on the desktop for the full view at any size. The widget reads the cache through `tst-pulse --widget`. Keep the application in the tray if you want automatic refreshes. The widget has its own synthetic mode and does not poll providers or access credentials. Run `./plasma/install.sh --remove` to remove only this widget.

Open **TST Pulse Settings → Appearance** to set **Widget scale** from 50% to 100%. A lower scale also lets you resize the widget smaller in Plasma's desktop edit mode. Enable **Transparent background** to show the readings over your wallpaper, or use **Overall widget opacity** to fade everything, including the readings, down to 0%. Changes take effect when you click **Apply** or **OK**. **Reset Appearance Defaults** restores Minimal and follows the app's theme.

| Preset | Dark wallpaper (Mocha) | Light wallpaper (Latte) |
| --- | --- | --- |
| Minimal · 65% cards | [Screenshot](docs/widget-demo.png) | [Screenshot](docs/widget-minimal-light.png) |
| Glass · 38% cards, subtle borders | [Screenshot](docs/widget-glass-dark.png) | [Screenshot](docs/widget-glass-light.png) |
| Floating · 0% cards, text and meters | [Screenshot](docs/widget-floating-dark.png) | [Screenshot](docs/widget-floating-light.png) |
| Classic · 90% cards, more spacing | [Screenshot](docs/widget-classic-dark.png) | [Screenshot](docs/widget-classic-light.png) |

All screenshots use synthetic readings. All four presets leave the desktop surface transparent.

## History and costs

Snapshots refresh independently, usually every five minutes. Manual refresh has a 30-second cooldown. Failures back off and preserve last known values. A stale row carries an asterisk. An unknown reading appears as an em dash.

Open **Usage history** to see a provider's measurements across 24 hours, seven days, or thirty days. Graphs represent sampled readings. Changes in quota percentages are never converted into token counts. Desktop notifications report quota threshold crossings at 75%, 90%, and 100% and confirmed resets. They deduplicate across restarts. An initial observation establishes the notification baseline.

The footer totals configured monthly subscription prices. API spending and prepaid balances appear separately in their provider cards. Defaults and cached quota data from v0.1.0 migrate in place.

## Recommendations and estimates

Availability checks use all applicable quota windows. An exhausted weekly or monthly window blocks selection. Recommendations use your preference and current state, without comparing percentages across different services. Set a preference with `tst-pulse --prefer codex`. Local Inference is recommended only with an explicit fresh `"available": true` heartbeat in its aggregate file.

Exhaustion estimates need at least five comparable, recent samples in one reset cycle. The estimator rejects sparse, irregular, stale, or decreasing series, and suppresses projections beyond the next known reset. Estimates are shown as `est.` with a countdown.

## Troubleshooting

- If readings are stale, check the provider's status with `tst-pulse --doctor`. Manual refresh respects cooldowns and server backoff.
- If the Claude snapshot is missing or stale, enter a fresh reading using the manual flow above. Claude may omit the inactive session reset.
- If the widget is empty, open TST Pulse and refresh. A paused monitor or absent desktop process will not perform network requests on behalf of the widget.
- Share `tst-pulse --diagnostic-export` output for support. It omits paths, aliases, usage figures, and provider messages.
- Settings can clear history or cached usage independently. The `--clear-history` and `--clear-cache` commands do the same without changing credentials.

## Develop

Run `python -m unittest discover -s tests -v`. The settings file is `${XDG_CONFIG_HOME:-~/.config}/tst-pulse/config.json`. Absolute `codex_executable`, `opencode_executable`, and `agy_executable` overrides are available for local installs. See [the release checklist](CONTRIBUTING.md#release-review).

## License

TST Pulse is available under the [MIT license](LICENSE). See [CONTRIBUTING.md](CONTRIBUTING.md) for dependencies and release checks.

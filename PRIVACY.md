# Privacy

TST Pulse runs locally without analytics, remote dashboards, or a listening service. Enabling a provider allows periodic usage reads. Remove or disable it to stop subsequent reads. A request already in progress may finish.

| Location | Contents |
| --- | --- |
| `$XDG_CONFIG_HOME/tst-pulse` | Provider order, prices, theme, notification choices, window geometry, and optional local CLI/workspace paths |
| `$XDG_CACHE_HOME/tst-pulse` | Last known normalized usage, timestamps, plan labels, and sanitized status |
| `$XDG_STATE_HOME/tst-pulse` | Aggregate history, notification state, and an optional user-supplied local usage file |

Defaults are `~/.config`, `~/.cache`, and `~/.local/state`. The app does not collect prompts, conversation text, project names, source code, browser cookies, or provider response bodies. It uses a private cache and database. User-defined configuration paths may themselves disclose local directory names. Avoid sharing raw settings, caches, and live screenshots.

Codex and Antigravity CLI handle their own authentication and may maintain their own state. TST Pulse saves only model-group quota readings and reset times from Antigravity. Claude Code measurements are entered manually. OpenCode Go uses its existing API key entry or an explicitly supplied environment variable. OpenRouter uses its named environment variable or reads the saved OpenRouter key from OpenCode's local credential store. The optional management key and the GitHub key come from their named environment variables. TST Pulse does not copy credentials into its files. GitHub's account handle is used in memory for the authenticated billing request and is omitted from snapshots and diagnostics.

History retention defaults to 30 days. Set it to zero to turn history recording off. **Clear local history** removes recorded samples and keeps notification deduplication state. Purging the app removes its settings, cache and database. It leaves an optional user-supplied `local-usage.json` file and files belonging to other applications in place. Demo mode uses deterministic synthetic data in memory.

Desktop warnings appear through the system tray. Your desktop notification service may keep its own notification history.

Privacy mode conceals plan labels and account aliases while retaining usage figures. Presentation mode is separate and operates entirely on synthetic data. Diagnostic exports keep only integration and connection classifications. The Plasma widget reads the same normalized usage cache and never starts provider refreshes.

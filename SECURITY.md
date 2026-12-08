# Security

Report security issues privately to the maintainer through an established private contact channel. Include the version, affected feature, and minimal synthetic reproduction. Remove credentials, account identifiers, terminal transcripts, usage history, and private paths from reports.

TST Pulse runs as your user on Linux. It relies on your trusted local executables, system trust store, and operating-system permissions. Keep dependencies and native CLIs up to date. Use `--providers` to discover integrations without starting any CLI or contacting a provider. `--doctor` checks enabled providers and reports sanitized status.

## Provider boundaries

- Codex uses only the app-server initialization, account read, and rate-limit read methods over stdio. It uses an empty temporary working directory and disables plugins and hooks for its process.
- Google Antigravity uses the native `agy usage --json` subcommand in an empty temporary working directory. The subcommand reads quota without opening a conversation.
- Claude Code defaults to manual snapshots in distribution builds. The explicit private opt-in uses the existing local application and its own credential handling. TST Pulse checks for a personal subscription, refuses detected managed settings, disables customizations and hooks for the process, and requires the native command menu to advertise `/usage` before submitting it. A trust or login prompt is never accepted by TST Pulse. Dedicated workspace setup is described in the README.
- HTTPS integrations use documented GET endpoints, validate TLS, limit response sizes, and reject redirects. Secret-bearing requests are limited to their enabled provider's fixed origin. GitHub Copilot uses a manually supplied token with Plan read access. OpenRouter Credits is read separately when a Management API key is saved in settings and the credits integration is enabled.
- Local CLI subprocesses receive an allowlisted environment, use deadlines, and are terminated and reaped. No history or cache entry contains a raw provider response.
- TST Pulse does not ship third-party CLIs. CLI UI changes can make usage retrieval unavailable until the adapter is updated.

See [PRIVACY.md](PRIVACY.md) for local data handling and [CONTRIBUTING.md](CONTRIBUTING.md) for the publication checks.

The Plasma widget invokes the fixed cache-only launcher command. It neither calls provider endpoints nor reads credential stores. Start on login runs the ordinary installed desktop process in the tray.

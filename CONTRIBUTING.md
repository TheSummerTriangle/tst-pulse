# Contributing

TST Pulse targets Linux with Python 3.10+, Qt Quick and Rich. Run `python -m unittest discover -s tests -v` with the runtime dependencies installed. Test the desktop and the narrow terminal dashboard. Use synthetic provider fixtures for tests and artifacts.

## Interface design

Every visible element should communicate useful information or provide a necessary control. Lead with the provider, usage window, reading, progress, reset countdown, and meaningful status. Keep labels and alignment consistent, retain warnings where users need them, and put secondary detail in settings, diagnostics, or tooltips. Check narrow and short layouts on the installed Plasma desktop, including edits and a shell restart.

## Providers

Declare new adapters in `tst_pulse/providers.py`. Include authentication, transport, refresh intervals, supported measurements, and verification status. Return a `Snapshot` with quota `Usage` windows or typed `Metric` values. Retain the units supplied by the provider. Cumulative token and request counts, credit balances, API charges, prepaid balances, budgets, and subscription percentages have separate meanings.

Use official read-only APIs or documented native screens. Keep secrets in existing authorized storage and return fixed, sanitized diagnostics. User-supplied account handles, response labels, project paths, raw payloads, and real credentials belong outside fixtures and artifacts. Add a module to `assets/runtime-files.txt` when it ships as part of the app.

## Release review

1. Run the tests, `shellcheck install.sh uninstall.sh`, and `scripts/privacy_check.py`. Review the Git identities it flags. `--reviewed-noreply` records that the GitHub noreply disclosure has been reviewed for that audit run; it makes no Git changes.
2. Generate demo screenshots with `python scripts/demo_screenshots.py`. Inspect them visually. The automated check scans PNG metadata and SVG contents. Visual review checks the screenshot pixels.
3. Build a tracked source archive with `git archive --format=tar.gz --prefix=tst-pulse-VERSION/ HEAD` and rerun the privacy check with `--archive`. The checker covers reachable Git history and reflogs, including tag messages, and scans worktree content outside excluded build directories. Review exclusions and audit output. A pattern scan can miss credentials and personal information. Treat discoveries as findings, never print the secret, and keep publication paused while investigating.
4. Review upstream terms and dependencies, confirm live or fixture-only verification for every adapter, and test the archive under an isolated home directory. The Claude adapter uses the native CLI's own login and an interactive usage screen. Confirm that the intended form of public distribution complies with the current Claude Code terms before publishing. [Claude Code terms and authentication](https://code.claude.com/docs/en/legal-and-compliance)

The TST Pulse source uses the MIT license. The installer obtains dependencies independently and leaves their license terms in force.

| Dependency | License |
| --- | --- |
| PySide6 Essentials and Shiboken | LGPL-3.0-only / GPL-2.0-only / GPL-3.0-only options |
| pyte | LGPLv3 |
| Rich, wcwidth, markdown-it-py, mdurl | MIT |
| pexpect, ptyprocess | ISC |
| Pygments | BSD-2-Clause |

Catppuccin colors come from its published palette. [Catppuccin](https://catppuccin.com/palette/)

# TST Pulse 1.1.0

TST Pulse now tracks Google Antigravity's five-hour and weekly model quotas and reset times. The readings appear on the desktop dashboard, in the terminal, and in the Plasma widget.

Install Antigravity CLI 1.5.22 or later and sign in through `agy`. Then add **Google Antigravity** under **Settings → Providers**, or run `tst-pulse --provider add antigravity`. TST Pulse reads quota using `agy usage --json`. The published release was verified against a signed-in Antigravity CLI for weekly Gemini quota and reset time. Synthetic fixtures cover five-hour quota parsing, and the signed-out CLI was checked separately.

Download the Linux archive and run `./install.sh`. The optional Plasma package has its own `./install.sh`. Upgrades retain local settings and history. This release accepts manual Claude Code usage snapshots. Use `SHA256SUMS` to verify downloads.

See the [setup guide](https://github.com/TheSummerTriangle/tst-pulse/blob/v1.1.0/README.md#google-antigravity-setup).

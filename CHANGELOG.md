# Changelog

## 1.1.4

- Show the OpenRouter dollar credit balance inline with the Credits progress bar and whole-number percentage, right-aligned beneath the daily reset countdown.
- Size the countdown column for both reset times and balances so progress bars and percentage columns stay aligned across providers.
- Save an optional OpenRouter Management API key in the system credential store and refresh Credits immediately after saving or removing it.

## 1.1.2

- Show OpenRouter daily requests in the shared Plasma meter with a used-request bar, whole-percent remaining, and the 00:00 UTC reset countdown.
- Read the real free-request quota and daily spending with an existing OpenCode or OpenRouter key. Save or remove an optional Management API key in OpenRouter settings; credits refresh immediately and stay in the system credential store.

## 1.0.2

- Added Google Antigravity model quotas through the native Antigravity CLI.
- Let Plasma retain desktop widget dimensions across cache updates, appearance changes, and shell restarts.
- Reflow provider cards to fit the widget and scroll when height is limited.
- Simplify dashboard headings and usage rows, label stale readings directly, and move the OpenCode free-model quota limitation out of the dashboards.

## 1.0.1

- Removed desktop widget framing and redesigned provider usage as compact Catppuccin cards.
- Added persistent widget appearance controls and Minimal, Glass, Floating, and Classic presets.
- Added optional compact and hidden dashboard headings to the desktop app.

## 1.0.0

- Refined compact layouts, keyboard hints, and manual snapshot labels.
- Finalized the Linux desktop, terminal, and optional Plasma 6 packages.
- Prepared a separate public release with manual Claude Code snapshots.

## 0.9.0-rc.1

- Added quota-aware recommendations, conservative forecasts, account aliases, DeepSeek balances, and first-launch provider selection.
- Added desktop and terminal presentation controls, local-only diagnostics, snapshots and cache management.
- Added an optional cache-only Plasma 6 widget, atomic runtime activation, local rollback and Linux CI tests.
- Defaulted distribution builds to manual Claude snapshots. Kept native reads as an explicit private opt-in.

## 0.2.0

- Added an ordered provider catalog with separate subscription, billing, credit, and local counters.
- Added documented OpenRouter and GitHub Copilot readers, validated with synthetic fixtures.
- Added local usage graphs, retention, quota notifications, and monthly subscription totals.
- Added Catppuccin themes, dedicated Claude workspace setup, and a publication privacy checker.

## 0.1.0

- Added Qt Quick and Rich dashboards with shared local subscription usage, keyboard refresh and reset countdowns.
- Added usage reads for ChatGPT Codex, Claude Code and OpenCode Go, with independent retries and a last-known cache.
- Added KDE launch and tray integration, monthly price settings, diagnostics and isolated demo mode.

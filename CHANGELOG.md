# Changelog

## 1.1.3

- Use the shared quota rows for OpenRouter in the desktop app and Plasma widget. Daily requests and optional account credits show consumption bars and whole percentages remaining. Counts and spending appear on hover.
- Align Plasma progress tracks across providers and give desktop percentages room beside the bars.
- Simplify Codex desktop labels by removing inline exhaustion estimates.

## 1.1.2

- Show OpenRouter daily requests in the shared Plasma meter with a used-request bar and whole-percent remaining.
- Read the real free-request quota and daily spending with an existing OpenCode or OpenRouter key. Account credits use the optional management key.

## 1.1.1

- Shorten Google Antigravity's weekly quota label to **Weekly**.
- Round Antigravity's displayed used and remaining percentages to whole numbers while retaining the recorded precision.

## 1.1.0

- Add Google Antigravity model quotas and reset times to the desktop dashboard, terminal, and Plasma widget using the official Antigravity CLI.

## 1.0.2

- Remove the widget title, add transparent backgrounds and 50–100% scaling, and keep usage bars visible at small sizes.
- Let Plasma retain desktop widget dimensions across cache updates, appearance changes, and shell restarts.
- Reflow provider cards to fit the widget and scroll when height is limited.
- Simplify dashboard headings and usage rows, label stale readings directly, and move the OpenCode free-model quota limitation out of the dashboards.

## 1.0.1

- Removed desktop widget framing and redesigned provider usage as compact Catppuccin cards.
- Added persistent widget appearance controls and Minimal, Glass, Floating, and Classic presets.
- Added optional compact and hidden dashboard headings to the desktop app.

## 1.0.0

- First public release for Linux and optional KDE Plasma 6.
- Monitor Codex subscription quota and OpenCode Go with live integrations. Enter Claude Code quota manually.
- Add optional OpenRouter, GitHub Copilot, DeepSeek, and local inference counters. Paid API adapters are fixture-tested.
- Includes local history, threshold notifications, estimates, privacy mode, and synthetic presentation mode.
- Ships rootless installation, local rollback, and an independently installable Plasma widget.

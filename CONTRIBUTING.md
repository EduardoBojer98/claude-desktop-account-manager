# Contributing to Claude Desktop Account Manager

Thanks for helping. Bug reports, fixes and small improvements are welcome.

## Set up

Python 3.11 or newer on Linux.

```bash
git clone https://github.com/EduardoBojer98/claude-desktop-account-manager.git
cd claude-desktop-account-manager
python3 -m venv .venv
.venv/bin/pip install "PySide6-Essentials>=6.8" pyflakes
bin/claude-desktop-account-manager          # run from the checkout
```

## Before you open a pull request

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -t .
.venv/bin/python -m pyflakes switcher tests
```

- Tests use fake Claude Desktop folders in temporary directories. **Never** point a test, fixture or screenshot at
  your real `~/.config/Claude` or `~/.claude`, and never commit real account or organisation UUIDs, emails or logs.
- Keep changes small and focused, in the style of the surrounding code. Business logic lives in `switcher/core`
  and `switcher/services` (no Qt); QML only displays data and calls `backend` slots.
- New behaviour gets a test. Anything that touches Claude Desktop's files must keep the rules in
  [docs/SECURITY.md](docs/SECURITY.md) and [docs/BACKUPS.md](docs/BACKUPS.md): backup first, never overwrite,
  never touch sign-in data.
- Update the docs and `CHANGELOG.md` when behaviour changes.

## Reporting bugs

Open an issue with the bug template. Attach a diagnostics report (Settings → Advanced → Export diagnostics) only
after reading it: it masks emails and secrets but contains account UUIDs.

Security problems: see [SECURITY.md](SECURITY.md) instead of opening a public issue.

## Code of conduct

This project follows the [Code of Conduct](CODE_OF_CONDUCT.md).

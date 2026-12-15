"""Entry point for frozen builds (PyInstaller): same as `python -m switcher`."""
from switcher.ui.app import main

raise SystemExit(main())

import sys

from .base import Capability, Platform


def current() -> Platform:
    if sys.platform.startswith("linux"):
        from .linux import LinuxPlatform
        return LinuxPlatform()
    if sys.platform == "win32":
        from .stubs import WindowsPlatform
        return WindowsPlatform()
    if sys.platform == "darwin":
        from .stubs import MacPlatform
        return MacPlatform()
    raise SystemExit(f"unsupported platform: {sys.platform}")


def child_env(base=None) -> dict:
    """Environment for programs this app starts. A frozen build (PyInstaller inside the AppImage) points the
    library path at its own bundled libraries; another program must get the user's original values back."""
    import os
    env = dict(base if base is not None else os.environ)
    frozen = bool(getattr(sys, "frozen", False) or "APPDIR" in env)
    for key in ("LD_LIBRARY_PATH", "QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "SSL_CERT_FILE"):
        orig = env.pop(key + "_ORIG", None)   # PyInstaller keeps the user's value under *_ORIG
        if orig is not None:
            env[key] = orig
        elif frozen and key == "LD_LIBRARY_PATH":
            env.pop(key, None)
    for key in ("APPDIR", "APPIMAGE", "ARGV0", "OWD", "_MEIPASS2", "_PYI_APPLICATION_HOME_DIR",
                "_PYI_ARCHIVE_FILE", "_PYI_PARENT_PROCESS_LEVEL"):
        env.pop(key, None)
    return env


__all__ = ["Capability", "Platform", "child_env", "current"]

# SPDX-License-Identifier: AGPL-3.0-or-later
"""Small Windows helpers: keep the computer awake, and say when the minutes are ready.

Everything here uses Windows' own functions through ctypes, so nothing extra is installed, and
every helper quietly does nothing on other systems or if Windows refuses. Nothing is sent
anywhere: the notification is shown by Windows on this computer only.
"""

from __future__ import annotations

import contextlib
import sys

IS_WINDOWS = sys.platform.startswith("win")

# SetThreadExecutionState flags
_ES_CONTINUOUS = 0x80000000
_ES_SYSTEM_REQUIRED = 0x00000001


@contextlib.contextmanager
def keep_awake():
    """Stop Windows going to sleep while the block runs (the screen may still turn off).

    The request belongs to the calling thread, so use it in the thread that does the work;
    it ends when the block ends, or if the thread stops for any reason.
    """
    set_state = None
    if IS_WINDOWS:
        try:
            import ctypes
            set_state = ctypes.windll.kernel32.SetThreadExecutionState
            set_state.restype = ctypes.c_uint
            set_state.argtypes = [ctypes.c_uint]
            if not set_state(_ES_CONTINUOUS | _ES_SYSTEM_REQUIRED):
                set_state = None
        except (AttributeError, OSError):
            set_state = None
    try:
        yield set_state is not None
    finally:
        if set_state is not None:
            try:
                set_state(_ES_CONTINUOUS)
            except OSError:
                pass


def _hwnd(root) -> int:
    """The window handle Windows uses for a Tk main window (the frame around Tk's own window)."""
    import ctypes
    child = root.winfo_id()
    parent = ctypes.windll.user32.GetParent(child)
    return parent or child


def window_has_focus(root) -> bool:
    try:
        return root.focus_displayof() is not None
    except Exception:  # noqa: BLE001 - only used to decide whether to notify
        return False


def flash(root) -> bool:
    """Flash the app's taskbar button until the window is opened again."""
    if not IS_WINDOWS:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class FLASHWINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND), ("dwFlags", wintypes.DWORD),
                        ("uCount", wintypes.UINT), ("dwTimeout", wintypes.DWORD)]

        FLASHW_ALL, FLASHW_TIMERNOFG = 0x3, 0xC
        info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), _hwnd(root), FLASHW_ALL | FLASHW_TIMERNOFG, 0, 0)
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
        return True
    except (AttributeError, OSError, ValueError):
        return False


def beep() -> None:
    """The standard Windows 'done' sound (or the terminal bell elsewhere)."""
    if IS_WINDOWS:
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
            return
        except (ImportError, RuntimeError):
            pass


class Notifier:
    """Shows a Windows notification ('Your minutes are ready') from the app's own small tray icon.

    The tray icon is added only for the notification and removed again shortly after.
    """

    _ID = 1

    def __init__(self, root, icon_path: str | None = None):
        self.root = root
        self.icon_path = icon_path
        self._shown = False
        self._data = None

    def _struct(self):
        import ctypes
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                        ("Data4", ctypes.c_ubyte * 8)]

        class NOTIFYICONDATAW(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                        ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT),
                        ("hIcon", wintypes.HICON), ("szTip", wintypes.WCHAR * 128),
                        ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                        ("szInfo", wintypes.WCHAR * 256), ("uTimeoutOrVersion", wintypes.UINT),
                        ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
                        ("guidItem", GUID), ("hBalloonIcon", wintypes.HICON)]

        return NOTIFYICONDATAW

    def show(self, title: str, message: str, hide_after_ms: int = 20000) -> bool:
        if not IS_WINDOWS:
            return False
        try:
            import ctypes
            NOTIFYICONDATAW = self._struct()
            user32, shell32 = ctypes.windll.user32, ctypes.windll.shell32
            user32.LoadImageW.restype = ctypes.c_void_p
            user32.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint,
                                          ctypes.c_int, ctypes.c_int, ctypes.c_uint]
            shell32.Shell_NotifyIconW.argtypes = [ctypes.c_uint, ctypes.c_void_p]
            icon = None
            if self.icon_path:
                IMAGE_ICON, LR_LOADFROMFILE = 1, 0x10
                icon = user32.LoadImageW(None, self.icon_path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE)
            if not icon:
                IDI_INFORMATION = 32516
                user32.LoadIconW.restype = ctypes.c_void_p
                user32.LoadIconW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
                icon = user32.LoadIconW(None, ctypes.c_void_p(IDI_INFORMATION))
            NIM_ADD, NIM_MODIFY = 0, 1
            NIF_ICON, NIF_TIP, NIF_INFO = 0x2, 0x4, 0x10
            NIIF_INFO = 0x1
            self.hide()  # one at a time
            data = NOTIFYICONDATAW()
            data.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            data.hWnd = _hwnd(self.root)
            data.uID = self._ID
            data.uFlags = NIF_ICON | NIF_TIP
            data.hIcon = icon
            data.szTip = "Board Meeting Minutes Maker"
            if not shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(data)):
                return False
            self._data, self._shown = data, True
            data.uFlags = NIF_INFO
            data.szInfoTitle = title[:63]
            data.szInfo = message[:255]
            data.dwInfoFlags = NIIF_INFO
            ok = bool(shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(data)))
            self.root.after(hide_after_ms, self.hide)
            return ok
        except Exception:  # noqa: BLE001 - a notification must never stop the app
            return False

    def hide(self) -> None:
        if not (IS_WINDOWS and self._shown and self._data is not None):
            return
        try:
            import ctypes
            NIM_DELETE = 2
            ctypes.windll.shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._data))
        except Exception:  # noqa: BLE001
            pass
        self._shown = False


def drop_support(root) -> bool:
    """Turn on drag and drop for the window (tkinterdnd2); False if it isn't available."""
    try:
        from tkinterdnd2 import TkinterDnD
        TkinterDnD._require(root)
        return True
    except Exception:  # noqa: BLE001 - the Browse buttons still work without it
        return False

"""Global keyboard media keys on Windows (Play/Pause, Next, Previous, Stop), no extra dependencies."""
import ctypes
import os

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication

WM_HOTKEY = 0x0312
KEYS = {1: ('toggle', 0xB3), 2: ('next', 0xB0), 3: ('previous', 0xB1), 4: ('stop', 0xB2)}
MOD_NOREPEAT = 0x4000


class MediaKeys(QAbstractNativeEventFilter):
    """Registers hot keys for the main window; keys taken by another player stay with that player."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.registered = []
        self.hwnd = None

    def start(self):
        if os.name != 'nt' or self.registered:
            return self.registered
        user32 = ctypes.windll.user32
        self.hwnd = int(self.window.winId())
        for identifier, (_, key) in KEYS.items():
            if user32.RegisterHotKey(ctypes.c_void_p(self.hwnd), identifier, MOD_NOREPEAT, key):
                self.registered.append(identifier)
        if self.registered:
            QCoreApplication.instance().installNativeEventFilter(self)
        return self.registered

    def stop(self):
        if os.name == 'nt' and self.hwnd is not None:
            for identifier in self.registered:
                ctypes.windll.user32.UnregisterHotKey(ctypes.c_void_p(self.hwnd), identifier)
        if self.registered:
            QCoreApplication.instance().removeNativeEventFilter(self)
        self.registered = []

    def dispatch(self, identifier):
        action = KEYS.get(identifier, (None,))[0]
        playback = getattr(self.window, 'playback', None)
        if action is None or playback is None:
            return False
        if action == 'toggle':
            # Media keys pause the current queue regardless of the visible library view.
            if playback.player is not None and not playback.player.source().isEmpty():
                playback.pause_or_resume()
            else:
                playback.toggle()
        else:
            getattr(playback, action)()
        return True

    def nativeEventFilter(self, event_type, message):
        if event_type not in (b'windows_generic_MSG', 'windows_generic_MSG') or not message:
            return False, 0
        from ctypes import wintypes
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == WM_HOTKEY and msg.wParam in self.registered:
            return self.dispatch(msg.wParam), 0
        return False, 0

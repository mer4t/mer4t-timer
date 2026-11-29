"""Windows'a özgü işlemler."""
import logging

import win32api
import win32event
import win32gui
import winerror

from .config import WINDOW_WIDTH

SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN = 76, 77
SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 78, 79


def get_active_window():
    """Ön plandaki pencerenin (kimlik, başlık) bilgisini döndürür."""
    try:
        hwnd = win32gui.GetForegroundWindow()
        return hwnd, win32gui.GetWindowText(hwnd)
    except Exception as e:
        logging.warning(f"Could not get active window: {e}")
        return None, "Bilinmeyen Pencere"


def window_exists(hwnd):
    return bool(win32gui.IsWindow(hwnd))


def is_on_screen(x, y):
    """Pencerenin tutma yerinin, tüm monitörleri kapsayan alanda olup olmadığını kontrol eder."""
    try:
        left = win32api.GetSystemMetrics(SM_XVIRTUALSCREEN)
        top = win32api.GetSystemMetrics(SM_YVIRTUALSCREEN)
        width = win32api.GetSystemMetrics(SM_CXVIRTUALSCREEN)
        height = win32api.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    except Exception:
        return True
    return (left - WINDOW_WIDTH + 40 <= x <= left + width - 40
            and top <= y <= top + height - 40)


def acquire_single_instance_lock(name="mer4t-timer-tek-kopya"):
    """Program zaten açıksa None döner. Dönen kilit, program açık kaldıkça saklanmalıdır."""
    mutex = win32event.CreateMutex(None, False, name)
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return None
    return mutex

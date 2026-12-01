"""Windows'a özgü işlemler."""
import logging
import os
import sys

import pywintypes
import win32api
import win32con
import win32event
import win32gui
import win32process
import win32security
import winerror

from .config import WINDOW_WIDTH

SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN = 76, 77
SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 78, 79
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SINGLE_INSTANCE_NAME = "mer4t-timer-tek-kopya"

_instance_lock = None
_elevation_cache = {}  # pid -> yönetici mi


def get_active_window():
    """Ön plandaki pencerenin (kimlik, başlık) bilgisini döndürür."""
    try:
        hwnd = win32gui.GetForegroundWindow()
        return hwnd, win32gui.GetWindowText(hwnd)
    except Exception as e:
        logging.warning(f"Could not get active window: {e}")
        return None, "Bilinmeyen Pencere"


def foreground_window():
    try:
        return win32gui.GetForegroundWindow() or None
    except Exception:
        return None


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


def enable_dpi_awareness():
    """Ölçekli ekranlarda (%125, %150...) Windows'un programı bulanık büyütmesini önler.

    Pencere oluşturulmadan önce çağrılmalıdır. Ekran ölçeğine göre büyütmeyi
    program kendisi yapar (yazı tiplerini Tk, piksel boyutlarını ScalingMixin).
    """
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # Sistem DPI'ı
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()  # Windows 7
        except (AttributeError, OSError):
            pass


def monitor_work_area(hwnd):
    """Pencerenin bulunduğu monitörün görev çubuğu hariç alanı: (sol, üst, sağ, alt)."""
    try:
        monitor = win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST)
        return tuple(win32api.GetMonitorInfo(monitor)["Work"])
    except Exception:
        return None


def make_no_activate(hwnd):
    """Pencere gösterildiğinde ya da tıklandığında odağı (klavyeyi) almasın."""
    style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
    win32gui.SetWindowLong(
        hwnd, win32con.GWL_EXSTYLE,
        style | win32con.WS_EX_NOACTIVATE | win32con.WS_EX_TOOLWINDOW,
    )


# ---------------------------------------------------------------------------
# Yönetici (admin) pencereleri
# ---------------------------------------------------------------------------
def is_process_elevated(pid=None):
    """Süreç yönetici olarak mı çalışıyor? pid verilmezse bu program. Bilinmiyorsa None."""
    try:
        if pid is None:
            handle = win32api.GetCurrentProcess()
        else:
            handle = win32api.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        token = win32security.OpenProcessToken(handle, win32security.TOKEN_QUERY)
        return bool(win32security.GetTokenInformation(token, win32security.TokenElevation))
    except pywintypes.error as e:
        if e.winerror == winerror.ERROR_ACCESS_DENIED:
            return True  # Normal program yönetici sürecinin bilgisine erişemez
        return None


def input_blocked(hwnd):
    """Bu pencerede basılan tuşlar bu programa ulaşmıyor mu?

    Windows, normal bir programın yönetici olarak çalışan pencerelerdeki
    tuşları görmesine izin vermez (bazı oyunlar, anti-cheat, yönetici programları).
    """
    if hwnd is None or is_process_elevated() is not False:
        return False  # Bu program yöneticiyse her şeyi görür (ya da durum bilinmiyor)
    try:
        pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    except pywintypes.error:
        return False
    if pid not in _elevation_cache:
        _elevation_cache[pid] = bool(is_process_elevated(pid))
    return _elevation_cache[pid]


def relaunch_as_admin():
    """Programı yönetici olarak yeniden başlatır (Windows izin ister). Başarılıysa True."""
    if getattr(sys, "frozen", False):
        exe, params = sys.executable, ""
    else:
        exe, params = sys.executable, f'"{os.path.abspath(sys.argv[0])}"'
    try:
        result = win32api.ShellExecute(0, "runas", exe, params, os.getcwd(), win32con.SW_SHOWNORMAL)
        return result > 32
    except pywintypes.error:
        return False  # Kullanıcı izin vermedi


# ---------------------------------------------------------------------------
# Tek kopya
# ---------------------------------------------------------------------------
def acquire_single_instance_lock(name=SINGLE_INSTANCE_NAME):
    """Program zaten açıksa None döner. Dönen kilit, program açık kaldıkça saklanmalıdır."""
    global _instance_lock
    mutex = win32event.CreateMutex(None, False, name)
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return None
    if name == SINGLE_INSTANCE_NAME:
        _instance_lock = mutex
    return mutex


def release_single_instance_lock():
    """Yeniden başlatmadan önce kilidi bırakır ki yeni kopya açılabilsin."""
    global _instance_lock
    if _instance_lock is not None:
        win32api.CloseHandle(_instance_lock)
        _instance_lock = None

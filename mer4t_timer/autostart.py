"""Windows açılınca otomatik başlatma (kullanıcının kendi başlangıç listesi).

HKCU\\...\\Run anahtarına bir değer yazar; yönetici izni gerektirmez ve sadece
bu kullanıcıyı etkiler. Ayarlardaki kutucuk kapatılınca değer silinir.
"""
import logging
import os
import sys
import winreg

from .config import legacy_dir

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "mer4t-timer"


def launch_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    # Kaynak koddan çalışırken: konsol penceresi açılmasın diye pythonw.exe
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    interpreter = pythonw if os.path.exists(pythonw) else sys.executable
    return f'"{interpreter}" "{os.path.join(legacy_dir(), "main.py")}"'


def is_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, VALUE_NAME)
            return True
    except OSError:
        return False


def set_enabled(enabled):
    """Başarılıysa True."""
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, launch_command())
            else:
                try:
                    winreg.DeleteValue(key, VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError as e:
        logging.warning(f"Autostart could not be changed: {e}")
        return False

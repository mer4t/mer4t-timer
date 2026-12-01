"""Odaklı yazı kutusunu/alanı Windows UI Automation ile okuyan arka plan thread'i.

Klavye dinleyicisi yavaşlarsa Windows onu kapatır. Bu yüzden dinleyici sadece
pencereyi alıp buraya iletir; alan bilgisi bu thread'de okunur ve sonuç ana
thread'in kuyruğuna konur.
"""
import logging
import queue
import sys
import threading

import win32gui

from .place import FieldInfo, Place

UIA_TIMEOUT_MS = 500


def create_automation():
    """Bu thread için UI Automation nesnesi oluşturur; kullanılamıyorsa None."""
    try:
        sys.coinit_flags = 0  # comtypes bu thread'i çok iş parçacıklı (MTA) başlatsın
        import comtypes.client
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as uia_lib
    except Exception as e:
        logging.warning(f"UI Automation unavailable, field locking disabled: {e}")
        return None
    try:
        # Windows 8+: yanıt vermeyen uygulamalarda takılmamak için zaman aşımı ayarlanabilir
        automation = comtypes.client.CreateObject(uia_lib.CUIAutomation8, interface=uia_lib.IUIAutomation2)
        automation.TransactionTimeout = UIA_TIMEOUT_MS
        automation.ConnectionTimeout = UIA_TIMEOUT_MS
        return automation
    except Exception:
        pass
    try:
        return comtypes.client.CreateObject(uia_lib.CUIAutomation, interface=uia_lib.IUIAutomation)
    except Exception as e:
        logging.warning(f"UI Automation could not be created: {e}")
        return None


def read_focused_field(automation, hwnd):
    """Odaklı alanın kimlik bilgilerini döndürür; okunamazsa ya da alan pencerenin
    kendisiyse (ör. oyunlar) None."""
    if automation is None:
        return None
    try:
        return field_from_element(automation.GetFocusedElement(), hwnd)
    except Exception as e:
        logging.debug(f"Focused field could not be read: {e}")
        return None


def field_from_element(element, hwnd):
    """UI Automation elemanından alan kimliğini çıkarır (konum, hwnd penceresine göre)."""
    try:
        if element.CurrentNativeWindowHandle == hwnd:
            return None  # Odak pencerenin kendisinde: içeride ayırt edilecek alan yok
        rect = element.CurrentBoundingRectangle
        win_left, win_top, _, _ = win32gui.GetWindowRect(hwnd)
        return FieldInfo(
            control_type=element.CurrentControlType,
            automation_id=element.CurrentAutomationId or "",
            name=element.CurrentName or "",
            class_name=element.CurrentClassName or "",
            rect=(rect.left - win_left, rect.top - win_top, rect.right - win_left, rect.bottom - win_top),
            runtime_id=tuple(element.GetRuntimeId() or ()),
        )
    except Exception as e:
        logging.debug(f"Field info could not be read: {e}")
        return None


class FocusReader:
    """Tuş basışlarını sırayla işler: (pencere, başlık) alır, Place üretip on_place'e verir."""

    def __init__(self, on_place, read_field=read_focused_field, automation_factory=create_automation):
        self._on_place = on_place
        self._read_field = read_field
        self._automation_factory = automation_factory
        self._requests = queue.Queue()
        threading.Thread(target=self._run, name="focus-reader", daemon=True).start()

    def submit(self, hwnd, title, need_field):
        self._requests.put((hwnd, title, need_field))

    def _run(self):
        automation = None
        automation_ready = False
        while True:
            hwnd, title, need_field = self._requests.get()
            field = None
            if need_field and hwnd is not None:
                if not automation_ready:
                    automation = self._automation_factory()
                    automation_ready = True
                field = self._read_field(automation, hwnd)
            self._on_place(Place(hwnd, title, field) if hwnd is not None else None)

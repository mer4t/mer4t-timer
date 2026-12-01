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


READ_TIMEOUT_SECONDS = 1.0
FIRST_READ_TIMEOUT_SECONDS = 5.0  # İlk okumada UI Automation hazırlanıyor olabilir


class _FieldWorker:
    """UI Automation çağrılarını yapan thread. Takılırsa terk edilir, yerine yenisi açılır."""

    def __init__(self, read_field, automation_factory):
        self._read_field = read_field
        self._automation_factory = automation_factory
        self._jobs = queue.Queue()
        self.ready = threading.Event()
        threading.Thread(target=self._run, name="focus-field", daemon=True).start()

    def read(self, hwnd):
        result = queue.Queue(maxsize=1)
        self._jobs.put((hwnd, result))
        return result

    def _run(self):
        automation = self._automation_factory()
        self.ready.set()
        while True:
            hwnd, result = self._jobs.get()
            try:
                field = self._read_field(automation, hwnd)
            except Exception:
                field = None
            result.put(field)


class FocusReader:
    """Tuş basışlarını sırayla işler: (pencere, başlık) alır, Place üretip on_place'e verir.

    Alan okuma ayrı bir işçi thread'de yapılır ve en fazla READ_TIMEOUT_SECONDS
    beklenir. Yanıt vermeyen bir uygulama okumayı takarsa o basış alan bilgisi
    olmadan işlenir ve takılan işçinin yerine yenisi açılır; sonraki Enter'lar beklemez.
    """

    def __init__(self, on_place, read_field=read_focused_field, automation_factory=create_automation,
                 timeout=READ_TIMEOUT_SECONDS):
        self._on_place = on_place
        self._read_field = read_field
        self._automation_factory = automation_factory
        self._timeout = timeout
        self._requests = queue.Queue()
        # UI Automation ilk Enter'dan önce hazır olsun diye işçi hemen başlatılır
        self._worker = _FieldWorker(read_field, automation_factory)
        threading.Thread(target=self._run, name="focus-reader", daemon=True).start()

    def submit(self, hwnd, title, need_field):
        self._requests.put((hwnd, title, need_field))

    def _read_with_timeout(self, hwnd):
        if self._worker is None:
            self._worker = _FieldWorker(self._read_field, self._automation_factory)
        timeout = self._timeout if self._worker.ready.is_set() else max(self._timeout, FIRST_READ_TIMEOUT_SECONDS)
        try:
            return self._worker.read(hwnd).get(timeout=timeout)
        except queue.Empty:
            logging.warning("Focused field read timed out; replacing the reader thread")
            self._worker = None  # Takılan thread terk edilir (daemon, program kapanınca biter)
            return None

    def _run(self):
        while True:
            hwnd, title, need_field = self._requests.get()
            if hwnd is None:
                self._on_place(None)
                continue
            field = self._read_with_timeout(hwnd) if need_field else None
            self._on_place(Place(hwnd, title, field))

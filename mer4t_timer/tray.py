"""Sistem tepsisi (saat yanındaki) ikonu; yeni bağımlılık olmadan pywin32 ile.

Gizli pencere ana thread'de oluşturulur. Tk'nin olay döngüsü bu thread'in
Windows mesajlarını da işlediği için tıklamalar doğrudan ana thread'de
çalışır; Tkinter'a güvenle dokunulabilir.
"""
import logging

import win32api
import win32con
import win32gui

WM_TRAY = win32con.WM_USER + 20
CLASS_NAME = "mer4tTimerTray"
FIRST_COMMAND_ID = 1000

# Pencere sınıfı bir kez kaydedilir; mesajlar pencere kimliğine göre doğru ikona yönlendirilir.
# (Sınıfa bir nesnenin metotları bağlansaydı, sonra oluşturulan ikonların tıklamaları
# ilk nesneye giderdi.)
_instances = {}
_class_registered = False


def _window_proc(hwnd, msg, wparam, lparam):
    tray = _instances.get(hwnd)
    if tray is not None and tray._handle(msg, wparam, lparam):
        return 0
    return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)


def _register_class(instance):
    global _class_registered
    if _class_registered:
        return
    window_class = win32gui.WNDCLASS()
    window_class.hInstance = instance
    window_class.lpszClassName = CLASS_NAME
    window_class.lpfnWndProc = _window_proc
    win32gui.RegisterClass(window_class)
    _class_registered = True


class TrayIcon:
    def __init__(self, tooltip, icon_path, on_left_click, menu_items):
        """menu_items: her açılışta çağrılır; [(etiket, fonksiyon), ...] döndürür (None: ayraç)."""
        self._tooltip = tooltip
        self._on_left_click = on_left_click
        self._menu_items = menu_items
        self._commands = {}
        self._taskbar_created = win32gui.RegisterWindowMessage("TaskbarCreated")

        instance = win32api.GetModuleHandle(None)
        _register_class(instance)
        self.hwnd = win32gui.CreateWindow(CLASS_NAME, "mer4t-timer", 0, 0, 0, 0, 0, 0, 0, instance, None)
        _instances[self.hwnd] = self
        try:
            self._icon = win32gui.LoadImage(
                instance, icon_path, win32con.IMAGE_ICON, 0, 0,
                win32con.LR_LOADFROMFILE | win32con.LR_DEFAULTSIZE,
            )
        except win32gui.error:
            self._icon = win32gui.LoadIcon(0, win32con.IDI_APPLICATION)
        self._add()

    def _data(self, flags):
        return (self.hwnd, 0, flags, WM_TRAY, self._icon, self._tooltip)

    def _add(self):
        flags = win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP
        try:
            win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, self._data(flags))
        except win32gui.error as e:
            logging.warning(f"Tray icon could not be added: {e}")

    def set_tooltip(self, text):
        text = text[:120]  # Windows sınırı 128 karakter
        if text == self._tooltip:
            return
        self._tooltip = text
        try:
            win32gui.Shell_NotifyIcon(win32gui.NIM_MODIFY, self._data(win32gui.NIF_TIP))
        except win32gui.error:
            pass

    def remove(self):
        try:
            win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, (self.hwnd, 0))
        except win32gui.error:
            pass
        _instances.pop(self.hwnd, None)
        win32gui.DestroyWindow(self.hwnd)

    def _handle(self, msg, wparam, lparam):
        """Mesajı işlediyse True."""
        if msg == WM_TRAY:
            if lparam == win32con.WM_LBUTTONUP:
                self._on_left_click()
            elif lparam == win32con.WM_RBUTTONUP:
                self._show_menu()
            return True
        if msg == win32con.WM_COMMAND:
            callback = self._commands.get(win32api.LOWORD(wparam))
            if callback is not None:
                callback()
            return True
        if msg == self._taskbar_created:
            self._add()  # Gezgin yeniden başladıysa ikon kaybolmasın
            return True
        return False

    def _show_menu(self):
        menu = win32gui.CreatePopupMenu()
        self._commands = {}
        for index, item in enumerate(self._menu_items()):
            if item is None:
                win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, None)
                continue
            label, callback = item
            command_id = FIRST_COMMAND_ID + index
            win32gui.AppendMenu(menu, win32con.MF_STRING, command_id, label)
            self._commands[command_id] = callback
        x, y = win32gui.GetCursorPos()
        # Windows kuralı: menünün dışına tıklanınca kapanması için pencere öne alınmalı
        win32gui.SetForegroundWindow(self.hwnd)
        win32gui.TrackPopupMenu(menu, win32con.TPM_LEFTALIGN | win32con.TPM_BOTTOMALIGN, x, y, 0, self.hwnd, None)
        win32gui.PostMessage(self.hwnd, win32con.WM_NULL, 0, 0)

"""mer4t-timer başlatıcı."""
import logging
import tkinter as tk
from tkinter import messagebox

from mer4t_timer import winutil
from mer4t_timer.app import AfkTimerApp


def main():
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )
    winutil.enable_dpi_awareness()
    if winutil.acquire_single_instance_lock() is None:
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo("Sayaç", "Program zaten açık.")
        root.destroy()
        return
    AfkTimerApp().run()


if __name__ == "__main__":
    main()

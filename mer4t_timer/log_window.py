"""AFK günlüğü penceresi: detay listesi ve günlük özet."""
import csv
import logging
import os
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

from .chart import AfkChart
from .config import DATE_FORMAT, FONT
from .storage import daily_summary, filter_records, record_years, total_seconds
from .widgets import two_digit_range


def build_tree(parent, theme, columns, height):
    """Başlıklı, kaydırma çubuklu tablo. columns: [(anahtar, başlık, genişlik), ...]"""
    frame = tk.Frame(parent, bg=theme["bg"], padx=10, pady=2)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", height=height)
    for key, heading, width in columns:
        tree.heading(key, text=heading)
        tree.column(key, width=width, anchor="center")
    tree.tag_configure("alt_row", background=theme["tree_alt"])

    scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)
    tree.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")
    return frame, tree


def clear_tree(tree):
    for item in tree.get_children():
        tree.delete(item)


class LogWindowMixin:
    def show_afk_log_window(self):
        win = self.open_child_window("log_win", "Günlük", 700, 560)
        if win is None:
            return
        theme = self.theme

        notebook = ttk.Notebook(win)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_detail = tk.Frame(notebook, bg=theme["bg"])
        notebook.add(tab_detail, text="  📋 Detay  ")
        refresh_detail = self._build_detail_tab(tab_detail, theme)

        tab_summary = tk.Frame(notebook, bg=theme["bg"])
        notebook.add(tab_summary, text="  📊 Günlük Özet  ")
        refresh_summary = self._build_summary_tab(tab_summary, theme)

        tab_chart = tk.Frame(notebook, bg=theme["bg"])
        notebook.add(tab_chart, text="  📈 Grafik  ")
        refresh_chart = self._build_chart_tab(tab_chart, theme)

        self._log_refreshers = (refresh_detail, refresh_summary, refresh_chart)

        # Özet ve grafik sekmesine geçildiğinde güncel veriyle yenile
        def on_tab_change(event):
            index = notebook.index(notebook.select())
            if index == 1:
                refresh_summary()
            elif index == 2:
                refresh_chart()

        notebook.bind("<<NotebookTabChanged>>", on_tab_change)

    # -----------------------------------------------------------------------
    # Grafik sekmesi
    # -----------------------------------------------------------------------
    def _build_chart_tab(self, tab, theme):
        # Dönem seçimi grafiğin üstünde tek satırda
        controls = tk.Frame(tab, bg=theme["bg"], pady=8)
        controls.pack(fill="x", padx=10)
        self.chart = AfkChart(tab, theme, self.afk_log.read_records)
        self.chart_days_var = tk.IntVar(value=self.chart.days)
        for days in (7, 14, 30):
            tk.Radiobutton(
                controls, text=f"Son {days} gün", value=days, variable=self.chart_days_var,
                command=lambda: self.chart.set_days(self.chart_days_var.get()),
                bg=theme["bg"], fg=theme["fg"], selectcolor=theme["btn"],
                activebackground=theme["bg"], activeforeground=theme["fg"],
                font=(FONT, 9), cursor="hand2",
            ).pack(side="left", padx=(0, 8))
        tk.Label(
            controls, text="Ayrıntı için çubukların üzerine gelin",
            bg=theme["bg"], fg=theme["faint"], font=(FONT, 7),
        ).pack(side="right")
        return self.chart.refresh

    # -----------------------------------------------------------------------
    # Detay sekmesi
    # -----------------------------------------------------------------------
    def _build_detail_tab(self, tab, theme):
        filter_frame = tk.Frame(tab, bg=theme["bg"], pady=10)
        filter_frame.pack(fill="x")

        today = datetime.now()
        day_var = tk.StringVar(value=today.strftime("%d"))
        month_var = tk.StringVar(value=today.strftime("%m"))
        year_var = tk.StringVar(value=today.strftime("%Y"))

        summary_frame = tk.Frame(tab, bg=theme["bg"])
        summary_frame.pack(fill="x", padx=10, pady=(0, 4))
        lbl_summary = tk.Label(
            summary_frame,
            text="0 kayıt  |  Toplam: 0 dk AFK",
            font=(FONT, 8),
            bg=theme["bg"], fg=theme["faint"],
        )
        lbl_summary.pack(side="left")

        tree_frame, detail_tree = build_tree(tab, theme, [
            ("tarih", "TARİH", 90),
            ("saat", "SAAT", 70),
            ("sure", "SÜRE(sn)", 70),
            ("pencere", "AFK KALINAN PENCERE", 380),
        ], height=11)
        tree_frame.pack(fill="both", expand=True)

        def refresh_detail(*args):
            clear_tree(detail_tree)
            records = filter_records(
                self.afk_log.read_records(), day_var.get(), month_var.get(), year_var.get(),
            )
            for index, parts in enumerate(records):
                tag = "alt_row" if index % 2 == 1 else ""
                detail_tree.insert("", "end", values=parts, tags=(tag,))
            total = total_seconds(records)
            lbl_summary.config(
                text=f"{len(records)} kayıt  |  Toplam: {total // 60} dk {total % 60} sn AFK"
            )

        combo_opts = {"state": "readonly", "width": 6, "font": (FONT, 9)}
        years = record_years(self.afk_log.read_records(), today.strftime("%Y"))
        filters = [
            (day_var, two_digit_range(1, 32), (10, 2)),
            (month_var, two_digit_range(1, 13), 2),
            (year_var, years, 2),
        ]
        for var, values, padx in filters:
            ttk.Combobox(filter_frame, textvariable=var, values=values, **combo_opts).pack(
                side="left", padx=padx,
            )

        def show_all():
            day_var.set("")
            month_var.set("")
            year_var.set("")

        tk.Button(
            filter_frame, text="Hepsini Göster",
            command=show_all,
            bg=theme["neutral_btn"], fg="white",
            font=(FONT, 8, "bold"),
            bd=0, padx=10,
        ).pack(side="left", padx=10)

        for var in (day_var, month_var, year_var):
            var.trace_add("write", refresh_detail)
        refresh_detail()

        btn_row = tk.Frame(tab, bg=theme["bg"])
        btn_row.pack(fill="x", padx=10, pady=8)

        tk.Button(
            btn_row, text="🗑️ Günlüğü Temizle",
            command=self._clear_log,
            bg=theme["danger_bg"], fg="white",
            font=(FONT, 9, "bold"),
            bd=0, pady=7,
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))

        tk.Button(
            btn_row, text="📤 CSV'ye Aktar",
            command=lambda: self._export_csv(detail_tree),
            bg=theme["info_bg"], fg="white",
            font=(FONT, 9, "bold"),
            bd=0, pady=7,
        ).pack(side="left", fill="x", expand=True, padx=4)

        tk.Button(
            btn_row, text="📁 Klasörü Aç",
            command=self._open_data_folder,
            bg=theme["neutral_btn"], fg="white",
            font=(FONT, 9, "bold"),
            bd=0, pady=7,
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))

        return refresh_detail

    def _clear_log(self):
        if not messagebox.askyesno(
            "Kayıtları Temizle",
            "Geçmiş kayıtlarınızı tamamen silmek istediğinizden emin misiniz?",
        ):
            return
        self.afk_log.clear()
        self.update_stats()
        for refresh in self._log_refreshers:
            refresh()
        messagebox.showinfo("Bilgi", "Kayıt geçmişiniz tertemiz edildi.")

    def _open_data_folder(self):
        """Ayar ve günlük dosyalarının bulunduğu klasörü Dosya Gezgini'nde açar."""
        try:
            os.startfile(self.data_path)
        except OSError as e:
            logging.warning(f"Could not open data folder: {e}")
            messagebox.showerror("Hata", f"Klasör açılamadı:\n{self.data_path}")

    def _export_csv(self, detail_tree):
        rows = [detail_tree.item(row_id, "values") for row_id in detail_tree.get_children()]
        if not rows:
            messagebox.showinfo("Dışa Aktar", "Dışa aktarılacak kayıt yok.")
            return
        file_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV Dosyası", "*.csv")],
            initialfile=f"afk_kayitlari_{datetime.now().strftime('%Y%m%d')}.csv",
            title="CSV Olarak Kaydet",
        )
        if not file_path:
            return
        try:
            with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["Tarih", "Saat", "Süre (sn)", "Pencere"])
                writer.writerows(rows)
            messagebox.showinfo("Dışa Aktar", f"{len(rows)} kayıt başarıyla aktarıldı.")
        except Exception as e:
            logging.warning(f"CSV export failed: {e}")
            messagebox.showerror("Hata", f"Dışa aktarma başarısız: {e}")

    # -----------------------------------------------------------------------
    # Günlük özet sekmesi
    # -----------------------------------------------------------------------
    def _build_summary_tab(self, tab, theme):
        tree_frame, summary_tree = build_tree(tab, theme, [
            ("tarih", "TARİH", 120),
            ("afk_sayisi", "AFK SAYISI", 100),
            ("toplam_dk", "TOPLAM AFK", 130),
            ("en_uzun_sn", "EN UZUN (sn)", 120),
        ], height=14)
        tree_frame.configure(pady=10)
        tree_frame.pack(fill="both", expand=True)
        summary_tree.tag_configure("today_row", background=theme["today_bg"], foreground=theme["today_fg"])

        def refresh_summary(*args):
            clear_tree(summary_tree)
            today_str = datetime.now().strftime(DATE_FORMAT)
            for index, (date_key, info) in enumerate(daily_summary(self.afk_log.read_records())):
                if date_key == today_str:
                    tag = "today_row"
                else:
                    tag = "alt_row" if index % 2 == 1 else ""
                total_str = f"{info['total'] // 60} dk {info['total'] % 60} sn"
                summary_tree.insert("", "end", values=(
                    date_key,
                    info["count"],
                    total_str,
                    info["max"],
                ), tags=(tag,))

        refresh_summary()
        return refresh_summary

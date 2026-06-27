# -*- coding: utf-8 -*-
"""
Q-Salt — metoda solna (rozcienczenia) do wyznaczania przeplywu Q.
Pythonowy odpowiednik programu MATLAB QSALT_GUI (Fundacja forScience).

Uruchomienie:  dwuklik na pliku  Q-Salt.pyw   (lub:  python Q-Salt.pyw)

Trzy zakladki:
  1) Obliczenia Q     — plik 'data', parametry, Q (L/s i m3/s), niepewnosc, QC, wykresy
  2) Przygotowanie    — surowy plik rejestratora + poziomy kalibracji -> plik 'data'
  3) Tryb wsadowy     — wiele plikow z tymi samymi parametrami -> tabela zbiorcza
"""

import os
import sys
import traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

import qsalt_core as core
import prepare_data as prep
import export_results as exporter
import batch
import session

FILETYPES_IN = [("Dane", "*.xls *.xlsx *.csv"), ("Wszystkie", "*.*")]


# ===========================================================================
class QSaltApp(ttk.Frame):
    def __init__(self, master):
        super().__init__(master, padding=8)
        self.pack(fill="both", expand=True)
        self.input_path = tk.StringVar()
        self._last_params = None   # ostatnio uzyte parametry (do eksportu)
        self._last_result = None   # ostatni wynik obliczen (do eksportu)

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)
        self.tab_calc = ttk.Frame(nb, padding=8)
        self.tab_prep = ttk.Frame(nb, padding=8)
        self.tab_batch = ttk.Frame(nb, padding=8)
        nb.add(self.tab_calc, text="  Obliczenia Q  ")
        nb.add(self.tab_prep, text="  Przygotowanie danych  ")
        nb.add(self.tab_batch, text="  Tryb wsadowy  ")

        self._build_calc_tab()
        self._build_prep_tab()
        self._build_batch_tab()

    # ------------------------------------------------------------------ CALC
    def _build_calc_tab(self):
        left = ttk.Frame(self.tab_calc)
        left.pack(side="left", fill="y", padx=(0, 10))

        ttk.Button(left, text="Wczytaj plik danych (.xls/.xlsx/.csv)…",
                   command=self._pick_input).pack(fill="x")
        ttk.Label(left, textvariable=self.input_path, foreground="#555",
                  wraplength=260).pack(fill="x", pady=(2, 8))

        # metoda pomiaru + wiele sond
        mrow = ttk.Frame(left)
        mrow.pack(fill="x", pady=(0, 4))
        ttk.Label(mrow, text="Metoda:").pack(side="left")
        self.method = tk.StringVar(value="slug")
        ttk.Combobox(mrow, textvariable=self.method, width=8, state="readonly",
                     values=["slug", "CRI"]).pack(side="left", padx=(4, 8))
        self.probe_paths = []
        ttk.Button(mrow, text="Sondy…", width=8,
                   command=self._pick_probes).pack(side="left")
        self.lbl_probes = ttk.Label(left, text="", foreground="#555", wraplength=260)
        self.lbl_probes.pack(fill="x")

        # parametry CRI (uzywane gdy metoda=CRI)
        cri = ttk.LabelFrame(left, text="CRI — wstrzykniecie ciagle", padding=6)
        cri.pack(fill="x", pady=(4, 0))
        ttk.Label(cri, text="Strumien q").grid(row=0, column=0, sticky="w")
        self.cri_rate = tk.StringVar(value="50")
        ttk.Entry(cri, textvariable=self.cri_rate, width=8).grid(row=0, column=1)
        self.cri_unit = tk.StringVar(value="ml/s")
        ttk.Combobox(cri, textvariable=self.cri_unit, width=7, state="readonly",
                     values=list(core.RATE_UNIT_TO_M3S.keys())).grid(
            row=0, column=2, padx=(4, 0))
        ttk.Label(cri, text="u(q) [%]").grid(row=1, column=0, sticky="w", pady=(3, 0))
        self.cri_urate = tk.StringVar(value="0")
        ttk.Entry(cri, textvariable=self.cri_urate, width=8).grid(
            row=1, column=1, pady=(3, 0))

        # pola parametrow: (etykieta, klucz, wartosc domyslna)
        self.fields = {}
        specs = [
            ("Krok czasowy  TimeInt [s]", "time_interval", "1"),
            ("Objetosc wstrzyknieta  Volume", "injected_volume", "1000"),
            ("Woda ze strumienia  Vol_0 [ml]", "stream_water_0", "1900"),
            ("Roztwor pierwotny  X [ml]", "salt_injected", "30"),
            ("Woda w naczyniu kalibr.  Vol_c [ml]", "calib_water", "1900"),
            ("Krok kalibracji  Y [ml]", "calib_step", "1"),
            ("Laczna obj. wtorna  Y_tot [ml]", "calib_total", "27"),
        ]
        form = ttk.LabelFrame(left, text="Parametry pomiaru", padding=8)
        form.pack(fill="x")
        for i, (label, key, default) in enumerate(specs):
            ttk.Label(form, text=label).grid(row=i, column=0, sticky="w", pady=2)
            var = tk.StringVar(value=default)
            ttk.Entry(form, textvariable=var, width=10).grid(
                row=i, column=1, padx=(6, 0), pady=2)
            self.fields[key] = var
        # jednostka objetosci wstrzyknietej (decyduje o jednostce Q)
        r = len(specs)
        ttk.Label(form, text="Jednostka Volume").grid(
            row=r, column=0, sticky="w", pady=2)
        self.volume_unit = tk.StringVar(value="ml")
        ttk.Combobox(form, textvariable=self.volume_unit, width=7, state="readonly",
                     values=["ml", "l", "m3"]).grid(row=r, column=1, padx=(6, 0))
        # tryb tla: srednia (MATLAB) lub interpolacja liniowa dryfu
        ttk.Label(form, text="Tryb tla").grid(row=r + 1, column=0, sticky="w", pady=2)
        self.background_mode = tk.StringVar(value="mean")
        ttk.Combobox(form, textvariable=self.background_mode, width=7,
                     state="readonly", values=["mean", "linear"]).grid(
            row=r + 1, column=1, padx=(6, 0))

        # wejscia niepewnosci typu B (GUM) — wzgledne, w procentach
        unc = ttk.LabelFrame(left, text="Niepewnosc typ B [%] (GUM)", padding=6)
        unc.pack(fill="x", pady=(6, 0))
        self.unc_fields = {}
        for i, (label, key) in enumerate([
                ("Objetosc V", "u_volume_rel"),
                ("Stezenie/kalibr.", "u_conc_rel"),
                ("Czas", "u_time_rel")]):
            ttk.Label(unc, text=label).grid(row=i, column=0, sticky="w", pady=1)
            v = tk.StringVar(value="0")
            ttk.Entry(unc, textvariable=v, width=7).grid(row=i, column=1, padx=(6, 0))
            self.unc_fields[key] = v

        pbtn = ttk.Frame(left)
        pbtn.pack(fill="x", pady=(4, 0))
        ttk.Button(pbtn, text="Zapisz parametry…", command=self._save_params).pack(
            side="left", expand=True, fill="x", padx=(0, 2))
        ttk.Button(pbtn, text="Wczytaj parametry…", command=self._load_params).pack(
            side="left", expand=True, fill="x", padx=(2, 0))

        ttk.Button(left, text="OBLICZ  Q", command=self._calculate).pack(
            fill="x", pady=(10, 4))
        self.btn_export = ttk.Button(left, text="Eksportuj wyniki…  (PDF / Excel)",
                                     command=self._export, state="disabled")
        self.btn_export.pack(fill="x", pady=(0, 6))

        res = ttk.LabelFrame(left, text="Wynik", padding=8)
        res.pack(fill="x")
        self.lbl_Q = ttk.Label(res, text="Q = —", font=("Segoe UI", 13, "bold"))
        self.lbl_Q.pack(anchor="w")
        self.lbl_Q2 = ttk.Label(res, text="", font=("Segoe UI", 10))
        self.lbl_Q2.pack(anchor="w")
        self.lbl_k = ttk.Label(res, text="k = —")
        self.lbl_k.pack(anchor="w")
        self.lbl_extra = ttk.Label(res, text="", foreground="#555")
        self.lbl_extra.pack(anchor="w")

        qc = ttk.LabelFrame(left, text="Kontrola jakosci", padding=8)
        qc.pack(fill="x", pady=(6, 0))
        self.lbl_qc = ttk.Label(qc, text="—", wraplength=270, justify="left")
        self.lbl_qc.pack(anchor="w")

        # wykresy
        self.fig = Figure(figsize=(6.4, 5.2), dpi=100)
        self.ax_wave = self.fig.add_subplot(211)
        self.ax_cal = self.fig.add_subplot(212)
        self.fig.tight_layout(pad=2.5)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.tab_calc)
        self.canvas.get_tk_widget().pack(side="right", fill="both", expand=True)
        self._draw_empty()

    def _draw_empty(self):
        for ax, title, xl in ((self.ax_wave, "Fala solna", "Czas [s]"),
                              (self.ax_cal, "Kalibracja", "Krok kalibracji")):
            ax.clear()
            ax.set_title(title)
            ax.set_xlabel(xl)
            ax.set_ylabel("Przewodnosc [uS/cm]")
            ax.grid(True, alpha=0.3)
        self.canvas.draw()

    def _pick_input(self):
        path = filedialog.askopenfilename(
            title="Wybierz plik z danymi (arkusz 'data')", filetypes=FILETYPES_IN)
        if path:
            self.input_path.set(path)

    def _pick_probes(self):
        paths = filedialog.askopenfilenames(
            title="Wybierz pliki sond (ten sam przekroj)", filetypes=FILETYPES_IN)
        self.probe_paths = list(paths)
        if self.probe_paths:
            self.lbl_probes.config(
                text=f"Sondy ({len(self.probe_paths)}): test wymieszania (slug)")
        else:
            self.lbl_probes.config(text="")

    def _read_params(self) -> core.QSaltParams:
        vals = {}
        for key, var in self.fields.items():
            txt = var.get().strip().replace(",", ".")
            vals[key] = float(txt)
        vals["volume_unit"] = self.volume_unit.get()
        vals["background_mode"] = self.background_mode.get()
        for key, var in self.unc_fields.items():     # % -> ulamek
            txt = var.get().strip().replace(",", ".") or "0"
            vals[key] = float(txt) / 100.0
        return core.QSaltParams(**vals)

    def _save_params(self):
        try:
            params = self._read_params()
        except ValueError:
            messagebox.showwarning("Q-Salt", "Najpierw uzupelnij parametry liczbami.")
            return
        path = filedialog.asksaveasfilename(
            title="Zapisz parametry", defaultextension=".json",
            filetypes=[("Parametry Q-Salt", "*.json")])
        if path:
            session.save_params(path, params)
            messagebox.showinfo("Q-Salt", f"Zapisano parametry:\n{path}")

    def _load_params(self):
        path = filedialog.askopenfilename(
            title="Wczytaj parametry", filetypes=[("Parametry Q-Salt", "*.json")])
        if not path:
            return
        try:
            p = session.load_params(path)
            for key, var in self.fields.items():
                var.set(f"{getattr(p, key):g}")
            self.volume_unit.set(p.volume_unit)
            self.background_mode.set(p.background_mode)
            for key, var in self.unc_fields.items():
                var.set(f"{getattr(p, key) * 100:g}")
        except Exception as e:
            messagebox.showerror("Q-Salt — blad", str(e))

    def _calculate(self):
        try:
            if not self.input_path.get():
                messagebox.showwarning("Q-Salt", "Najpierw wczytaj plik z danymi.")
                return
            params = self._read_params()
            extra_warn = []     # dodatkowe ostrzezenia (np. wymieszanie sond)

            if self.probe_paths and self.method.get() == "slug":
                # wiele sond -> test wymieszania
                waves, times = [], []
                for p in self.probe_paths:
                    s, c, t = core.load_input_file_with_time(p)
                    waves.append(s)
                    times.append(t)
                    calc = c
                mp = core.compute_multiprobe(params, waves, calc,
                                             time_list=times)
                r = mp.aggregate
                if mp.cv > 0.05:
                    extra_warn.append(("warn",
                                       f"Rozjazd sond CV={mp.cv*100:.1f}% (>5%) — "
                                       f"niepelne wymieszanie, Q niepewne."))
                else:
                    extra_warn.append(("ok",
                                       f"Zgodnosc {mp.n_probes} sond: CV="
                                       f"{mp.cv*100:.1f}% (wymieszanie OK)."))
            elif self.method.get() == "CRI":
                cri = core.CRIParams(
                    injection_rate=float(self.cri_rate.get().replace(",", ".")),
                    rate_unit=self.cri_unit.get(),
                    u_rate_rel=float(self.cri_urate.get().replace(",", ".") or 0) / 100)
                salt, calc, _ = core.load_input_file_with_time(self.input_path.get())
                r = core.compute_cri(params, cri, salt, calc)
            else:
                salt, calc, time_s = core.load_input_file_with_time(
                    self.input_path.get())
                r = core.compute(params, salt, calc, time_s=time_s)

            self._last_params = params
            self._last_result = r
            self.btn_export.config(state="normal")

            dom_name, dom_u = core.dominant_uncertainty(r)
            self.lbl_Q.config(
                text=f"Q = {r.Q_ls:.4g} ± {r.U95_m3s*1000:.2g} L/s  (U, k=2)")
            self.lbl_Q2.config(
                text=(f"    = {r.Q_m3s:.4g} m3/s   "
                      f"niepewnosc zlozona ±{r.u_combined_rel*100:.2f}% "
                      f"(dominuje: {dom_name})"))
            self.lbl_k.config(text=f"k = {r.k:.6e}  (±{r.k_stderr:.2g})  "
                                   f"[{r.method}]")
            if r.method == "CRI":
                detail = (f"EC plateau = {r.plateau_ec:.1f} uS/cm\n"
                          f"ECbg = {r.ec_background:.2f} uS/cm\n"
                          f"RC plateau = {r.k*(r.plateau_ec-r.ec_background):.2e}\n"
                          f"R^2 kalibracji = {r.r_squared:.5f}")
            else:
                if r.integration_method == "trapez":
                    integ = (f"calka: trapez (os czasu), krok ~{r.dt_median:.0f}s"
                             + (f", {r.n_gaps} luk" if r.n_gaps else ""))
                else:
                    integ = f"calka: staly krok {params.time_interval:g}s"
                detail = (f"ECbg = {r.ec_background:.2f} uS/cm  (tlo: "
                          f"{r.background_mode})\n"
                          f"suma (EC-ECbg) = {r.sum_real_ec:.1f}\n"
                          f"R^2 kalibracji = {r.r_squared:.5f}\n{integ}\n"
                          f"wplyw dryfu tla na Q: {r.bg_drift_rel*100:.2f}%")
            self.lbl_extra.config(text=detail)

            # kontrola jakosci
            checks = extra_warn + core.quality_checks(r)
            icon = {"ok": "OK:", "warn": "UWAGA:", "error": "BLAD:"}
            color = {"ok": "#1a7f37", "warn": "#9a6700", "error": "#cf222e"}
            worst = "ok"
            for lvl, _ in checks:
                if lvl == "error":
                    worst = "error"
                elif lvl == "warn" and worst != "error":
                    worst = "warn"
            self.lbl_qc.config(
                text="\n".join(f"{icon[l]} {m}" for l, m in checks),
                foreground=color[worst])

            # wykres fali solnej + linia tla
            self.ax_wave.clear()
            self.ax_wave.plot(r.salt_wave_ec, color="red", lw=1)
            if r.background_mode == "linear" and r.ec_bg_vector is not None:
                self.ax_wave.plot(r.ec_bg_vector, color="gray", ls="--", lw=1,
                                  label="tlo (linear)")
            else:
                self.ax_wave.axhline(r.ec_background, color="gray", ls="--", lw=1,
                                     label=f"tlo {r.ec_background:.0f}")
            if r.method == "CRI":
                self.ax_wave.axhline(r.plateau_ec, color="green", ls=":", lw=1.2,
                                     label=f"plateau {r.plateau_ec:.0f}")
            self.ax_wave.set_title("Fala solna")
            self.ax_wave.set_xlabel("Czas [s]")
            self.ax_wave.set_ylabel("Przewodnosc [uS/cm]")
            self.ax_wave.grid(True, alpha=0.3)
            self.ax_wave.legend(fontsize=8)

            # wykres kalibracji + linia regresji
            self.ax_cal.clear()
            self.ax_cal.plot(r.calib_ec, "o", color="k", markerfacecolor="r",
                             ms=4, label="pomiar")
            if r.k != 0:
                rc_line = r.relative_conc
                self.ax_cal.set_xlabel("EC kalibracji [uS/cm]")
                self.ax_cal.set_ylabel("Wzgledne stezenie RC")
                self.ax_cal.clear()
                self.ax_cal.plot(r.calib_ec, rc_line, "o", color="k",
                                 markerfacecolor="r", ms=4, label="RC vs EC")
                xs = np.linspace(r.calib_ec.min(), r.calib_ec.max(), 50)
                # linia regresji: RC = k*EC + b ; b z punktu sredniego
                b = rc_line.mean() - r.k * r.calib_ec.mean()
                self.ax_cal.plot(xs, r.k * xs + b, "-", color="C0", lw=1,
                                 label=f"k={r.k:.3e}")
            self.ax_cal.set_title("Kalibracja  (RC vs EC)")
            self.ax_cal.set_xlabel("EC kalibracji [uS/cm]")
            self.ax_cal.set_ylabel("Wzgledne stezenie RC")
            self.ax_cal.grid(True, alpha=0.3)
            self.ax_cal.legend(fontsize=8)

            self.fig.tight_layout(pad=2.5)
            self.canvas.draw()
        except Exception as e:
            messagebox.showerror("Q-Salt — blad", f"{e}\n\n{traceback.format_exc()}")

    def _export(self):
        if self._last_result is None:
            messagebox.showinfo("Q-Salt", "Najpierw wykonaj obliczenie.")
            return
        src = self.input_path.get()
        default = os.path.splitext(os.path.basename(src))[0] + "-raport.pdf"
        path = filedialog.asksaveasfilename(
            title="Eksportuj wyniki", initialfile=default, defaultextension=".pdf",
            filetypes=[("Raport PDF", "*.pdf"), ("Arkusz Excel", "*.xlsx")])
        if not path:
            return
        try:
            saved = exporter.export_results(
                path, self._last_params, self._last_result, source_file=src)
            if messagebox.askyesno("Q-Salt", f"Zapisano:\n{saved}\n\nOtworzyc plik?"):
                os.startfile(saved)  # noqa: only Windows; ignore elsewhere
        except AttributeError:
            messagebox.showinfo("Q-Salt", f"Zapisano: {saved}")
        except Exception as e:
            messagebox.showerror("Q-Salt — blad", f"{e}\n\n{traceback.format_exc()}")

    # ------------------------------------------------------------------ PREP
    def _build_prep_tab(self):
        self.prep_qfile = tk.StringVar()
        self.prep_out = tk.StringVar()
        self.prep_calfile = tk.StringVar()

        f = ttk.Frame(self.tab_prep)
        f.pack(side="left", fill="y", padx=(0, 10))

        ttk.Label(f, text="1. Surowy plik pomiarowy (fala solna):").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 2))
        ttk.Entry(f, textvariable=self.prep_qfile, width=46).grid(
            row=1, column=0, sticky="we")
        ttk.Button(f, text="Wybierz…", command=self._prep_pick_q).grid(
            row=1, column=1, padx=4)

        ttk.Label(f, text="2. Poziomy EC kalibracji (po przecinku, kolejne kroki):"
                  ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(10, 2))
        self.prep_calib = tk.Text(f, height=5, width=48)
        self.prep_calib.grid(row=3, column=0, columnspan=2, sticky="we")
        self.prep_calib.insert("1.0",
                               "163,249,332,417,501,584,666,748,830,911,991")

        det = ttk.LabelFrame(f, text="…lub wykryj automatycznie z pliku kalibr.",
                             padding=6)
        det.grid(row=4, column=0, columnspan=2, sticky="we", pady=(8, 0))
        ttk.Entry(det, textvariable=self.prep_calfile, width=30).grid(
            row=0, column=0, sticky="we")
        ttk.Button(det, text="Plik…", command=self._prep_pick_cal).grid(
            row=0, column=1, padx=3)
        ttk.Label(det, text="Liczba krokow:").grid(row=1, column=0, sticky="e",
                                                   pady=(4, 0))
        self.prep_nsteps = tk.StringVar(value="27")
        ttk.Entry(det, textvariable=self.prep_nsteps, width=6).grid(
            row=1, column=1, sticky="w", pady=(4, 0))
        ttk.Button(det, text="Wykryj plateau i wczytaj do pola powyzej",
                   command=self._prep_detect).grid(
            row=2, column=0, columnspan=2, sticky="we", pady=(6, 0))
        det.columnconfigure(0, weight=1)

        ttk.Label(f, text="3. Plik wynikowy:").grid(
            row=5, column=0, columnspan=2, sticky="w", pady=(10, 2))
        ttk.Entry(f, textvariable=self.prep_out, width=46).grid(
            row=6, column=0, sticky="we")
        ttk.Button(f, text="Zapisz jako…", command=self._prep_pick_out).grid(
            row=6, column=1, padx=4)

        opts = ttk.Frame(f)
        opts.grid(row=7, column=0, columnspan=2, sticky="w", pady=6)
        self.prep_trim = tk.BooleanVar(value=True)
        self.prep_time = tk.BooleanVar(value=False)
        self.prep_ec25 = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="Przytnij baseline fali",
                        variable=self.prep_trim).grid(row=0, column=0, sticky="w")
        ttk.Checkbutton(opts, text="Dolacz os czasu (calka trapezowa)",
                        variable=self.prep_time).grid(row=1, column=0, sticky="w")
        ttk.Checkbutton(opts, text="Kompensacja EC->EC25 (z 'EC Abs' + temperatura)",
                        variable=self.prep_ec25).grid(row=2, column=0, sticky="w")

        ttk.Button(f, text="PRZYGOTUJ PLIK", command=self._prep_build).grid(
            row=8, column=0, sticky="w", pady=8)
        self.prep_status = ttk.Label(f, text="", foreground="#1a7f37",
                                     wraplength=360, justify="left")
        self.prep_status.grid(row=9, column=0, columnspan=2, sticky="w")
        f.columnconfigure(0, weight=1)

        # podglad detekcji plateau
        self.prep_fig = Figure(figsize=(5.2, 4.2), dpi=100)
        self.prep_ax = self.prep_fig.add_subplot(111)
        self.prep_ax.set_title("Podglad detekcji plateau")
        self.prep_ax.set_xlabel("Czas [s]")
        self.prep_ax.set_ylabel("EC [uS/cm]")
        self.prep_ax.grid(True, alpha=0.3)
        self.prep_fig.tight_layout()
        self.prep_canvas = FigureCanvasTkAgg(self.prep_fig, master=self.tab_prep)
        self.prep_canvas.get_tk_widget().pack(side="right", fill="both", expand=True)

    def _prep_pick_q(self):
        path = filedialog.askopenfilename(
            title="Surowy plik pomiarowy", filetypes=FILETYPES_IN)
        if path:
            self.prep_qfile.set(path)
            if not self.prep_out.get():
                self.prep_out.set(os.path.splitext(path)[0] + "-data.xlsx")

    def _prep_pick_cal(self):
        path = filedialog.askopenfilename(
            title="Surowy plik kalibracyjny", filetypes=FILETYPES_IN)
        if path:
            self.prep_calfile.set(path)

    def _prep_detect(self):
        try:
            cal = self.prep_calfile.get().strip()
            if not cal:
                messagebox.showwarning("Q-Salt", "Wskaz surowy plik kalibracyjny.")
                return
            n = int(float(self.prep_nsteps.get())) if self.prep_nsteps.get() else None
            raw = prep.read_logger_ec(cal)
            levels = prep.detect_plateaus(raw, n_steps=n)
            if len(levels) == 0:
                messagebox.showwarning("Q-Salt", "Nie wykryto plateau — wpisz recznie.")
                return
            self.prep_calib.delete("1.0", "end")
            self.prep_calib.insert("1.0", ",".join(f"{x:.0f}" for x in levels))

            # podglad: surowy przebieg + wykryte poziomy
            self.prep_ax.clear()
            self.prep_ax.plot(raw, color="steelblue", lw=0.8, label="EC (surowe)")
            for lv in levels:
                self.prep_ax.axhline(lv, color="red", lw=0.6, alpha=0.5)
            self.prep_ax.set_title(f"Wykryto {len(levels)} plateau")
            self.prep_ax.set_xlabel("Czas [s]")
            self.prep_ax.set_ylabel("EC [uS/cm]")
            self.prep_ax.grid(True, alpha=0.3)
            self.prep_ax.legend(fontsize=8)
            self.prep_fig.tight_layout()
            self.prep_canvas.draw()
            self.prep_status.config(
                foreground="#9a6700",
                text=f"Wykryto {len(levels)} poziomow — SPRAWDZ podglad i popraw "
                     f"recznie, jesli trzeba.")
        except Exception as e:
            messagebox.showerror("Q-Salt — blad", f"{e}\n\n{traceback.format_exc()}")

    def _prep_pick_out(self):
        path = filedialog.asksaveasfilename(
            title="Zapisz plik danych", defaultextension=".xlsx",
            filetypes=[("Excel", "*.xlsx")])
        if path:
            self.prep_out.set(path)

    def _prep_build(self):
        try:
            qfile = self.prep_qfile.get().strip()
            out = self.prep_out.get().strip()
            if not qfile or not out:
                messagebox.showwarning("Q-Salt", "Podaj plik wejsciowy i wynikowy.")
                return
            raw = self.prep_calib.get("1.0", "end").replace(";", ",")
            levels = [float(x) for x in raw.split(",") if x.strip()]
            if not levels:
                messagebox.showwarning("Q-Salt", "Podaj poziomy kalibracji.")
                return
            prep.build_from_raw(qfile, levels, out, trim=self.prep_trim.get(),
                                include_time=self.prep_time.get(),
                                ec25=self.prep_ec25.get())
            extra = ("".join([" +czas" if self.prep_time.get() else "",
                              " +EC25" if self.prep_ec25.get() else ""]))
            self.prep_status.config(
                foreground="#1a7f37",
                text=f"OK — zapisano: {out}  ({len(levels)} krokow kalibracji){extra}")
        except Exception as e:
            messagebox.showerror("Q-Salt — blad", f"{e}\n\n{traceback.format_exc()}")

    # ----------------------------------------------------------------- BATCH
    def _build_batch_tab(self):
        f = self.tab_batch
        self.batch_files = []

        ttk.Label(f, text="Tryb wsadowy — policz Q dla wielu plikow z TYMI SAMYMI "
                          "parametrami (z zakladki Obliczenia Q).",
                  wraplength=720).pack(anchor="w")

        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=8)
        ttk.Button(bar, text="Dodaj pliki…", command=self._batch_add).pack(side="left")
        ttk.Button(bar, text="Wyczysc", command=self._batch_clear).pack(
            side="left", padx=4)
        ttk.Button(bar, text="POLICZ WSZYSTKIE", command=self._batch_run).pack(
            side="left", padx=4)
        ttk.Button(bar, text="Eksportuj tabele…", command=self._batch_export).pack(
            side="left", padx=4)

        cols = ("plik", "Q_ls", "Q_m3s", "niepewnosc_%", "k", "R2", "uwagi")
        self.batch_tree = ttk.Treeview(f, columns=cols, show="headings", height=16)
        widths = {"plik": 200, "Q_ls": 90, "Q_m3s": 90, "niepewnosc_%": 90,
                  "k": 110, "R2": 80, "uwagi": 320}
        heads = {"plik": "Plik", "Q_ls": "Q [L/s]", "Q_m3s": "Q [m3/s]",
                 "niepewnosc_%": "± %", "k": "k", "R2": "R^2", "uwagi": "Uwagi / blad"}
        for c in cols:
            self.batch_tree.heading(c, text=heads[c])
            self.batch_tree.column(c, width=widths[c],
                                   anchor="w" if c in ("plik", "uwagi") else "e")
        self.batch_tree.pack(fill="both", expand=True)
        self.batch_rows = []

    def _batch_add(self):
        paths = filedialog.askopenfilenames(
            title="Wybierz pliki danych", filetypes=FILETYPES_IN)
        for p in paths:
            if p not in self.batch_files:
                self.batch_files.append(p)
        self._batch_refresh_list()

    def _batch_clear(self):
        self.batch_files = []
        self.batch_rows = []
        self._batch_refresh_list()

    def _batch_refresh_list(self):
        for it in self.batch_tree.get_children():
            self.batch_tree.delete(it)
        for p in self.batch_files:
            self.batch_tree.insert("", "end",
                                   values=(os.path.basename(p), "", "", "", "", "", ""))

    def _batch_run(self):
        if not self.batch_files:
            messagebox.showinfo("Q-Salt", "Najpierw dodaj pliki.")
            return
        try:
            params = self._read_params()
        except ValueError:
            messagebox.showwarning("Q-Salt", "Uzupelnij parametry w zakladce "
                                              "Obliczenia Q.")
            return
        self.batch_rows = batch.process_files(self.batch_files, params)
        for it in self.batch_tree.get_children():
            self.batch_tree.delete(it)
        for row in self.batch_rows:
            if "error" in row:
                vals = (row["plik"], "", "", "", "", "", "BLAD: " + row["error"])
            else:
                vals = (row["plik"], f"{row['Q_ls']:.3f}", f"{row['Q_m3s']:.4g}",
                        f"{row['niepewnosc_%']:.2f}", f"{row['k']:.3e}",
                        f"{row['R2']:.4f}", row["ostrzezenia"])
            self.batch_tree.insert("", "end", values=vals)

    def _batch_export(self):
        if not self.batch_rows:
            messagebox.showinfo("Q-Salt", "Najpierw policz (POLICZ WSZYSTKIE).")
            return
        path = filedialog.asksaveasfilename(
            title="Eksportuj tabele zbiorcza", defaultextension=".xlsx",
            filetypes=[("Excel", "*.xlsx")])
        if not path:
            return
        try:
            batch.export_summary_xlsx(path, self.batch_rows, self._read_params())
            if messagebox.askyesno("Q-Salt", f"Zapisano:\n{path}\n\nOtworzyc?"):
                os.startfile(path)
        except Exception as e:
            messagebox.showerror("Q-Salt — blad", f"{e}\n\n{traceback.format_exc()}")


# ===========================================================================
def _selftest():
    """Smoke-test: zbuduj aplikację bez pętli zdarzeń i zamknij. Zwraca kod 0/1.
    Używane do weryfikacji spakowanego .exe (Q-Salt.exe --selftest)."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        root = tk.Tk()
        root.withdraw()
        app = QSaltApp(root)
        root.update_idletasks()
        assert hasattr(app, "btn_export") and hasattr(app, "batch_tree")
        root.destroy()
        print("Q-Salt selftest: OK")
        return 0
    except Exception:
        traceback.print_exc()
        print("Q-Salt selftest: FAIL")
        return 1


def main():
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    root = tk.Tk()
    root.title("Q-Salt — metoda solna (forScience)")
    root.geometry("1024x680")
    try:
        ttk.Style().theme_use("vista")
    except tk.TclError:
        pass
    QSaltApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

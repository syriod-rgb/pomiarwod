# -*- coding: utf-8 -*-
"""
export_results.py
=================
Eksport wynikow obliczen metody solnej (Q-Salt) do:
  - PDF   — raport jednostronicowy: parametry, wyniki, wykresy (fala solna + kalibracja),
  - XLSX  — arkusze: 'Wyniki' (parametry + wyniki), 'Fala solna', 'Kalibracja'.

PDF korzysta z matplotlib (juz wymagany), XLSX z openpyxl. Brak nowych zaleznosci.
Funkcja `export_results(path, ...)` sama wybiera format po rozszerzeniu pliku.
"""

from __future__ import annotations

import os
from datetime import datetime

import numpy as np

from qsalt_core import QSaltParams, QSaltResult, quality_checks


# etykiety parametrow (klucz -> opis) w kolejnosci jak w GUI
PARAM_LABELS = [
    ("time_interval", "Krok czasowy TimeInt [s]"),
    ("injected_volume", "Objetosc wstrzyknieta Volume"),
    ("stream_water_0", "Woda ze strumienia Vol_0 [ml]"),
    ("salt_injected", "Roztwor pierwotny X [ml]"),
    ("calib_water", "Woda w naczyniu kalibr. Vol_c [ml]"),
    ("calib_step", "Krok kalibracji Y [ml]"),
    ("calib_total", "Laczna obj. wtorna Y_tot [ml]"),
]


def _integ_text(result: QSaltResult) -> str:
    """Opis metody całkowania / wyznaczenia Q do raportu."""
    if result.method == "CRI":
        rc = result.k * (result.plateau_ec - result.ec_background)
        return (f"Metoda: CRI (wstrzykniecie ciagle); EC plateau "
                f"{result.plateau_ec:.1f} uS/cm, RC={rc:.2e}")
    if result.integration_method == "trapez":
        s = f"Całka: trapez (oś czasu), krok ~{result.dt_median:.0f}s"
        if result.n_gaps:
            s += f", {result.n_gaps} luk"
        return s
    return "Całka: stały krok (suma prostokątna, jak MATLAB)"


def _regression_line(result: QSaltResult):
    """Punkty linii regresji RC = k*EC + b dla wykresu kalibracji."""
    ec = result.calib_ec
    b = result.relative_conc.mean() - result.k * ec.mean()
    xs = np.linspace(ec.min(), ec.max(), 50)
    return xs, result.k * xs + b


# ---------------------------------------------------------------------------
def export_pdf(path: str, params: QSaltParams, result: QSaltResult,
               source_file: str = "") -> None:
    """Zapisuje jednostronicowy raport PDF z wynikami i wykresami."""
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_pdf import PdfPages

    fig = Figure(figsize=(8.27, 11.69), dpi=150)  # A4 pionowo

    # --- naglowek + tekst ---
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    head = fig.add_axes([0.06, 0.66, 0.88, 0.30])
    head.axis("off")
    lines = [
        ("Q-Salt — raport metody solnej", 15, "bold"),
        (f"Data raportu: {stamp}", 9, "normal"),
        (f"Plik zrodlowy: {os.path.basename(source_file)}" if source_file else "",
         9, "normal"),
        ("", 4, "normal"),
        ("WYNIK", 12, "bold"),
        (f"Q = {result.Q_ls:.4g} +/- {result.U95_m3s*1000:.2g} L/s  (U, k=2)",
         13, "bold"),
        (f"Q = {result.Q_m3s:.4g} m3/s   (niepewnosc zlozona "
         f"±{result.u_combined_rel*100:.2f}%)", 11, "normal"),
        (f"k = {result.k:.6e}  (±{result.k_stderr:.2g})  [{result.method}]",
         10, "normal"),
        (f"ECbg (tlo) = {result.ec_background:.2f} uS/cm  (tryb: "
         f"{result.background_mode})", 10, "normal"),
        ((f"suma (EC - ECbg) = {result.sum_real_ec:.1f}"
          if result.method != "CRI" else
          f"EC plateau = {result.plateau_ec:.1f} uS/cm"), 10, "normal"),
        (f"R^2 kalibracji = {result.r_squared:.5f}", 10, "normal"),
        (_integ_text(result), 9, "normal"),
    ]
    y = 1.0
    for text, size, weight in lines:
        if text:
            head.text(0.0, y, text, fontsize=size, fontweight=weight,
                      va="top", ha="left", transform=head.transAxes)
        y -= 0.058 if size >= 12 else 0.046

    # kontrola jakosci
    checks = quality_checks(result)
    prefix = {"ok": "OK:", "warn": "UWAGA:", "error": "BLAD:"}
    head.text(0.0, y - 0.01, "Kontrola jakosci:", fontsize=10, fontweight="bold",
              va="top", transform=head.transAxes)
    y -= 0.06
    for lvl, msg in checks:
        head.text(0.0, y, f"{prefix[lvl]} {msg}", fontsize=7.5, va="top",
                  ha="left", wrap=True, transform=head.transAxes,
                  color={"ok": "#1a7f37", "warn": "#9a6700",
                         "error": "#cf222e"}[lvl])
        y -= 0.04

    # parametry — druga kolumna
    par = fig.add_axes([0.55, 0.66, 0.40, 0.30])
    par.axis("off")
    par.text(0.0, 1.0, "PARAMETRY", fontsize=12, fontweight="bold",
             va="top", transform=par.transAxes)
    yy = 0.90
    for key, label in PARAM_LABELS:
        par.text(0.0, yy, f"{label}: {getattr(params, key):g}",
                 fontsize=9, va="top", transform=par.transAxes)
        yy -= 0.058

    # budzet niepewnosci GUM (skladowe wzgledne)
    par.text(0.0, yy - 0.01, "Budzet niepewnosci (GUM):", fontsize=9.5,
             fontweight="bold", va="top", transform=par.transAxes)
    yy -= 0.07
    for name, u in (result.uncertainty_components or []):
        par.text(0.0, yy, f"  {name}: {u*100:.2f}%", fontsize=8, va="top",
                 transform=par.transAxes)
        yy -= 0.045
    par.text(0.0, yy, f"  = zlozona {result.u_combined_rel*100:.2f}%",
             fontsize=8, fontweight="bold", va="top", transform=par.transAxes)

    # --- wykres fali solnej + linia tla ---
    ax1 = fig.add_axes([0.14, 0.37, 0.80, 0.24])
    ax1.plot(result.salt_wave_ec, color="red", lw=1)
    if result.background_mode == "linear" and result.ec_bg_vector is not None:
        ax1.plot(result.ec_bg_vector, color="gray", ls="--", lw=1, label="tlo (linear)")
    else:
        ax1.axhline(result.ec_background, color="gray", ls="--", lw=1,
                    label=f"tlo {result.ec_background:.0f}")
    ax1.set_title("Fala solna")
    ax1.set_xlabel("Czas [s]")
    ax1.set_ylabel("Przewodnosc [uS/cm]")
    ax1.grid(True, alpha=0.3)
    ax1.legend(fontsize=8)

    # --- wykres kalibracji ---
    ax2 = fig.add_axes([0.14, 0.06, 0.80, 0.24])
    ax2.plot(result.calib_ec, result.relative_conc, "o", color="k",
             markerfacecolor="r", ms=4, label="RC vs EC")
    xs, ys = _regression_line(result)
    ax2.plot(xs, ys, "-", color="C0", lw=1, label=f"k={result.k:.3e}")
    ax2.set_title(f"Kalibracja  (R^2 = {result.r_squared:.5f})")
    ax2.set_xlabel("EC kalibracji [uS/cm]")
    ax2.set_ylabel("Wzgledne stezenie RC")
    ax2.grid(True, alpha=0.3)
    ax2.legend(fontsize=8)

    with PdfPages(path) as pdf:
        pdf.savefig(fig)


# ---------------------------------------------------------------------------
def export_xlsx(path: str, params: QSaltParams, result: QSaltResult,
                source_file: str = "") -> None:
    """Zapisuje wyniki, parametry oraz dane do pliku Excel (3 arkusze)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "Wyniki"
    bold = Font(bold=True)

    ws["A1"] = "Q-Salt — wyniki metody solnej"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "Data raportu:"
    ws["B2"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    ws["A3"] = "Plik zrodlowy:"
    ws["B3"] = os.path.basename(source_file)

    rows = [
        ("WYNIK", ""),
        ("Q [L/s]", result.Q_ls),
        ("Q [m3/s]", result.Q_m3s),
        ("niepewnosc zlozona [%]", result.u_combined_rel * 100.0),
        ("U rozszerzona (k=2) [m3/s]", result.U95_m3s),
        ("k", result.k),
        ("blad k", result.k_stderr),
        ("ECbg (tlo) [uS/cm]", result.ec_background),
        ("tryb tla", result.background_mode),
        ("wplyw dryfu tla na Q [%]", result.bg_drift_rel * 100.0),
        ("metoda Q", result.method),
        ("suma (EC - ECbg)", result.sum_real_ec),
        ("EC plateau (CRI) [uS/cm]", result.plateau_ec),
        ("R^2 kalibracji", result.r_squared),
        ("metoda calki", result.integration_method),
        ("mediana kroku [s]", result.dt_median),
        ("luki rejestracji", result.n_gaps),
        ("", ""),
        ("BUDZET NIEPEWNOSCI (GUM, % wzgl.)", ""),
    ]
    rows += [(f"  {name}", u * 100.0) for name, u in
             (result.uncertainty_components or [])]
    rows += [("  = zlozona", result.u_combined_rel * 100.0), ("", ""),
             ("PARAMETRY", "")]
    rows += [(label, getattr(params, key)) for key, label in PARAM_LABELS]
    rows += [("jednostka Volume", params.volume_unit), ("", ""),
             ("KONTROLA JAKOSCI", "")]
    rows += [(lvl.upper(), msg) for lvl, msg in quality_checks(result)]

    r = 5
    for label, value in rows:
        ws.cell(row=r, column=1, value=label)
        if label in ("WYNIK", "PARAMETRY", "KONTROLA JAKOSCI"):
            ws.cell(row=r, column=1).font = bold
        else:
            ws.cell(row=r, column=2, value=value)
        r += 1
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 60

    # arkusz fali solnej
    ws_w = wb.create_sheet("Fala solna")
    ws_w.append(["EC [uS/cm]", "EC - ECbg"])
    for ec, real in zip(result.salt_wave_ec, result.real_ec):
        ws_w.append([float(ec), float(real)])

    # arkusz kalibracji
    ws_c = wb.create_sheet("Kalibracja")
    ws_c.append(["EC [uS/cm]", "Cum_Y [ml]", "RC"])
    for ec, cy, rc in zip(result.calib_ec, result.cum_volume,
                          result.relative_conc):
        ws_c.append([float(ec), float(cy), float(rc)])

    wb.save(path)


# ---------------------------------------------------------------------------
def export_results(path: str, params: QSaltParams, result: QSaltResult,
                   source_file: str = "") -> str:
    """
    Eksport wg rozszerzenia pliku: .pdf -> raport PDF, .xlsx -> arkusz Excel.
    Zwraca faktyczna sciezke zapisu.
    """
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        export_pdf(path, params, result, source_file)
    elif ext in (".xlsx", ".xls"):
        if ext == ".xls":
            path = path[:-4] + ".xlsx"
        export_xlsx(path, params, result, source_file)
    else:
        raise ValueError(f"Nieobslugiwane rozszerzenie: {ext} (uzyj .pdf lub .xlsx)")
    return path

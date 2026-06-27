# -*- coding: utf-8 -*-
"""
batch.py
========
Tryb wsadowy — przetwarzanie wielu plikow pomiarowych metoda solna z tymi samymi
parametrami i zapis tabeli zbiorczej do Excela. Przydatne przy kampaniach
pomiarowych (wiele profili tego samego dnia z ta sama kalibracja).
"""

from __future__ import annotations

import os
from datetime import datetime

from qsalt_core import (QSaltParams, compute, load_input_file_with_time,
                        quality_checks)


def process_files(paths, params: QSaltParams):
    """
    Liczy Q dla listy plikow. Zwraca liste slownikow z wynikami; bledne pliki
    dostaja pole 'error' zamiast wynikow (przetwarzanie nie przerywa sie).
    """
    rows = []
    for p in paths:
        row = {"plik": os.path.basename(p)}
        try:
            salt, calc, time_s = load_input_file_with_time(p)
            r = compute(params, salt, calc, time_s=time_s)
            warns = [m for lvl, m in quality_checks(r) if lvl != "ok"]
            row.update({
                "Q_m3s": r.Q_m3s,
                "Q_ls": r.Q_ls,
                "niepewnosc_%": r.u_combined_rel * 100.0,
                "k": r.k,
                "ECbg": r.ec_background,
                "R2": r.r_squared,
                "calka": r.integration_method,
                "ostrzezenia": " | ".join(warns) if warns else "",
            })
        except Exception as e:  # noqa: BLE001 — chcemy kontynuowac mimo bledu
            row["error"] = str(e)
        rows.append(row)
    return rows


def export_summary_xlsx(path: str, rows, params: QSaltParams) -> None:
    """Zapisuje tabele zbiorcza wynikow wsadowych do pliku Excel."""
    import pandas as pd

    cols = ["plik", "Q_m3s", "Q_ls", "niepewnosc_%", "k", "ECbg", "R2",
            "calka", "ostrzezenia", "error"]
    df = pd.DataFrame(rows)
    for c in cols:
        if c not in df.columns:
            df[c] = ""
    df = df[cols]

    with pd.ExcelWriter(path, engine="openpyxl") as w:
        df.to_excel(w, sheet_name="Zbiorczo", index=False)
        meta = pd.DataFrame({
            "parametr": ["data", "TimeInt", "Volume", "jednostka Volume",
                         "Vol_0", "X", "Vol_c", "Y", "Y_tot"],
            "wartosc": [datetime.now().strftime("%Y-%m-%d %H:%M"),
                        params.time_interval, params.injected_volume,
                        params.volume_unit, params.stream_water_0,
                        params.salt_injected, params.calib_water,
                        params.calib_step, params.calib_total],
        })
        meta.to_excel(w, sheet_name="Parametry", index=False)

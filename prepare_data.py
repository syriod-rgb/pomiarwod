# -*- coding: utf-8 -*-
"""
prepare_data.py
===============
Przygotowanie ("obrobka") surowych plikow z rejestratora Hanna HI98194 do
formatu wejsciowego programu Q-Salt (arkusz 'data': kol. 1 = fala solna EC,
kol. 2 = kolejne poziomy EC kalibracji).

Zastepuje reczne przerabianie plikow opisane w mailu:
 - z pliku pomiarowego (np. F030822Q.xls) pobiera szereg EC[uS/cm] = fala solna,
 - poziomy kalibracji (np. z F030822QC.xls) podajesz jako liste odczytow plateau
   albo zlecasz ich automatyczne wykrycie z ciaglej rejestracji.

Format surowy: arkusz ' Log data - 1', naglowki w pierwszym wierszu, kolumna
'EC[uS/cm]'. Funkcje sa odporne na rozne nazwy/kodowanie naglowka.
"""

from __future__ import annotations

from typing import Sequence

import numpy as np
import pandas as pd

from qsalt_core import correct_ec_to_25c, EC_TEMP_ALPHA


RAW_SHEET = " Log data - 1"


# ---------------------------------------------------------------------------
def _find_ec_column(df: pd.DataFrame) -> int:
    """Znajdz indeks kolumny EC[uS/cm] po naglowku w pierwszym wierszu."""
    header = df.iloc[0].astype(str).str.lower()
    for idx, name in header.items():
        n = name.replace(" ", "")
        # 'ec[us/cm]' / 'ec[µs/cm]' / 'ec[�s/cm]' — bierzemy pierwsze "ec[" ktore
        # nie jest "ecabs"
        if n.startswith("ec[") and "abs" not in n:
            return int(idx)
    # awaryjnie: typowa pozycja w plikach Hanna to kolumna o indeksie 3
    return 3


def read_logger_ec(path: str, sheet: str = RAW_SHEET) -> np.ndarray:
    """
    Wczytuje szereg czasowy EC[uS/cm] z surowego pliku rejestratora
    (.xls/.xlsx lub .csv). Dopasowuje nazwe arkusza i kolumne EC.
    """
    if path.lower().endswith(".csv"):
        df = pd.read_csv(path, header=None, sep=None, engine="python")
        col = _find_ec_column(df)
        return pd.to_numeric(df.iloc[1:, col], errors="coerce").dropna().to_numpy()

    xl = pd.ExcelFile(path)
    target = None
    for name in xl.sheet_names:
        if name.strip().lower() == sheet.strip().lower():
            target = name
            break
    if target is None:
        # wybierz arkusz z najwieksza liczba wierszy (to zwykle 'Log data')
        target = max(xl.sheet_names,
                     key=lambda s: xl.parse(s, header=None).shape[0])

    df = xl.parse(target, header=None)
    col = _find_ec_column(df)
    ec = pd.to_numeric(df.iloc[1:, col], errors="coerce").dropna().to_numpy()
    return ec


# ---------------------------------------------------------------------------
def _logger_sheet_df(path: str, sheet: str = RAW_SHEET) -> pd.DataFrame:
    """Wczytuje surowy arkusz rejestratora (z nagłówkiem w 1. wierszu)."""
    if path.lower().endswith(".csv"):
        return pd.read_csv(path, header=None, sep=None, engine="python")
    xl = pd.ExcelFile(path)
    target = None
    for name in xl.sheet_names:
        if name.strip().lower() == sheet.strip().lower():
            target = name
            break
    if target is None:
        target = max(xl.sheet_names,
                     key=lambda s: xl.parse(s, header=None).shape[0])
    return xl.parse(target, header=None)


def _col_by_header(df: pd.DataFrame, match_fn) -> int:
    """Indeks pierwszej kolumny, której znormalizowany nagłówek spełnia match_fn."""
    header = df.iloc[0].astype(str).str.lower().str.replace(" ", "", regex=False)
    for idx, name in header.items():
        if match_fn(name):
            return int(idx)
    return None


def _parse_time_seconds(date_col: pd.Series, time_col: pd.Series) -> np.ndarray:
    """Łączy kolumny Date + Time rejestratora w sekundy względem 1. próbki."""
    dates = pd.to_datetime(date_col, errors="coerce")
    times = pd.to_timedelta(time_col.astype(str), errors="coerce")
    ts = dates.dt.normalize() + times
    t0 = ts.iloc[0]
    return (ts - t0).dt.total_seconds().to_numpy()


def read_logger_columns(path: str, sheet: str = RAW_SHEET) -> dict:
    """
    Wczytuje z surowego pliku rejestratora wszystkie istotne kolumny, dopasowane
    do siebie (wiersze bez EC odrzucone). Zwraca słownik:
        'ec'     — przewodność skompensowana (kolumna 'EC[uS/cm]'),
        'ec_abs' — przewodność NIEskompensowana ('EC Abs') lub None,
        'temp'   — temperatura [°C] lub None,
        'time_s' — oś czasu [s] względem startu lub None.
    """
    df = _logger_sheet_df(path, sheet)
    i_ec = _col_by_header(df, lambda n: n.startswith("ec[") and "abs" not in n)
    if i_ec is None:
        i_ec = _find_ec_column(df)
    i_abs = _col_by_header(df, lambda n: n.startswith("ec") and "abs" in n)
    i_temp = _col_by_header(df, lambda n: n.startswith("temp"))
    i_date = _col_by_header(df, lambda n: n.startswith("date") or n.startswith("data"))
    i_time = _col_by_header(df, lambda n: n.startswith("time") or n.startswith("godz")
                            or n == "czas")

    body = df.iloc[1:]
    ec = pd.to_numeric(body.iloc[:, i_ec], errors="coerce")
    mask = ec.notna().to_numpy()

    def col(i):
        if i is None:
            return None
        return pd.to_numeric(body.iloc[:, i], errors="coerce").to_numpy()[mask]

    time_s = None
    if i_date is not None and i_time is not None:
        t = _parse_time_seconds(body.iloc[:, i_date], body.iloc[:, i_time])[mask]
        if not np.any(np.isnan(t)):
            time_s = t

    return {"ec": ec.to_numpy()[mask], "ec_abs": col(i_abs),
            "temp": col(i_temp), "time_s": time_s}


def read_logger_ec_time(path: str, sheet: str = RAW_SHEET):
    """Skrót: zwraca (ec_skompensowane, oś_czasu_s lub None)."""
    c = read_logger_columns(path, sheet)
    return c["ec"], c["time_s"]


# ---------------------------------------------------------------------------
def trim_salt_wave(ec: np.ndarray, margin: int = 10,
                   rise_factor: float = 1.02) -> np.ndarray:
    """
    Lekko przycina baseline przed i za fala solna (jak reczne przygotowanie
    danych). Tlo szacowane z mediany poczatku; zostawia 'margin' probek tla z
    kazdej strony. Przyciecie nie wplywa istotnie na Q (tlo jest odejmowane).
    """
    start, end = trim_bounds(ec, margin, rise_factor)
    return ec[start:end]


def trim_bounds(ec: np.ndarray, margin: int = 10, rise_factor: float = 1.02):
    """Zwraca (start, end) okna fali solnej — by przyciąć też oś czasu spójnie."""
    ec = np.asarray(ec, dtype=float)
    if ec.size == 0:
        return 0, 0
    base = np.median(ec[: max(5, margin)])
    above = np.where(ec > base * rise_factor)[0]
    if above.size == 0:
        return 0, len(ec)
    start = max(0, above[0] - margin)
    end = min(len(ec), above[-1] + margin + 1)
    return start, end


def detect_plateaus(ec: np.ndarray, n_steps: int = None,
                    win: int = 5, std_factor: float = 0.4,
                    min_len: int = 4) -> np.ndarray:
    """
    Automatyczne wykrycie poziomow (plateau) z ciaglej rejestracji kalibracji.

    Algorytm wykrywa stabilne odcinki (niska zmiennosc lokalna) miedzy skokami
    EC po dodaniu kolejnej porcji roztworu i zwraca mediane kazdego plateau.
    Znacznie pewniejszy niz rowny podzial — ale ZAWSZE sprawdz wynik wzrokowo
    (funkcja podglada w GUI). Dla trudnych danych podaj poziomy recznie.

    Parametry:
        n_steps    — oczekiwana liczba krokow (opcjonalnie; jesli podana, wynik
                     jest dopasowywany do n_steps+1 poziomow),
        win        — okno lokalnej zmiennosci,
        std_factor — prog "stabilnosci" jako ulamek mediany odchylen,
        min_len    — minimalna dlugosc plateau (probki).
    """
    ec = np.asarray(ec, dtype=float)
    if ec.size == 0:
        return np.array([])

    # lokalne odchylenie standardowe (ruchome)
    n = len(ec)
    local_std = np.array([
        ec[max(0, i - win):min(n, i + win + 1)].std() for i in range(n)
    ])
    thr = std_factor * (np.median(local_std) + 1e-9)
    stable = local_std <= max(thr, 1e-9)

    # grupuj sasiadujace stabilne probki w plateau
    plateaus = []
    i = 0
    while i < n:
        if stable[i]:
            j = i
            while j < n and stable[j]:
                j += 1
            if j - i >= min_len:
                plateaus.append(float(np.median(ec[i:j])))
            i = j
        else:
            i += 1

    levels = np.array(plateaus)

    # jesli znana liczba krokow — dopasuj liczbe poziomow
    if n_steps is not None:
        want = n_steps + 1
        if len(levels) > want:
            # zostaw 'want' poziomow rozlozonych rownomiernie po INDEKSIE/kolejnosci
            # (randze), NIE po wartosci EC — kroki kalibracji bywaja nierownomierne
            idx = np.linspace(0, len(levels) - 1, want).round().astype(int)
            levels = levels[idx]
        elif len(levels) < want and len(levels) >= 2:
            import warnings
            warnings.warn(
                f"Wykryto {len(levels)} plateau, oczekiwano {want}. "
                f"Sprawdz dane lub podaj poziomy recznie.")
    return levels


# ---------------------------------------------------------------------------
def write_data_sheet(out_path: str,
                     salt_wave_ec: Sequence[float],
                     calib_levels: Sequence[float],
                     sheet_name: str = "data",
                     time_s: Sequence[float] = None) -> None:
    """
    Zapisuje plik wejsciowy dla Q-Salt: arkusz z kolumnami
    'EC[uS/cm]' (fala solna), 'Calibration' (poziomy kalibracji) oraz —
    opcjonalnie — 't[s]' (oś czasu fali, umożliwia całkę trapezową).
    Krotsze kolumny sa uzupelniane pustymi komorkami (program pomija NaN).
    """
    salt = list(salt_wave_ec)
    calib = list(calib_levels)
    cols = {"EC[uS/cm]": salt, "Calibration": calib}
    if time_s is not None:
        cols["t[s]"] = list(time_s)
    n = max(len(v) for v in cols.values())
    for key in cols:
        cols[key] = cols[key] + [np.nan] * (n - len(cols[key]))
    df = pd.DataFrame(cols)

    engine = "openpyxl" if out_path.lower().endswith("x") else None
    df.to_excel(out_path, sheet_name=sheet_name, index=False, engine=engine)


# ---------------------------------------------------------------------------
def build_from_raw(q_file: str,
                   calib_levels: Sequence[float],
                   out_path: str,
                   trim: bool = True,
                   include_time: bool = False,
                   ec25: bool = False,
                   alpha: float = EC_TEMP_ALPHA) -> None:
    """
    Pelny przeplyw: surowy plik pomiarowy + lista poziomow kalibracji -> plik
    wejsciowy Q-Salt.
        q_file       — surowy plik z fala solna (np. F030822Q.xls)
        calib_levels — lista odczytow EC kolejnych krokow kalibracji
        out_path     — plik wynikowy (.xlsx)
        include_time — dołącz oś czasu 't[s]' (umożliwia całkę trapezową)
        ec25         — kompensuj przewodność do 25°C z kolumny 'EC Abs' + temperatura
        alpha        — współczynnik temperaturowy [1/°C] (NaCl ~0.0191)
    """
    cols = read_logger_columns(q_file)
    ec = cols["ec"]
    if ec25:
        if cols["ec_abs"] is None or cols["temp"] is None:
            raise ValueError(
                "Kompensacja EC25 wymaga kolumn 'EC Abs' i temperatury w pliku "
                "rejestratora — nie znaleziono ich.")
        ec = correct_ec_to_25c(cols["ec_abs"], cols["temp"], alpha)
    time_s = cols["time_s"] if include_time else None

    if trim:
        start, end = trim_bounds(ec)
        ec = ec[start:end]
        if time_s is not None:
            time_s = time_s[start:end]

    write_data_sheet(out_path, ec, calib_levels, time_s=time_s)


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(
        description="Przygotowanie danych metody solnej dla programu Q-Salt.")
    p.add_argument("q_file", help="surowy plik pomiarowy (fala solna), .xls/.xlsx")
    p.add_argument("-o", "--out", required=True, help="plik wynikowy .xlsx")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--calib", help="lista poziomow EC kalibracji po przecinku, "
                                    "np. 163,249,332,...")
    g.add_argument("--calib-from", metavar="QC_FILE",
                   help="surowy plik kalibracyjny do automatycznego wykrycia "
                        "plateau (wymaga --n-steps)")
    p.add_argument("--n-steps", type=int,
                   help="liczba krokow kalibracji przy --calib-from")
    p.add_argument("--no-trim", action="store_true",
                   help="nie przycinaj baseline fali solnej")
    p.add_argument("--time", action="store_true",
                   help="dolacz os czasu 't[s]' (calka trapezowa)")
    p.add_argument("--ec25", action="store_true",
                   help="kompensuj EC do 25C z kolumny 'EC Abs' + temperatura")
    args = p.parse_args()

    if args.calib:
        levels = [float(x) for x in args.calib.replace(";", ",").split(",") if x.strip()]
    else:
        if not args.n_steps:
            p.error("--calib-from wymaga --n-steps")
        raw_calib = read_logger_ec(args.calib_from)
        levels = detect_plateaus(raw_calib, args.n_steps).tolist()
        print(f"Wykryto {len(levels)} poziomow: "
              f"{[round(x, 1) for x in levels]}")

    build_from_raw(args.q_file, levels, args.out, trim=not args.no_trim,
                   include_time=args.time, ec25=args.ec25)
    print(f"Zapisano: {args.out}"
          + (" (+os czasu)" if args.time else "")
          + (" (+EC25)" if args.ec25 else ""))

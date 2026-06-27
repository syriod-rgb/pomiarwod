# -*- coding: utf-8 -*-
"""
qsalt_core.py
=============
Rdzen obliczeniowy metody solnej (rozcienczenia) do wyznaczania przeplywu Q.

Wierne odwzorowanie algorytmu z oryginalnego programu MATLAB `QSALT_GUI.m`
(Adam Nawrot, Fundacja forScience). Caly kod liczacy jest tutaj — pliki GUI i
przygotowania danych jedynie z niego korzystaja, dzieki czemu logike obliczen
mozna testowac niezaleznie od interfejsu.

Odpowiedniki zmiennych MATLAB -> Python:
    TimeInt   -> time_interval   [s]   krok czasowy rejestracji fali solnej
    Volume    -> injected_volume       objetosc wstrzyknietego roztworu (slug)
    Vol_0     -> stream_water_0        woda ze strumienia do roztworu wtornego
    X         -> salt_injected         objetosc roztworu pierwotnego (solanki)
    Vol_c     -> calib_water           woda ze strumienia w naczyniu kalibr.
    Y         -> calib_step            krok kalibracji (przyrost obj. wtornego)
    Y_tot     -> calib_total           laczna objetosc roztworu wtornego

Wynik:
    k  - wspolczynnik kalibracji (nachylenie regresji RC vs EC)
    Q  - przeplyw = Volume / (k * TimeInt * sum(EC - ECbg))
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

import numpy as np


# ---------------------------------------------------------------------------
# Parametry wejsciowe (odpowiadaja polom w GUI MATLAB)
# ---------------------------------------------------------------------------
# wspolczynniki przeliczenia jednostki objetosci wstrzyknietej na m^3
VOLUME_UNIT_TO_M3 = {"ml": 1e-6, "l": 1e-3, "m3": 1.0}
# jednostki natezenia wstrzykiwania (CRI) -> m^3/s
RATE_UNIT_TO_M3S = {"ml/s": 1e-6, "l/s": 1e-3, "m3/s": 1.0,
                    "ml/min": 1e-6 / 60.0, "l/min": 1e-3 / 60.0}


@dataclass
class QSaltParams:
    time_interval: float    # TimeInt  [s]
    injected_volume: float  # Volume   (slug wstrzyknięty do rzeki)
    stream_water_0: float   # Vol_0
    salt_injected: float    # X
    calib_water: float      # Vol_c
    calib_step: float       # Y
    calib_total: float      # Y_tot
    volume_unit: str = "ml"  # jednostka injected_volume: 'ml' | 'l' | 'm3'
    background_mode: str = "mean"  # 'mean' (jak MATLAB) | 'linear' (interpolacja dryfu)
    # wejscia niepewnosci typu B (wzgledne, ulamek; 0 = pomijane w budzecie GUM)
    u_volume_rel: float = 0.0      # niepewnosc objetosci wstrzyknietej V
    u_conc_rel: float = 0.0        # niepewnosc stezenia/przygotowania roztworu kalibr.
    u_time_rel: float = 0.0        # niepewnosc czasu/probkowania


@dataclass
class CRIParams:
    """Parametry metody wstrzykniecia ciaglego (constant-rate injection)."""
    injection_rate: float          # q — natezenie wstrzykiwania roztworu
    rate_unit: str = "ml/s"        # 'ml/s'|'l/s'|'m3/s'|'ml/min'|'l/min'
    u_rate_rel: float = 0.0        # niepewnosc q (typ B, wzgledna)


# ---------------------------------------------------------------------------
# Wynik obliczen
# ---------------------------------------------------------------------------
@dataclass
class QSaltResult:
    Q: float                       # przeplyw [jednostka Volume / s]
    k: float                       # wspolczynnik kalibracji
    ec_background: float           # ECbg
    sum_real_ec: float             # suma (EC - ECbg)
    r_squared: float               # dopasowanie regresji kalibracyjnej
    Q_m3s: float = 0.0             # przeplyw w m^3/s
    Q_ls: float = 0.0             # przeplyw w l/s
    k_stderr: float = 0.0          # blad standardowy nachylenia k
    Q_stderr_m3s: float = 0.0      # niepewnosc Q (m^3/s) z bledu k
    Q_rel_uncert: float = 0.0      # wzgledna niepewnosc Q (ulamek)
    integral: float = 0.0          # ∫(EC-ECbg)dt  [uS/cm·s]
    integration_method: str = "prostokat"   # 'prostokat' (staly krok) | 'trapez'
    dt_median: float = 0.0         # mediana kroku czasu [s] (gdy os czasu)
    dt_cv: float = 0.0             # wsp. zmiennosci kroku (std/median)
    n_gaps: int = 0                # liczba luk w rejestracji (dt >> mediana)
    background_mode: str = "mean"  # uzyty tryb tla
    bg_drift_rel: float = 0.0      # |Q_mean - Q_linear|/Q — wplyw dryfu tla
    u_combined_rel: float = 0.0    # zlozona niepewnosc wzgledna wg GUM
    U95_m3s: float = 0.0           # niepewnosc rozszerzona U (k=2) [m^3/s]
    uncertainty_components: list = field(default=None, repr=False)  # (nazwa, u_rel)
    method: str = "slug"           # 'slug' (zrzut) | 'CRI' (wstrzykniecie ciagle)
    plateau_ec: float = 0.0        # EC plateau (tylko CRI)
    cum_volume: np.ndarray = field(default=None, repr=False)   # Cum_Y
    relative_conc: np.ndarray = field(default=None, repr=False)  # RC
    calib_ec: np.ndarray = field(default=None, repr=False)       # EC kalibracji
    real_ec: np.ndarray = field(default=None, repr=False)        # EC - ECbg
    salt_wave_ec: np.ndarray = field(default=None, repr=False)   # fala solna
    time_s: np.ndarray = field(default=None, repr=False)         # os czasu [s]
    ec_bg_vector: np.ndarray = field(default=None, repr=False)   # linia tla (do wykresu)


def _clean(values: Sequence[float]) -> np.ndarray:
    """Konwersja na wektor float i usuniecie NaN — odpowiednik num(~isnan(num))."""
    arr = np.asarray(values, dtype=float)
    return arr[~np.isnan(arr)]


# wspolczynnik temperaturowy przewodnosci dla rozcienczonego NaCl [1/°C]
EC_TEMP_ALPHA = 0.0191


def correct_ec_to_25c(ec_abs: Sequence[float], temp_c: Sequence[float],
                      alpha: float = EC_TEMP_ALPHA, ref: float = 25.0) -> np.ndarray:
    """
    Kompensacja temperaturowa przewodnosci do 25°C (przewodnosc wlasciwa EC25):
        EC25 = EC_T / (1 + alpha*(T - ref))

    UWAGA: stosuj do przewodnosci NIESKOMPENSOWANEJ (kolumna 'EC Abs' rejestratora).
    Rejestrator Hanna HI98194 zwykle kompensuje juz w kolumnie 'EC[uS/cm]' — podanie
    jej tutaj da PODWOJNA kompensacje. Patrz prepare_data.read_logger_columns.
    """
    ec_abs = np.asarray(ec_abs, dtype=float)
    temp_c = np.asarray(temp_c, dtype=float)
    return ec_abs / (1.0 + alpha * (temp_c - ref))


def trapezoid_integral(y: np.ndarray, t: np.ndarray) -> float:
    """
    Całka ∫ y dt metodą trapezów dla (potencjalnie nierównej) osi czasu t [s]:
        Σ 0.5*(y_i + y_{i+1})*(t_{i+1} - t_i)
    Odporna na zmienny krok próbkowania i luki rejestracji.
    """
    y = np.asarray(y, dtype=float)
    t = np.asarray(t, dtype=float)
    if len(y) != len(t):
        raise ValueError("Długości fali i osi czasu różne.")
    if len(y) < 2:
        return 0.0
    if np.any(np.diff(t) <= 0):
        raise ValueError("Oś czasu musi być ściśle rosnąca (cofnięcie/duplikat "
                         "znacznika czasu) — całka trapezowa byłaby błędna.")
    return float(np.trapezoid(y, t)) if hasattr(np, "trapezoid") \
        else float(np.trapz(y, t))


def _dt_stats(t: np.ndarray, gap_factor: float = 3.0):
    """Statystyki kroku czasu: (mediana, wsp. zmiennosci, liczba luk)."""
    t = np.asarray(t, dtype=float)
    if len(t) < 2:
        return 0.0, 0.0, 0
    dt = np.diff(t)
    dt = dt[dt > 0]
    if len(dt) == 0:
        return 0.0, 0.0, 0
    med = float(np.median(dt))
    cv = float(np.std(dt) / med) if med > 0 else 0.0
    n_gaps = int(np.sum(dt > gap_factor * med)) if med > 0 else 0
    return med, cv, n_gaps


def background_ec(salt_wave_ec: np.ndarray) -> float:
    """
    Tlo przewodnosci ECbg = srednia z pierwszej i ostatniej NIEZEROWEJ probki.
    Odpowiednik:
        EC_first = EC(find(EC,1,'first'));  EC_last = EC(find(EC,1,'last'));
        ECbg = (EC_first + EC_last)/2;
    """
    nz = np.nonzero(salt_wave_ec)[0]
    if nz.size == 0:
        raise ValueError("Fala solna zawiera same zera — brak danych EC.")
    return (salt_wave_ec[nz[0]] + salt_wave_ec[nz[-1]]) / 2.0


def baseline_vector(ec: np.ndarray, mode: str = "mean",
                    time_s: np.ndarray = None, n_base: int = None):
    """
    Linia tla ECbg dla fali solnej.
        'mean'   — stale tlo (EC_pierwsze+EC_ostatnie)/2  (zgodnie z MATLAB).
        'linear' — interpolacja liniowa miedzy SREDNIM tlem przed i po fali
                   (korekta monotonicznego dryfu tla, ISO 9555-1).
    Zwraca (ec_bg_skalar_reprez, ec_bg_wektor).
    """
    ec = np.asarray(ec, dtype=float)
    if mode != "linear" or len(ec) < 4:
        bg = background_ec(ec)
        return bg, np.full(len(ec), bg)

    if n_base is None:
        n_base = max(5, len(ec) // 20)
    # tlo = DOLNA czesc okna (fala kontaminuje tylko w gore) -> niski percentyl;
    # odporne na t_tightly przyciety front (kilka probek tla przed narastaniem).
    bg_before = float(np.percentile(ec[:n_base], 10))
    bg_after = float(np.percentile(ec[-n_base:], 10))
    x = np.asarray(time_s, dtype=float) if time_s is not None \
        else np.arange(len(ec), dtype=float)
    span = x[-1] - x[0]
    frac = (x - x[0]) / span if span != 0 else np.zeros(len(ec))
    bg_vec = bg_before + (bg_after - bg_before) * frac
    return float(np.mean(bg_vec)), bg_vec


def _integral_of(real_ec: np.ndarray, time_s: np.ndarray, time_interval: float):
    """∫(EC-ECbg)dt: trapez gdy podana os czasu, inaczej staly krok (jak MATLAB).
    Zwraca (integral, metoda, dt_med, dt_cv, n_gaps)."""
    if time_s is not None and len(time_s) == len(real_ec) and len(real_ec) >= 2:
        med, cv, n_gaps = _dt_stats(time_s)
        return trapezoid_integral(real_ec, time_s), "trapez", med, cv, n_gaps
    return float(time_interval * np.sum(real_ec)), "prostokat", 0.0, 0.0, 0


def calibration_k(params: QSaltParams, calib_ec: np.ndarray):
    """
    Wyznaczenie wspolczynnika kalibracji k metoda roztworu wtornego.

    RCsec = X / (Vol_0 + X)
    Cum_Y = 0 : Y : Y_tot
    RC    = RCsec * Cum_Y / (Vol_c + Cum_Y)
    k     = nachylenie regresji liniowej RC wzgledem EC kalibracji (wzor MNK
            identyczny jak w MATLAB).

    Zwraca: (k, cum_volume, relative_conc, r_squared)
    """
    # guardy na niefizyczne wejscia (inaczej cichy NaN w k i Q)
    if params.calib_water <= 0:
        raise ValueError("Vol_c (woda w naczyniu kalibr.) musi byc > 0.")
    if (params.stream_water_0 + params.salt_injected) == 0:
        raise ValueError("Vol_0 + X musi byc rozne od 0.")
    if params.calib_step == 0:
        raise ValueError("Krok kalibracji Y musi byc rozny od 0.")
    rc_sec = params.salt_injected / (params.stream_water_0 + params.salt_injected)

    # Cum_Y = [0:Y:Y_tot] — wlacznie z Y_tot (jak ':' w MATLAB)
    n_steps = int(round(params.calib_total / params.calib_step))
    cum_y = np.arange(n_steps + 1, dtype=float) * params.calib_step

    rc = rc_sec * cum_y / (params.calib_water + cum_y)

    # Dopasuj dlugosci: liczba krokow kalibracji musi zgadzac sie z liczba
    # zarejestrowanych poziomow EC. Przycinamy do wspolnej dlugosci i ostrzegamy.
    m = min(len(rc), len(calib_ec))
    if len(rc) != len(calib_ec):
        import warnings
        warnings.warn(
            f"Liczba krokow kalibracji ({len(rc)}) != liczba poziomow EC "
            f"({len(calib_ec)}). Uzywam pierwszych {m} par."
        )
    x = calib_ec[:m]   # EC (Calc)
    y = rc[:m]         # RC

    # Regresja liniowa metoda najmniejszych kwadratow (wzor jak w MATLAB)
    n = len(x)
    sum_x = x.sum()
    sum_xx = (x * x).sum()
    sum_y = y.sum()
    sum_xy = (x * y).sum()
    denom = n * sum_xx - sum_x ** 2
    if denom == 0:
        raise ValueError("Nie mozna wyznaczyc k — zerowy mianownik regresji.")
    k = (n * sum_xy - sum_x * sum_y) / denom
    intercept = (sum_xx * sum_y - sum_x * sum_xy) / denom

    # wspolczynnik determinacji R^2 (kontrola jakosci kalibracji)
    y_hat = k * x + intercept
    ss_res = float(((y - y_hat) ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")

    # blad standardowy nachylenia k (do oceny niepewnosci Q)
    if n > 2:
        s_xx = float(((x - x.mean()) ** 2).sum())
        k_se = float(np.sqrt((ss_res / (n - 2)) / s_xx)) if s_xx > 0 else 0.0
    else:
        k_se = 0.0

    return k, cum_y[:m], y, r2, k_se


def compute(params: QSaltParams,
            salt_wave_ec: Sequence[float],
            calib_ec: Sequence[float],
            time_s: Sequence[float] = None) -> QSaltResult:
    """
    Pelne obliczenie Q z metody solnej.

    Parametry:
        params       — zestaw parametrow pomiaru (QSaltParams)
        salt_wave_ec — szereg czasowy przewodnosci fali solnej (kolumna EC)
        calib_ec     — poziomy przewodnosci kolejnych krokow kalibracji (Calc)
        time_s       — OPCJONALNA os czasu [s] dla fali solnej. Gdy podana,
                       calka liczona jest metoda trapezow (odporna na nierowny
                       krok i luki). Bez niej — staly krok TimeInt (jak MATLAB).

    Tlo: params.background_mode = 'mean' (jak MATLAB) lub 'linear' (interpolacja
    dryfu). Niezaleznie liczona jest tez wersja alternatywna, by oszacowac wplyw
    dryfu tla (skladowa ΔQ budzetu niepewnosci GUM).
    """
    ec = _clean(salt_wave_ec)
    calc = _clean(calib_ec)

    t_arr = None
    if time_s is not None:
        ta = np.asarray(time_s, dtype=float)
        if len(ta) == len(ec) and len(ta) >= 2:
            t_arr = ta

    k, cum_y, rc, r2, k_se = calibration_k(params, calc)

    # --- tlo (wybrany tryb) + calka ∫(EC-ECbg)dt -----------------------------
    mode = params.background_mode if params.background_mode in ("mean", "linear") \
        else "mean"
    ec_bg, bg_vec = baseline_vector(ec, mode, t_arr)
    real_ec = ec - bg_vec
    sum_real_ec = float(real_ec.sum())
    integral, method, dt_med, dt_cv, n_gaps = _integral_of(
        real_ec, t_arr, params.time_interval)

    denom = k * integral
    if denom == 0:
        raise ValueError("Zerowy mianownik w obliczeniu Q.")
    Q = params.injected_volume / denom   # w jednostce Volume / s

    # przeliczenie na jednostki fizyczne wg zadeklarowanej jednostki objetosci
    unit_factor = VOLUME_UNIT_TO_M3.get(params.volume_unit, 1e-6)
    Q_m3s = Q * unit_factor
    Q_ls = Q_m3s * 1000.0

    # --- wplyw dryfu tla: porownaj z trybem alternatywnym --------------------
    alt_mode = "linear" if mode == "mean" else "mean"
    _, bg_alt = baseline_vector(ec, alt_mode, t_arr)
    integral_alt, *_ = _integral_of(ec - bg_alt, t_arr, params.time_interval)
    if k * integral_alt != 0:
        Q_alt = params.injected_volume / (k * integral_alt)
        bg_drift_rel = abs(Q - Q_alt) / abs(Q) if Q != 0 else 0.0
    else:
        bg_drift_rel = 0.0

    # --- budzet niepewnosci wg GUM (propagacja wieloskladnikowa) -------------
    u_k = abs(k_se / k) if k != 0 else 0.0
    components = [
        ("kalibracja k", u_k),
        ("dryf tla", bg_drift_rel),
        ("objetosc V", abs(params.u_volume_rel)),
        ("stezenie roztworu", abs(params.u_conc_rel)),
        ("czas/probkowanie", abs(params.u_time_rel)),
    ]
    u_combined = float(np.sqrt(sum(u * u for _, u in components)))
    U95_m3s = 2.0 * u_combined * abs(Q_m3s)

    # zachowanie wstecznej kompatybilnosci: Q_rel_uncert = skladowa k (jak dotad)
    rel_uncert = u_k
    Q_stderr_m3s = abs(Q_m3s) * rel_uncert

    return QSaltResult(
        Q=Q,
        k=k,
        ec_background=ec_bg,
        sum_real_ec=sum_real_ec,
        r_squared=r2,
        Q_m3s=Q_m3s,
        Q_ls=Q_ls,
        k_stderr=k_se,
        Q_stderr_m3s=Q_stderr_m3s,
        Q_rel_uncert=rel_uncert,
        integral=float(integral),
        integration_method=method,
        dt_median=dt_med,
        dt_cv=dt_cv,
        n_gaps=n_gaps,
        background_mode=mode,
        bg_drift_rel=bg_drift_rel,
        u_combined_rel=u_combined,
        U95_m3s=U95_m3s,
        uncertainty_components=components,
        cum_volume=cum_y,
        relative_conc=rc,
        calib_ec=calc[:len(rc)],
        real_ec=real_ec,
        salt_wave_ec=ec,
        time_s=t_arr,
        ec_bg_vector=bg_vec,
    )


# ===========================================================================
# Metoda wstrzykniecia ciaglego (CRI / constant-rate injection)
# ===========================================================================
def cri_plateau_ec(ec: np.ndarray, ec_bg: float = None, level_frac: float = 0.5):
    """
    Wykrywa EC plateau metody ciaglej: najdluzszy spojny odcinek powyzej polowy
    wysokosci sygnalu; zwraca (EC_plateau, (start,end), blad_sredniej_plateau).
    EC_plateau to MEDIANA rdzenia plateau, wiec jej niepewnosc to blad estymatora
    (std/sqrt(n)), nie surowy rozrzut probek.
    Dedykowane CRI (NIE reuzywa detect_plateaus, ktory sluzy do schodkow kalibracji).
    """
    ec = _clean(ec)
    if ec_bg is None:
        ec_bg = background_ec(ec)
    peak = float(ec.max())
    if peak <= ec_bg:
        raise ValueError("Brak plateau CRI — sygnal nie przekracza tla.")
    thr = ec_bg + level_frac * (peak - ec_bg)
    high = ec >= thr

    best = (0, 0)
    i = 0
    while i < len(ec):
        if high[i]:
            j = i
            while j < len(ec) and high[j]:
                j += 1
            if (j - i) > (best[1] - best[0]):
                best = (i, j)
            i = j
        else:
            i += 1
    s, e = best
    if e - s < 1:
        raise ValueError("Nie wykryto plateau CRI.")
    seg = ec[s:e]
    # przytnij ramiona (narastanie/opadanie): srodkowe 80%
    m = len(seg)
    a, b = (int(m * 0.1), int(m * 0.9)) if m >= 10 else (0, m)
    core_seg = seg[a:b] if b > a else seg
    n = len(core_seg)
    # blad sredniej (Typ A) wartosci reprezentatywnej plateau = std/sqrt(n)
    sem = float(np.std(core_seg, ddof=1) / np.sqrt(n)) if n >= 2 else 0.0
    return float(np.median(core_seg)), (s, e), sem


def compute_cri(params: QSaltParams, cri: CRIParams,
                salt_wave_ec: Sequence[float], calib_ec: Sequence[float],
                plateau_ec: float = None) -> QSaltResult:
    """
    Q metoda wstrzykniecia ciaglego (CRI). Reuzywa kalibracje k (ta sama metoda
    roztworu wtornego co slug). Bilans masy znacznika w stanie ustalonym:
        q = (Q+q)*RC_plateau   =>   Q = q*(1 - RC)/RC,   RC = k*(EC_plateau - ECbg)
    gdzie q — natezenie wstrzykiwania, RC — wzgledne stezenie roztworu na plateau.
    """
    ec = _clean(salt_wave_ec)
    calc = _clean(calib_ec)
    ec_bg = background_ec(ec)
    k, cum_y, rc_cal, r2, k_se = calibration_k(params, calc)

    plateau_std = 0.0
    if plateau_ec is None:
        plateau_ec, _, plateau_std = cri_plateau_ec(ec, ec_bg)

    rc = k * (plateau_ec - ec_bg)            # wzgledne stezenie na plateau
    if rc <= 0:
        raise ValueError("RC plateau <= 0 — sprawdz kalibracje / plateau.")

    q_m3s = cri.injection_rate * RATE_UNIT_TO_M3S.get(cri.rate_unit, 1e-6)
    Q_m3s = q_m3s * (1.0 - rc) / rc
    Q_ls = Q_m3s * 1000.0

    # budzet niepewnosci GUM: Q = q*(1-RC)/RC, RC = k*(EC_pl-ECbg)
    # wrazliwosc wzgledna Q na RC = -1/(1-RC) => skladowe zalezne od RC * sens
    u_k = abs(k_se / k) if k != 0 else 0.0
    delta = plateau_ec - ec_bg
    u_plateau = (plateau_std / delta) if delta > 0 and plateau_std > 0 else 0.0
    sens = 1.0 / (1.0 - rc)            # rc w (0,1) -> dzielnik bezpieczny
    components = [
        ("strumien q", abs(cri.u_rate_rel)),
        ("kalibracja k", sens * u_k),
        ("plateau EC", sens * u_plateau),
        ("stezenie roztworu", abs(params.u_conc_rel)),
    ]
    u_combined = float(np.sqrt(sum(u * u for _, u in components)))
    U95_m3s = 2.0 * u_combined * abs(Q_m3s)

    return QSaltResult(
        Q=Q_m3s, k=k, ec_background=ec_bg, sum_real_ec=0.0, r_squared=r2,
        Q_m3s=Q_m3s, Q_ls=Q_ls, k_stderr=k_se,
        Q_stderr_m3s=abs(Q_m3s) * u_k, Q_rel_uncert=u_k,
        integral=0.0, integration_method="CRI (plateau)",
        u_combined_rel=u_combined, U95_m3s=U95_m3s,
        uncertainty_components=components, method="CRI", plateau_ec=plateau_ec,
        cum_volume=cum_y, relative_conc=rc_cal, calib_ec=calc[:len(rc_cal)],
        real_ec=ec - ec_bg, salt_wave_ec=ec,
    )


# ===========================================================================
# Wiele sond w przekroju — usrednienie Q i test pelnego wymieszania
# ===========================================================================
@dataclass
class MultiProbeResult:
    Q_m3s: float
    Q_ls: float
    cv: float                      # wsp. zmiennosci Q miedzy sondami (miara wymieszania)
    n_probes: int
    u_combined_rel: float
    U95_m3s: float
    per_probe: list = field(default=None, repr=False)        # lista QSaltResult
    uncertainty_components: list = field(default=None, repr=False)
    aggregate: "QSaltResult" = field(default=None, repr=False)  # wynik zbiorczy


def compute_multiprobe(params: QSaltParams, salt_waves, calib_ec,
                       time_list=None) -> MultiProbeResult:
    """
    Liczy Q dla N sond rownoleglych (ten sam przekroj), usrednia i ocenia
    KOMPLETNOSC WYMIESZANIA przez wsp. zmiennosci CV miedzy sondami. CV zasila
    skladowa niepewnosci typu A (blad sredniej = CV/sqrt(N)).
    """
    if len(salt_waves) < 1:
        raise ValueError("Brak danych sond.")
    results = []
    for i, sw in enumerate(salt_waves):
        t = time_list[i] if time_list is not None else None
        results.append(compute(params, sw, calib_ec, time_s=t))

    Qs = np.array([r.Q_m3s for r in results], dtype=float)
    Q_mean = float(np.mean(Qs))
    cv = float(np.std(Qs) / Q_mean) if Q_mean != 0 and len(Qs) > 1 else 0.0
    u_mix = cv / np.sqrt(len(Qs)) if len(Qs) > 1 else 0.0   # blad sredniej (typ A)

    # skladowe pojedynczej sondy (wspolne k itd.) + wymieszanie
    base = list(results[0].uncertainty_components or [])
    comps = base + [("wymieszanie (sondy)", u_mix)]
    u_combined = float(np.sqrt(sum(u * u for _, u in comps)))
    U95 = 2.0 * u_combined * abs(Q_mean)

    import dataclasses
    agg = dataclasses.replace(
        results[0], Q=Q_mean, Q_m3s=Q_mean, Q_ls=Q_mean * 1000.0,
        u_combined_rel=u_combined, U95_m3s=U95, uncertainty_components=comps,
        method=f"slug ({len(Qs)} sond)")

    return MultiProbeResult(
        Q_m3s=Q_mean, Q_ls=Q_mean * 1000.0, cv=cv, n_probes=len(Qs),
        u_combined_rel=u_combined, U95_m3s=U95, per_probe=results,
        uncertainty_components=comps, aggregate=agg)


def mixing_length_estimate(width_m: float, mean_depth_m: float = None,
                           coeff_range=(25.0, 50.0)):
    """
    Zgrubne (RZAD WIELKOSCI) oszacowanie dlugosci pelnego wymieszania poprzecznego
    dla malego, turbulentnego cieku: L ≈ coeff * szerokosc, coeff ~ 25-50.
    Zwraca (L_min, L_max) [m]. To wskazowka planistyczna, NIE precyzyjny wzor —
    rzeczywiste wymieszanie potwierdzaj zgodnoscia kilku sond (CV).
    (mean_depth_m przyjmowane dla zgodnosci interfejsu; nie wplywa na to oszacowanie.)
    """
    if width_m <= 0:
        raise ValueError("Szerokosc musi byc dodatnia.")
    lo, hi = coeff_range
    return lo * width_m, hi * width_m


# ---------------------------------------------------------------------------
# Wczytanie pliku wejsciowego w formacie zgodnym z MATLAB (arkusz 'data')
# kolumna 1 = EC (fala solna), kolumna 2 = Calc (kalibracja)
# ---------------------------------------------------------------------------
_TIME_HEADERS = {"t[s]", "t [s]", "t", "time", "czas", "czas[s]", "czas [s]",
                 "time[s]", "time [s]"}


def _read_data_table(path: str, sheet: str = "data"):
    """Wczytuje arkusz 'data' i zwraca (DataFrame_bez_naglowka, header_or_None)."""
    import pandas as pd

    if path.lower().endswith(".csv"):
        df = pd.read_csv(path, header=None, sep=None, engine="python")
    else:
        xl = pd.ExcelFile(path)
        target = None
        for name in xl.sheet_names:
            if name.strip().lower() == sheet.strip().lower():
                target = name
                break
        if target is None:
            target = xl.sheet_names[0]
        df = xl.parse(target, header=None)

    header = None
    if not _is_number(df.iloc[0, 0]):     # pierwszy wiersz to naglowek
        header = [str(v).strip().lower().replace(" ", "") for v in df.iloc[0]]
        df = df.iloc[1:]
    return df, header


def load_input_file(path: str, sheet: str = "data"):
    """
    Wczytuje plik .xls/.xlsx/.csv z arkuszem 'data':
        kol. 1 -> EC (fala solna),  kol. 2 -> Calc (kalibracja).
    Zwraca (salt_wave_ec, calib_ec).  (Wariant z osią czasu: load_input_file_with_time)
    """
    import pandas as pd
    df, _ = _read_data_table(path, sheet)
    salt = pd.to_numeric(df.iloc[:, 0], errors="coerce").to_numpy()
    calc = pd.to_numeric(df.iloc[:, 1], errors="coerce").to_numpy()
    return _clean(salt), _clean(calc)


def load_input_file_with_time(path: str, sheet: str = "data"):
    """
    Jak load_input_file, ale dodatkowo zwraca oś czasu, jeśli arkusz ma kolumnę
    z nagłówkiem czasu (np. 't[s]'). Zwraca (salt, calc, time_s_or_None).
    Oś czasu jest dopasowana do PRÓBEK FALI (te same wiersze co kol. EC).
    """
    import pandas as pd
    df, header = _read_data_table(path, sheet)

    salt_raw = pd.to_numeric(df.iloc[:, 0], errors="coerce").to_numpy()
    calc = _clean(pd.to_numeric(df.iloc[:, 1], errors="coerce").to_numpy())

    time_col = None
    if header is not None:
        for idx, name in enumerate(header):
            if idx >= 2 and name in _TIME_HEADERS:   # czas tylko z jawnego naglowka
                time_col = idx
                break

    mask = ~np.isnan(salt_raw)
    salt = salt_raw[mask]
    time_s = None
    if time_col is not None:
        t_raw = pd.to_numeric(df.iloc[:, time_col], errors="coerce").to_numpy()
        t = t_raw[mask]
        if not np.any(np.isnan(t)) and len(t) == len(salt):
            time_s = t
    return salt, calc, time_s


def _is_number(v) -> bool:
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------------------
# Kontrola jakosci pomiaru — automatyczne ostrzezenia
# ---------------------------------------------------------------------------
def quality_checks(result: QSaltResult,
                   drift_tol: float = 0.05,
                   r2_min: float = 0.99,
                   recovery_tol: float = 0.05,
                   min_peak_ratio: float = 1.5):
    """
    Zwraca liste (poziom, komunikat), poziom in {'ok','warn','error'}.
    Sprawdza typowe problemy pomiaru metoda solna:
      - dryf tla (pierwsza vs ostatnia probka) — warunki nieustalone,
      - liniowosc kalibracji (R^2),
      - niepelny powrot fali do tla (obcieta calka -> zawyzone Q),
      - sila sygnalu (stosunek piku do tla),
      - poprawnosc znaku/sumy.
    """
    msgs = []
    ec = result.salt_wave_ec
    bg = result.ec_background

    # --- CRI: osobny zestaw sprawdzen (slug-owe nie maja sensu) ---
    if result.method == "CRI":
        rc = result.k * (result.plateau_ec - bg)
        if not np.isnan(result.r_squared) and result.r_squared < r2_min:
            msgs.append(("warn", f"Niska liniowosc kalibracji R^2="
                                 f"{result.r_squared:.4f} (<{r2_min})."))
        if rc > 0.1:
            msgs.append(("warn", f"Wzgledne stezenie na plateau RC={rc:.2f} "
                                 f"(>0.1) — silne rozcienczenie, sprawdz dawke/q."))
        if result.plateau_ec <= bg:
            msgs.append(("error", "Plateau <= tlo — brak sygnalu CRI."))
        if result.Q_m3s <= 0:
            msgs.append(("error", "Q <= 0 — sprawdz dane CRI."))
        if not msgs:
            msgs.append(("ok", "Brak zastrzezen — CRI wyglada poprawnie."))
        return msgs

    # 1) dryf tla
    if ec is not None and len(ec) and bg:
        nz = np.nonzero(ec)[0]
        first, last = ec[nz[0]], ec[nz[-1]]
        drift = abs(last - first) / bg
        if drift > drift_tol:
            msgs.append(("warn",
                         f"Dryf tla {drift*100:.1f}% (poczatek {first:.0f} vs "
                         f"koniec {last:.0f} uS/cm) — warunki moga byc nieustalone."))

    # 1b) wplyw dryfu tla na Q (mean vs linear baseline)
    if result.background_mode == "mean" and result.bg_drift_rel > 0.02:
        msgs.append(("warn",
                     f"Tryb tla 'srednia' a dryf wplywa na Q o "
                     f"{result.bg_drift_rel*100:.1f}% — rozwaz tryb 'linear' "
                     f"(interpolacja liniowa tla)."))

    # 2) liniowosc kalibracji
    if not np.isnan(result.r_squared):
        if result.r_squared < r2_min:
            msgs.append(("warn",
                         f"Niska liniowosc kalibracji R^2={result.r_squared:.4f} "
                         f"(<{r2_min}). Sprawdz odczyty plateau."))

    # 3) niepelny powrot do tla (ogon fali wciaz podniesiony)
    if ec is not None and len(ec) >= 20 and bg:
        peak = float(ec.max())
        tail = float(np.median(ec[-max(5, len(ec)//20):]))
        if peak > bg:
            residual = (tail - bg) / (peak - bg)
            if residual > recovery_tol:
                msgs.append(("warn",
                             f"Fala nie wrocila do tla (ogon {residual*100:.0f}% "
                             f"wysokosci piku) — pomiar przerwany za wczesnie, "
                             f"Q moze byc zawyzone."))

    # 4) sila sygnalu
    if ec is not None and len(ec) and bg:
        ratio = float(ec.max()) / bg if bg else 0
        if ratio < min_peak_ratio:
            msgs.append(("warn",
                         f"Slaby sygnal: pik tylko {ratio:.2f}x tla — rozwaz "
                         f"wieksza dawke soli."))

    # 4b) luki w rejestracji (tylko gdy uzyto osi czasu / trapezu)
    if result.integration_method == "trapez":
        if result.n_gaps > 0:
            msgs.append(("warn",
                         f"Wykryto {result.n_gaps} luk w rejestracji czasu "
                         f"(krok >> mediana {result.dt_median:.0f}s) — calka "
                         f"trapezowa je mostkuje, ale sprawdz ciaglosc danych."))
        elif result.dt_cv > 0.25:
            msgs.append(("warn",
                         f"Nierowny krok probkowania (zmiennosc {result.dt_cv*100:.0f}%) "
                         f"— uzyto calki trapezowej (poprawnie)."))

    # 5) poprawnosc obliczenia
    if result.sum_real_ec <= 0:
        msgs.append(("error",
                     "Suma (EC-ECbg) <= 0 — sprawdz dane fali solnej / tlo."))
    if result.Q_m3s < 0:
        msgs.append(("error", "Q ujemne — sprawdz parametry i dane."))

    if not msgs:
        msgs.append(("ok", "Brak zastrzezen — pomiar wyglada poprawnie."))
    return msgs


def dominant_uncertainty(result: QSaltResult):
    """Zwraca (nazwa, u_rel) najwiekszej skladowej budzetu niepewnosci."""
    comps = result.uncertainty_components or []
    nonzero = [(n, u) for n, u in comps if u > 0]
    if not nonzero:
        return ("—", 0.0)
    return max(nonzero, key=lambda c: c[1])

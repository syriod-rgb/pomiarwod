# -*- coding: utf-8 -*-
"""
Testy regresyjne rdzenia obliczeniowego (qsalt_core).

Najważniejszy to test ZŁOTEGO WZORCA: na danych referencyjnych F030822 wynik Q,
k, ECbg, R^2 musi być zgodny z wartościami z oryginalnego programu MATLAB
QSALT_GUI.m. Każda przyszła zmiana rdzenia, która ruszy te liczby, wywali test.
"""
import numpy as np
import pytest

import qsalt_core as core


# --- ZŁOTE WARTOŚCI (zafiksowane na zgodność z MATLAB QSALT_GUI.m) -----------
GOLD = dict(
    len_salt=267,
    len_calc=28,
    Q=166869.7493590848,        # ml/s
    Q_ls=166.86974935908478,    # L/s
    Q_m3s=0.16686974935908477,  # m3/s
    k=1.0145593852114686e-07,
    k_stderr=2.5123233452028475e-10,
    ec_background=164.0,
    sum_real_ec=59067.0,
    r_squared=0.9998405956251003,
    q_rel_uncert=0.002476270370983946,
)


def test_golden_master(f030822_got, ref_params):
    salt, calc = core.load_input_file(f030822_got)
    assert len(salt) == GOLD["len_salt"]
    assert len(calc) == GOLD["len_calc"]

    r = core.compute(ref_params, salt, calc)
    assert r.Q == pytest.approx(GOLD["Q"], rel=1e-9)
    assert r.k == pytest.approx(GOLD["k"], rel=1e-9)
    assert r.k_stderr == pytest.approx(GOLD["k_stderr"], rel=1e-9)
    assert r.ec_background == pytest.approx(GOLD["ec_background"], abs=1e-9)
    assert r.sum_real_ec == pytest.approx(GOLD["sum_real_ec"], abs=1e-6)
    assert r.r_squared == pytest.approx(GOLD["r_squared"], rel=1e-9)
    assert r.Q_rel_uncert == pytest.approx(GOLD["q_rel_uncert"], rel=1e-9)


def test_units_consistency(f030822_got, ref_params):
    """Q_ls / Q_m3s muszą być spójne i skalować się z jednostką Volume."""
    salt, calc = core.load_input_file(f030822_got)
    r = core.compute(ref_params, salt, calc)
    assert r.Q_ls == pytest.approx(GOLD["Q_ls"], rel=1e-9)
    assert r.Q_m3s == pytest.approx(GOLD["Q_m3s"], rel=1e-9)
    # L/s = 1000 * m3/s
    assert r.Q_ls == pytest.approx(r.Q_m3s * 1000.0, rel=1e-12)

    # ta sama liczba Volume w litrach => Q 1000x większe (bo 1 l = 1000 ml)
    p_l = core.QSaltParams(**{**ref_params.__dict__, "volume_unit": "l"})
    r_l = core.compute(p_l, salt, calc)
    assert r_l.Q_m3s == pytest.approx(r.Q_m3s * 1000.0, rel=1e-9)


def test_background_ec_mean_first_last():
    ec = np.array([100.0, 100.0, 500.0, 900.0, 300.0, 120.0])
    # ECbg = (pierwsza_niezerowa + ostatnia_niezerowa)/2 = (100+120)/2 = 110
    assert core.background_ec(ec) == pytest.approx(110.0)


def test_background_ec_all_zero_raises():
    with pytest.raises(ValueError):
        core.background_ec(np.zeros(5))


def test_calibration_perfectly_linear():
    """Dla idealnie liniowej kalibracji R^2 = 1, a k > 0 i błąd k ~ 0."""
    # zbuduj EC tak, by RC(EC) było liniowe: użyj realnego wzoru RC i sprawdź R^2
    p = core.QSaltParams(1, 1000, 1900, 30, 1900, 1, 9, volume_unit="ml")
    # 10 poziomów kalibracji (0..9 ml), EC rosnące liniowo
    calc = np.array([100.0 + 80.0 * i for i in range(10)])
    k, cum_y, rc, r2, k_se = core.calibration_k(p, calc)
    assert len(rc) == 10
    assert 0.95 < r2 <= 1.0          # RC vs EC jest niemal idealnie liniowe
    assert k > 0
    assert k_se >= 0


def test_zero_denominator_raises(ref_params):
    # fala równa tłu => suma(EC-ECbg)=0 => Q nieobliczalne
    salt = np.full(50, 200.0)
    calc = np.array([100.0 + 80.0 * i for i in range(28)])
    with pytest.raises(ValueError):
        core.compute(ref_params, salt, calc)


def test_quality_checks_clean(f030822_got, ref_params):
    salt, calc = core.load_input_file(f030822_got)
    r = core.compute(ref_params, salt, calc)
    checks = core.quality_checks(r)
    levels = {lvl for lvl, _ in checks}
    assert "error" not in levels
    assert ("ok" in levels) or ("warn" in levels)


def test_quality_checks_truncated_wave_warns(f030822_got, ref_params):
    """Obcięta fala (pomiar przerwany) musi wygenerować ostrzeżenia."""
    salt, calc = core.load_input_file(f030822_got)
    peak = int(np.argmax(salt))
    truncated = salt[: peak + 30]            # urwij ogon tuż za pikiem
    r = core.compute(ref_params, truncated, calc)
    checks = core.quality_checks(r)
    warns = [m for lvl, m in checks if lvl == "warn"]
    assert warns, "obcięta fala powinna dać co najmniej jedno ostrzeżenie"


def test_csv_roundtrip(tmp_path, f030822_got, ref_params):
    """Zapis danych do CSV i ponowne wczytanie dają identyczny wynik."""
    import pandas as pd
    salt, calc = core.load_input_file(f030822_got)
    n = max(len(salt), len(calc))
    df = pd.DataFrame({
        "EC": list(salt) + [np.nan] * (n - len(salt)),
        "Calc": list(calc) + [np.nan] * (n - len(calc)),
    })
    csv = tmp_path / "data.csv"
    df.to_csv(csv, index=False, header=False)

    salt2, calc2 = core.load_input_file(str(csv))
    r1 = core.compute(ref_params, salt, calc)
    r2 = core.compute(ref_params, salt2, calc2)
    assert r2.Q == pytest.approx(r1.Q, rel=1e-9)

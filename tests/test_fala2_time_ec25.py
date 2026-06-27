# -*- coding: utf-8 -*-
"""
Fala 2 — testy osi czasu + całki trapezowej oraz kompensacji temperaturowej EC25.

Kluczowe: WSTECZNA ZGODNOŚĆ — bez osi czasu wynik musi być identyczny jak dotąd
(metoda prostokątna, zgodna z MATLAB).
"""
import numpy as np
import pytest

import qsalt_core as core
import prepare_data as prep


# --- całka trapezowa --------------------------------------------------------
def test_trapezoid_linear_exact():
    """Trapez całkuje funkcję liniową dokładnie: ∫_0^10 (2t) dt = 100."""
    t = np.linspace(0, 10, 11)
    y = 2 * t
    assert core.trapezoid_integral(y, t) == pytest.approx(100.0, rel=1e-12)


def test_trapezoid_uneven_grid():
    """Działa też na nierównej osi czasu (∫ const dt = const * długość)."""
    t = np.array([0.0, 1.0, 3.0, 7.0, 10.0])
    y = np.full_like(t, 5.0)
    assert core.trapezoid_integral(y, t) == pytest.approx(50.0, rel=1e-12)


# --- wsteczna zgodność ------------------------------------------------------
def test_compute_without_time_is_rectangle(f030822_got, ref_params):
    salt, calc = core.load_input_file(f030822_got)
    r = core.compute(ref_params, salt, calc)               # bez time_s
    assert r.integration_method == "prostokat"
    assert r.Q == pytest.approx(166869.7493590848, rel=1e-9)   # złoty wzorzec
    assert r.integral == pytest.approx(r.sum_real_ec * ref_params.time_interval)


def test_compute_with_uniform_time_matches_trapezoid(f030822_got, ref_params):
    """Na równej siatce dt=1 trapez = Σy − 0.5(y0+yn); Q liczone z tej całki."""
    salt, calc = core.load_input_file(f030822_got)
    t = np.arange(len(salt), dtype=float)                  # krok 1 s
    r = core.compute(ref_params, salt, calc, time_s=t)
    assert r.integration_method == "trapez"
    real = salt - r.ec_background
    expected_integral = real.sum() - 0.5 * (real[0] + real[-1])
    assert r.integral == pytest.approx(expected_integral, rel=1e-9)
    # różnica wobec prostokątów jest mała (endpointy bliskie tła)
    r_rect = core.compute(ref_params, salt, calc)
    assert r.Q_ls == pytest.approx(r_rect.Q_ls, rel=0.01)


def test_dt_stats_and_gap_detection():
    salt = np.concatenate([[164.0], np.full(40, 600.0), [164.0]])
    calc = np.array([100.0 + 80.0 * i for i in range(28)])
    t = np.arange(len(salt), dtype=float)
    t[30:] += 50.0                                         # luka 50 s w środku
    p = core.QSaltParams(1, 1000, 1900, 30, 1900, 1, 27)
    r = core.compute(p, salt, calc, time_s=t)
    assert r.integration_method == "trapez"
    assert r.n_gaps >= 1
    warns = [m for lvl, m in core.quality_checks(r) if lvl == "warn"]
    assert any("luk" in w for w in warns)


# --- EC25 -------------------------------------------------------------------
def test_correct_ec_to_25c_known_values():
    ec = np.array([1000.0, 500.0])
    temp = np.array([25.0, 15.0])
    out = core.correct_ec_to_25c(ec, temp, alpha=0.0191)
    assert out[0] == pytest.approx(1000.0)                 # T=25 -> bez zmian
    assert out[1] == pytest.approx(500.0 / (1 + 0.0191 * (15 - 25)))


# --- odczyt osi czasu / kolumn z surowego pliku Hanna -----------------------
def test_read_logger_ec_time_real(f030822_raw_q):
    ec, t = prep.read_logger_ec_time(f030822_raw_q)
    assert t is not None
    assert len(t) == len(ec) == 792
    assert np.all(np.diff(t) > 0)                          # czas rośnie
    assert np.median(np.diff(t)) == pytest.approx(1.0)     # krok 1 s


def test_read_logger_columns_real(f030822_raw_q):
    c = prep.read_logger_columns(f030822_raw_q)
    assert c["ec"] is not None and len(c["ec"]) == 792
    assert c["ec_abs"] is not None                         # Hanna ma 'EC Abs'
    assert c["temp"] is not None                           # i temperaturę
    assert c["time_s"] is not None


# --- pełna ścieżka: build z osią czasu -> compute trapez --------------------
def test_build_with_time_then_trapez(f030822_raw_q, tmp_path):
    levels = [163, 249, 332, 417, 501, 584, 666, 748, 830, 911, 991, 1072,
              1151, 1231, 1310, 1390, 1469, 1547, 1625, 1701, 1779, 1855, 1934,
              2010, 2086, 2162, 2238, 2313]
    out = tmp_path / "data_t.xlsx"
    prep.build_from_raw(f030822_raw_q, levels, str(out), trim=True, include_time=True)
    salt, calc, t = core.load_input_file_with_time(str(out))
    assert t is not None and len(t) == len(salt)
    p = core.QSaltParams(1, 1000, 1900, 30, 1900, 1, 27, volume_unit="ml")
    r = core.compute(p, salt, calc, time_s=t)
    assert r.integration_method == "trapez"
    assert r.Q_ls == pytest.approx(166.87, rel=0.03)


def test_build_with_ec25(f030822_raw_q, tmp_path):
    """EC25 zmienia falę względem wersji skompensowanej przez logger."""
    levels = [163, 249, 332, 417]
    out_plain = tmp_path / "plain.xlsx"
    out_ec25 = tmp_path / "ec25.xlsx"
    prep.build_from_raw(f030822_raw_q, levels, str(out_plain), trim=False)
    prep.build_from_raw(f030822_raw_q, levels, str(out_ec25), trim=False, ec25=True)
    s_plain, _ = core.load_input_file(str(out_plain))
    s_ec25, _ = core.load_input_file(str(out_ec25))
    assert len(s_plain) == len(s_ec25)
    # przy temperaturze != 25 EC25 różni się od kolumny skompensowanej loggera
    assert not np.allclose(s_plain, s_ec25)


def test_time_column_not_confused_with_step_index(f050924_got):
    """Plik -got ma nieoznaczoną 3. kolumnę (indeks kroku) — NIE jest osią czasu."""
    salt, calc, t = core.load_input_file_with_time(f050924_got)
    assert t is None

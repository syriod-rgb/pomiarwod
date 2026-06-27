# -*- coding: utf-8 -*-
"""
Fala 3 — testy korekty dryfu tła (interpolacja liniowa) i budżetu niepewności GUM.
Zasada: tryb 'mean' = zachowanie MATLAB (złoty wzorzec nietknięty).
"""
import numpy as np
import pytest

import qsalt_core as core


def _drifting_dataset(n=200, drift=(100.0, 200.0), peak=800.0):
    """Fala solna na NIELINIOWO (kwadratowo) dryfującym tle z garbem w środku.

    Dla idealnie LINIOWEGO dryfu całki mean i linear są tożsame (∫ odchylenia=0),
    więc do rozróżnienia trybów potrzebny jest dryf nieliniowy — realny przy
    zmianach nasłonecznienia/temperatury w trakcie pomiaru.
    """
    x = np.arange(n)
    base = drift[0] + (drift[1] - drift[0]) * (x / (n - 1)) ** 2   # krzywizna
    bump = peak * np.exp(-((x - n / 2) ** 2) / (2 * (n / 12) ** 2))
    ec = base + bump
    calc = np.array([100.0 + 80.0 * i for i in range(28)])
    return ec, calc


# --- tło: tryby ------------------------------------------------------------
def test_background_mode_mean_is_golden(f030822_got, ref_params):
    salt, calc = core.load_input_file(f030822_got)
    r = core.compute(ref_params, salt, calc)             # domyślnie mean
    assert r.background_mode == "mean"
    assert r.ec_background == pytest.approx(164.0)
    assert r.Q == pytest.approx(166869.7493590848, rel=1e-9)


def test_baseline_vector_linear_interpolates():
    ec = np.concatenate([np.full(20, 100.0), np.full(20, 200.0)])
    rep, vec = core.baseline_vector(ec, "linear")
    assert vec[0] == pytest.approx(100.0, abs=1.0)
    assert vec[-1] == pytest.approx(200.0, abs=1.0)
    assert np.all(np.diff(vec) >= -1e-9)                 # rośnie monotonicznie
    assert rep == pytest.approx(np.mean(vec))


def test_linear_corrects_drift_changes_Q():
    ec, calc = _drifting_dataset()
    p_mean = core.QSaltParams(1, 1000, 1900, 30, 1900, 1, 27, background_mode="mean")
    p_lin = core.QSaltParams(1, 1000, 1900, 30, 1900, 1, 27, background_mode="linear")
    r_mean = core.compute(p_mean, ec, calc)
    r_lin = core.compute(p_lin, ec, calc)
    assert r_mean.background_mode == "mean"
    assert r_lin.background_mode == "linear"
    # przy silnym dryfie tryby dają zauważalnie różne Q
    assert abs(r_mean.Q - r_lin.Q) / r_mean.Q > 0.02


def test_bg_drift_rel_small_on_flat(f030822_got, ref_params):
    salt, calc = core.load_input_file(f030822_got)
    r = core.compute(ref_params, salt, calc)
    assert r.bg_drift_rel < 0.01                          # płaskie tło -> mały dryf


def test_bg_drift_rel_large_on_drift():
    ec, calc = _drifting_dataset()
    p = core.QSaltParams(1, 1000, 1900, 30, 1900, 1, 27)
    r = core.compute(p, ec, calc)
    assert r.bg_drift_rel > 0.02


# --- budżet niepewności GUM ------------------------------------------------
def test_gum_combines_quadrature(f030822_got):
    salt, calc = core.load_input_file(f030822_got)
    p = core.QSaltParams(1, 1000, 1900, 30, 1900, 1, 27,
                         u_volume_rel=0.03, u_conc_rel=0.01, u_time_rel=0.0)
    r = core.compute(p, salt, calc)
    u_k = abs(r.k_stderr / r.k)
    expected = np.sqrt(u_k**2 + r.bg_drift_rel**2 + 0.03**2 + 0.01**2)
    assert r.u_combined_rel == pytest.approx(expected, rel=1e-9)


def test_expanded_uncertainty_k2(f030822_got, ref_params):
    salt, calc = core.load_input_file(f030822_got)
    r = core.compute(ref_params, salt, calc)
    assert r.U95_m3s == pytest.approx(2.0 * r.u_combined_rel * abs(r.Q_m3s), rel=1e-12)


def test_gum_default_close_to_k_only(f030822_got, ref_params):
    """Bez wejść typu B i na płaskim tle budżet ≈ składowa k (jak dawniej)."""
    salt, calc = core.load_input_file(f030822_got)
    r = core.compute(ref_params, salt, calc)
    assert r.u_combined_rel == pytest.approx(r.Q_rel_uncert, abs=2e-3)


def test_dominant_uncertainty_picks_largest(f030822_got, ref_params):
    salt, calc = core.load_input_file(f030822_got)
    p = core.QSaltParams(1, 1000, 1900, 30, 1900, 1, 27, u_volume_rel=0.5)
    r = core.compute(p, salt, calc)
    name, u = core.dominant_uncertainty(r)
    assert name == "objetosc V"
    assert u == pytest.approx(0.5)


def test_qc_suggests_linear_on_drift():
    ec, calc = _drifting_dataset()
    p = core.QSaltParams(1, 1000, 1900, 30, 1900, 1, 27, background_mode="mean")
    r = core.compute(p, ec, calc)
    warns = [m for lvl, m in core.quality_checks(r) if lvl == "warn"]
    assert any("linear" in w for w in warns)

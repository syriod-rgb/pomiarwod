# -*- coding: utf-8 -*-
"""
Fala 4 — metoda wstrzyknięcia ciągłego (CRI) i wiele sond + test wymieszania.
"""
import numpy as np
import pytest

import qsalt_core as core


def _cri_wave(bg=164.0, plateau=600.0, n_bg=30, n_plat=90):
    """Sygnał CRI: tło -> schodek do plateau -> powrót do tła."""
    return np.concatenate([np.full(n_bg, bg), np.full(n_plat, plateau),
                           np.full(n_bg, bg)])


# --- detekcja plateau -------------------------------------------------------
def test_cri_plateau_detection():
    ec = _cri_wave(plateau=600.0)
    plateau, (s, e), std = core.cri_plateau_ec(ec, ec_bg=164.0)
    assert plateau == pytest.approx(600.0, abs=1.0)
    assert e - s >= 80                       # wykryto szeroki odcinek plateau
    assert std == pytest.approx(0.0, abs=1e-9)


def test_cri_plateau_no_signal_raises():
    with pytest.raises(ValueError):
        core.cri_plateau_ec(np.full(50, 164.0), ec_bg=164.0)


# --- obliczenie Q metodą CRI ------------------------------------------------
def test_compute_cri_matches_mass_balance(f030822_got, ref_params):
    _, calc = core.load_input_file(f030822_got)      # realna kalibracja -> k
    ec = _cri_wave(bg=164.0, plateau=600.0)
    cri = core.CRIParams(injection_rate=50.0, rate_unit="ml/s")
    r = core.compute_cri(ref_params, cri, ec, calc)

    k, *_ = core.calibration_k(ref_params, calc)
    rc = k * (600.0 - 164.0)
    q_m3s = 50.0 * 1e-6
    Q_expected = q_m3s * (1.0 - rc) / rc
    assert r.method == "CRI"
    assert r.plateau_ec == pytest.approx(600.0, abs=1.0)
    assert r.Q_m3s == pytest.approx(Q_expected, rel=1e-9)
    assert r.Q_ls == pytest.approx(Q_expected * 1000.0, rel=1e-12)


def test_cri_rate_unit_scaling(f030822_got, ref_params):
    _, calc = core.load_input_file(f030822_got)
    ec = _cri_wave()
    r_ml = core.compute_cri(ref_params, core.CRIParams(50.0, "ml/s"), ec, calc)
    r_lmin = core.compute_cri(ref_params, core.CRIParams(3000.0, "ml/min"), ec, calc)
    # 50 ml/s = 3000 ml/min -> ten sam strumień -> to samo Q
    assert r_lmin.Q_m3s == pytest.approx(r_ml.Q_m3s, rel=1e-9)


def test_cri_manual_plateau_override(f030822_got, ref_params):
    _, calc = core.load_input_file(f030822_got)
    ec = _cri_wave(plateau=600.0)
    r = core.compute_cri(ref_params, core.CRIParams(50.0, "ml/s"), ec, calc,
                         plateau_ec=550.0)
    assert r.plateau_ec == 550.0           # użyto wartości podanej ręcznie


def test_cri_quality_checks(f030822_got, ref_params):
    _, calc = core.load_input_file(f030822_got)
    r = core.compute_cri(ref_params, core.CRIParams(50.0, "ml/s"),
                         _cri_wave(), calc)
    levels = {lvl for lvl, _ in core.quality_checks(r)}
    assert "error" not in levels


# --- wiele sond + wymieszanie ----------------------------------------------
def test_multiprobe_identical_cv_zero(f030822_got, ref_params):
    salt, calc = core.load_input_file(f030822_got)
    res = core.compute_multiprobe(ref_params, [salt, salt.copy()], calc)
    assert res.n_probes == 2
    assert res.cv == pytest.approx(0.0, abs=1e-12)
    single = core.compute(ref_params, salt, calc)
    assert res.Q_m3s == pytest.approx(single.Q_m3s, rel=1e-9)


def test_multiprobe_cv_and_mixing_uncertainty(f030822_got, ref_params):
    salt, calc = core.load_input_file(f030822_got)
    bg = core.background_ec(salt)
    # 3 sondy o roznym sygnale (rozne wymieszanie) -> rozne Q
    p1 = salt
    p2 = bg + (salt - bg) * 1.10
    p3 = bg + (salt - bg) * 0.90
    res = core.compute_multiprobe(ref_params, [p1, p2, p3], calc)
    assert res.n_probes == 3
    assert res.cv > 0.02                   # rozjazd miedzy sondami
    names = [n for n, _ in res.uncertainty_components]
    assert "wymieszanie (sondy)" in names
    assert res.u_combined_rel >= max(u for _, u in res.uncertainty_components)


def test_mixing_length_estimate():
    lo, hi = core.mixing_length_estimate(width_m=2.0)
    assert lo == pytest.approx(50.0)       # 25 * 2
    assert hi == pytest.approx(100.0)      # 50 * 2
    with pytest.raises(ValueError):
        core.mixing_length_estimate(0.0)

# -*- coding: utf-8 -*-
"""
Testy regresyjne dla poprawek z audytu (Fala audytowa).
Każdy test pilnuje konkretnej naprawionej usterki, żeby nie wróciła.
"""
import dataclasses

import numpy as np
import pytest

import qsalt_core as core
import prepare_data as prep


# --- #1 niemonotoniczna oś czasu -------------------------------------------
def test_trapezoid_rejects_nonmonotonic_time():
    y = np.array([1.0, 2.0, 3.0, 4.0])
    t = np.array([0.0, 1.0, 0.5, 2.0])          # cofnięcie czasu
    with pytest.raises(ValueError):
        core.trapezoid_integral(y, t)


def test_compute_rejects_nonmonotonic_time(f030822_got, ref_params):
    salt, calc = core.load_input_file(f030822_got)
    t = np.arange(len(salt), dtype=float)
    t[len(salt) // 2:] -= 100.0                 # zegar cofnięty w środku
    with pytest.raises(ValueError):
        core.compute(ref_params, salt, calc, time_s=t)


def test_compute_accepts_monotonic_time(f030822_got, ref_params):
    salt, calc = core.load_input_file(f030822_got)
    t = np.arange(len(salt), dtype=float)
    r = core.compute(ref_params, salt, calc, time_s=t)   # rosnący -> OK
    assert r.integration_method == "trapez"


# --- #2 współczynnik wrażliwości CRI 1/(1-RC) ------------------------------
def test_cri_uncertainty_includes_sensitivity(f030822_got, ref_params):
    _, calc = core.load_input_file(f030822_got)
    ec = np.concatenate([np.full(30, 164.0), np.full(90, 600.0), np.full(30, 164.0)])
    cri = core.CRIParams(50.0, "ml/s")
    r = core.compute_cri(ref_params, cri, ec, calc)
    rc = r.k * (r.plateau_ec - r.ec_background)
    sens = 1.0 / (1.0 - rc)
    u_k = abs(r.k_stderr / r.k)
    comp = dict(r.uncertainty_components)["kalibracja k"]
    assert comp == pytest.approx(sens * u_k, rel=1e-9)
    assert sens >= 1.0                          # zawsze >= 1, nigdy nie zaniża


# --- #3 niepewność plateau = błąd średniej (std/sqrt(n)) -------------------
def test_cri_plateau_uncertainty_is_sem():
    vals = np.array([598.0, 602.0, 599.0, 601.0, 600.0, 603.0, 597.0, 600.0])
    ec = np.concatenate([np.full(20, 164.0), vals, np.full(20, 164.0)])
    _, _, sem = core.cri_plateau_ec(ec, ec_bg=164.0)
    expected = np.std(vals, ddof=1) / np.sqrt(len(vals))
    assert sem == pytest.approx(expected, rel=1e-9)
    assert sem < np.std(vals, ddof=1)           # SEM mniejsze niż surowe std


# --- #4 guardy na niefizyczne wejścia kalibracji ---------------------------
def test_calibration_zero_water_raises(f030822_got, ref_params):
    _, calc = core.load_input_file(f030822_got)
    bad = dataclasses.replace(ref_params, calib_water=0.0)
    with pytest.raises(ValueError):
        core.calibration_k(bad, calc)


def test_calibration_zero_secondary_raises(f030822_got, ref_params):
    _, calc = core.load_input_file(f030822_got)
    bad = dataclasses.replace(ref_params, stream_water_0=-30.0, salt_injected=30.0)
    with pytest.raises(ValueError):
        core.calibration_k(bad, calc)


def test_calibration_valid_still_works(f030822_got, ref_params):
    salt, calc = core.load_input_file(f030822_got)
    r = core.compute(ref_params, salt, calc)    # poprawne wartości -> bez zmian
    assert r.k == pytest.approx(1.0145593852114686e-07, rel=1e-9)


# --- #5 detect_plateaus nadal działa (poprawka dotyczyła komentarza) -------
def test_detect_plateaus_reduction_by_index():
    levels_true = [100, 200, 300, 400, 500, 600]
    sig = np.concatenate([np.full(30, lv, dtype=float) for lv in levels_true])
    out = prep.detect_plateaus(sig, n_steps=3)   # want=4 < 6 wykrytych
    assert len(out) == 4

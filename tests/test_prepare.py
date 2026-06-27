# -*- coding: utf-8 -*-
"""Testy modułu obróbki danych (prepare_data) i auto-detekcji plateau."""
import numpy as np
import pytest

import prepare_data as prep
import qsalt_core as core


def test_read_logger_ec_hanna(f030822_raw_q):
    """Surowy plik Hanna: odczyt kolumny EC[uS/cm] z arkusza ' Log data - 1'."""
    ec = prep.read_logger_ec(f030822_raw_q)
    assert len(ec) == 792          # liczba próbek logu
    assert ec.min() == pytest.approx(164.0)
    assert ec.max() == pytest.approx(1944.0)


def test_trim_salt_wave_keeps_peak():
    base = np.full(100, 200.0)
    bump = np.array([200, 400, 900, 1500, 900, 400, 200], dtype=float)
    ec = np.concatenate([base, bump, base])
    trimmed = prep.trim_salt_wave(ec, margin=5)
    assert len(trimmed) < len(ec)          # baseline przycięty
    assert trimmed.max() == pytest.approx(1500.0)   # pik zachowany


def test_detect_plateaus_synthetic():
    """Schodkowy sygnał o znanych, płaskich poziomach (jak całkowite odczyty EC)
    z ostrymi skokami — detekcja musi odtworzyć liczbę i wartości plateau."""
    levels_true = [100, 200, 300, 400, 500]
    segments = [np.full(30, lv, dtype=float) for lv in levels_true]
    sig = np.concatenate(segments)
    detected = prep.detect_plateaus(sig, n_steps=len(levels_true) - 1)
    assert len(detected) == len(levels_true)
    for got, exp in zip(sorted(detected), levels_true):
        assert got == pytest.approx(exp, abs=2.0)


def test_detect_plateaus_real(f030822_raw_qc):
    """Na realnym pliku kalibracyjnym detekcja zbliża się do ręcznych odczytów."""
    raw = prep.read_logger_ec(f030822_raw_qc)
    levels = prep.detect_plateaus(raw, n_steps=27)
    assert len(levels) >= 20                # wykryto większość schodków
    assert levels[0] == pytest.approx(163.0, abs=5)   # pierwszy poziom ~ tło


def test_write_data_sheet_roundtrip(tmp_path):
    salt = [164.0, 200.0, 500.0, 200.0, 164.0]
    calib = [163.0, 250.0, 330.0]
    out = tmp_path / "data.xlsx"
    prep.write_data_sheet(str(out), salt, calib)

    s, c = core.load_input_file(str(out))
    assert list(s) == salt
    assert list(c) == calib       # krótsza kolumna wyrównana NaN-ami, potem oczyszczona


def test_build_from_raw_matches_direct(f030822_raw_q, tmp_path):
    """Pełna ścieżka surowy->data daje Q bliskie liczeniu z gotowego pliku."""
    levels = [163, 249, 332, 417, 501, 584, 666, 748, 830, 911, 991, 1072,
              1151, 1231, 1310, 1390, 1469, 1547, 1625, 1701, 1779, 1855, 1934,
              2010, 2086, 2162, 2238, 2313]
    out = tmp_path / "built.xlsx"
    prep.build_from_raw(f030822_raw_q, levels, str(out), trim=True)
    salt, calc = core.load_input_file(str(out))
    p = core.QSaltParams(1, 1000, 1900, 30, 1900, 1, 27, volume_unit="ml")
    r = core.compute(p, salt, calc)
    # różnica wynika tylko z przycięcia baseline — musi być mała (<2%)
    assert r.Q_ls == pytest.approx(166.87, rel=0.02)

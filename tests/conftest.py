# -*- coding: utf-8 -*-
"""Wspolna konfiguracja testow: sciezki, fixtury, dostep do modulow projektu."""
import os
import sys
import warnings

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

import qsalt_core as core  # noqa: E402


@pytest.fixture
def ref_params():
    """Parametry pomiaru dla zestawu referencyjnego F030822 (z dane kalibracyjne)."""
    return core.QSaltParams(
        time_interval=1, injected_volume=1000, stream_water_0=1900,
        salt_injected=30, calib_water=1900, calib_step=1, calib_total=27,
        volume_unit="ml")


@pytest.fixture
def f030822_got():
    return os.path.join(DATA, "F030822QC-got.xls")


@pytest.fixture
def f050924_got():
    return os.path.join(DATA, "F050924QC-got.xls")


@pytest.fixture
def f030822_raw_q():
    return os.path.join(DATA, "F030822Q.xls")


@pytest.fixture
def f030822_raw_qc():
    return os.path.join(DATA, "F030822QC.xls")


@pytest.fixture(autouse=True)
def _silence_calib_mismatch_warning():
    # niektore pliki referencyjne maja inna liczbe poziomow niz domyslny Y_tot —
    # to celowo ostrzega, ale nie chcemy hałasu w testach, ktore tego nie badaja
    warnings.filterwarnings("ignore", message="Liczba krokow kalibracji")
    yield

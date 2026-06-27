# -*- coding: utf-8 -*-
"""Testy trybu wsadowego, zapisu parametrów i eksportu wyników."""
import os

import pytest

import batch
import session
import export_results as exporter
import qsalt_core as core


def test_session_roundtrip(tmp_path, ref_params):
    path = tmp_path / "params.json"
    session.save_params(str(path), ref_params)
    loaded = session.load_params(str(path))
    assert loaded == ref_params
    assert loaded.volume_unit == "ml"


def test_session_ignores_unknown_fields(tmp_path):
    import json
    path = tmp_path / "p.json"
    data = {"time_interval": 2, "injected_volume": 500, "stream_water_0": 1900,
            "salt_injected": 30, "calib_water": 1900, "calib_step": 1,
            "calib_total": 27, "volume_unit": "l", "obce_pole": 123}
    path.write_text(json.dumps(data), encoding="utf-8")
    p = session.load_params(str(path))      # nie wywala się na nieznanym polu
    assert p.time_interval == 2
    assert p.volume_unit == "l"


def test_batch_process_two_files(f030822_got, f050924_got, ref_params):
    rows = batch.process_files([f030822_got, f050924_got], ref_params)
    assert len(rows) == 2
    assert all("error" not in r for r in rows)
    by_name = {r["plik"]: r for r in rows}
    assert by_name["F030822QC-got.xls"]["Q_ls"] == pytest.approx(166.87, rel=1e-3)
    assert by_name["F050924QC-got.xls"]["Q_ls"] == pytest.approx(227.55, rel=1e-3)


def test_batch_handles_bad_file(tmp_path, ref_params):
    bad = tmp_path / "nie_istnieje.xlsx"
    rows = batch.process_files([str(bad)], ref_params)
    assert len(rows) == 1
    assert "error" in rows[0]               # błąd nie przerywa wsadu


def test_batch_export_xlsx(tmp_path, f030822_got, ref_params):
    rows = batch.process_files([f030822_got], ref_params)
    out = tmp_path / "zbiorczo.xlsx"
    batch.export_summary_xlsx(str(out), rows, ref_params)
    assert out.exists() and out.stat().st_size > 0


def test_export_pdf_and_xlsx(tmp_path, f030822_got, ref_params):
    import matplotlib
    matplotlib.use("Agg")
    salt, calc = core.load_input_file(f030822_got)
    r = core.compute(ref_params, salt, calc)

    pdf = tmp_path / "raport.pdf"
    xlsx = tmp_path / "raport.xlsx"
    exporter.export_results(str(pdf), ref_params, r, "F030822QC-got.xls")
    exporter.export_results(str(xlsx), ref_params, r, "F030822QC-got.xls")
    assert pdf.exists() and pdf.stat().st_size > 1000
    assert xlsx.exists() and xlsx.stat().st_size > 1000


def test_export_rejects_unknown_extension(tmp_path, f030822_got, ref_params):
    salt, calc = core.load_input_file(f030822_got)
    r = core.compute(ref_params, salt, calc)
    with pytest.raises(ValueError):
        exporter.export_results(str(tmp_path / "x.txt"), ref_params, r)

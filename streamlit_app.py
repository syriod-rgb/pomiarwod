# -*- coding: utf-8 -*-
"""
Q-Salt — wersja webowa (Streamlit). Ten sam rdzeń obliczeniowy co aplikacja
desktopowa (qsalt_core), działa w przeglądarce — bez instalacji u odbiorcy.

Lokalnie:   streamlit run streamlit_app.py
W chmurze:  Streamlit Community Cloud (share.streamlit.io) -> wskaż repo i ten plik.
"""
import os
import tempfile

import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
import numpy as np
import streamlit as st

import qsalt_core as core
import prepare_data as prep
import batch as batchmod
import export_results as exporter

st.set_page_config(page_title="Q-Salt — metoda solna", page_icon="🌊",
                   layout="wide")


def _save_upload(uploaded) -> str:
    """Zapisuje wgrany plik do pliku tymczasowego i zwraca ścieżkę."""
    suffix = os.path.splitext(uploaded.name)[1] or ".xlsx"
    tf = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tf.write(uploaded.getbuffer())
    tf.close()
    return tf.name


def _params_form(prefix=""):
    """Wspólny formularz parametrów pomiaru. Zwraca QSaltParams."""
    c1, c2 = st.columns(2)
    with c1:
        time_interval = st.number_input("Krok czasowy TimeInt [s]", value=1.0,
                                        key=prefix + "ti")
        injected_volume = st.number_input("Objętość wstrzyknięta Volume", value=1000.0,
                                          key=prefix + "vol")
        stream_water_0 = st.number_input("Woda ze strumienia Vol_0 [ml]", value=1900.0,
                                        key=prefix + "v0")
        salt_injected = st.number_input("Roztwór pierwotny X [ml]", value=30.0,
                                       key=prefix + "x")
    with c2:
        calib_water = st.number_input("Woda w naczyniu kalibr. Vol_c [ml]", value=1900.0,
                                     key=prefix + "vc")
        calib_step = st.number_input("Krok kalibracji Y [ml]", value=1.0,
                                    key=prefix + "y")
        calib_total = st.number_input("Łączna obj. wtórna Y_tot [ml]", value=27.0,
                                     key=prefix + "yt")
        volume_unit = st.selectbox("Jednostka Volume", ["ml", "l", "m3"],
                                   key=prefix + "u")
    c3, c4 = st.columns(2)
    with c3:
        background_mode = st.selectbox("Tryb tła", ["mean", "linear"],
                                       key=prefix + "bg",
                                       help="mean = jak MATLAB; linear = interpolacja dryfu")
    with c4:
        st.caption("Niepewność typu B [%] (GUM)")
        u1, u2, u3 = st.columns(3)
        uv = u1.number_input("V", value=0.0, key=prefix + "uv")
        uc = u2.number_input("stęż.", value=0.0, key=prefix + "uc")
        ut = u3.number_input("czas", value=0.0, key=prefix + "ut")
    return core.QSaltParams(
        time_interval=time_interval, injected_volume=injected_volume,
        stream_water_0=stream_water_0, salt_injected=salt_injected,
        calib_water=calib_water, calib_step=calib_step, calib_total=calib_total,
        volume_unit=volume_unit, background_mode=background_mode,
        u_volume_rel=uv / 100, u_conc_rel=uc / 100, u_time_rel=ut / 100)


def _show_result(r, extra_checks=None):
    """Prezentacja wyniku QSaltResult + QC + wykresy."""
    dom_name, _ = core.dominant_uncertainty(r)
    m1, m2, m3 = st.columns(3)
    m1.metric("Q", f"{r.Q_ls:.4g} L/s", f"± {r.U95_m3s*1000:.2g} (k=2)")
    m2.metric("Q", f"{r.Q_m3s:.4g} m³/s")
    m3.metric("Niepewność złożona", f"±{r.u_combined_rel*100:.2f}%",
              f"dominuje: {dom_name}")

    st.write(f"**k** = {r.k:.6e} (±{r.k_stderr:.2g}) · **metoda** {r.method} · "
             f"**ECbg** {r.ec_background:.2f} µS/cm (tło: {r.background_mode})")
    if r.method == "CRI":
        st.write(f"**EC plateau** {r.plateau_ec:.1f} µS/cm · "
                 f"**RC** {r.k*(r.plateau_ec-r.ec_background):.2e} · "
                 f"**R²** {r.r_squared:.5f}")
    else:
        st.write(f"**R²** {r.r_squared:.5f} · {exporter._integ_text(r)} · "
                 f"wpływ dryfu tła na Q: {r.bg_drift_rel*100:.2f}%")

    checks = (extra_checks or []) + core.quality_checks(r)
    for lvl, msg in checks:
        {"ok": st.success, "warn": st.warning, "error": st.error}[lvl](msg)

    # budżet niepewności
    with st.expander("Budżet niepewności (GUM)"):
        for name, u in (r.uncertainty_components or []):
            st.write(f"- {name}: {u*100:.2f}%")
        st.write(f"**= złożona {r.u_combined_rel*100:.2f}%**")

    # wykresy
    fig = Figure(figsize=(9, 6))
    ax1 = fig.add_subplot(211)
    ax1.plot(r.salt_wave_ec, color="red", lw=1)
    if r.background_mode == "linear" and r.ec_bg_vector is not None:
        ax1.plot(r.ec_bg_vector, color="gray", ls="--", lw=1, label="tło (linear)")
    else:
        ax1.axhline(r.ec_background, color="gray", ls="--", lw=1,
                    label=f"tło {r.ec_background:.0f}")
    if r.method == "CRI":
        ax1.axhline(r.plateau_ec, color="green", ls=":", lw=1.2,
                    label=f"plateau {r.plateau_ec:.0f}")
    ax1.set_title("Fala solna"); ax1.set_xlabel("Czas [s]")
    ax1.set_ylabel("Przewodność [µS/cm]"); ax1.grid(True, alpha=0.3); ax1.legend(fontsize=8)
    ax2 = fig.add_subplot(212)
    if r.calib_ec is not None and r.relative_conc is not None:
        ax2.plot(r.calib_ec, r.relative_conc, "o", color="k", markerfacecolor="r", ms=4)
        xs = np.linspace(r.calib_ec.min(), r.calib_ec.max(), 50)
        b = r.relative_conc.mean() - r.k * r.calib_ec.mean()
        ax2.plot(xs, r.k * xs + b, "-", color="C0", lw=1, label=f"k={r.k:.3e}")
    ax2.set_title(f"Kalibracja (R²={r.r_squared:.5f})")
    ax2.set_xlabel("EC kalibracji [µS/cm]"); ax2.set_ylabel("RC")
    ax2.grid(True, alpha=0.3); ax2.legend(fontsize=8)
    fig.tight_layout()
    st.pyplot(fig)


def _download_reports(params, r):
    """Przyciski pobrania raportu PDF i XLSX."""
    c1, c2 = st.columns(2)
    for col, ext, label, mime in [
            (c1, ".pdf", "📄 Raport PDF", "application/pdf"),
            (c2, ".xlsx", "📊 Raport Excel",
             "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")]:
        tf = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
        tf.close()
        exporter.export_results(tf.name, params, r, source_file="Q-Salt web")
        with open(tf.name, "rb") as fh:
            col.download_button(label, fh.read(), file_name="raport" + ext, mime=mime)


# ===========================================================================
st.title("🌊 Q-Salt — metoda solna (wyznaczanie przepływu Q)")
st.caption("Wersja webowa · ten sam rdzeń obliczeniowy co aplikacja desktopowa · "
           "Fundacja forScience")

tab_calc, tab_prep, tab_batch = st.tabs(
    ["Obliczenia Q", "Przygotowanie danych", "Tryb wsadowy"])

# --- OBLICZENIA -------------------------------------------------------------
with tab_calc:
    up = st.file_uploader("Plik danych (arkusz 'data'): EC + kalibracja",
                          type=["xls", "xlsx", "csv"], key="calc_up")
    method = st.radio("Metoda", ["slug", "CRI"], horizontal=True)
    cri_rate = cri_unit = cri_u = None
    if method == "CRI":
        cc1, cc2, cc3 = st.columns(3)
        cri_rate = cc1.number_input("Strumień q", value=50.0)
        cri_unit = cc2.selectbox("Jednostka q", list(core.RATE_UNIT_TO_M3S.keys()))
        cri_u = cc3.number_input("u(q) [%]", value=0.0)
    probes = st.file_uploader(
        "Wiele sond (opcjonalnie, slug — test wymieszania)",
        type=["xls", "xlsx", "csv"], accept_multiple_files=True, key="probes_up")
    params = _params_form("calc_")

    if st.button("OBLICZ Q", type="primary"):
        try:
            if probes and method == "slug":
                waves, times, calc = [], [], None
                for pf in probes:
                    s, c, t = core.load_input_file_with_time(_save_upload(pf))
                    waves.append(s); times.append(t); calc = c
                mp = core.compute_multiprobe(params, waves, calc, time_list=times)
                r = mp.aggregate
                extra = [("warn", f"Rozjazd sond CV={mp.cv*100:.1f}% (>5%) — "
                          "niepełne wymieszanie, Q niepewne.")] if mp.cv > 0.05 else \
                        [("ok", f"Zgodność {mp.n_probes} sond: CV={mp.cv*100:.1f}%.")]
                _show_result(r, extra)
                _download_reports(params, r)
            elif not up:
                st.warning("Wgraj plik danych.")
            elif method == "CRI":
                salt, calc, _ = core.load_input_file_with_time(_save_upload(up))
                cri = core.CRIParams(cri_rate, cri_unit, u_rate_rel=cri_u / 100)
                r = core.compute_cri(params, cri, salt, calc)
                _show_result(r); _download_reports(params, r)
            else:
                salt, calc, t = core.load_input_file_with_time(_save_upload(up))
                r = core.compute(params, salt, calc, time_s=t)
                _show_result(r); _download_reports(params, r)
        except Exception as e:
            st.error(f"Błąd: {e}")

# --- PRZYGOTOWANIE ----------------------------------------------------------
with tab_prep:
    st.write("Surowy plik rejestratora → plik wejściowy `data`.")
    qf = st.file_uploader("Surowy plik pomiarowy (fala solna)",
                          type=["xls", "xlsx", "csv"], key="prep_q")
    levels_txt = st.text_area(
        "Poziomy EC kalibracji (po przecinku)",
        value="163,249,332,417,501,584,666,748,830,911,991")
    qcf = st.file_uploader("…lub surowy plik kalibracyjny do auto-detekcji plateau",
                           type=["xls", "xlsx", "csv"], key="prep_qc")
    nsteps = st.number_input("Liczba kroków kalibracji (do auto-detekcji)",
                             value=27, step=1)
    o1, o2, o3 = st.columns(3)
    trim = o1.checkbox("Przytnij baseline", value=True)
    inc_time = o2.checkbox("Dołącz oś czasu (trapez)", value=False)
    ec25 = o3.checkbox("Kompensacja EC→EC₂₅", value=False)

    if qcf is not None and st.button("Wykryj plateau z pliku kalibracyjnego"):
        try:
            raw = prep.read_logger_ec(_save_upload(qcf))
            lv = prep.detect_plateaus(raw, n_steps=int(nsteps))
            st.success(f"Wykryto {len(lv)} poziomów (sprawdź!): "
                       + ",".join(f"{x:.0f}" for x in lv))
        except Exception as e:
            st.error(f"Błąd detekcji: {e}")

    if st.button("PRZYGOTUJ PLIK", type="primary"):
        try:
            if not qf:
                st.warning("Wgraj surowy plik pomiarowy.")
            else:
                levels = [float(x) for x in levels_txt.replace(";", ",").split(",")
                          if x.strip()]
                out = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
                out.close()
                prep.build_from_raw(_save_upload(qf), levels, out.name, trim=trim,
                                    include_time=inc_time, ec25=ec25)
                with open(out.name, "rb") as fh:
                    st.download_button("⬇️ Pobierz plik data.xlsx", fh.read(),
                                       file_name="data.xlsx")
                st.success(f"Gotowe ({len(levels)} kroków kalibracji).")
        except Exception as e:
            st.error(f"Błąd: {e}")

# --- WSADOWY ----------------------------------------------------------------
with tab_batch:
    st.write("Policz Q dla wielu plików z tymi samymi parametrami.")
    bfiles = st.file_uploader("Pliki danych", type=["xls", "xlsx", "csv"],
                              accept_multiple_files=True, key="batch_up")
    bparams = _params_form("batch_")
    if st.button("POLICZ WSZYSTKIE", type="primary"):
        if not bfiles:
            st.warning("Wgraj pliki.")
        else:
            paths = [_save_upload(f) for f in bfiles]
            rows = batchmod.process_files(paths, bparams)
            for row, f in zip(rows, bfiles):     # zachowaj kolejność -> oryginalne nazwy
                row["plik"] = f.name
            import pandas as pd
            st.dataframe(pd.DataFrame(rows), use_container_width=True)
            out = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
            out.close()
            batchmod.export_summary_xlsx(out.name, rows, bparams)
            with open(out.name, "rb") as fh:
                st.download_button("⬇️ Pobierz tabelę zbiorczą", fh.read(),
                                   file_name="zbiorczo.xlsx")

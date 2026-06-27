# -*- coding: utf-8 -*-
"""
session.py
==========
Zapis i wczytanie parametrow pomiaru (7 pol + jednostka) do pliku JSON.
Przy kampaniach kalibracja jest stala — wygodnie zapisac raz i wczytywac.
"""

from __future__ import annotations

import json
from dataclasses import asdict

from qsalt_core import QSaltParams


def save_params(path: str, params: QSaltParams) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(asdict(params), f, ensure_ascii=False, indent=2)


def load_params(path: str) -> QSaltParams:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    # tylko znane pola (odpornosc na starsze/nowsze pliki)
    allowed = QSaltParams.__dataclass_fields__.keys()
    return QSaltParams(**{k: v for k, v in data.items() if k in allowed})

# Q-Salt — wersja webowa (chmura)

`streamlit_app.py` to pełna wersja przeglądarkowa Q-Salt: **ten sam rdzeń
obliczeniowy** (`qsalt_core.py`) co aplikacja desktopowa, tylko interfejs jest
webowy. Działa w przeglądarce — odbiorca **niczego nie instaluje**, a problem z
blokowaniem `.exe` (AppLocker/Defender) **w ogóle nie występuje**.

Ma 3 zakładki jak desktop: **Obliczenia Q** (slug/CRI + wiele sond, wynik z
niepewnością GUM, wykresy, pobranie raportu PDF/Excel), **Przygotowanie danych**
(surowy plik → `data`, auto-detekcja plateau, oś czasu, EC₂₅) i **Tryb wsadowy**.

## Uruchomienie lokalne
```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```
Otworzy się w przeglądarce pod `http://localhost:8501`.

## Wdrożenie w chmurze (za darmo) — Streamlit Community Cloud
1. Wypchnij repozytorium na GitHub (patrz niżej).
2. Wejdź na <https://share.streamlit.io>, zaloguj się kontem GitHub.
3. **New app** → wybierz repo, gałąź `main`, plik główny `streamlit_app.py`.
4. **Deploy**. Po chwili dostaniesz publiczny link `https://<nazwa>.streamlit.app`,
   który możesz wysłać współpracownikom — otwierają w przeglądarce, też na telefonie.

Streamlit Cloud sam zainstaluje `requirements.txt`. Aktualizacje: każdy `git push`
na `main` automatycznie przebudowuje aplikację.

## Inne opcje chmurowe (równoważne)
- **Hugging Face Spaces** (typ „Streamlit") — wgrywasz repo, dostajesz publiczny URL.
- **Docker** na dowolnym hostingu: obraz `python:3.12-slim` + `pip install -r
  requirements.txt` + `streamlit run streamlit_app.py --server.port $PORT`.
- **Azure/GCP/AWS** (App Service / Cloud Run / App Runner) — ten sam kontener.

## Uwaga
Wersja webowa i desktopowa korzystają z tych samych plików rdzenia, więc każda
poprawka logiki (np. z audytu) działa od razu w obu. Wersja desktopowa (`.exe`)
pozostaje dla pracy offline w terenie bez internetu.

# Q-Salt (Python) — metoda solna do wyznaczania przepływu Q

Pythonowy odpowiednik programu MATLAB **QSALT_GUI** (Fundacja forScience).
Powstał, żeby z metody solnej mogły korzystać osoby bez licencji MATLAB.
Algorytm obliczeń jest **wiernym przeniesieniem** `QSALT_GUI.m` — sprawdzonym
na Twoich danych (patrz „Walidacja").

## Co jest w paczce

| Plik | Rola |
|------|------|
| `Q-Salt.pyw` | Program z interfejsem graficznym (3 zakładki: *Obliczenia Q*, *Przygotowanie danych*, *Tryb wsadowy*) |
| `qsalt_core.py` | Rdzeń obliczeniowy — cała logika metody solnej (k oraz Q) |
| `prepare_data.py` | Obróbka surowych plików rejestratora Hanna → plik wejściowy `data` (+ auto-detekcja plateau, CSV) |
| `export_results.py` | Eksport wyników do **PDF** (raport z wykresami) lub **Excel** (3 arkusze) |
| `batch.py` | Tryb wsadowy — wiele plików → tabela zbiorcza do Excela |
| `session.py` | Zapis/wczytanie parametrów pomiaru (JSON) |
| `tests/` | Testy regresyjne (pytest, 61 testów) + dane referencyjne |
| `qsalt.spec`, `build_exe.ps1`, `installer.iss` | Budowanie samodzielnego `.exe` / instalatora |
| `streamlit_app.py`, `requirements.txt`, `WERSJA-WEBOWA.md` | **Wersja webowa** (chmura) — patrz niżej |
| `Uruchom Q-Salt.bat` | Dwuklik = uruchomienie (przy pierwszym razie doinstaluje biblioteki) |
| `wymagania.txt` | Lista bibliotek |

## Instalacja (raz)

1. Zainstaluj **Python 3.10+** z <https://python.org> (zaznacz *Add Python to PATH*).
2. Wejdź do folderu i zainstaluj biblioteki:
   ```
   python -m pip install -r wymagania.txt
   ```
   (albo po prostu uruchom `Uruchom Q-Salt.bat` — zrobi to automatycznie).

## Uruchomienie

- **Bez instalacji Pythona:** rozpakuj paczkę `Q-Salt-x.y.z-win64.zip` i uruchom
  `Q-Salt.exe` (zalecane dla odbiorców w terenie).
- **Ze źródeł:** dwuklik na **`Uruchom Q-Salt.bat`**, lub w terminalu: `python Q-Salt.pyw`.

### Zakładka „Obliczenia Q"
1. *Wczytaj plik danych* — plik z arkuszem **`data`**: kolumna 1 = fala solna (EC),
   kolumna 2 = poziomy EC kalibracji. (Pliki `*-got.xls` są w tym formacie; działa
   też `.csv`.) **Metoda**: `slug` (zrzut) lub `CRI` (wstrzyknięcie ciągłe — podaj
   strumień `q`). Przycisk **Sondy…** wczytuje wiele plików jednego przekroju
   (test pełnego wymieszania).
2. Wpisz 7 parametrów pomiaru + wybierz **jednostkę `Volume`** (ml / l / m³),
   **tryb tła** (`mean` = jak MATLAB, `linear` = interpolacja dryfu) oraz
   opcjonalne **niepewności typu B** (objętość, stężenie, czas — w %).
3. **OBLICZ Q** — pokaże:
   - `Q` jednocześnie w **L/s i m³/s** (koniec z dwuznacznością jednostek),
   - **niepewność rozszerzona** `Q ± U (k=2)` i złożona niepewność wg **GUM**
     z dominującą składową,
   - `k` ± błąd, tło `ECbg` (+ tryb), `R²`, wpływ dryfu tła na `Q`,
     oraz **panel kontroli jakości** (ostrzeżenia),
   - dwa wykresy (linia tła rysowana też w trybie `linear`).
4. **Zapisz/Wczytaj parametry** — zapamiętanie zestawu parametrów do pliku `.json`.
5. **Eksportuj wyniki…** — zapis raportu:
   - `*.pdf` — raport A4 (parametry, wyniki w L/s i m³/s, niepewność, QC, wykresy),
   - `*.xlsx` — arkusze *Wyniki*, *Fala solna*, *Kalibracja*.

**Kontrola jakości (QC)** ostrzega o typowych problemach metody solnej:
dryf tła (warunki nieustalone), niskie `R²`, niepełny powrót fali do tła
(za wcześnie przerwany pomiar → zawyżone `Q`), zbyt słaby sygnał.

### Zakładka „Przygotowanie danych"
Zastępuje ręczne przerabianie plików:
1. Wskaż **surowy plik pomiarowy** (fala solna, np. `F030822Q.xls` lub `.csv`).
2. **Poziomy EC kalibracji**: wpisz ręcznie po przecinku **albo** wskaż surowy plik
   kalibracyjny i kliknij *Wykryj plateau* — program automatycznie odczyta poziomy
   i pokaże **podgląd** (zawsze sprawdź wzrokowo i popraw, jeśli trzeba).
3. Opcje: **Dołącz oś czasu** (zapisze kolumnę `t[s]` → całka trapezowa) oraz
   **Kompensacja EC→EC₂₅** (z kolumny `EC Abs` + temperatura).
4. *Przygotuj plik* → powstaje gotowy plik `…-data.xlsx` do zakładki Obliczenia Q.

### Zakładka „Tryb wsadowy"
Dla kampanii pomiarowych: *Dodaj pliki…* → *POLICZ WSZYSTKIE* (z parametrami z
zakładki Obliczenia Q) → tabela `Q` dla każdego pliku z ostrzeżeniami QC →
*Eksportuj tabelę…* do Excela (arkusze *Zbiorczo* + *Parametry*).

## Użycie z linii poleceń (opcjonalnie, do automatyzacji)

```bash
# obróbka: surowy plik + poziomy kalibracji -> plik 'data'
python prepare_data.py F030822Q.xls --calib 163,249,332,417,501,584 -o F030822-data.xlsx

# z osią czasu (całka trapezowa) i kompensacją EC25
python prepare_data.py F030822Q.xls --calib 163,249,332 -o out.xlsx --time --ec25

# albo automatyczne wykrycie plateau z surowego pliku kalibracyjnego
python prepare_data.py F030822Q.xls --calib-from F030822QC.xls --n-steps 27 -o out.xlsx
```

## Algorytm (zgodność z MATLAB)

| MATLAB | Python | Znaczenie |
|--------|--------|-----------|
| `TimeInt` | `time_interval` | krok czasowy rejestracji [s] |
| `Volume` | `injected_volume` | objętość wstrzykniętego roztworu (slug) |
| `Vol_0` | `stream_water_0` | woda ze strumienia do roztworu wtórnego |
| `X` | `salt_injected` | objętość roztworu pierwotnego (solanki) |
| `Vol_c` | `calib_water` | woda w naczyniu kalibracyjnym |
| `Y` | `calib_step` | krok kalibracji |
| `Y_tot` | `calib_total` | łączna objętość roztworu wtórnego |

Kroki: `ECbg = (EC_pierwsze + EC_ostatnie)/2` → kalibracja
`RCsec = X/(Vol_0+X)`, `RC = RCsec·ΣY/(Vol_c+ΣY)`, regresja `RC` vs `EC` daje `k`
→ `Q = Volume / (k · TimeInt · Σ(EC − ECbg))`.

> **Jednostki:** wybierasz jednostkę `Volume` (ml / l / m³) w GUI, a program sam
> podaje `Q` w **L/s i m³/s**. (Oryginał MATLAB nie przeliczał jednostek — to było
> źródłem nieporozumień; tutaj jest to rozwiązane.)

> **Całka (Fala 2):** gdy plik `data` zawiera kolumnę `t[s]`, całka liczona jest
> metodą **trapezów** po rzeczywistej osi czasu (odporna na nierówny krok i luki
> rejestracji, wg ISO 9555-1). Bez osi czasu — stały krok `TimeInt` (zgodnie z
> MATLAB). Opcjonalnie **kompensacja EC→EC₂₅** (`EC₂₅ = EC_T/(1+α·(T−25))`, α≈0.0191
> dla NaCl) z nieskompensowanej kolumny `EC Abs` — bez podwójnej kompensacji.

> **Metody i wymieszanie (Fala 4):** oprócz metody **slug** (zrzut) dostępna jest
> metoda **CRI** (wstrzyknięcie ciągłe o stałym natężeniu `q`): z plateau przewodności
> `Q = q·(1−RC)/RC`, gdzie `RC = k·(EC_plateau − ECbg)` (ta sama kalibracja `k`).
> Plateau wykrywane automatycznie (najdłuższy stabilny odcinek ≥½ wysokości) lub
> podawane ręcznie. **Wiele sond**: `Q` liczone per sonda i uśredniane; współczynnik
> zmienności **CV** między sondami mierzy kompletność wymieszania (CV>5% ⇒ ostrzeżenie
> o niepełnym wymieszaniu) i zasila składową niepewności typu A. `mixing_length_estimate()`
> daje zgrubne widełki drogi mieszania. Podstawy: ISO 9555-1/-4, Day (1977), Rutherford (1994).

> **Tło i niepewność (Fala 3):** tryb tła `linear` zastępuje stałe `ECbg` linią
> bazową interpolowaną między tłem przed i po fali (korekta dryfu, ISO 9555-1);
> tryb `mean` (domyślny) = zgodność z MATLAB. Raportowany jest **wpływ dryfu tła
> na Q** (różnica `mean` vs `linear`). Niepewność liczona jako **budżet GUM**
> (JCGM 100:2008): `u_c/Q = √((u_k/k)² + u_tło² + u_V² + u_stęż² + u_czas²)`,
> z niepewnością rozszerzoną `U = 2·u_c` i tabelą wkładów. Dla idealnie liniowego
> dryfu `mean` i `linear` dają tę samą całkę (∫ odchylenia = 0) — różnica pojawia
> się przy dryfie nieliniowym/szumie końców, co metryka uczciwie pokazuje.

## Rozwój: testy i budowanie `.exe`

**Testy regresyjne** (chronią zgodność z MATLAB przy każdej zmianie rdzenia):
```bash
python -m pip install -r wymagania-dev.txt
python -m pytest            # 22 testy: złoty wzorzec Q/k/ECbg/R², jednostki, QC, obróbka, batch
```
Test `test_golden_master` ma zaszyte „złote" wartości z danych `F030822`; jeśli jakaś
zmiana ruszy `Q`, `k`, `ECbg` lub `R²`, test wywali — to siatka bezpieczeństwa.
CI (GitHub Actions, `.github/workflows/tests.yml`) uruchamia je przy każdym pushu.

**Budowanie samodzielnego `.exe`** (dla odbiorców bez Pythona) — dwie drogi:

1. **W CI (zalecane)** — workflow `.github/workflows/build-exe.yml` na czystym
   runnerze Windows uruchamia testy, buduje `.exe`, robi smoke-test i publikuje
   artefakt `Q-Salt-win64` (a przy tagu `vX.Y.Z` dokłada ZIP do GitHub Release).
   Omija lokalne blokady antywirusa/polityk firmowych.
2. **Lokalnie:**
   ```powershell
   ./build_exe.ps1
   ```
   Powstaje `dist\Q-Salt\Q-Salt.exe` (tryb `--onedir`), smoke-test
   (`Q-Salt.exe --selftest`) i paczka `Q-Salt-1.0.0-win64.zip`.
   Opcjonalny instalator: skompiluj `installer.iss` w Inno Setup → `…-setup.exe`.

> ⚠️ **Uwaga (środowiska firmowe):** bootloader PyInstallera bywa blokowany przez
> Defender/AppLocker, gdy `.exe` leży w `Downloads`/profilu użytkownika (odmowa
> dostępu przy uruchomieniu). Rozwiązania: budować przez CI, dodać wyjątek w
> antywirusie, albo **zainstalować do `Program Files`** instalatorem `installer.iss`
> — ścieżki systemowe są domyślnie dozwolone przez reguły AppLocker.

## Wersja webowa (chmura)

`streamlit_app.py` to pełna wersja przeglądarkowa — ten sam rdzeń obliczeniowy,
działa bez instalacji u odbiorcy i **omija blokadę `.exe`** (AppLocker/Defender).
Lokalnie: `streamlit run streamlit_app.py`. W chmurze (za darmo): Streamlit
Community Cloud. Szczegóły i inne hostingi: **`WERSJA-WEBOWA.md`**.

## Audyt i odporność

Aplikacja przeszła wielagentowy audyt (6 wymiarów + adwersaryjna weryfikacja).
Naprawiono 5 defektów brzegowych, m.in. odrzucanie **niemonotonicznej osi czasu**
(cofnięty zegar dawał cicho ujemną całkę), poprawiony **budżet niepewności CRI**
(czynnik 1/(1−RC)) i **plateau** (błąd średniej std/√n), oraz guardy na niefizyczne
parametry kalibracji. Każda poprawka ma test regresyjny; złoty wzorzec MATLAB
pozostał nietknięty.

## Walidacja

Na danych `F030822`:
- `k = 1.0146·10⁻⁷`, `R² = 0.99984` (kalibracja liniowa — zgodnie z oczekiwaniem),
- `Q = 166.9 L/s = 0.1669 m³/s`, niepewność **±0.25 %**,
- ścieżka *surowy plik → obróbka → obliczenie* daje `Q` różniące się o **0.67 %**
  od liczenia na gotowym pliku `-got` (różnica wynika z przycięcia baseline i jest
  nieistotna — tło jest odejmowane),
- **auto-detekcja plateau** z surowego pliku kalibracyjnego odtworzyła poziomy
  niemal identyczne z ręcznymi (`163, 248, 332, 417, 501, 584…` vs `163, 249, 332…`).

---

## Odpowiedź na pytanie o prompt (jeden czy dwa programy?)

**Lepiej jeden prompt opisujący jeden program z dwoma modułami** (obróbka danych
+ obliczenia), bo oba dzielą ten sam format danych i ten sam słownik pojęć — sztuczny
podział na dwa zlecenia rodzi niespójności na styku. Właśnie tak jest zrobiona ta
paczka: wspólny rdzeń + GUI z dwiema zakładkami.

Gdybyś chciał odtworzyć/rozszerzyć to promptem, użyj mniej więcej takiego:

> Napisz w Pythonie program „Q-Salt" do wyznaczania przepływu rzeki metodą solną
> (rozcieńczenia), będący odpowiednikiem mojego programu MATLAB `QSALT_GUI.m`
> (w załączeniu). Program ma mieć GUI (tkinter) z dwiema zakładkami:
> (1) **Przygotowanie danych** — z surowego pliku rejestratora Hanna HI98194
> (arkusz „ Log data - 1", kolumna „EC[µS/cm]") wyciąga falę solną, a poziomy
> kalibracji przyjmuje jako listę odczytów plateau; zapisuje plik wejściowy z
> arkuszem „data" (kol. 1 = fala solna EC, kol. 2 = poziomy kalibracji);
> (2) **Obliczenia Q** — wczytuje plik „data", przyjmuje 7 parametrów
> (TimeInt, Volume, Vol_0, X, Vol_c, Y, Y_tot), liczy tło `ECbg=(EC_pierwsze+EC_ostatnie)/2`,
> współczynnik kalibracji `k` z regresji liniowej RC vs EC, gdzie
> `RCsec=X/(Vol_0+X)`, `RC=RCsec·ΣY/(Vol_c+ΣY)`, oraz przepływ
> `Q=Volume/(k·TimeInt·Σ(EC−ECbg))`; pokazuje k, Q i dwa wykresy (fala solna,
> kalibracja). Zachowaj 1:1 wzory z oryginału, nie przeliczaj jednostek. Dodaj
> obsługę błędów i instrukcję uruchomienia.

Załączniki do takiego promptu: `QSALT_GUI.m`, jeden surowy plik `…Q.xls`, jeden
plik kalibracyjny `…QC.xls` i jeden gotowy `…-got.xls` jako wzorzec formatu.

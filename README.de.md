# Luftlinientool (LLT) / Direct-Line Network Tool (DLNT)

[![English](https://img.shields.io/badge/Sprache-English-2563eb?style=for-the-badge)](README.md)
[![Neuestes Release herunterladen](https://img.shields.io/badge/Download-Neuestes%20Release-10b981?style=for-the-badge)](https://github.com/isv-vuv/luftlinientool/releases/latest)

Erstellen von Luftlinienverbindungen für Verkehrszellen (Bezirke) eines Verkehrsmodells in PTV Visum anhand ihrer Zentralität gemäß den Richtlinien für integrierte Netzgestaltung (RIN).

---

## Download & Installation

### Option 1: Fertiges Release-Paket (empfohlen für Anwender)

Lade **`DLNT_release.zip`** aus dem [neuesten GitHub Release](https://github.com/isv-vuv/luftlinientool/releases/latest) herunter und entpacke das Archiv in einen lokalen Ordner. Das Paket enthält ausschließlich die zur Ausführung benötigten Dateien (ohne Beispielmodelle, Beispiele oder Tests).

### Option 2: Minimal benötigte Dateien aus dem Repository

Wer das Tool ohne `examples/`, `tests/`, `test_scenarios/` oder `Visum/` nutzen möchte, benötigt nur:

- `dlnt_GUI.py` *(GUI-Startskript)*
- `cfl_directlinenetwork_tool.py` *(Berechnungskern)*
- `localisation/` (`__init__.py`, `language_management.py`, `translations.json`)
- `documentation/` *(optional — nur für das **Info**-Fenster in der GUI erforderlich)*

---

## Anwendung

### Anwendung mit graphischer Benutzeroberfläche (GUI)

Zwei Startmöglichkeiten:

- **Ohne laufende Visum-Instanz:** `dlnt_GUI.py` extern starten (eine `.ver`-Datei im Dateidialog auswählen).
- **In laufender Visum-Instanz:** In PTV Visum über **Skripte -> Skript-Datei ausführen** die Datei `dlnt_GUI.py` auswählen.

#### Ablauf in der GUI

1. **Automatischer Datenimport:** Beim Öffnen der GUI werden die Bezirksdaten automatisch aus dem geöffneten Visum-Modell eingelesen.
2. **Bezirksattribute:** Attribut für **Zentralität** (Standard: `TypeNo`) sowie optional **Quellbezirk-Filter (optional)** und **Zielbezirk-Filter (optional)** auswählen.
3. **Berechnung konfigurieren:** Gewünschte Verbindungsfunktionsstufen (**VFS**) über die Checkboxen aktivieren und Werte festlegen:
   - **Zentralität** *(Attributwert)*
   - **Austauschfunktion** *(n-nächste Nachbarn)*
   - **Versorgungsfunktion** *(n Versorgungszentren)*
   - Mehrfachauswahl und gemeinsames Ausfüllen im Visum-Stil werden unterstützt; die Spalte **Status** zeigt `Inaktiv`, `Nicht berechnet`, `Berechnet`, `Veraltet` oder `Exportiert`.
4. **Berechnung starten:** Unterhalb der Tabelle auf **Berechnen** klicken.
5. **Nach Visum exportieren:**
   - **Matrizen** (mit Option **Bestehende Matrix überschreiben**)
   - **Strecken**
   - **Beides** *(exportiert Matrizen und Streckennetz und löscht unbenutzte Knoten)*
6. **Tools-Seitenleiste:** Sprachumschalter (**English** / **Deutsch**), **Berechnungen zurücksetzen**, **Defaultwerte übernehmen**, **Info**, **Eingefügte Strecken filtern** und **Eingefügte Strecken löschen**.

#### Hinweise

- Bei Änderung eines Attributs unter **Bezirksattribute** werden vorhandene Ergebnisse zurückgesetzt und die Bezirksdaten in einer neuen `DirectLineNetworkCalculator`-Instanz neu eingelesen.
- Werden Bezirkswerte in Visum geändert, während die GUI geöffnet ist, muss das Attribut neu übernommen (oder die GUI neu gestartet) werden, damit die Änderungen geladen werden.
- **Defaultwerte übernehmen** setzt die Standardparameter zurück (`n = 1`, `v = 0`, `Zentralität = TypeNo`).
- **Berechnungen zurücksetzen** löscht alle zuvor berechneten Ergebnisse im Speicher.

### Aufruf per Code (ohne GUI)

Die Klasse `DirectLineNetworkCalculator` kann auch direkt aus Python heraus für Import, Berechnung und Export verwendet werden. Ein Beispiel befindet sich unter [examples/example_application_wo_gui.py](examples/example_application_wo_gui.py).

---

## Voraussetzungen

Verkehrsmodell in PTV Visum mit kategorisierten Bezirken:

- **Attribut für die Zentralität der Bezirke:** je **kleiner** der Zahlenwert, desto größer ist die Zentralität des Bezirks.

  Beispiel über `TypeNo`:
  - `0` ... Metropolregion
  - `1` ... Oberzentrum
  - `2` ... Mittelzentrum
  - `3` ... Grundzentrum
  - `4` ... Ort ohne zentrale Funktion
  - `5` ... Teilort

- *(optional)* aktiver Bezirksfilter in Visum
- *(optional)* Attribut für Quellbezirke (`0` = Nein, `1` = Ja)
- *(optional)* Attribut für Zielbezirke (`0` = Nein, `1` = Ja)

---

## Projektstruktur

- `dlnt_GUI.py`, `cfl_directlinenetwork_tool.py`: GUI-Startskript und Berechnungskern.
- `localisation/`: Sprachverwaltung (`language_management.py`) und Übersetzungsdatei (`translations.json`).
- `Visum/`: Beispiel-Visummodelle (`*.ver`) und Grafikparameter (`Links_VFS.gpa`).
- `examples/`: Beispielskript zur Ausführung ohne GUI (`example_application_wo_gui.py`).
- `test_scenarios/`: Skript zur automatischen Ausführung von Testszenarien (`testing_scenarios.py`) sowie PowerPoint-Vorlage/-Ergebnisse (`Layout.pptx`, `Testszenarien.pptx`).
- `tests/`: Automatisierte Unit- und GUI-Tests.
- `documentation/`: Benutzer- und Codedokumentation (`en/`, `de/`, `code/`).
- `build_release.py`: Erzeugt das schlanke Release-Archiv `dist/DLNT_release.zip`.

---

## Automatisierte Tests & Release-Paket

Automatisierte Tests mit dem Visum-Python (inkl. `wxPython`) ausführen:

```powershell
python -m unittest discover -s tests -v
```

Schlankes Release-Zip (`dist/DLNT_release.zip`) lokal erzeugen:

```powershell
python build_release.py
```

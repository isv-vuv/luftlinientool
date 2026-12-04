# Direct-Line Network Tool (DLNT)

[![Deutsch](https://img.shields.io/badge/Language-Deutsch-2563eb?style=for-the-badge)](README.de.md)
[![Download Latest Release](https://img.shields.io/badge/Download-Latest%20Release-10b981?style=for-the-badge)](https://github.com/isv-vuv/luftlinientool/releases/latest)

Calculation of direct-line networks based on traffic cells and their centrality according to the German guidelines for integrated network design (RIN).

---

## Download & Installation

### Option 1: Pre-packaged Release (recommended for end users)

Download **`DLNT_release.zip`** from the [Latest GitHub Release](https://github.com/isv-vuv/luftlinientool/releases/latest) and extract it to a local folder. The archive contains only the files required to run the tool (without sample models, examples, or automated tests).

### Option 2: Minimal Files from Repository

If you only want the runtime files without `examples/`, `tests/`, `test_scenarios/`, or `Visum/`, copy only:

- `dlnt_GUI.py` *(GUI entry point)*
- `cfl_directlinenetwork_tool.py` *(core calculation module)*
- `localisation/` (`__init__.py`, `language_management.py`, `translations.json`)
- `documentation/` *(optional — only needed for the **Info** dialog in the GUI)*

---

## Application

### Application using the Graphical User Interface (GUI)

Two ways to launch:

- **No running Visum model:** Run `dlnt_GUI.py` externally (select a `.ver` model file in the file dialog).
- **Running Visum model:** Open **Scripts -> Run script file** in PTV Visum and select `dlnt_GUI.py`.

#### GUI Workflow

1. **Automatic Data Import:** When the GUI opens, zone data is imported automatically from the active Visum model.
2. **Zone Attributes:** Choose the zone attribute for **Centrality** (default: `TypeNo`) and optionally **Origin filter (optional)** / **Destination filter (optional)**.
3. **Calculation:** Activate the desired Connectivity Function Levels (**CFL**) via the row checkboxes and configure:
   - **Centrality** *(Attribute value)*
   - **Exchange Function** *(n-nearest neighbours)*
   - **Supply Function** *(n supply centres)*
   - Supports Visum-style multi-cell selection & fill; the **Status** column shows `Inactive`, `Not Calculated`, `Calculated`, `Outdated`, or `Exported`.
4. **Execute Calculation:** Click **Calculate** below the table.
5. **Export to Visum:**
   - **Matrices** (with **Overwrite existing matrix** checkbox)
   - **Links**
   - **Both** *(exports matrices, link network, and removes unused nodes)*
6. **Tools Sidebar:** Switch between **English** / **Deutsch**, **Reset Calculation**, **Set Default Configuration**, **Info**, **Filter inserted links**, and **Delete inserted links**.

#### Notes

- Changing any selection in **Zone Attributes** resets existing calculations and re-imports zone data into a fresh `DirectLineNetworkCalculator` instance.
- If zone values are modified directly in Visum while the GUI is open, re-apply a zone attribute (or restart the GUI) so the updated values are loaded.
- **Set Default Configuration** restores default table parameters (`n = 1`, `v = 0`, `Centrality = TypeNo`).
- **Reset Calculation** clears all previously calculated results in memory.

### Command-based Application (without GUI)

Instantiate `DirectLineNetworkCalculator` directly in Python and call its import, calculation, and export methods. See [examples/example_application_wo_gui.py](examples/example_application_wo_gui.py).

---

## Requirements

Transport model in PTV Visum with categorised zones:

- **Attribute for centrality of traffic cells:** the **smaller** the number, the higher the centrality of the zone.

  Example via `TypeNo`:
  - `0` ... Metropolitan region
  - `1` ... Higher-order centre
  - `2` ... Middle-order centre
  - `3` ... Lower-order centre
  - `4` ... Place without central function
  - `5` ... Suburb

- *(optional)* Active zone filter in Visum
- *(optional)* Origin filter attribute (`0` = No, `1` = Yes)
- *(optional)* Destination filter attribute (`0` = No, `1` = Yes)

---

## Project Structure

- `dlnt_GUI.py`, `cfl_directlinenetwork_tool.py`: GUI entry point and core calculation module.
- `localisation/`: Language management (`language_management.py`) and translation strings (`translations.json`).
- `Visum/`: Sample Visum version files (`*.ver`) and graphic parameters (`Links_VFS.gpa`).
- `examples/`: Standalone usage examples without GUI (`example_application_wo_gui.py`).
- `test_scenarios/`: Visum test-scenario runner (`testing_scenarios.py`) and PowerPoint templates/outputs (`Layout.pptx`, `Testszenarien.pptx`).
- `tests/`: Automated unit and GUI tests.
- `documentation/`: User and code documentation (`en/`, `de/`, `code/`).
- `build_release.py`: Packages the minimal runtime release archive `dist/DLNT_release.zip`.

---

## Automated Tests & Release Packaging

Run the automated test suite using Visum's Python (with `wxPython` installed):

```powershell
python -m unittest discover -s tests -v
```

Build the minimal runtime zip (`dist/DLNT_release.zip`):

```powershell
python build_release.py
```

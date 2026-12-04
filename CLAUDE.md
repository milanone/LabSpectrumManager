# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the Application

```bash
# Headless / no console window
pythonw LabSpectrumManager.pyw [optional_spectrum_file]
```

## Dependencies

No requirements file exists. The application relies on these packages being installed in the system Python environment:
- `numpy`, `pandas`, `matplotlib` — data processing and plotting
- `tkinter` — standard library GUI
- `tkinterdnd2` — optional, enables drag-and-drop file loading
- `scipy` — optional, enables the constrained-refinement step in the scattering correction
  auto-fit (`scipy.optimize.minimize`, SLSQP); without it, the auto-fit falls back to the plain
  least-squares solution with a per-point offset clamp
- [PlotStyleKit](https://github.com/milanone/PlotStyleKit) — optional sibling repo (not a pip package). Provides the shared
  "Origin-like" matplotlib style (`origin_style.py`), the standalone figure editor (`plot_editor.pyw`, class `PlotEditor`)
  behind `File → Save Figure (pickle)` / `File → Edit Figure...`, and `plotstylekit.py`, the integration module this
  program talks to. It is found by the common bootstrap block near the top of `LabSpectrumManager.pyw` (the same text as in
  PlotStyleKit's README: change it there, not here): `psk` is that module or None, `PSK_PROBLEM` says why. If it is not found and
  the user has not declined, `_offer_plotstylekit()` asks for the folder 400 ms after the window opens, with a Cancel that is
  remembered; File > PlotStyleKit... (`plotstylekit_dialog()`) changes it later and redraws. Fallbacks without it: default
  matplotlib styling, `salva_figura_pickle()` writes a plain pickle of the figure, and `apri_editor_figura()` offers to
  locate PlotStyleKit (`_need_plotstylekit`). `tests/test_plotstylekit.py` drives all of this with answers in place of the
  dialogs, on a synthetic CSV spectrum. (The block and the methods around it are English, as in every program that uses
  the module, even though this project's own identifiers and comments are Italian.)

No external binaries required — `.sp` (FTIR PerkinElmer) files are parsed natively (see `leggi_sp()` below).

## Architecture

The entire application is a single file (`LabSpectrumManager.pyw`) with one class: `LabSpectrumManager`.

### Data Model

Loaded spectra are stored in `self.spectra` (dict):
```python
{
  'spectrum_name': {
    'df': pd.DataFrame,   # indexed by wavelength/wavenumber, one column per sample
    'info': {'Sample': str, 'Date': str, 'Type': str}
  }
}
```

### UI Layout (3-pane `PanedWindow`)

| Panel | Contents |
|-------|----------|
| Left (400px) | Data table — `ttk.Treeview` grid of merged spectra (X + one column per sample), user-resizable columns, vertical + horizontal scrollbars |
| Center (700px) | Matplotlib graph with interactive cursor overlay |
| Right (400px) | Spectrum listbox (multi-select), remove/clear/hide/show buttons, metadata display, all inside a scrollable canvas (`self.f_right_inner`) since some operation panels (Deconvolution) can need more vertical space than the window has |

### File Format Support

| Extension | Type | Method |
|-----------|------|--------|
| `.dsp` | UV-Vis (GENESYS text file) | `leggi_dsp()` — wavelength range + point count + Y values; `_genesys_header()` (shared with `.dti`) reads user, start and save date, method, instrument, serial number, accessory, software version and run log at fixed lines, only the fields whose meaning is evident |
| `.dsw` | UV-Vis (Varian Cary WinUV) | `leggi_dsw()` — MFC-serialized `TContinuumStore`; data = consecutive float32 (X, Y) pairs located by searching the Start wavelength and validated against the Data Interval; point count from the 'Parameter List' text. Verified on one Cary 500 absorbance scan (Y matches the stored peak labels); first trace only |
| `.dti` | Kinetics (Thermo GENESYS 180, VISIONlite Rate 5.4) | `leggi_dti()` — cp1252 text, one value per line: `sinacsa`, `Time`, then (0-based lines) 4 time unit, 5/6 start/end, 7 interval, 8 point count, 9 ordinate, 12 wavelength, 15 start date, 19 run log (`\|`-separated), data after `#DATA`. No per-point times: X = linspace(start, end, n). Type `Kinetics`: time X label (`_time_xlabel()` must follow the by-type axis labels in every operation panel), Origin headers Time/Absorbance. Scattering correction and simulator are not meaningful on it and are not blocked. Verified on two files (1356 and 5157 points, 734 nm, 1 s interval; durations agree with the start/end dates within 11 s), not against a VISIONlite export. Times come from `_time_grid()` (start + i*interval, 6 decimals) so that runs share rows in the data table. `leggi_csv()` / `leggi_txt()` read an X header `Time (min\|sec\|s\|h)` as Kinetics (`time_header()`), so an exported CSV comes back as kinetics; `tests/test_dti_reader.py` |
| `.sp` | FTIR PerkinElmer | `leggi_sp()` — native binary parser (magic `PEPE`, `DSet2DC1DI` blocks), no external tool |
| `.spc` | Fluorescence (Shimadzu RF-5301) or UV-Vis (Shimadzu UV-1900/UVProbe) | `leggi_spc()` — flat binary for RF-5301; if the file starts with the OLE2 signature `D0CF11E0`, dispatches to `leggi_spc_uvprobe()` (uses the native mini OLE reader `_ole_streams()`; X/Y are float64 streams, X stored descending and re-sorted). UV-1900 verified on one absorbance file only |
| `.vspd` | UV-Vis (Shimadzu UV-1900, LabSolutions UV-Vis 1.12) | `leggi_vspd()` — checks the OLE2 signature and calls `leggi_spc_uvprobe()`: same `DataSpectrumStorage/Data/{X,Y} Data.1` float64 streams (401 points, X descending, re-sorted). Differences from the UVProbe `.SPC`: no `PageTexts` (acquisition parameters sit in the binary `MeasurementParametersStream`, not decoded, so Scan Speed/Slit are not shown); the instrument name comes from `InstrumentNameStream`; the date is the OLE double in `DataSetHeaderInfo` at offset `1 + len + 4` (after the `RawData`/`Manipulated` string). Measuring mode assumed absorbance (values 0-2 fit). Verified on one file against values read with olefile, not against a LabSolutions export; tests in `tests/test_vspd_reader.py` (synthetic files via a minimal OLE2 writer; the real-file test skips if the sample is missing) |
| `.csv` | UV-Vis or FTIR | `leggi_csv()` — plain table; auto-detects type by threshold: max value > 2000 → FTIR wavenumbers |
| `.csv` | pairs of columns + metadata | `is_pair_header()` on line 1 sends the file to `_leggi_csv_cary()` (checked before the Cary report and BMG tests). Data stop at the first empty line; `split_metadata_blocks()` finds each block by the name written twice (`name,` / `name`); `parse_cary_record()` turns it into info keys (Cary names kept) and the raw lines stay in `info['Cary Record']` (hidden in the metadata panel, written back verbatim). Files of Export CSV add a `Lab Spectrum Manager :` section and an `LSM state:` JSON line (name, info, `fit`, `residual_of`): loaded without parsing. No rounding on read for pair files, nor for `.dsw` (shortest decimal of each float32); the other readers still use `_round_sig()`. UTF-8 with BOM, else latin-1. Verified on one Cary 500 export (two scans); Cary kinetics never seen. `tests/test_csv_metadata.py` |
| `.txt` | any | `leggi_txt()` — text table (X + one spectrum per column). Separator: tab, else `;` (decimal comma), else `,` if it splits a line into numbers, else white space. The last non-numeric line before the data is the header (cell 0 describes X, the others name the spectra; a missing or units-only name — `_UNIT_RE`, which includes single letters a/t/r — takes the file name, numbered for several columns; clashes get `_2`). Type from the header of X (raman, fluoresc/emission/excitation, wavenumber/cm-1 -> FTIR, wavelength/nm -> UV-Vis), else max X > 2000 -> FTIR. UTF-8 with latin-1 fallback; rows of another width are skipped; no numbers -> error message. Verified on one PhotochemCAD file (beta-carotene in acetone, normalised to 1; the sample is outside the repository and its test skips if missing); tests in `tests/test_txt_reader.py` |
| `.csv` | UV-Vis (BMG plate reader) | `leggi_csv()` dispatches to `_leggi_csv_bmg()` when `Test run no.` is in the first 4096 chars — one spectrum per well, optional mean-blank subtraction (asks via `askyesno` unless `sottrai_bianco` is passed); format and limits documented in README "BMG plate-reader CSV"; tests in `tests/test_bmg_reader.py` |

### Key Methods

- `processa_file()` — dispatches to the correct parser based on file extension; an existing file of another extension is
  reported (only existing ones: `__init__` passes `sys.argv`, which under unittest holds test names, and a dialog there
  hangs the run). `_open_files()` serves drop, Open Files and the command line: a `.lsmsession` goes to
  `apri_sessione(path)` first, spectra are then added to it (`tests/test_open_session.py`)
- `_popola_tabella_dati()` — rebuilds the Data Table `ttk.Treeview` columns (X + one per
  spectrum) and rows from the merged, rounded DataFrame; called by `aggiorna_vista()`. NaN
  (non-overlapping X ranges between spectra of different resolution/span) renders as an empty
  cell, matching the old CSV-text `to_csv(na_rep='')` behavior it replaced
- `_copia_tabella_dati()` / `_seleziona_tutto_tabella()` — Ctrl+C / Ctrl+A on the Data Table (also
  in its right-click menu) copy the selected rows (header included, tab-separated) to the
  clipboard, replacing the old Text widget's native select-all-and-copy now that it's a Treeview.
  Selecting nothing and pressing Ctrl+C is a no-op (leaves the clipboard untouched)
- Scattering equation: `SCATTER_FORM` (the model as text) and `scatter_equation(VS, P, M, OFF)` (the same with the parameters,
  signs folded into the operators) are module-level and the single place where the formula is written as text; the panel
  shows them (`_sc_eq_label`, refreshed by `_sc_aggiorna_preview()`), `_sc_auto()` adds the window, point count and rms residual
  (`_sc_fit_label`), `_sc_copia_equazione()` fills the clipboard and `_sc_applica()` stores `info['Scatter equation']` next to
  the older low-precision `Scatter VS/P/Slope/Offset` keys. If the model in `_sc_aggiorna_preview()` changes, change the text
  too: `tests/test_scatter_equation.py` evaluates the text against the model
- Offset-free fit and vesicle theory: module-level `fit_power_law(x, y, P=None, m=0.0)` (plain LS of `VS*(x/1000)^-P - m*x`,
  grid scan over P from 1 up with no upper limit (the range grows by 5 while the best P is at its edge, stop at 200), VS and slope solved linearly; returns `VS, P, m, rms`), used by `_sc_auto()` when
  `self._sc_OFF_lock` ("fix offset = 0") is set (that branch skips the SLSQP "trace <= spectrum" constraint on purpose and
  returns early), and by `vesicle_P_curve()`. P has no upper limit: the SLSQP bound is `(1.0, None)`, `fit_power_law()` extends its scan, and `_sc_set_P()` widens the P slider (`_linked_set_range`) when a fitted P is above it (reopening the panel resets the range to 1-5). With the offset fixed at 0, the `keep under data` flag (`_sc_UNDER`, enabled only then) calls `fit_power_law(..., under=(x, y))`: the trace must stay under the points of the whole spectrum (points at or below zero are left out of the constraint, because with VS >= 0 they would force VS = 0 and the fit would seem not to start; `_sc_auto()` counts them in the label), VS gives way (closed form for a fixed slope, SLSQP for a free one), and P (3 decimals), slope (8) and VS (6 significant digits, rounded down) are rounded before the constraint is checked; the general fit does the same rounding before its final guarantee. With a large P, VS is tiny: `_sc_set_VS()` keeps 6 significant digits (the VS box is formatted `{:.6g}`, as is `Scatter VS` in the metadata; with decimals a re-read of the box would zero it) and re-ranges the VS slider to a power of 10 above twice the value; the general auto-fit starts from the exponent of the plain power-law fit of the window (capped at 30), so that SLSQP converges also for P = 12-20. Mie for a coated sphere (Bohren-Huffman, core = water): `_mie_coefs()`,
  `vesicle_turbidity()` (total scattering minus the light inside the collection half-angle `acc_deg`, which still reaches
  the detector), `vesicle_population()` (log-normal average), `vesicle_P_curve()`; `scipy.special` is imported only inside
  `_mie_coefs()`. The former "P vs size (theory)" window (`_sc_curva_teorica`) was removed because the simulator covers it;
  `vesicle_P_curve()` stays as a pure function used by the tests and by `report/make_figures.py` (figure 5). Origin of the defaults: three POPC-cholesterol-PEG
  spectra (UV-1900) with DLS (Horiba): a half-angle of ~10 deg is compatible with all three (assumed, not determined: the 130 nm latex does not constrain it, the rms against the angle is flat between 2 and 15 deg and the absolute amplitude moves by only 1.8 % between 1 and 10 deg, against 6-8 % of concentration uncertainty; for liposomes it is degenerate with the size above ~300 nm; a certified standard of 500-1000 nm would pin it, the effect there being 10-60 %); shell thickness and dn matter little for the
  shape but set the absolute amplitude by a factor ~2-3; the 3-pass 450 nm sample looked multilamellar (~7 lamellae, from the
  amplitude at 10 mg/mL). Not verified: other instruments (the half-angle is instrument-specific), other lipids, vesicles
  below ~60 nm. `tests/test_scatter_mie.py`
- `vesicle_amplitude(lam, d, sigma, n, c_mg_ml, path_cm, ...)`: absorbance of a suspension of n-lamellar vesicles from the lipid concentration in the cuvette (vesicles per nm^3 = lipids per nm^3 / lipids per vesicle, times `vesicle_population()`, times the path); a multilamellar vesicle is one shell of thickness `n*rep-(rep-t_bil)` with the index excess averaged over the water gaps. `solid_sphere_amplitude(lam, d, sigma, c_pct_wv, path_cm, n589, density, acc_deg)` is the same for homogeneous spheres (a latex standard): particles = mass / (density x mean volume), the Mie cross-section with a per-wavelength index (polystyrene dispersion `_ps_dispersion()`, approximate coefficients, not verified; the 1 nm water core of the coated-sphere code is kept). In the simulator the `Sample type` combobox (`SIM_MODES`) greys out the other type's fields (`on_mode()`) and sets usual starting values (4 % w/v, sigma 0.05); `win._sim_mode` is the test handle. Verified on one certified latex lot (carboxyl polystyrene, TEM 130 nm, CV 10.4 %, 4.2 % w/v, n 1.591 at 590 nm, density 1.055; the product is sold as "0.1 um"): at 1:200-1:400 in 10 mM NaCl the absolute spectrum with no free parameter is within 0-8 % (k = 1.00 and 1.08, shape rms 1.6-2.0 %), the measured pure-power-law P (3.35-3.53) lies on the theoretical curve at 130 nm, and the 1:800 sample is 27 % ABOVE the prediction (its real concentration is higher than nominal; the three dilution-ratio checks agree on L2/L1 = 1.5-1.7 instead of 2; pipetted volumes were not recorded). DLS Z-average is 6-27 % above the TEM diameter at 90 degrees (138-165 nm, PI 0.06-0.14, larger when more dilute) and 135 nm at 173 degrees; with the Z-average as one narrow peak the UV amplitude is predicted within 6-17 % and the shape within 2-5 %, whereas the two-peak DLS split gives 16-19 % shape error. Full tables, figures and the conclusions (liposomes included) are in `report/size_from_turbidity_report.md`, regenerated by `report/make_figures.py` (uses the gitignored `size da spettro scattering/` data: the UV and DLS measurements of the liposomes and of the latex). Default `n589` is 1.592 (certificate: 1.591; the difference is negligible). `lipid_mixture(chol_pct, peg_pct, ...)` turns a POPC/cholesterol/PEG-lipid composition into the mean molar mass, area per molecule (-9% per 10 mol% cholesterol), bilayer thickness (+0.4 nm per 10 mol%) and shell index excess (PEG as a film of pure polymer, volume = PEG mass / 1.2 g/cm3, index excess 0.127, `peg_leaflets` leaflets of it); all of these are order-of-magnitude assumptions, not measurements, and the simulator shows the resulting values under the plot. DLS is not part of this program: it had a `.nsz` reader (Horiba SZ-100 result, attached to a spectrum as metadata), an attach button in the simulator and a correlogram analysis; all of it was removed on 2026-11-21 because the simulator does not need DLS to converge (`Fit size` scans 30-900 nm whatever the starting diameter) and a width taken from the DLS PI is misleading (the instrument's own distribution width is fixed by its preset, sigma ~0.24). The DLS files are read and analysed in DLSManager (github.com/milanone/DLSManager). Sessions saved earlier may carry `DLS ...` metadata rows: they are only text. Help texts: module-level `ToolTip(widget, text)` (shown after 500 ms of hover, hidden on leave or click) and the dicts `SIM_TIPS` (one text per simulator field key) and `SIM_BUTTON_TIPS`; a new simulator field needs an entry in `SIM_TIPS` (a test checks it). `open_simulator()` is its window ("Spectrum simulator", a tool of its own since 2026-11-21: a button in the operations grid, independent of the scattering panel, it works on the spectrum selected in the list with its own wavelength range; theory in absolute scale overlaid on the measured spectrum, residual below, rms and best amplitude factor k; every field updates the plot after 450 ms; "Fit size" / "Fit size + amplitude" scan the diameter and refine with `minimize_scalar`, k solved analytically; `win._sim_vars/_sim_fit/_sim_update` are handles for the tests). Checked on the three POPC-cholesterol-PEG spectra: 100 nm -> 80 nm, k = 0.83, rms 0.0008; 200 nm -> 170 nm, k = 1.08 (DLS 177 nm), rms 0.0019; 3-pass 450 nm with 4 lamellae -> ~634 nm, k = 1.01, rms 0.0009 (7 lamellae: k = 0.58, rms 0.0014) (DLS 300-410 nm: size and half-angle are degenerate for large particles). Not verified: any independent lamellarity measurement (cryo-TEM, SAXS, phosphate assay), lipids other than POPC (cholesterol and PEG are not in the lipid count)
- Version and updates: module-level `__version__` (change it together with the tag `vX.Y.Z` of each publication; the check
  compares `parse_version()` tuples, so `v1.10.0` > `v1.9.0`), `fetch_latest_release()` (GitHub API `releases/latest`,
  falling back to the newest tag when there is no release; `None` if nothing is published), `download_release(tag,
  folder)` (raw file at the tag, must compile and contain the program class, saved as `LabSpectrumManager_<tag>.pyw`
  without overwriting). `Help > Check for updates...` -> `check_for_updates()` (thread, so the window does not freeze) ->
  `_update_result()` (message or "Update available" window with notes, Download..., Open on GitHub). Deliberately NOT a
  self-replacing update: the running file is never touched. `tests/test_updates.py` mocks `_github_get` (no network).
  Verified live against the real repository: before the first release the answer was "nothing published"; with release
  `v1.0.0` the query returns it and the downloaded file is identical to the committed one. The "newer version" window
  was only seen with a fake release (the real flow needs a version above the running one).
- `LabSpectrumManager.__init__` binds `<ButtonPress-1>` on the `Button` class to `focus_set()`: a Tk button does not take the focus
  when clicked, so a number typed in an entry and not confirmed with Enter (Trim limits, fit range, baseline anchors, ...) was
  not committed before the button's command ran. `tests/test_entry_commit_on_button.py` clicks Apply with real Tk events
- `apri_derivata()` / `_dv_derivata()` — 1st/2nd derivative via `_savgol(..., deriv=1|2, dx=...)`
  (see below); `dx` is `median(abs(diff(x)))`, always positive regardless of whether the spectrum's
  index happens to run ascending or descending, so the derivative's sign follows increasing X by
  convention. Same window/poly controls as Smoothing, but the "Smooth" slider defaults to 0.6 (not
  0.0): a derivative taken with the minimal window is almost pure noise, unlike a lightly-smoothed
  spectrum, so starting near "no smoothing" like Smoothing does would make the first thing the user
  sees look broken
- `apri_shift_scale()` / `_ss_applica()` — Shift / Scale panel: `Y_new = Y * Factor + Offset` on all
  selected spectra (same type required), live preview, result saved as new `<name>_ss` spectra with
  `Factor`/`Offset` in the metadata. The multiplication happens before the offset is added, so the
  offset is in the final Y units
- `_listbox_tasto_destro()` also offers Rename (`_rinomina_spettro()`, one spectrum) and Move up/down/top/
  bottom (`_sposta_spettri()`). The order of `self.spectra` is the order of the list, graph colours and
  CSV export columns, so reordering rebuilds the dict; renaming rebuilds it too (keeps position) and
  must also rename the DataFrame column, `info['Sample']` (if equal to the old name) and the
  `_hidden_spectra` entry. Both refuse to run while an operation panel is open, because panels
  hold spectrum names
- `aggiorna_vista()` — refreshes all three panels after any data change; auto-selects the
  listbox entry when exactly one spectrum is loaded, so single-selection tools (Trim,
  Smoothing, Deconvolution, ...) work without an explicit click first
- `_evidenzia_selezionati()` — on `<<ListboxSelect>>` (and at the end of `aggiorna_vista()`, since `selection_set()` fires no event) thickens the plot lines of the selected spectra (lw 2.6 vs 1.5) without redrawing everything. Only lines tagged `_lsm_main` by `aggiorna_vista()` are touched, so traces drawn by operation panels keep their own widths; legend handles keep the default width until the next redraw
- `on_mouse_move()` / `on_mouse_leave()` — interactive crosshair cursor tracking on plot
- `carica_da_dialog()` / `handle_drop()` — file import entry points (dialog and DnD)
- `esporta_csv()` — `write_spectra_csv()`: every entry with all its metadata, own X per spectrum, full precision, Cary
  layout, comma separated, UTF-8 with BOM (not the `;` latin-1 of other lab apps: it follows the Cary export)
- `salva_figura_pickle()` / `apri_editor_figura()` — save the current figure as a live
  `Figure` pickle / open it in PlotStyleKit's `PlotEditor` (see Dependencies above) through `psk.save_pickle_dialog()` /
  `psk.edit_dialog()`; both work on an in-memory pickle round-trip copy, restyled to the Origin `single` preset (`unpin=False`:
  this view does not pin its legend), so the live panel view is never mutated
- `apri_trim()` / `_tr_applica()` — crop a spectrum to a window (draggable vertical lines or
  typed values in the entry boxes, both snapped to the nearest real data point — never an
  interpolated x) and store the selection as a new, independent spectrum; the source trace is
  left untouched
- `open_linear_baseline()` / `_lb_apply()` — "Linear Baseline": a straight line drawn on the graph (any spectrum type)
  and subtracted everywhere; separate from `apri_baseline()` ("Baseline (FTIR)", anchors tied to the data, constant
  beyond them). Module-level `linear_baseline(x, p1, p2)` / `linear_equation()` are the pure part. The state is
  `_lb_pts` (two `[x, y]`): x snaps to a data point, y is free. A press within 10 px of an end drags it; elsewhere a new
  line starts only after a 6 px movement, so a plain click changes nothing. Events are ignored while the toolbar zoom/pan
  is active (a message says so). The axis limits are set once on opening, so editing never moves a zoomed view;
  `toolbar.update()` makes Home return to that view. `_lb_entry_commit()` reads only the boxes whose text differs from
  what was written, so exact values are not replaced by their 6-digit display. Result `<name>_linbl`, metadata `Linear Baseline Point 1/2`,
  `Slope`, `Intercept`. Identifiers, comments and messages of this tool are English. Tests:
  `tests/test_linear_baseline.py` (synthetic matplotlib mouse events). Also tried in the real window with Tk events on
  the canvas and the toolbar zoom button, on synthetic UV-Vis data only (not on FTIR, not with a physical mouse)
- Help > Program guide (F1): module-level `HELP_TEXT` (small markup described in the comment above it), `help_runs()` /
  `parse_help()` and the class `HelpWindow`; `open_help()` keeps one window. The text is embedded because the update
  downloads only the `.pyw`. It is a user manual (impersonal, no development notes) and describes the behaviour of the
  code: **change it together with any change of behaviour** (and the README). Known behaviours it warns about:
  the binary readers overwrite a spectrum with the same file name; `HELP_TOOL_SECTIONS` are indented in the contents. `tests/test_help.py`
  The simulator has four sections of its own (`simulator`, `simfields`, `simmodel`, `simresults`); their numbers come
  from the code and `report/size_from_turbidity_report.md`.
  Fixed in 1.1.1: `solid_sphere_amplitude()` passed shell = median radius, which hollowed the spheres larger than the
  median (-4 % at sigma 0.2, -13 % at 0.3); it passes infinity now. Latex k became 0.99 / 1.08 / 1.26 (L3/L2/L1, were
  1.00 / 1.08 / 1.27, as still quoted in the older notes above)
- Releases: `__version__` and the tag `vX.Y.Z` together, then `gh release create`. 1.1.0 (2026-12-01): Linear
  Baseline, one panel at a time, Scaled Subtraction fix, program guide. 1.1.1: full simulator guide, numbered `_corr`, solid-sphere fix. 1.1.2: buttons "Normalize" and "Smoothing" ("Selected" only on commands that act without a panel), new screenshot. 1.1.3: `.txt` text tables (`leggi_txt`). 1.2.0 (2026-12-05): GENESYS `.dti` kinetics, Append Kinetics, Despike, Curve Fit, CSV with metadata (Cary layout)
- `append_kinetics()` ("Append Kinetics", no panel) — joins selected `Kinetics` entries into `<first>_app`: ordered and
  shifted by the start dates in `info['Date']` (`dd/mm/yyyy HH:MM:SS`), so the pause stays in the time axis; fallback
  (no dates or overlap): one median step after the previous end, list order. No Y shift; refuses different wavelength,
  time unit or ordinate; `info['Junctions']` records start, gap and method. `tests/test_dti_reader.py`
- Despike and Curve Fit (English code): module-level `despike()` (Hampel filter with a global noise floor from the
  point-to-point differences, or `whole_range`; interpolate or remove), `FIT_MODELS` / `fit_model()` (variable
  projection: grid on a 600-point sample for the non-linear parameters, then `scipy.optimize.least_squares`; amplitudes by
  linear LS; standard errors from the full Jacobian; `x0=True` models count t from the start of the range),
  `fit_report()`, and `RangeCursors` (From/To boxes + two draggable lines; they work with zoom/pan active: a press on a line
  cancels the interaction the toolbar has just started, through the private `_zoom_info` / `_pan_info` / `_id_drag` of
  matplotlib 3.11; reusable by new panels). These two panels keep a zoomed view on open, Apply and Cancel
  (`_view_snapshot()` / `_view_restore()`, Home stays the full view). The older panels (Trim etc.) do neither. In
  synthetic tests a motion event must carry `buttons`, or matplotlib cancels the zoom drag. Panels `open_despike()` (`_ds_*`) and `open_curve_fit()` (`_ft_*`). A new model is one
  entry in `FIT_MODELS` plus its search space in `_fit_search_space()`, a test and a row in the guide.
  `tests/test_despike_fit.py`. Tried on the joined GENESYS runs, not with a physical mouse
- Fitted curves are not measurements: the entry has `'fit': {source, model, lo, hi, report}` beside `df`/`info` (saved
  in sessions; derived traces copy only `info`, so they are ordinary traces), residuals have `'residual_of'`. Dashed
  line, red name, `_write_metadata()` shows only the report when the clicked entry (`_clicked_fit()`) is a fit,
  `_pick_fit_curve()` selects it from the graph, double click / `open_curve_fit()` on it resumes (Apply rewrites via
  `_store_derived(replace=)`, "Apply as a new fit" adds). `_rinomina_spettro()` updates both links. Despike refuses a
  fit; the older tools do not
- `_refuse_if_panel_open(title)` — first statement of every panel opener (`apri_*`, `open_linear_baseline`): only one
  operation panel can be open, also the same tool cannot be reopened over itself. It refuses instead of closing the open
  panel, so unapplied work is not lost. A new tool needs this call, an entry in `_pannello_attivo()` and in
  `_cursor_panel_attivo()`, and a row in `tests/test_one_panel_at_a_time.py`. The Spectrum simulator is a separate
  window and is not affected
- `hide_selected()` / `show_selected()` (and the listbox's right-click Hide/Show) — exclude a
  spectrum from the graph and cursor readout without removing it; still listed (greyed out) and
  still present in the data table and metadata panel. Both call `aggiorna_vista(keep_zoom=True)`: if the toolbar's
  navigation stack is not empty (the user zoomed/panned) the X/Y limits are saved before `ax.clear()` and restored
  before the redraw; other callers still get the full view. Home returns to the view stored before the hide/show.
  `tests/test_keep_zoom.py` (real toolbar zoom via synthetic mouse events)
- `apri_deconvoluzione()` — the fit-restriction window (`self._dc_range`, two draggable vertical
  lines) has entry boxes like Trim's, same real-data-point snapping. Left-click both adds a peak
  and starts a line drag if near a line; `_dc_drag_stop()` only counts it as a drag (and skips
  adding a peak) if the mouse actually moved (`self._dc_drag_moved`) — otherwise a stationary
  click near either line is treated as a normal add-peak click. Without this, a peak near either
  edge of the range is unclickable, which matters now that the range defaults to the whole
  spectrum (both lines sit right at the plot's outer edges)
- `_dc_ridisegna()` — the drawn fit/guess curve and each peak component are masked to
  `self._dc_range` (`curve_fit` in `_dc_fit()` already only used that window); only the raw
  spectrum trace is drawn across the full range, for context
- `_dc_add_mode` (checkbox "Add/remove peaks") gates click-to-add and right-click-remove
  in `_dc_press()`/`_dc_drag_stop()` — the range-line drag stays active either way. Toggling it
  on, and opening the panel at all, call `_dc_disattiva_toolbar_mode()`: matplotlib's pan/zoom
  toolbar mode silently swallows canvas clicks while active, which is a common cause of "clicking
  does nothing" after zooming in to inspect a peak before adding it
- The plot canvas's `<Button-3>` binding (`plot_widget.bind('<Button-3>', self._menu_grafico,
  add='+')`) MUST keep `add='+'`. `FigureCanvasTk.__init__` already binds `<Button-1/2/3>` on the
  same Tk widget to generate matplotlib's `button_press_event`; binding `<Button-3>` again
  without `add='+'` replaces that binding instead of adding to it, so no single right-click ever
  reaches any `mpl_connect('button_press_event', ...)` handler again — e.g. deconvolution's
  right-click-to-remove — while `<Double-Button-3>` (bound separately by matplotlib) still works,
  which is why the symptom looks like "only double right-click removes a peak"
- `on_exit()` — wired to both `File → Exit` and the window close button; asks for confirmation
  when `self._dirty` is set. `self._dirty` is set by every operation that creates a derived or
  clipboard-pasted spectrum (average, scattering correction, subtraction, normalize, baseline,
  smoothing, deconvolution, trim, linear baseline, paste), and cleared by `esporta_csv()` and `clear_all()`

Method names follow Italian conventions (`leggi` = read, `aggiorna` = update, `carica` = load).

## Editing conventions
- Edits must be surgical and non-destructive
- Never refactor or rename existing methods unless explicitly asked
- Never change the public interface without explicit instruction
- Preserve all existing comments and docstrings
- When in doubt, ask before modifying
- User-facing widget text — button/checkbox/label captions, panel titles — is English (the exit
  confirmation, panel titles like "Scattering Correction"/"Trim", "Fit range:", "From"/"To", etc.
  all are). `messagebox` body text stays Italian (the app's established mixed convention: English
  chrome, Italian prose). Code comments and identifiers stay Italian either way.
- Any new widget that belongs in the right panel (a new operation button, a new panel frame) must
  be parented to `self.f_right_inner`, not `self.f_right` — the latter is now just the outer
  frame holding the scrollable canvas + scrollbar; parenting to it directly would place the
  widget outside the scrollable area.

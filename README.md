# LabSpectrumManager

Viewer and editor for UV-Vis, FTIR and fluorescence spectra: load, overlay and compare multiple
spectra together, with an interactive cursor on the plot and a set of processing tools —
scattering correction (Rayleigh/Mie), adaptive baseline, scaled subtraction between spectra,
averaging, smoothing (boxcar or Savitzky-Golay) and multi-peak deconvolution
(Lorentzian/Gaussian/pseudo-Voigt).

![LabSpectrumManager screenshot](screenshot.png)

## Supported formats

| Extension | Type | Notes |
|---|---|---|
| `.dsp` | UV-Vis (binary) | native parser |
| `.dsw` | UV-Vis (Varian/Agilent Cary WinUV) | native parser; verified on one Cary 500 absorbance scan, only the first trace is read |
| `.dti` | kinetics (Thermo GENESYS 180, VISIONlite Rate) | native text parser, absorbance against time at one wavelength; verified on two files at 734 nm. No time is stored per point: the axis is the nominal one, even if the instrument log reports that the interval was not kept. Other ordinates and other `.dti` modes have never been seen. **Append Kinetics** joins runs (e.g. one stopped by mistake and restarted), keeping the pause between their start dates. **Despike** (spike detection or removal of a whole interval) and **Curve Fit** (linear, polynomial, exponential, double and stretched exponential, second order, power law, Gaussian, Lorentzian, sigmoid) work on any trace, on the interval chosen with two vertical cursors; non-linear fits need `scipy` |
| `.sp` | FTIR PerkinElmer (binary) | native parser (no external tool required) |
| `.spc` | Fluorescence (Shimadzu RF-5301) or UV-Vis (Shimadzu UV-1900 / UVProbe) | native parsers; the container type is detected from the file signature. UV-1900 verified on one absorbance file |
| `.vspd` | UV-Vis (Shimadzu UV-1900, LabSolutions UV-Vis) | native parser (same OLE2 container and X/Y streams as the UV-1900 `.spc`). Verified on one absorbance scan (200-600 nm, 1 nm step); the measuring mode is assumed to be absorbance, other modes are untested. If a file does not load, send the first bytes of it |
| `.csv` | UV-Vis or FTIR | type auto-detected from the X-axis values |
| `.csv` | UV-Vis or kinetics (Cary WinUV export, and **Export CSV** of this program) | one X,Y pair of columns per spectrum, then the metadata — see [CSV with metadata](#csv-with-metadata). Verified on one Cary 500 export with two absorbance scans; a Cary kinetics export has never been seen |
| `.txt` | any (type from the header of X) | text table: X in the first column, one spectrum per further column; tabs, semicolons, commas or spaces; optional header line and comment lines. Covers the PhotochemCAD spectra (`Wavelength (nm)`, tab, name; values normalised to 1, loaded as they are). Verified on one PhotochemCAD file (beta-carotene in acetone, 325-700 nm, 751 points) |
| `.csv` | UV-Vis (BMG plate reader) | absorbance spectra per well; detected from the header — see [BMG plate-reader CSV](#bmg-plate-reader-csv) |

Support for other instrument/vendor-specific formats can be added on request — open an issue with
a sample file.

## CSV with metadata

`File → Export CSV` writes the layout of the Cary exports: a row with the names (`a,,b,,`), a row with the axes,
one pair of columns (X, Y) for each spectrum, an empty line and one block of metadata for each spectrum
(acquisition parameters, operations, function and parameters of a fit). The file is UTF-8. Opening it restores
spectra, metadata and fits. The metadata of a Cary export are listed in the metadata panel and its acquisition
block is written again line by line. Values of Cary files (`.csv` and `.dsw`) keep all their digits.
From the Genesys `.dsp` and `.dti` files the user, dates, method, instrument, serial number, accessory, software
version and run log are read: check them before sharing an exported file.

## BMG plate-reader CSV

A `.csv` exported by a **BMG** microplate reader (the sample files came from a BMG Omega, with
the data folder `...\BMG\Omega\User\Data` in the header) holding **absorbance spectra, one per
well**. It is recognised by `Test run no.:` in the first lines and read by `_leggi_csv_bmg()`.
Tests: `tests/test_bmg_reader.py`.

### File layout

Text file, `;` separator, CRLF line ends, `.` as decimal separator in the files seen so far. One
row of metadata per line, then the table:

```
User: USER;Path: C:\...\BMG\Omega\User\Data;Test run no.: 459
Test name: 350_1000_sp;Date: 03/07/2025;Time: 17:02:38
                                                   <- blank line
ID1: <experiment name>;                            <- line 4
Absorbance spectrum
                                                   <- blank line
Raw Data  (Abs Spectrum)#                          <- or "Blank corrected based on Raw Data   (Abs Spectrum)#"
                                                   <- blank line
 Well; Content; 1 - 1; 1 - 1; ...                  <- one "1 - 1" per wavelength (ignored)
;Wavelength [nm];350;351;352;...;1000;             <- 651 points, 1 nm step in the sample
A01;Blank B;0.322;0.320;...                        <- one row per well: id; content; one value per wavelength
A02;Sample X1;0.384;0.381;...
```

Every table row — the `Well; Content` row, the `Wavelength` row and the data rows — ends with a
trailing `;`, so each has `2 + number of wavelengths + 1` fields (654 for 651 wavelengths).
The metadata lines have no fixed position apart from being above the `;Wavelength [nm]` row:
the reader looks for that row instead of counting lines.

### Raw and blank-corrected exports

The same run can be exported twice:

- **Raw data** — every well has its values, including the `Blank` wells.
- **Blank corrected** — the `Blank` rows are **present but empty** (all fields blank), and each
  sample is `sample − mean of all the blank wells` (the mean over the blank wells of the whole
  plate, *not* the blank in the same row: for sample `A02` the blank `A01` alone gives a
  different result). Checked on one export (3 samples, 3 blanks, 350–1000 nm): subtracting the
  mean of the raw blanks reproduces the software's corrected values to within 0.001, i.e. the
  3-decimal rounding of the file. So the raw file is enough to obtain the corrected spectra.

### How LabSpectrumManager reads it

- Each well with data becomes one spectrum, named `<file name>_<well>` (e.g. `run_A02`); the
  well content (`Sample X1`), experiment name (`ID1`), test name and run number, date and time,
  the "Raw Data / Blank corrected" line and the instrument appear in the metadata panel.
- Spectra are typed **UV-Vis** (X axis in nm).
- **Raw file with `Blank` wells:** a dialog asks whether to subtract the mean of the blanks. *Yes*
  loads only the samples, already corrected; *No* loads samples and blanks as they are.
- **Blank-corrected file:** the empty blank rows are skipped, nothing is asked.
- Empty cells are dropped; a decimal comma is accepted; the file is read as `latin-1` like the
  other CSV readers.
- A well whose content starts with `Blank` is treated as a blank, anything else as a sample. If a
  file contains only blanks they are loaded as ordinary spectra.

### Limits

Only one export has been inspected, with a single plate, a single measurement per well and only the
contents `Sample` and `Blank`. Not covered, because they were never seen: other well types
(standards, controls — they would be loaded as samples), several plates or repeated cycles in one
file, fluorescence or luminescence exports (the header says `Absorbance spectrum`), and a Time
or Date written in another locale format (shown as found). If a file does not load, send the first
10–15 lines of the export — the header and two data rows are enough to adapt the reader.

## Dependencies

`numpy`, `pandas`, `matplotlib`, `tkinter` (standard library); `tkinterdnd2` is optional and
enables drag-and-drop file loading; `scipy` is optional and enables the constrained refinement
step in the scattering correction auto-fit (a plain least-squares fallback is used without it).
[PlotStyleKit](https://github.com/milanone/PlotStyleKit) is optional: it provides the shared Origin-like plot
style and the standalone figure editor behind `File → Save Figure (pickle)` / `File → Edit Figure...`. The program looks
for it next to itself (`../PlotStyleKit`), in `~/progetti/PlotStyleKit`, in the folder named by the environment variable
`PLOTSTYLEKIT` and in the folder you chose the last time; if it finds none it says so at start and asks for the folder,
with *Cancel* for going without it (it will not ask again; *File > PlotStyleKit...* changes that). Without it the app
uses default matplotlib styling, *Save Figure (pickle)* writes the figure as drawn and *Edit Figure...* offers to locate
PlotStyleKit.

## Running

```
pythonw LabSpectrumManager.pyw [spectrum_file]
```

*Help > Program guide* (or *F1*) opens the manual inside the program: contents list, formatted text with links between
sections, *Back* and a text search. It is part of the `.pyw` file, so it is available also after an update.

*Help > Check for updates...* asks GitHub (only when chosen, nothing is sent but a generic client name) for the latest
published version and compares it with the one running (`__version__`). If a newer one exists, the window shows its
release notes with *Download...* (saves `LabSpectrumManager_<version>.pyw` in a chosen folder: the running file is
never replaced, an existing file is never overwritten, and a download that does not compile is discarded) and *Open on
GitHub*. Versions are the tags (or releases) of the repository, `vMAJOR.MINOR.PATCH`.

## Interface

Three panels side by side: a data table of the merged spectra on the left, a Matplotlib graph
with an interactive crosshair cursor in the center, and a list of loaded spectra (multi-select)
with metadata on the right — which scrolls vertically, since some tool panels (Deconvolution)
can need more room than the window has. The X/Y readout that follows the cursor picks its corner
automatically to avoid the plotted curves, and can be dragged anywhere on the graph.

The data table's columns (one per spectrum, plus X) can be resized by dragging their border, and
the table scrolls both ways once there are more columns or rows than fit. Select rows (click,
Shift/Ctrl to extend, Ctrl+A for all) and Ctrl+C — or right-click — to copy them, header included,
tab-separated, ready to paste into Excel/Origin.

Right-click a spectrum in the list to **rename** it or to **move** it (up, down, top, bottom; several
selected spectra move together). The list order is the order of the graph colours and of the columns in
`File → Export CSV`. Rename and move are not available while an operation panel is open.

Any spectrum can be hidden from the graph (Hide Selected / Show Selected, or right-click in the
list) without removing it — it stays in the list (greyed out), data table and metadata, just off
the plot. Closing the app (window close button or `File → Exit`) asks for confirmation if there
are calculated results — averages, fits, corrections, trims, pasted data — that haven't been
exported yet with `File → Export CSV` or saved with `File → Save Session...`.

`File → Save Session...` saves everything currently loaded — every spectrum, including ones
derived from a processing tool (scattering correction, baseline, smoothing, fit, trim, average,
...) — to a single `.lsmsession` file, so the work can be resumed later instead of redone step by
step. `File → Open Session...` reloads it, replacing what's currently loaded. Each processing
panel must be closed (Apply or Cancel) before saving, with one exception: Deconvolution can be
saved mid-fit — peaks, fit range, profile and offset not yet applied — and reopening the session
restores the panel to that exact state so the fit can be resumed.

`File → Save Figure (pickle)` saves the current graph as a live, re-editable `Figure` object
(not a raster image); `File → Edit Figure...` opens it directly in PlotStyleKit's figure editor
for titles, axis labels, per-line styling, legend placement and publication-size PNG/SVG/PDF
export — see Dependencies.

## Processing tools

One operation panel is open at a time: to switch tool, close the current one with *Apply* or *Cancel* first (the Spectrum
simulator, a window of its own, is always available).

- **Scattering correction** — estimates and subtracts a baseline of the form
  `VS · (λ/1000)^-P − M·λ + Offset`, with a constrained auto-fit (SLSQP) over the whole spectrum
  by default: the power term models Rayleigh (P≈4, small particles) to Mie (P down to 1, large
  particles) scattering, the linear term covers residual baseline drift unrelated to scattering
  and is fixed at zero unless unlocked. The panel shows the equation with the current (or fitted)
  parameters in place of the symbols, the residual of the last auto-fit, and a *Copy equation*
  button (form and parameters, ready for a report); the corrected spectrum keeps the parameters and
  the equation (`Scatter equation`, full precision) in its metadata. Theory and operating procedure in
  [`scattering_correction_theory.md`](scattering_correction_theory.md). *fix offset = 0* makes **Auto** fit the
  pure power law by plain least squares (the right model for non-absorbing particles such as liposomes);
  *keep under data*, available with the offset fixed, forces the trace under the experimental points anyway (VS gives
  way; points at or below zero, as after a blank subtraction, are left out of the constraint and counted in the label). The exponent P has no upper limit (the fit and the slider follow it, and VS with it, down to very small values). The
  exponent P that Mie theory predicts for unilamellar vesicles is steep up to about 130 nm and flat above it
  (figure 5 of the [report](report/size_from_turbidity_report.md)), so above that size P alone does not give the
  size: the Spectrum simulator fits it from the whole spectrum. Needs `scipy`. Checked on three POPC–cholesterol–PEG
  samples against DLS (agreement at 177 nm; a 126 nm DLS sample gave ~80 nm from the spectrum); the model is
  unilamellar and its shell parameters are fixed assumptions, editable in the simulator.
- **Spectrum simulator** (button in the tool list) — works on the selected UV-Vis spectrum, with its own wavelength
  range. It overlays on the measured spectrum the theoretical one, in absolute scale and with no free
  amplitude: it is computed from the lipid concentration (stock, dilution, loss, cuvette path), the diameter and width
  of the population, the number of lamellae, the shell (bilayer thickness, index, repeat distance, POPC molar mass and
  area per lipid) and the collection half-angle. The residual is drawn below, with the rms and the amplitude factor k
  that would make them agree (k = 1: the absolute scale agrees). *Fit size* finds the diameter with the least rms at the
  given k; *Fit size + amplitude* also solves k. The absolute scale depends on bilayer thickness x index (a factor 2-3),
  so k is best calibrated on extruded unilamellar samples and then used to count the lamellae of others. The default shell index excess is 0.155, the value for egg lecithin of Khlebtsov et al. On the three
  samples above: 100 nm (undiluted, 0.1 cm) fits at 80 nm with k = 0.8, 200 nm at 170 nm with k = 1.1 (DLS 177 nm), the
  3-pass 450 nm sample at ~630 nm with 4 lamellae and k = 1.0 (DLS 300-410 nm).
  The *Sample type* box switches to **solid spheres (latex)**: the concentration is then in % w/v of solids, with the particle index (polystyrene
  1.592 at 589 nm, with the dispersion of polystyrene) and the density (1.055 g/mL) instead of the lipid fields; it is
  meant for a size standard such as a 100 nm carboxyl latex (the polystyrene index dispersion is approximate).
  Checked on a certified carboxyl latex lot (TEM 130 nm, CV 10.4 %, 4.2 % w/v; sold as "0.1 µm"): the absolute spectrum
  predicted from the certificate with no free parameter is within 0-8 % at 1:200-1:400 (k = 0.99 and 1.08, shape within
  2 %), the measured exponent P (3.35-3.53) agrees with the theory at 130 nm, and DLS (Z-average as the diameter) predicts
  the UV amplitude within 6-17 % and its shape within 2-5 %. DLS Z-average is 6-27 % above the TEM diameter at 90°
  (135 nm at 173°), and the 100 nm liposomes give 80 nm from the UV against 126 nm from DLS (agreement at 200 nm: 170 against
  177 nm). Details, tables, figures and practical recommendations: [`report/size_from_turbidity_report.md`](report/size_from_turbidity_report.md).
  The lipid composition (mol% of cholesterol and of PEG-lipid; the rest is POPC) sets the mean molar mass, the area
  per molecule, the bilayer thickness and a film of PEG in the shell (order-of-magnitude assumptions, stated in
  `lipid_mixture()`): for a 85/10/5 POPC/cholesterol/DSPE-PEG2000 mixture k drops from 1.1 to 0.9 on the 200 nm
  sample, the sizes do not change.
- **Baseline (FTIR)** — a two-anchor baseline for FTIR spectra: the two vertical lines are dragged on the graph, the
  baseline joins the spectrum points under them and stays constant beyond each anchor.
- **Linear Baseline** — a straight line drawn on the graph and subtracted over the whole spectrum, typically for a linear
  drift (any spectrum type). Drag across the graph to draw the line, drag either end to adjust it, or type X and Y of the
  two ends (Enter, or just press *Apply*). The ends are free in Y (they need not touch the spectrum), X snaps to a data
  point, and the line is extrapolated beyond them. Line, equation and corrected trace are previewed live. With the
  toolbar zoom or pan active the graph is zoomed as usual; after switching it off the line is edited in the zoomed view.
  *Apply* stores a new `<name>_linbl` spectrum with the two points, slope and intercept in its metadata; the source is
  left untouched.
- **Adaptive baseline** — a lower envelope via iterated moving averages with a minimum
  constraint, adjustable window via a slider (from "flat" to "hugging the signal").
- **Scaled subtraction** — subtracts a reference spectrum B from a spectrum A with an adjustable
  coefficient `k` (`Result = A − k × B`), useful for removing a solvent/blank contribution.
- **Average** of several selected spectra.
- **Smoothing** — repeated moving average (boxcar, ~Gaussian) or Savitzky-Golay filter (local
  polynomial fit, better preserves peak height and shape).
- **Derivative** — 1st or 2nd derivative via Savitzky-Golay (exact derivative of a local
  polynomial fit, in real X units), with the same adjustable smoothing/polynomial-order controls
  as Smoothing, useful for resolving overlapping bands or removing a sloping baseline.
- **Shift / Scale** — vertical translation and/or multiplication by an arbitrary factor
  (`Y_new = Y × Factor + Offset`) of one or more selected spectra, with live preview; the result is
  stored as new `_ss` spectra and the originals are left untouched.
- **Deconvolution** — interactive multi-peak fit (click to add/remove a peak) with a
  Lorentzian, Gaussian or pseudo-Voigt profile; the fit is restricted to a window settable by
  dragging its two boundary lines or typing exact values, same as Trim below.
- **Trim** — crops a spectrum to a window (drag the two vertical lines, or type exact start/end
  values) and stores the selected portion as a new, independent spectrum, leaving the source
  trace untouched; the window edges always snap to a real data point.

## Structure

- `LabSpectrumManager.pyw` — main application (a single `LabSpectrumManager` class)
- `old version and side projects/` — earlier versions (v0-v2) and side projects
  (`scattering.pyw`, `spc_plotter.pyw`) kept as historical reference
- `test_sp_reader.py` — test for the native `.sp` parser (FTIR PerkinElmer)
- `tests/test_scatter_mie.py` — offset-free power-law fit and the vesicle Mie theory (Rayleigh limit, textbook
  solid-sphere check, panel and simulator)
- `report/size_from_turbidity_report.md` — report on size from UV-Vis turbidity checked against DLS and a latex standard
  (liposomes and latex, tables, figures in `report/figures/`); `report/make_figures.py` rebuilds the figures and prints the
  numbers from the example data (not in the repository)
- `tests/test_help.py` — the in-program guide: links, every main button and menu entry named, the window
- `tests/test_linear_baseline.py` — the drawn linear baseline: the line, and the panel driven with mouse events
- `tests/test_bmg_reader.py` — unit tests for the BMG plate-reader CSV reader (synthetic files;
  run with `python -m unittest discover -s tests -v`)

## References

The method (Mie theory of a bilayer sphere, specific turbidity and wavelength exponent, acceptance angle of the detector) follows:

- N. G. Khlebtsov, L. A. Kovler, S. V. Zagirova, B. N. Khlebtsov, V. A. Bogatyrev, *Spectroturbidimetry of liposome suspensions*, Colloid Journal 63(4), 491-498 (2001).
- D. H. Melik, H. S. Fogler, *Turbidimetric determination of particle size distributions of colloidal systems*, J. Colloid Interface Sci. 92(1), 161 (1983).
- C. Lo Pò et al., *Monte Carlo approach to the evaluation of nanoparticles size distribution from the analysis of UV-Vis-NIR spectra*, Micromachines 14, 2208 (2023), doi 10.3390/mi14122208.

What comes from them and what are our own assumptions (collection half-angle 10°, assumed and not determined by the measurements so far, shell parameters, multilamellar model, PEG film) is in section 9 of the [report](report/size_from_turbidity_report.md).

## License

[MIT](LICENSE)

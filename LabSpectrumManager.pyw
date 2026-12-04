import numpy as np
import matplotlib.pyplot as plt
import os
import sys
import struct
import re
import datetime
import pickle
import traceback
import tkinter as tk
from tkinter import filedialog, scrolledtext, messagebox, Listbox, ttk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
import pandas as pd

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAS_DND = True
except ImportError:
    HAS_DND = False

# ---- Version and update check (Help > Check for updates...) -----------------------------------------------------------
__version__ = "1.2.0"
GITHUB_REPO = "milanone/LabSpectrumManager"
PROGRAM_FILE = "LabSpectrumManager.pyw"


def parse_version(tag):
    """'v1.2.3' -> (1, 2, 3); anything that is not a number after the dots (a suffix such as '-rc1') is ignored."""
    nums = re.findall(r"\d+", str(tag).strip().lstrip("vV").split("-")[0])
    return tuple(int(n) for n in nums) or (0,)


def _github_get(url, timeout=10):
    """GET with a generic client name (no personal data goes out); returns the response bytes."""
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "LabSpectrumManager-update-check",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_latest_release(repo=GITHUB_REPO, timeout=10):
    """Latest published version of the repository: {'tag', 'notes', 'url'}, or None when nothing is published.
    Uses the latest GitHub release; with no release yet it falls back to the newest tag. Network errors propagate."""
    import json as _json
    import urllib.error
    try:
        d = _json.loads(_github_get(f"https://api.github.com/repos/{repo}/releases/latest", timeout))
        return {"tag": d["tag_name"], "notes": d.get("body") or "", "url": d.get("html_url") or f"https://github.com/{repo}"}
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    tags = _json.loads(_github_get(f"https://api.github.com/repos/{repo}/tags", timeout))
    if not tags:
        return None
    best = max(tags, key=lambda t: parse_version(t["name"]))
    return {"tag": best["name"], "notes": "", "url": f"https://github.com/{repo}/releases/tag/{best['name']}"}


def download_release(tag, folder, repo=GITHUB_REPO, timeout=30):
    """Download the program file of a tag into `folder` as LabSpectrumManager_<tag>.pyw. The running program is never
    touched, and an existing file is never overwritten (a counter is added). The text must compile and contain the
    program class, otherwise nothing is written. Returns the path."""
    data = _github_get(f"https://raw.githubusercontent.com/{repo}/{tag}/{PROGRAM_FILE}", timeout)
    text = data.decode("utf-8")
    compile(text, PROGRAM_FILE, "exec")
    if "class LabSpectrumManager" not in text:
        raise ValueError("the downloaded file is not the program")
    base = os.path.join(folder, f"LabSpectrumManager_{tag}")
    path, n = base + ".pyw", 1
    while os.path.exists(path):
        n += 1
        path = f"{base}_{n}.pyw"
    with open(path, "wb") as f:
        f.write(data)
    return path


# ---- PlotStyleKit bootstrap: the same text in every program (PlotStyleKit/README.md, 'Using it from a program') ----
import json
import os

PSK_MIN_API = 2
PSK_CONFIG = os.path.join(os.path.expanduser('~'), '.plotstylekit.json')


def _psk_config():
    try:
        with open(PSK_CONFIG, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _psk_save(**changes):
    cfg = _psk_config()
    cfg.update(changes)
    try:
        with open(PSK_CONFIG, 'w', encoding='utf-8') as f:
            json.dump(cfg, f)
    except OSError:
        pass


def _psk_try(folder, min_api):
    """(module, problem): problem is None when plotstylekit.py in `folder` loads and is recent enough."""
    import importlib.util as ilu
    path = os.path.join(folder, 'plotstylekit.py')
    if not os.path.isfile(path):
        return None, f"plotstylekit.py is not in {folder}"
    try:
        spec = ilu.spec_from_file_location('plotstylekit', path)
        mod = ilu.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as e:
        return None, f"plotstylekit.py in {folder} cannot be loaded: {e}"
    if getattr(mod, 'API', 0) < min_api:
        return None, (f"PlotStyleKit in {folder} is too old for this program (API {getattr(mod, 'API', '?')}, "
                      f"it needs {min_api}): update it")
    return mod, None


def _load_plotstylekit(min_api=PSK_MIN_API):
    """(module, problem): the first usable PlotStyleKit, or None and a sentence saying what was wrong."""
    here = os.path.dirname(os.path.abspath(__file__))
    folders = [here, os.environ.get('PLOTSTYLEKIT'), _psk_config().get('path'), os.path.join(here, '..', 'PlotStyleKit'),
               os.path.expanduser(os.path.join('~', 'progetti', 'PlotStyleKit'))]
    problem = "PlotStyleKit was not found (next to the program, PLOTSTYLEKIT, a folder you chose, ../PlotStyleKit)"
    for folder in filter(None, folders):
        if os.path.isfile(os.path.join(folder, 'plotstylekit.py')):
            mod, why = _psk_try(folder, min_api)
            if mod is not None:
                return mod, None
            problem = why
    return None, problem


def _ask_plotstylekit_folder(parent, problem, min_api=PSK_MIN_API):
    """The warning that asks for the folder of PlotStyleKit. Returns the module, or None if the user cancels
    (remembered: the program is not asked again) or closes the folder dialog (asked again next time)."""
    from tkinter import filedialog, messagebox
    while True:
        if not messagebox.askokcancel(
                "PlotStyleKit", problem + ".\n\nOK: choose the folder that contains plotstylekit.py.\n"
                "Cancel: use the program without it (plain matplotlib look, no Edit Figure). You will not be asked "
                "again; File > PlotStyleKit... lets you change your mind.", parent=parent):
            _psk_save(declined=True)
            return None
        folder = filedialog.askdirectory(parent=parent, title="Folder of PlotStyleKit (contains plotstylekit.py)")
        if not folder:
            return None
        mod, why = _psk_try(folder, min_api)
        if mod is not None:
            _psk_save(path=folder, declined=False)
            return mod
        problem = why


psk, PSK_PROBLEM = _load_plotstylekit()
if psk is not None:
    try:
        psk.setup()
    except Exception as e:
        psk, PSK_PROBLEM = None, f"PlotStyleKit failed to start: {e}"
# ---- end of the PlotStyleKit bootstrap ----


# Scattering model subtracted from a UV-Vis spectrum (wavelength in nm); the one place where it is written as text.
SCATTER_FORM = "A_corr(λ) = A(λ) − [ VS·(λ/1000)^(−P) − m·λ + Offset ]"


def scatter_equation(VS, P, M, OFF):
    """The fitted scattering term as text, with the optimised parameters in place of the symbols
    (signs folded into the operators, so negative values do not read '+ -0.02')."""
    def term(v, tail):
        return f" {'−' if v < 0 else '+'} {abs(v):.6g}{tail}"
    return (f"Scatter(λ) = {VS:.6g}·(λ/1000)^(−{P:.4g})"
            + term(-M, "·λ") + term(OFF, "") + "   (λ in nm)")


class ToolTip:
    """Small yellow help box shown after the pointer rests on a widget for `delay` ms; hidden on leave or click."""

    def __init__(self, widget, text, delay=500, wraplength=340):
        self.widget, self.text, self.delay, self.wraplength = widget, text, delay, wraplength
        self._after, self._tip = None, None
        widget.bind('<Enter>', self._schedule, add='+')
        widget.bind('<Leave>', self._hide, add='+')
        widget.bind('<ButtonPress>', self._hide, add='+')

    def _schedule(self, _event=None):
        self._hide()
        self._after = self.widget.after(self.delay, self._show)

    def _show(self):
        self._after = None
        if self._tip is not None or not self.text:
            return
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self._tip = tk.Toplevel(self.widget)
        self._tip.wm_overrideredirect(True)
        self._tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self._tip, text=self.text, justify=tk.LEFT, bg='#ffffe0', relief=tk.SOLID, borderwidth=1,
                 font=('Arial', 8), wraplength=self.wraplength).pack()

    def _hide(self, _event=None):
        if self._after is not None:
            self.widget.after_cancel(self._after)
            self._after = None
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None


# Help texts of the simulator fields (key -> text); the keys are those of the field table in open_simulator()
SIM_MODES = ("Lipid vesicles", "Solid spheres (latex)")
SIM_TIPS = {
    'mode': "Lipid vesicles: a thin lipid shell in water (the concentration is in mg/mL of lipid). Solid spheres: "
            "homogeneous particles such as a polystyrene latex size standard (the concentration is in % w/v of solids). "
            "The fields of the other type are greyed out.",
    'nsph': "Refractive index of the solid particles at 589 nm (polystyrene 1.592). The dispersion with wavelength is "
            "that of polystyrene, which is only an approximation for other materials.",
    'rho': "Density of the solid particles, g/mL (polystyrene latex 1.055). With the % w/v it gives the number of "
           "particles.",
    'c': "Concentration of the stock suspension: lipid vesicles, mg/mL (= g/L) of the total lipid, cholesterol and "
         "PEG-lipid included; solid spheres, % w/v of solids (4% w/v = 40 mg/mL).",
    'dil': "Dilution of the stock in the cuvette: 40 means 1 part of stock in 40 parts in total. 1 = measured undiluted.",
    'loss': "Percentage of the material lost during the preparation (extrusion, filtration, adsorption). It lowers the "
            "concentration in the cuvette and so the predicted amplitude.",
    'path': "Optical path of the cuvette in cm. The predicted absorbance is proportional to it.",
    'd': "Median outer diameter of the particle population, nm. 'Fit size' finds the value that agrees best with the "
         "measurement.",
    'sg': "Width σ of the log-normal size distribution: the spread of ln(diameter), about the relative standard "
          "deviation of the size (0.2 = 20%). It is related to the DLS polydispersity index by PDI ≈ σ² "
          "(σ 0.2 ≈ PDI 0.04, σ 0.3 ≈ PDI 0.09). A wider population smooths the oscillations of large particles.",
    'n': "Number of concentric bilayers of each vesicle. Extruded vesicles (11 passes) are unilamellar (1). The "
         "amplitude is roughly proportional to the number of lamellae at a given lipid concentration.",
    'acc': "Collection half-angle of the instrument: the light scattered forward inside this cone still reaches the "
           "detector, so it does not count as absorbance. It is not in the instrument specifications and is a "
           "property of the geometry; 10° is compatible with the samples measured so far but is not determined by "
           "them. It matters for particles larger than about 150 nm (it lowers their apparent P) and not for "
           "small ones.",
    't': "Thickness of the lipid (POPC) bilayer, nm, used as the scattering shell. In the simulator cholesterol "
         "thickens it (+0.4 nm per 10 mol%).",
    'dn': "Refractive index excess of the lipid shell over water (0.155 for egg lecithin, from the literature). Together with the "
          "thickness it sets the absolute amplitude, which goes roughly as (thickness × index excess)²: this is the "
          "main uncertainty of the absolute scale (a factor 2-3).",
    'rep': "Repeat distance of a multilamellar vesicle, nm: bilayer plus the water gap between two lamellae. Used only "
           "for more than one lamella.",
    'mw': "Molar mass of POPC, g/mol (760.08). With the other components it gives the mean molar mass of the mixture, "
          "i.e. the number of lipid molecules in the cuvette.",
    'area': "Area per POPC molecule in the bilayer, nm² (0.65). With the lipid concentration it gives the number of "
            "lipids per vesicle, so the number of vesicles. Cholesterol reduces it (below).",
    'k': "Amplitude factor multiplied by the theoretical spectrum. k = 1 is the pure prediction from the lipid "
         "concentration. The value that would make theory and measurement agree is shown under the plot: it absorbs "
         "the errors of the lipid amount (loss, concentration), of the shell (thickness × index) and of the number "
         "of lamellae. 'Fit size + amplitude' sets it. A k near 1 means that the absolute scale agrees.",
    'off': "Constant added to the theory (baseline or cuvette mismatch). 0 for a perfect blank.",
    'chol': "Cholesterol, mol% of all the lipid molecules. Condenses the bilayer: smaller area per molecule and a "
            "thicker bilayer (assumed -9% area and +0.4 nm per 10 mol%).",
    'peg': "PEG-lipid (for example DSPE-PEG2000), mol% of all the lipid molecules. Its polymer corona adds a thin "
           "film of PEG to the shell, which scatters a little.",
    'pegmw': "Molar mass of the PEG chain, g/mol (2000). It gives the volume of polymer per chain.",
    'peglmw': "Molar mass of the whole PEG-lipid, g/mol (2805.5 for DSPE-mPEG2000), used for the mean molar mass.",
    'pegl': "Number of leaflets that carry PEG: 2 when the PEG-lipid was mixed in before the film was made, 1 if it is "
            "only on the outer leaflet, 0 to ignore the PEG film.",
    'lo': "Shortest wavelength of the window used for the comparison, nm. Below about 350-400 nm lipids and other "
          "components may absorb, which the scattering model does not include.",
    'hi': "Longest wavelength of the window used for the comparison, nm.",
}
SIM_BUTTON_TIPS = {
    'fit': "Finds the diameter with the least rms residual, keeping every other field as typed, k included.",
    'fitk': "Finds the diameter and, for each diameter, the amplitude factor k that minimises the rms residual. The "
            "shape of the spectrum fixes the size; k then says how far the absolute scale is from the prediction.",
    'update': "Redraws with the current values (the plot also updates by itself after each edit).",
}


def fit_power_law(x, y, P=None, m=0.0, p_lo=1.0, p_hi=None, under=None):
    """Least-squares fit of y = VS*(x/1000)^-P - m*x with NO offset (plain, unconstrained).
    P=None optimises the exponent above p_lo (grid scan, VS and the slope are linear so they are solved exactly at
    each P). There is no upper limit by default: the scan starts at p_lo..5 and, when the best exponent is at its upper
    edge, goes on in steps of 5 until the optimum is inside (a safety stop at 200, far beyond any physical exponent);
    a number as p_hi restores a limit. m=None fits the slope too, a number keeps it fixed. Returns (VS, P, m, rms).
    under=(xc, yc) forces the trace to stay at or below the points yc at xc (also outside the fitted window): with no
    offset to lower, VS gives way (for a fixed slope VS = min(least-squares VS, min over the points of the value that
    touches the first one); a free slope is solved with SLSQP). Points of yc at or below zero are left out of the
    constraint (a trace with VS >= 0 cannot go under them; they would force VS = 0). The returned P (3 decimals), slope
    (8 decimals) and VS (6 significant digits, rounded down) are the rounded values and the constraint holds for them."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    if under is not None:
        xc, yc = np.asarray(under[0], float), np.asarray(under[1], float)
        keep = yc > 0                       # a trace with VS >= 0 cannot go under a point at or below zero: leave those out
        xc, yc = xc[keep], yc[keep]

    def solve(p):
        t = (x / 1000.0) ** -p
        if m is None:
            c, *_ = np.linalg.lstsq(np.column_stack([t, -x]), y, rcond=None)
            vs, mm = float(c[0]), float(c[1])
        else:
            vs, mm = float((t @ (y + m * x)) / (t @ t)), float(m)
        return vs, mm, float(np.sqrt(np.mean((y - (vs * t - mm * x)) ** 2)))

    def solve_under(p, mm_fixed):
        """Constrained VS (and slope when mm_fixed is None) at the exponent p."""
        t, tc = (x / 1000.0) ** -p, (xc / 1000.0) ** -p
        if mm_fixed is not None:
            vs = float((t @ (y + mm_fixed * x)) / (t @ t))
            vs = max(min(vs, float(np.min((yc + mm_fixed * xc) / tc)) if yc.size else vs), 0.0)
            return vs, float(mm_fixed), float(np.sqrt(np.mean((y - (vs * t - mm_fixed * x)) ** 2)))
        try:
            from scipy.optimize import minimize
        except ImportError:
            return solve_under(p, 0.0)
        A, Ac = np.column_stack([t, -x]), np.column_stack([tc, -xc])
        sc = np.maximum(np.abs(A).max(axis=0), 1e-300)
        As, Acs = A / sc, Ac / sc
        q0, *_ = np.linalg.lstsq(As, y, rcond=None)
        res = minimize(lambda q: float((As @ q - y) @ (As @ q - y)), q0, jac=lambda q: 2.0 * As.T @ (As @ q - y),
                       method='SLSQP', bounds=[(0.0, None), (None, None)],
                       constraints=[{'type': 'ineq', 'fun': lambda q: yc - Acs @ q, 'jac': lambda q: -Acs}],
                       options={'maxiter': 200, 'ftol': 1e-14})
        vs, mm = (res.x / sc) if np.all(np.isfinite(res.x)) else (0.0, 0.0)
        return float(vs), float(mm), float(np.sqrt(np.mean((y - (vs * t - mm * x)) ** 2)))

    def finish_under(p, mm):
        """Round P and the slope, then recompute VS under the constraint and round it down."""
        p = round(float(p), 3)
        mm = round(float(mm), 8)
        vs, _, r = solve_under(p, mm)
        vs = float(f"{vs * (1.0 - 2e-6):.6g}")
        t = (x / 1000.0) ** -p
        return vs, p, mm, float(np.sqrt(np.mean((y - (vs * t - mm * x)) ** 2)))

    if P is not None:
        if under is not None:
            return finish_under(P, m if m is not None else solve_under(float(P), None)[1])
        vs, mm, r = solve(float(P))
        return vs, float(P), mm, r
    hi = 5.0 if p_hi is None else float(p_hi)
    step = 0.025 if under is None else 0.05
    score = (lambda p: solve(p)[2]) if under is None else (lambda p: solve_under(p, m)[2])
    while True:
        grid = np.linspace(p_lo, hi, int(round((hi - p_lo) / step)) + 1)
        best = min(grid, key=score)
        if p_hi is not None or best < hi - 1e-9 or hi >= 200.0:
            break
        hi += 5.0                                      # the optimum is at the edge of the range: keep going
    fine = np.linspace(max(p_lo, best - step), best + step if p_hi is None else min(hi, best + step), 101)
    best = min(fine, key=score)
    if under is not None:
        return finish_under(best, solve_under(best, m)[1])
    vs, mm, r = solve(best)
    return vs, float(best), mm, r


# ---- Mie theory for a vesicle (thin lipid shell in water): the theoretical P(d) curve of the scattering panel ----
# Bohren & Huffman ch. 8 coefficients for a coated sphere; the core has the index of the medium. scipy.special is
# imported only here, so the rest of the program does not need it.
def _water_index(lam):
    return 1.3245 + 3.0e3 / np.asarray(lam, float) ** 2     # Cauchy fit: 1.333 at 589 nm, 1.343 at 400 nm


def _mie_coefs(lam, d, t, dn):
    from scipy.special import spherical_jn, spherical_yn

    def ric(n, z):
        j, yy = spherical_jn(n, z), spherical_yn(n, z)
        jp, yp = spherical_jn(n, z, derivative=True), spherical_yn(n, z, derivative=True)
        return z * j, j + z * jp, -z * yy, -(yy + z * yp)

    lam = np.asarray(lam, float)
    nm = _water_index(lam)
    k = 2 * np.pi * nm / lam
    b = d / 2.0
    a = max(b - t, 1e-6)
    m2 = (nm + dn) / nm
    x, y = k * a, k * b
    nmax = int(np.ceil(y.max() + 4 * y.max() ** (1 / 3) + 2))
    an, bn = [], []
    for n in range(1, nmax + 1):
        p1x, d1x, _, _ = ric(n, x)
        p2x, d2x, c2x, dc2x = ric(n, m2 * x)
        py, dpy, cy, dcy = ric(n, y)
        p2y, d2y, c2y, dc2y = ric(n, m2 * y)
        xi, dxi = py - 1j * cy, dpy - 1j * dcy
        An = (m2 * p2x * d1x - d2x * p1x) / (m2 * c2x * d1x - dc2x * p1x)
        Bn = (m2 * p1x * d2x - p2x * d1x) / (m2 * dc2x * p1x - d1x * c2x)
        an.append((py * (d2y - An * dc2y) - m2 * dpy * (p2y - An * c2y)) /
                  (xi * (d2y - An * dc2y) - m2 * dxi * (p2y - An * c2y)))
        bn.append((m2 * py * (d2y - Bn * dc2y) - dpy * (p2y - Bn * c2y)) /
                  (m2 * xi * (d2y - Bn * dc2y) - dxi * (p2y - Bn * c2y)))
    return np.array(an), np.array(bn), k


def vesicle_turbidity(lam, d, t=4.5, dn=0.155, acc_deg=10.0):
    """Cross-section (nm^2) of one vesicle (outer diameter d nm, shell t nm, index excess dn) as a spectrophotometer
    sees it: total scattering minus the light scattered inside the collection half-angle acc_deg, which still reaches
    the detector (0 = true extinction)."""
    an, bn, k = _mie_coefs(lam, d, t, dn)
    N = an.shape[0]
    n = np.arange(1, N + 1)[:, None]
    csca = 2 * np.pi / k ** 2 * np.sum((2 * n + 1) * (abs(an) ** 2 + abs(bn) ** 2), axis=0)
    if acc_deg <= 0:
        return csca
    th = np.linspace(0, np.radians(acc_deg), 200)
    mu = np.cos(th)
    pi_prev, pi_cur = np.zeros_like(mu), np.ones_like(mu)
    S1 = np.zeros((len(th), len(k)), complex)
    S2 = np.zeros_like(S1)
    for i in range(1, N + 1):
        if i > 1:
            pi_prev, pi_cur = pi_cur, ((2 * i - 1) / (i - 1)) * mu * pi_cur - (i / (i - 1)) * pi_prev
        tau = i * mu * pi_cur - (i + 1) * pi_prev
        w = (2 * i + 1) / (i * (i + 1))
        S1 += w * (np.outer(pi_cur, an[i - 1]) + np.outer(tau, bn[i - 1]))
        S2 += w * (np.outer(tau, an[i - 1]) + np.outer(pi_cur, bn[i - 1]))
    dC = (abs(S1) ** 2 + abs(S2) ** 2) / (2 * k ** 2)
    trapz = getattr(np, 'trapezoid', None) or np.trapz        # renamed in numpy 2
    return csca - 2 * np.pi * trapz(dC * np.sin(th)[:, None], th, axis=0)


def vesicle_population(lam, d_med, sigma, t=4.5, dn=0.155, acc_deg=10.0, nbin=11):
    """Number-weighted mean cross-section of a log-normal population (median d_med nm, shape sigma)."""
    if sigma <= 0:
        return vesicle_turbidity(lam, d_med, t, dn, acc_deg)
    z = np.linspace(-2.5, 2.5, nbin)
    w = np.exp(-z ** 2 / 2)
    w /= w.sum()
    return sum(wi * vesicle_turbidity(lam, d_med * np.exp(sigma * zi), min(t, d_med * np.exp(sigma * zi) / 2 - 1),
                                      dn, acc_deg) for zi, wi in zip(z, w))


def vesicle_P_curve(diameters, lam, sigma=0.2, t=4.5, dn=0.155, acc_deg=10.0):
    """Exponent P of the pure power law VS*(lam/1000)^-P (no offset, no slope) fitted on the theoretical spectrum of
    vesicles of each median diameter, over the wavelengths lam: the same fit that the panel makes on a measurement."""
    return np.array([fit_power_law(lam, vesicle_population(lam, d, sigma, t, dn, acc_deg), m=0.0)[1]
                     for d in diameters])


def vesicle_amplitude(lam, d, sigma, n=1, c_mg_ml=10.0, path_cm=1.0, t_bil=4.5, dn=0.155, rep=7.0, acc_deg=10.0,
                      mw=760.08, area=0.65, nbin=11):
    """Absorbance (as the spectrophotometer reads it) of a suspension of n-lamellar vesicles at the wavelengths lam,
    from the lipid concentration alone: vesicles per nm^3 = lipid molecules per nm^3 / lipids per vesicle, times the
    cross-section of one vesicle, times the path. Defaults: POPC (760.08 g/mol, 0.65 nm^2 per lipid), bilayer
    4.5 nm, index excess 0.155 (egg lecithin, Khlebtsov et al. 2001). A multilamellar vesicle is one shell of thickness n*rep-(rep-t_bil) (rep = bilayer +
    water repeat distance) whose index excess is averaged over the water gaps: dn*n*t_bil/thickness; its lipids are
    the sum over the n concentric bilayers. c_mg_ml is the lipid concentration IN THE CUVETTE (mg/mL = g/L)."""
    T = n * rep - (rep - t_bil)
    dne = dn * n * t_bil / T
    if sigma > 0:
        z = np.linspace(-2.5, 2.5, nbin)
        w = np.exp(-z ** 2 / 2)
        w /= w.sum()
        diam = d * np.exp(sigma * z)
    else:
        w, diam = np.array([1.0]), np.array([float(d)])
    lipids = sum(wi * sum(4 * np.pi * ((di / 2 - k * rep) ** 2 + (di / 2 - k * rep - t_bil) ** 2) / area
                          for k in range(n) if di / 2 - k * rep - t_bil > 0) for wi, di in zip(w, diam))
    rho = c_mg_ml / mw * 6.022e23 / 1e24                      # lipid molecules per nm^3
    C = vesicle_population(lam, d, sigma, T, dne, acc_deg, nbin)
    return path_cm * 1e7 / np.log(10) * rho / lipids * C


def _ps_dispersion(lam):
    """Wavelength dependence of the refractive index of polystyrene (Cauchy form, approximate coefficients, not verified
    against a reference): n(lam) = 1.5718 + 0.0084/lam^2 with lam in um. Only differences are used."""
    return 0.0084 / (np.asarray(lam, float) / 1000.0) ** 2


def solid_sphere_amplitude(lam, d, sigma, c_pct_wv=1.0, path_cm=1.0, n589=1.592, density=1.055, acc_deg=10.0,
                           nbin=11):
    """Absorbance (as the spectrophotometer reads it) of a suspension of solid spheres in water at the wavelengths lam,
    for example a polystyrene latex size standard: particles per cm^3 = mass concentration / (density x mean volume),
    times the cross-section of one sphere (Mie theory, same collection half-angle as the vesicles), times the path.
    d is the median diameter (nm) of a log-normal population of width sigma (about the CV of the size). c_pct_wv is the
    solids concentration IN THE CUVETTE in % w/v (g per 100 mL). The index of the particles is n589 at 589 nm with the
    dispersion of polystyrene (a different material gets the same dispersion shape: a simplification)."""
    lam = np.asarray(lam, float)
    dn = n589 + (_ps_dispersion(lam) - _ps_dispersion(589.0)) - _water_index(lam)       # index excess, per wavelength
    if sigma > 0:
        z = np.linspace(-2.5, 2.5, nbin)
        w = np.exp(-z ** 2 / 2)
        w /= w.sum()
        diam = d * np.exp(sigma * z)
    else:
        w, diam = np.array([1.0]), np.array([float(d)])
    volume = float(np.sum(w * np.pi / 6 * diam ** 3)) * 1e-21                           # cm^3, number-weighted mean
    n_per_cm3 = (c_pct_wv / 100.0) / density / volume
    # shell = infinity: vesicle_population() then limits it to each particle's own radius minus 1 nm (a negligible water
    # core). With the median radius, every sphere larger than the median would be hollow.
    C = vesicle_population(lam, d, sigma, np.inf, dn, acc_deg, nbin)                    # nm^2
    return n_per_cm3 * C * 1e-14 * path_cm / np.log(10)


def lipid_mixture(chol_pct=0.0, peg_pct=0.0, mw_popc=760.08, area_popc=0.65, t_popc=4.5, dn_popc=0.155,
                  mw_chol=386.65, mw_pegl=2805.5, peg_mw=2000.0, peg_leaflets=2):
    """Effective lipid, area and shell parameters of a POPC / cholesterol / PEG-lipid bilayer (mol%), for
    vesicle_amplitude(): mean molar mass, mean area per molecule, bilayer thickness and shell index excess.
    Assumptions (order-of-magnitude, not fitted): cholesterol condenses the bilayer, -9% of the area per molecule and
    +0.4 nm of thickness per 10 mol%; the bilayer index excess is not changed by cholesterol; the PEG chains (volume from
    the PEG mass at 1.2 g/cm^3, index excess 0.127 over water) are a thin film of polymer whose scattering adds to the
    shell, peg_leaflets leaflets of it (2 when the PEG-lipid was mixed in before the film was made). A corona a few nm
    thick is far thinner than the wavelength, so only its total polarisability matters, not its position or profile."""
    xc, xp = chol_pct / 100.0, peg_pct / 100.0
    if xc < 0 or xp < 0 or xc + xp > 1:
        raise ValueError("the mole fractions must be >= 0 and add up to at most 100%")
    mw = (1 - xc - xp) * mw_popc + xc * mw_chol + xp * mw_pegl
    area = area_popc * (1 - 0.9 * xc)
    t = t_popc + 4.0 * xc
    film = (peg_mw / 1.2 / 6.022e23 * 1e21) * xp / area            # nm of pure PEG per leaflet
    dn = dn_popc + peg_leaflets * film * 0.127 / t
    return {'mw': mw, 'area': area, 't': t, 'dn': dn, 'peg_film': film}


def linear_baseline(x, p1, p2):
    """Straight line through p1 = (x1, y1) and p2 = (x2, y2), evaluated on the whole of x
    (extrapolated beyond the two points). Returns (line, slope, intercept at x = 0)."""
    (x1, y1), (x2, y2) = p1, p2
    if x1 == x2:
        raise ValueError("The two points need different X values.")
    slope = (y2 - y1) / (x2 - x1)
    x = np.asarray(x, dtype=float)
    return y1 + slope * (x - x1), float(slope), float(y1 - slope * x1)


def linear_equation(slope, intercept):
    sign = '-' if intercept < 0 else '+'
    return f"baseline = {slope:.6g}·X {sign} {abs(intercept):.6g}"


# --- CSV with metadata, in the layout of the Cary exports ---------------------------------------------------
# Names row ("a,,b,,"), header row ("Wavelength (nm),Abs,..."), one X,Y pair of columns per spectrum, an empty
# line, then one block of metadata per spectrum that starts with the name written twice.

CARY_RECORD = 'Cary Record'          # info key: the acquisition block of a Cary file, kept line by line
CSV_SECTION = 'Lab Spectrum Manager :'
CSV_STATE = 'LSM state: '            # one JSON line per block: what is needed to load the entry back as it was


def time_header(text):
    """'Time (unit)' if the header of an X column names a time axis, else None."""
    found = re.match(r'\s*(?:time|tempo)\s*[(\[]\s*(min|sec|s|h)\s*[)\]]', str(text or ''), re.IGNORECASE)
    return f"Time ({found.group(1).lower()})" if found else None


def is_pair_header(line):
    """True for the header row of a table with one pair of columns (X, Y) per spectrum."""
    sep = ';' if ';' in line else ','
    cells = [c.strip() for c in line.split(sep)]
    while cells and not cells[-1]:
        cells.pop()
    if len(cells) < 2 or len(cells) % 2:
        return False
    return all(re.match(r'(wavelength|wavenumber|raman shift)\b', c, re.IGNORECASE) or time_header(c)
               for c in cells[::2])


def parse_cary_record(record):
    """Metadata of the acquisition block of a Cary export (the lines that follow the name of the spectrum)."""
    meta, log, in_log = {}, [], False
    labels = (('Collection Time', 'Date'), ('Operator Name', 'Operator'),
              ('Scan Software Version', 'Software Version'), ('Method Name', 'Method'),
              ('Date/Time stamp', 'Method Date'))
    for line in record:
        text = line.strip()
        if not text:
            continue
        found = next(((key, text[len(start):]) for start, key in labels if text.startswith(start)), None)
        if found:
            value = found[1].strip().lstrip(':').strip()
            if value:
                meta[found[0]] = value
            continue
        tag = re.match(r'<(.+?)>\s*[,;]\s*(.*)$', text)
        if tag:
            if tag.group(2).strip():
                meta.setdefault(tag.group(1), tag.group(2).strip())
            in_log = False
            continue
        if text.startswith('Method Log'):
            in_log = True
            continue
        if in_log:
            if not text.startswith(('Method Modifications', 'End Method Modifications')):
                log.append(text)
            continue
        pair = re.match(r'(\S.*?)\s{2,}(\S.*)$', text)
        if pair:
            meta.setdefault(pair.group(1), pair.group(2).strip())
    if log:
        meta['Method Log'] = '; '.join(log)
    return meta


def split_metadata_blocks(lines, names, sep):
    """The metadata block of each spectrum (its lines after the two that carry the name), or None.

    lines: what follows the data. With a single spectrum a tail in another form is taken whole."""
    starts, pos = [], 0
    for name in names:
        found = next((i for i in range(pos, len(lines) - 1)
                      if lines[i].strip().rstrip(sep) == name and lines[i + 1].strip() == name), None)
        starts.append(found)
        if found is not None:
            pos = found + 2
    blocks = []
    for k, start in enumerate(starts):
        if start is None:
            blocks.append(None)
            continue
        end = next((n for n in starts[k + 1:] if n is not None), len(lines))
        block = lines[start + 2:end]
        while block and not block[-1].strip():
            block.pop()
        blocks.append(block)
    if len(names) == 1 and blocks == [None]:
        tail = [ln for ln in lines if ln.strip()]
        blocks = [tail or None]
    return blocks


def csv_axis_headers(info):
    kind = info.get('Type')
    if kind == 'Kinetics':
        x = info.get('X Axis') or 'Time (min)'
    elif kind == 'Raman':
        x = 'Raman shift (cm-1)'
    elif kind == 'FTIR':
        x = 'Wavenumber (cm-1)'
    else:
        x = 'Wavelength (nm)'
    y = info.get('Y Axis') or ('Abs' if kind in ('UV-Vis', 'Kinetics', None) else 'Y')
    return x, str(y).replace(',', ' ').replace(';', ' ')


def write_spectra_csv(path, spectra):
    """Writes all the entries of `spectra` (name -> {'df', 'info', ...}) with data at full precision and, after
    the data, every metadata. The file is UTF-8 with a byte order mark and has CR LF line ends."""
    names = list(spectra)
    columns = []
    for name in names:
        series = spectra[name]['df'].iloc[:, 0].dropna()
        columns.append([(f"{float(x):.10g}", f"{float(y):.12g}")
                        for x, y in zip(series.index, series.to_numpy())])
    lines = [''.join(f"{name},," for name in names),
             ''.join(f"{x},{y}," for x, y in (csv_axis_headers(spectra[n]['info']) for n in names))]
    for row in range(max((len(c) for c in columns), default=0)):
        lines.append(''.join(f"{c[row][0]},{c[row][1]}," if row < len(c) else ",," for c in columns))
    lines.append('')

    def one_line(value):
        return ' '.join(str(value).split('\n'))

    for name in names:
        entry = spectra[name]
        info = entry['info']
        record = info.get(CARY_RECORD) or []
        recorded = parse_cary_record(record)
        lines += [f"{name},", name]
        lines += record
        lines.append(CSV_SECTION)
        lines += [f"{key:<33} {one_line(value)}" for key, value in info.items()
                  if key != CARY_RECORD and recorded.get(key) != value]
        if 'fit' in entry:
            lines += ['Fit Report :', f"Fitted on: {entry['fit']['source']}"]
            lines += [ln for ln in entry['fit']['report'].split('\n') if ln.strip()]
        state = {'name': name, 'info': {k: v for k, v in info.items() if k != CARY_RECORD}}
        state.update({k: entry[k] for k in ('fit', 'residual_of') if k in entry})
        lines += [CSV_STATE + json.dumps(state, ensure_ascii=False, default=str), '']
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        f.write('\r\n'.join(lines) + '\r\n')


def despike(x, y, window=11, threshold=5.0, lo=None, hi=None, whole_range=False, remove=False):
    """Removes spikes (or a whole disturbed interval) between lo and hi.

    Spikes are found with a Hampel filter: a point is flagged when it is farther from the running median of
    `window` points than `threshold` times the local noise (1.4826 x median absolute deviation, but never below
    the noise of the whole trace estimated from the point-to-point differences, so that quantised flat stretches
    do not flag everything). With whole_range every point of the interval is flagged. Flagged points are replaced
    by linear interpolation between the good ones, or dropped with remove=True.
    Returns (x_new, y_new, flagged mask of the input)."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    inside = np.ones(len(x), dtype=bool)
    if lo is not None:
        inside &= x >= lo
    if hi is not None:
        inside &= x <= hi
    if whole_range:
        flagged = inside.copy()
    else:
        window = max(3, int(window) | 1)
        window = min(window, len(y) if len(y) % 2 else len(y) - 1)
        if window < 3:
            return x.copy(), y.copy(), np.zeros(len(y), dtype=bool)
        half = window // 2
        padded = np.pad(y, half, mode='reflect', reflect_type='odd')
        views = np.lib.stride_tricks.sliding_window_view(padded, window)
        median = np.median(views, axis=1)
        mad = np.median(np.abs(views - median[:, None]), axis=1)
        floor = 1.4826 * float(np.median(np.abs(np.diff(y)))) / np.sqrt(2.0)
        if floor == 0:
            steps = np.abs(np.diff(y))
            floor = float(steps[steps > 0].min()) if np.any(steps > 0) else 0.0
        flagged = inside & (np.abs(y - median) > threshold * np.maximum(1.4826 * mad, floor))
    good = ~flagged
    if good.sum() < 2:
        raise ValueError("fewer than 2 points would be left")
    if remove:
        return x[good], y[good], flagged
    order = np.argsort(x[good])
    y_new = y.copy()
    y_new[flagged] = np.interp(x[flagged], x[good][order], y[good][order])
    return x.copy(), y_new, flagged


# Fit models. Each is linear in its amplitudes for given non-linear parameters, so only the latter are searched
# (a grid for the starting point, then least squares): no starting values have to be typed.
# 'basis' gives the columns of the design matrix; 'x0' says that x is counted from the start of the fit range.
def _exp(t, tau):
    return np.exp(-t / tau)


FIT_MODELS = {
    'Linear': dict(
        formula="y = a + b·x", linear=('a', 'b'), nonlinear=(),
        basis=lambda x, p: [np.ones_like(x), x]),
    'Polynomial, 2nd degree': dict(
        formula="y = a + b·x + c·x²", linear=('a', 'b', 'c'), nonlinear=(),
        basis=lambda x, p: [np.ones_like(x), x, x ** 2]),
    'Polynomial, 3rd degree': dict(
        formula="y = a + b·x + c·x² + d·x³", linear=('a', 'b', 'c', 'd'), nonlinear=(),
        basis=lambda x, p: [np.ones_like(x), x, x ** 2, x ** 3]),
    'Exponential': dict(
        formula="y = y0 + A·exp(-t/tau)", linear=('y0', 'A'), nonlinear=('tau',), x0=True,
        basis=lambda t, p: [np.ones_like(t), _exp(t, p[0])]),
    'Exponential + linear drift': dict(
        formula="y = y0 + A·exp(-t/tau) + m·t", linear=('y0', 'A', 'm'), nonlinear=('tau',), x0=True,
        basis=lambda t, p: [np.ones_like(t), _exp(t, p[0]), t]),
    'Double exponential': dict(
        formula="y = y0 + A1·exp(-t/tau1) + A2·exp(-t/tau2)", linear=('y0', 'A1', 'A2'),
        nonlinear=('tau1', 'tau2'), x0=True,
        basis=lambda t, p: [np.ones_like(t), _exp(t, p[0]), _exp(t, p[1])]),
    'Stretched exponential': dict(
        formula="y = y0 + A·exp(-(t/tau)^beta)", linear=('y0', 'A'), nonlinear=('tau', 'beta'), x0=True,
        basis=lambda t, p: [np.ones_like(t), np.exp(-(t / p[0]) ** p[1])]),
    'Second order': dict(
        formula="y = y0 + A/(1 + t/tau)", linear=('y0', 'A'), nonlinear=('tau',), x0=True,
        basis=lambda t, p: [np.ones_like(t), 1.0 / (1.0 + t / p[0])]),
    'Power law': dict(
        formula="y = a·x^b   (x > 0)", linear=('a',), nonlinear=('b',),
        basis=lambda x, p: [x ** p[0]]),
    'Gaussian + offset': dict(
        formula="y = y0 + A·exp(-(x-xc)²/(2·w²))", linear=('y0', 'A'), nonlinear=('xc', 'w'),
        basis=lambda x, p: [np.ones_like(x), np.exp(-0.5 * ((x - p[0]) / p[1]) ** 2)]),
    'Lorentzian + offset': dict(
        formula="y = y0 + A/(1 + ((x-xc)/w)²)   (w = half width)", linear=('y0', 'A'), nonlinear=('xc', 'w'),
        basis=lambda x, p: [np.ones_like(x), 1.0 / (1.0 + ((x - p[0]) / p[1]) ** 2)]),
    'Sigmoid (logistic)': dict(
        formula="y = y0 + A/(1 + exp(-(x-xc)/w))", linear=('y0', 'A'), nonlinear=('xc', 'w'),
        basis=lambda x, p: [np.ones_like(x), 0.5 * (1.0 + np.tanh(0.5 * (x - p[0]) / p[1]))]),
}


def _fit_search_space(name, x):
    """(grids, lower bounds, upper bounds) of the non-linear parameters for the data x."""
    lo, hi = float(x.min()), float(x.max())
    span = hi - lo
    step = span / max(len(x) - 1, 1)
    taus = np.geomspace(max(step, span / 1000), span * 10, 40)
    tau = (taus, step / 2, span * 100)
    centre = (np.linspace(lo, hi, 41), lo - span, hi + span)
    width = (np.geomspace(max(step, span / 500), span, 25), step / 4, span * 5)
    spaces = {
        'tau': tau, 'tau1': tau, 'tau2': tau, 'xc': centre, 'w': width,
        'beta': (np.linspace(0.2, 3.0, 15), 0.05, 5.0),
        'b': (np.linspace(-6.0, 6.0, 49), -30.0, 30.0),
    }
    chosen = [spaces[p] for p in FIT_MODELS[name]['nonlinear']]
    return [c[0] for c in chosen], [c[1] for c in chosen], [c[2] for c in chosen]


def fit_model(name, x, y):
    """Least-squares fit of FIT_MODELS[name]. Returns a dict with 'params' (list of (name, value, standard error)),
    'curve' (a function of x), 'r2', 'rms', 'n', 'x0' (origin of t, or None) and 'at_limit' (names of non-linear
    parameters stopped by their bounds). The non-linear models need scipy."""
    model = FIT_MODELS[name]
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    keep = np.isfinite(x) & np.isfinite(y)
    x, y = x[keep], y[keep]
    names = model['linear'] + model['nonlinear']
    if len(x) <= len(names):
        raise ValueError(f"at least {len(names) + 1} points are needed in the fit range")
    if name == 'Power law' and x.min() <= 0:
        raise ValueError("the power law needs X > 0 over the whole fit range")
    x0 = float(x.min()) if model.get('x0') else None
    u = x - x0 if x0 is not None else x

    def solve(p, at, values):
        with np.errstate(over='ignore', invalid='ignore', under='ignore'):
            basis = np.column_stack(model['basis'](at, p))
        if not np.all(np.isfinite(basis)):
            return None
        scale = np.linalg.norm(basis, axis=0)
        scale[scale == 0] = 1.0
        coef = np.linalg.lstsq(basis / scale, values, rcond=None)[0] / scale
        return coef, basis @ coef - values

    p = []
    at_limit = []
    if model['nonlinear']:
        from scipy.optimize import least_squares
        grids, lower, upper = _fit_search_space(name, u)
        sample = np.unique(np.linspace(0, len(u) - 1, min(len(u), 600)).astype(int))
        best = None
        for index in np.ndindex(*[len(g) for g in grids]):
            trial = [float(g[i]) for g, i in zip(grids, index)]
            if name == 'Double exponential' and trial[0] >= trial[1]:
                continue
            solved = solve(trial, u[sample], y[sample])
            if solved is None:
                continue
            cost = float(np.sum(solved[1] ** 2))
            if best is None or cost < best[0]:
                best = (cost, trial)
        if best is None:
            raise ValueError("no starting point found for this model")

        def residual(q):
            solved = solve(q, u, y)
            return solved[1] if solved is not None else np.full(len(u), 1e30)

        found = least_squares(residual, best[1], bounds=(lower, upper), x_scale=np.maximum(np.abs(best[1]), 1e-6),
                              ftol=1e-12, xtol=1e-12, gtol=1e-12, max_nfev=400)
        p = [float(v) for v in found.x]
        if name == 'Double exponential':
            p.sort()
        for pname, value, a, b in zip(model['nonlinear'], p, lower, upper):
            if value <= a + 1e-6 * abs(a) or value >= b - 1e-6 * abs(b):
                at_limit.append(pname)
    coef, res = solve(p, u, y)
    full = np.array(list(coef) + p, dtype=float)
    k = len(coef)

    def evaluate(theta, at):
        return np.column_stack(model['basis'](at, theta[k:])) @ theta[:k]

    # standard errors from the Jacobian of the whole model at the solution (columns normalised: amplitudes and
    # time constants differ by orders of magnitude)
    jac = np.empty((len(u), len(full)))
    jac[:, :k] = np.column_stack(model['basis'](u, p))
    for j in range(k, len(full)):
        h = 1e-6 * max(abs(full[j]), 1e-3)
        up, down = full.copy(), full.copy()
        up[j] += h
        down[j] -= h
        jac[:, j] = (evaluate(up, u) - evaluate(down, u)) / (2 * h)
    scale = np.linalg.norm(jac, axis=0)
    scale[scale == 0] = 1.0
    variance = float(res @ res) / (len(u) - len(full))
    cov = np.linalg.pinv((jac / scale).T @ (jac / scale)) / np.outer(scale, scale) * variance
    errors = np.sqrt(np.clip(np.diag(cov), 0, None))
    total = float(np.sum((y - y.mean()) ** 2))

    def curve(at):
        at = np.asarray(at, dtype=float)
        return evaluate(full, at - x0 if x0 is not None else at)

    return {'model': name, 'formula': model['formula'], 'x0': x0, 'n': len(u), 'curve': curve, 'at_limit': at_limit,
            'params': [(pname, float(v), float(e)) for pname, v, e in zip(names, full, errors)],
            'r2': 1.0 - float(res @ res) / total if total > 0 else float('nan'),
            'rms': float(np.sqrt(np.mean(res ** 2)))}


def fit_report(result, lo, hi):
    """The result of fit_model() as text."""
    lines = [f"Model: {result['model']}", result['formula'], f"Range: {lo:.6g} to {hi:.6g}  ({result['n']} points)"]
    if result['x0'] is not None:
        lines.append(f"t = X - {result['x0']:.6g}")
    for name, value, error in result['params']:
        lines.append(f"{name:<5} = {value:.6g} ± {error:.2g}")
    for name, value, error in result['params']:
        if name.startswith('tau') and result['model'] in ('Exponential', 'Exponential + linear drift',
                                                         'Double exponential'):
            number = name[3:]
            lines.append(f"k{number:<4} = {1 / value:.6g} ± {error / value ** 2:.2g}")
            lines.append(f"t1/2{f' ({number})' if number else ''} = {value * np.log(2):.6g}")
    lines.append(f"R² = {result['r2']:.6f}   rms = {result['rms']:.4g}")
    if result['at_limit']:
        lines.append(f"Warning: {', '.join(result['at_limit'])} at the search limit; not determined by these data.")
    return '\n'.join(lines)


class RangeCursors:
    """From/To boxes and two draggable vertical lines selecting an interval of a trace. Limits fall on real data
    points. on_change(final) is called while dragging (final False) and when a limit is settled (final True).
    The lines can be dragged while the zoom or pan tool of the toolbar is active: a press on a line takes the mouse
    from the tool, a press anywhere else zooms or pans as usual."""

    def __init__(self, app, frame, on_change, bg='#f0f4f7'):
        self.app, self.on_change = app, on_change
        row = tk.Frame(frame, bg=bg)
        row.pack(padx=10, pady=(4, 0))
        self.entries = []
        for text in ('From', 'To'):
            tk.Label(row, text=text, bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
            entry = tk.Entry(row, width=10, font=('Consolas', 9), justify='center')
            entry.pack(side=tk.LEFT, padx=(4, 12))
            entry.bind('<Return>', self.commit)
            entry.bind('<FocusOut>', self.commit)
            self.entries.append(entry)
        tk.Button(frame, text="Bring cursors into view", font=('Arial', 8),
                  command=self.into_view).pack(pady=(4, 0))
        self.x = None
        self.lines = []
        self.cids = []
        self.drag = None
        self.shown = ['', '']

    def attach(self, x):
        self.x = np.unique(np.asarray(x, dtype=float))
        ax, canvas = self.app.ax, self.app.canvas
        self.lines = [ax.axvline(v, color='purple', ls='--', lw=1.5, alpha=0.8, label='_range')
                      for v in (self.x[0], self.x[-1])]
        self.cids = [canvas.mpl_connect('button_press_event', self.press),
                     canvas.mpl_connect('motion_notify_event', self.move),
                     canvas.mpl_connect('button_release_event', self.release)]
        self.write()

    def detach(self):
        for cid in self.cids:
            self.app.canvas.mpl_disconnect(cid)
        self.cids, self.lines, self.x, self.drag = [], [], None, None

    def limits(self):
        a, b = (float(line.get_xdata()[0]) for line in self.lines)
        return min(a, b), max(a, b)

    def snap(self, value):
        return float(self.x[np.argmin(np.abs(self.x - value))])

    def set(self, lo, hi):
        lo, hi = self.snap(min(lo, hi)), self.snap(max(lo, hi))
        if lo == hi:
            i = int(np.searchsorted(self.x, lo))
            lo, hi = (lo, float(self.x[i + 1])) if i < len(self.x) - 1 else (float(self.x[i - 1]), hi)
        for line, value in zip(self.lines, (lo, hi)):
            line.set_xdata([value, value])
        self.write()

    def write(self):
        for i, (entry, value) in enumerate(zip(self.entries, self.limits())):
            self.shown[i] = f"{value:.6g}"
            entry.delete(0, tk.END)
            entry.insert(0, self.shown[i])

    def commit(self, event=None):
        if self.x is None:
            return
        texts = [e.get().strip() for e in self.entries]
        if texts == self.shown:
            return
        try:
            # an untouched box keeps the exact value, not its rounded display
            values = [old if t == s else float(t) for t, s, old in zip(texts, self.shown, self.limits())]
        except ValueError:
            self.write()
            return
        self.set(*values)
        self.on_change(True)

    def into_view(self):
        """Puts the two lines inside the visible part of the trace (10 % in from each side)."""
        if self.x is None:
            return
        a, b = sorted(self.app.ax.get_xlim())
        a, b = max(a, float(self.x[0])), min(b, float(self.x[-1]))
        if b <= a:
            return
        self.set(a + 0.1 * (b - a), b - 0.1 * (b - a))
        self.on_change(True)

    def _take_mouse_from_toolbar(self):
        """The toolbar sees the press first and has already started a zoom box or a pan: cancel it.
        Uses private attributes of matplotlib's NavigationToolbar2 (checked with 3.11)."""
        toolbar, canvas = self.app.toolbar, self.app.canvas
        zoom = getattr(toolbar, '_zoom_info', None)
        if zoom is not None:
            canvas.mpl_disconnect(zoom.cid)
            toolbar.remove_rubberband()
            toolbar._zoom_info = None
        pan = getattr(toolbar, '_pan_info', None)
        if pan is not None:
            canvas.mpl_disconnect(pan.cid)
            for ax in pan.axes:
                ax.end_pan()
            toolbar._id_drag = canvas.mpl_connect('motion_notify_event', toolbar.mouse_move)
            toolbar._pan_info = None

    def press(self, event):
        if event.inaxes != self.app.ax or event.button != 1:
            return
        distance = [abs(event.x - self.app.ax.transData.transform((line.get_xdata()[0], 0))[0])
                    for line in self.lines]
        nearest = int(np.argmin(distance))
        if distance[nearest] < 8:
            self.drag = nearest
            self._take_mouse_from_toolbar()

    def move(self, event):
        if self.drag is None or event.inaxes != self.app.ax or event.xdata is None:
            return
        value = self.snap(event.xdata)
        other = float(self.lines[1 - self.drag].get_xdata()[0])
        if (self.drag == 0 and value >= other) or (self.drag == 1 and value <= other):
            return
        self.lines[self.drag].set_xdata([value, value])
        self.write()
        self.on_change(False)

    def release(self, event):
        if self.drag is not None:
            self.drag = None
            self.on_change(True)


# ---- Help > Program guide ---------------------------------------------------------------------------------------------
# The guide lives inside this file because an update downloads this file alone. Markup: "# anchor | Title" starts a
# section (listed in the contents), "## Title" a subsection, "- " a list item, "> " a boxed note, "| a | b |" table rows
# (the first one is the header); inline **bold**, `code` and [text](#anchor). It describes the program as it is: change
# it together with the behaviour (tests/test_help.py checks the links and that every button and menu entry is named).
HELP_TEXT = """
# start | Overview

LabSpectrumManager loads, overlays and processes UV-Vis, FTIR, fluorescence and Raman spectra. Every processing tool stores its result as a new spectrum and leaves the source spectrum unchanged.

- [Opening spectra](#open)
- [The main window](#window)
- [The list of spectra](#list)
- [Processing tools](#tools)
- [Saving, exporting and figures](#save)
- [Updates and installation](#updates)

## A typical session

- Open one or more files (`File > Open Files`, or drag them onto the window).
- Select a spectrum in the list on the right.
- Press the button of a tool, adjust it while watching the preview, then press **Apply** (or **Cancel**).
- Save the work with `File > Save Session...`, or export the values with `File > Export CSV`.

# open | Opening spectra

Files are opened with `File > Open Files (.dsp, .dsw, .dti, .sp, .spc, .vspd, .csv, .txt)`, by dragging them onto the window (this needs the package `tkinterdnd2`), or by giving them on the command line. A saved session (`.lsmsession`) can be opened in the same ways as well as with `File > Open Session...`; it replaces what is loaded.

| Extension | Content | Notes |
| `.dsp` | UV-Vis | binary file |
| `.dsw` | UV-Vis, Varian/Agilent Cary WinUV | only the first trace of the file is read |
| `.dti` | kinetics, Thermo GENESYS 180 | absorbance against time, see below |
| `.sp` | FTIR, PerkinElmer | binary file |
| `.spc` | Fluorescence, Shimadzu RF-5301 | |
| `.spc` | UV-Vis, Shimadzu UV-1900 (UVProbe) | read as absorbance |
| `.vspd` | UV-Vis, Shimadzu LabSolutions UV-Vis | read as absorbance |
| `.csv` | UV-Vis or FTIR | see below |
| `.txt` | any, from the header | text table of numbers, see below |

> For `.dsp`, `.dsw`, `.dti`, `.sp`, `.spc` and `.vspd` files the spectrum takes the name of the file: opening a second file with the same name replaces the first spectrum.

## Kinetics (.dti)

A `.dti` file of the GENESYS 180 (VISIONlite Rate) holds the absorbance at one wavelength against time. It is loaded with the type Kinetics: the X axis is the time, and the wavelength, the date, the interval and the log of the run are listed in the metadata. The file stores no time for the single points: they are the nominal times, evenly spaced from the start to the end of the run. A message in `Instrument log` saying that the interval could not be kept is a reason to check the time scale. Kinetic traces and spectra are best not loaded together, since they share the X axis. A CSV or text file whose X column is headed `Time (min)` (also sec, s, h), such as an export of kinetic traces, is loaded as kinetics; the other metadata of the original run are not in the file (save a session to keep them).

## CSV files

In a plain CSV file (comma separated) the first column is X and every other column is a spectrum. The file is taken as FTIR when the largest X value is above 2000, otherwise as UV-Vis.

CSV exports of the Cary software, with one pair of columns for each spectrum followed by the metadata, are recognised too: the acquisition parameters, the method and its log are listed in the metadata panel and are written again by `File > Export CSV`. A Cary "Scan Analysis Report" holds only parameters and contains no spectrum to load.

Values of Cary files (`.csv` exports and `.dsw`) and of the files written by this program are loaded with all their digits; values of plain CSV files are rounded to 4 significant digits.

## Text tables (.txt)

A text file with X in the first column and one spectrum for each further column, such as the spectra of PhotochemCAD (`Wavelength (nm)`, tab, name of the spectrum) or a table saved from a spreadsheet. Columns may be separated by tabs, semicolons (with decimal comma), commas or spaces. Lines before the numbers are comments and the last of them is the header: its first cell describes X, the others name the spectra (a spectrum without a name takes the name of the file). The type follows from the header of X: nm gives UV-Vis, cm-1 or wavenumber gives FTIR, Raman or fluorescence words give those types; without a clue, an X above 2000 is taken as FTIR. Values are rounded to 4 significant digits, as for plain CSV files. Spectra normalised to a maximum of 1, as those of PhotochemCAD, are loaded as they are.

## BMG plate-reader CSV

An export of absorbance spectra from a BMG microplate reader gives one spectrum for each well, named `<file>_<well>`. When a raw export contains wells marked `Blank`, the program asks whether to subtract the mean of all the blank wells from the samples. An export that is already blank-corrected is loaded as it is.

## Pasting from the clipboard

Two columns of numbers (X and Y), copied for example from a spreadsheet, become a new spectrum: click on the graph and press `Ctrl+V`, or right-click on the graph and choose **Paste from clipboard**. Columns may be separated by tabs, semicolons (with decimal comma), spaces or commas. A header line gives the name of the spectrum and helps to recognise its type; when the type is not clear the program asks for it (UV-Vis, FTIR or Raman). Pasting is not available while a tool panel is open.

# window | The main window

The window has three parts: the data table on the left, the graph in the centre, and on the right the list of spectra, the tool buttons and the metadata. The borders between them can be dragged. The right part scrolls when it is taller than the window.

## Data table

One column for X and one for each spectrum; a cell is empty where a spectrum has no point at that X. Column borders can be dragged. Rows are selected with a click (`Shift` or `Ctrl` to extend, `Ctrl+A` for all) and copied with `Ctrl+C`, header included, ready to paste into a spreadsheet. The right-click menu offers the same commands.

## Graph

The toolbar above the graph returns to the first view (house), goes back and forward between views, pans, zooms on a rectangle, adjusts the margins and saves the image.

Moving the pointer over the graph shows a vertical cursor with X and the value of each visible spectrum at the nearest point. The box places itself away from the curves and can be dragged elsewhere. The cursor is off while a tool panel is open. The spectra selected in the list are drawn thicker.

## Metadata

Below the tool buttons: the information read from each file and, for calculated spectra, the operation, the source spectrum and the parameters used.

# list | The list of spectra

A click selects a spectrum and a second click deselects it; several spectra can be selected at the same time. With only one spectrum loaded, it is selected automatically.

- **Remove Selected** removes the selected spectra; **Clear All** removes everything.
- **Hide Selected** and **Show Selected** take spectra off the graph and the cursor without removing them. A hidden spectrum is greyed in the list and stays in the data table and in the exported CSV.

The right-click menu of the list also offers:

- **Copy X,Y values to clipboard**.
- **Copy for Origin**: tab-separated values with the Long Name, Units and Comments rows, for one or several spectra.
- **Rename...** (one spectrum).
- **Move up**, **Move down**, **Move to top**, **Move to bottom**: the order of the list is the order of the graph colours and of the exported columns.

# tools | Processing tools

A tool works on the spectrum or spectra selected in the list. Its panel appears below the buttons and the graph shows the preview. **Apply** stores the result as a new spectrum; **Cancel** discards it.

Only one tool panel can be open at a time: close it with **Apply** or **Cancel** before opening another one. Removing, renaming and moving spectra also require the panel to be closed. The [Spectrum Simulator](#simulator) has a window of its own and is always available.

| Button | Spectra to select | Result |
| [Average Selected](#average) | two or more of the same type | `avg(...)` |
| [Scaled Subtraction](#subtraction) | two of the same type | `<A>_minus_<k>x<B>` |
| [Scattering Correction](#scattering) | one, not FTIR | `<name>_corr` |
| [Normalize](#normalize) | one or more of the same type | `<name>_norm<X>` |
| [Baseline (FTIR)](#baseline) | one FTIR spectrum | `<name>_blc` |
| [Adaptive Baseline](#adaptive) | one | `<name>_abl` |
| [Linear Baseline](#linear) | one | `<name>_linbl` |
| [Smoothing](#smooth) | one | `<name>_smooth` |
| [Derivative](#derivative) | one | `<name>_d1` or `<name>_d2` |
| [Shift / Scale](#shift) | one or more of the same type | `<name>_ss` |
| [Deconvolution](#deconvolution) | one | `<name>_fit`, `<name>_L1`, ... |
| [Trim](#trim) | one | `<name>_trim` |
| [Spectrum Simulator](#simulator) | one UV-Vis spectrum | no new spectrum |
| [Append Kinetics](#append) | two or more kinetic runs | `<first>_app` |
| [Despike](#despike) | one | `<name>_despike` |
| [Curve Fit](#curvefit) | one | `<name>_fit`, `<name>_res` |

Numbers typed in the boxes are written with a decimal point.

# append | Append Kinetics

Joins kinetic runs into one trace, for example a measurement that was stopped and started again. The runs are put in the order of their start dates and each one is placed at its true distance in time from the first, so the pause between two runs remains in the time axis (the graph draws a straight segment across it). Without usable dates, or if the dates would make two runs overlap, a run is placed one interval after the end of the previous one, in the order of the list. Absorbance values are not shifted. The runs must have the same wavelength, time unit and ordinate. The result is a new trace named after the first run with the ending `_app`; `Junctions` in the metadata lists where each further run starts, the length of the pause and how it was placed. The original runs are kept and can be hidden.

# despike | Despike

Removes spikes or a disturbed stretch, such as the jumps recorded while a cuvette is handled during a kinetic run. Only the interval between the two vertical lines is treated; they are dragged on the graph or typed in `From` and `To`. The points that will be treated are marked in red. The lines can also be dragged while the zoom or pan tool is active: a press on a line moves it, a press elsewhere zooms or pans. If the graph is zoomed when the tool is opened, the view is kept and the lines are placed inside it; `Bring cursors into view` does the same after a later zoom. **Apply** and **Cancel** keep the zoom too. The same holds for [Curve Fit](#curvefit).

- `Detect spikes`: a point is treated when it is farther from the running median of `Window` points than `Threshold` times the noise. The window must be more than twice as wide as the widest spike. A lower threshold treats more points; sharp true peaks can be taken for spikes.
- `Whole interval`: every point between the lines is treated. This is the way to cut out a long disturbance.

The treated points are replaced by a straight line between the good neighbours, or removed with `Remove the points`. A change of level that stays after a disturbance is not corrected. The result is a new trace `<name>_despike`; the original is kept.

# curvefit | Curve Fit

Fits a function to the interval between the two vertical lines. The fit is repeated when a line is released, a value is confirmed or another model is chosen; no starting values are needed.

| Model | Function |
| Linear | y = a + b·x |
| Polynomial, 2nd and 3rd degree | y = a + b·x + c·x² (+ d·x³) |
| Exponential | y = y0 + A·exp(-t/tau) |
| Exponential + linear drift | y = y0 + A·exp(-t/tau) + m·t |
| Double exponential | y = y0 + A1·exp(-t/tau1) + A2·exp(-t/tau2) |
| Stretched exponential | y = y0 + A·exp(-(t/tau)^beta) |
| Second order | y = y0 + A/(1 + t/tau) |
| Power law | y = a·x^b, X above zero |
| Gaussian + offset | y = y0 + A·exp(-(x-xc)²/(2·w²)) |
| Lorentzian + offset | y = y0 + A/(1 + ((x-xc)/w)²), w = half width at half height |
| Sigmoid (logistic) | y = y0 + A/(1 + exp(-(x-xc)/w)) |

In the exponential and second order models `t` is counted from the first point of the interval, so `A` is the amplitude there. For the exponential models the rate constants `k = 1/tau` and the half-lives are listed too; in the second order model `tau` is the half-life of the amplitude A. The values after ± are standard errors from the least-squares fit, which assume independent noise and a correct model: they are usually smaller than the true uncertainty. A warning says when a parameter stopped at the limit of the search, which means that the interval does not determine it. Non-linear models need `scipy`.

**Apply** stores the fitted curve over the interval as `<name>_fit`, with the parameters in the metadata, and optionally the residuals as `<name>_res`. `Copy results` puts the text of the results on the clipboard.

A fitted curve is not a measurement: it is drawn dashed and its name is written in red in the list. A click on its name, or on the curve in the graph, shows the function and the parameters in the metadata panel. To resume it, select it and press `Curve Fit`, or double-click its name: the tool opens on the trace that was fitted, with the same model and interval; **Apply** rewrites that fit (and its residuals), `Apply as a new fit` keeps the old one and adds another. Opening the tool on a trace that already has a fit starts from the model and interval of the last one. Fits are kept in saved sessions.

# average | Average Selected

Point-by-point mean of the selected spectra, calculated at once without a panel. No interpolation is made: where the X values differ, the mean at each X uses only the spectra that have a point there. Spectra with different X steps should therefore not be averaged.

# subtraction | Scaled Subtraction

Calculates `Result = A − k × B`, for example to remove a solvent or blank contribution. A is the selected spectrum that comes first in the list; **Swap A ↔ B** exchanges the two.

- The slider sets k from -5 to 5; the left and right arrow keys change it by 0.001.
- **Ref** draws another loaded spectrum as a dotted reference.
- The values of B are taken at the X values of A without interpolation, so the two spectra need the same X points.

# scattering | Scattering Correction

Estimates the light scattered by suspended particles and subtracts it:

`{SCATTER_FORM}`

| Parameter | Meaning |
| **VS** | value of the power-law term at 1000 nm |
| **P** | exponent: 4 for particles much smaller than the wavelength (Rayleigh), lower for larger particles (Mie) |
| **Slope (m)** | linear term for a residual drift of the baseline |
| **Offset** | constant term |

Each parameter has a slider and a box; the buttons 1, 2, 3, 4 set P. The equation with the current values is shown in the panel and **Copy equation** copies it. The two vertical lines on the graph limit the fit window (by default the whole spectrum).

**Auto (fit window)** fits the parameters in the window, keeping the scattering curve at or below the spectrum. A parameter is held at its value by **fix slope** (set by default) or **fix P**.

- **fix offset = 0** fits the pure power law by plain least squares, which is the appropriate model for particles that do not absorb, such as liposomes.
- **keep under data** (with the offset fixed) keeps the curve below the experimental points also in that case; points at or below zero are left out of this condition.

The constrained fit uses `scipy`; without it a simpler least-squares solution is used. The parameters and the equation are stored in the metadata of the result.

The exponent P changes with the particle size only up to about 130 nm for unilamellar vesicles. To estimate the size of larger particles use the [Spectrum Simulator](#simulator).

# normalize | Normalize

Divides each selected spectrum by its own value at the X typed in **λ norm** (nearest data point), so that it equals 1 there. A spectrum whose value at that point is zero is skipped. The preview shows the originals dashed and the normalised curves.

# baseline | Baseline (FTIR)

A baseline defined by two anchor points, for FTIR spectra. The two vertical lines are dragged on the graph, or their positions are typed in **Anchor 1** and **Anchor 2**. The baseline joins the points of the spectrum under the two lines and stays constant beyond each of them. For a linear drift that continues over the whole range use [Linear Baseline](#linear).

# adaptive | Adaptive Baseline

An automatic lower envelope of the spectrum. The slider goes from a flat line at the minimum of the spectrum (left) to a baseline that closely follows the signal (right). The preview shows the spectrum and the baseline; the corrected spectrum appears after **Apply**.

# linear | Linear Baseline

A straight line drawn on the graph and subtracted over the whole spectrum, typically to correct a linear drift.

- Drag across the graph to draw a new line, or drag one of its two ends to adjust it.
- The values can be typed in the X and Y boxes of **Point 1** and **Point 2**.
- X moves to the nearest data point. Y is free: the ends need not lie on the spectrum.
- The line is extended beyond the two points. The graph shows the spectrum, the line and the corrected trace.

While the zoom or pan tool of the toolbar is active the mouse acts on the view; switch the tool off to edit the line in the zoomed view. The two points, slope and intercept are stored in the metadata.

# smooth | Smoothing

The slider **Amount** sets the smoothing, from none to a window of about 10% of the points.

- **Moving avg**: repeated moving average.
- **Sav-Golay**: Savitzky-Golay filter (local polynomial fit of order 2, 3 or 4), which preserves peak height and shape better.

# derivative | Derivative

First or second derivative (**Order**) from a Savitzky-Golay local polynomial fit, expressed per unit of X. **Smooth** sets the window: a small window gives a noisy derivative. The polynomial order is chosen with **Poly**. The calculation assumes evenly spaced X values.

# shift | Shift / Scale

Calculates `Y_new = Y × Factor + Offset` for all the selected spectra; the multiplication comes first, so the offset is in the final units. The other visible spectra of the same type stay on the graph as a reference.

# deconvolution | Deconvolution

Fits a sum of peaks plus a constant offset. The fit needs `scipy`.

- With **Add/remove peaks** ticked, a left click on the graph adds a peak and a right click removes the nearest one.
- The fit range is set by dragging the two vertical lines or with **From** and **To**.
- **Profile** chooses Lorentzian, Gaussian or pseudo-Voigt peaks.
- **Fit** optimises position, width, height and offset. **Clear peaks** starts again.
- The box lists centre, width at half height (FWHM), height, area and R². **Copy results** copies it.

> Peaks and offset are constrained to be positive or zero. A spectrum with negative values or a sloping background needs a baseline correction first.

**Apply** stores the total fit and one spectrum for each peak. A fit that has not been applied yet can be saved with `File > Save Session...` and resumed later.

# trim | Trim

Keeps a part of a spectrum. Drag the two vertical lines or type the limits in **From** and **To**; the limits always fall on data points.

# simulator | Spectrum Simulator

The simulator answers the question: what spectrum would a suspension of particles of a given size, composition and concentration give in this spectrophotometer? The theoretical spectrum is calculated with Mie theory and overlaid on the measured one in **absolute scale**, without any free multiplier unless one is asked for. From the comparison a particle size is obtained, and the concentration, the structure of the vesicles or the assumptions can be checked.

It applies to UV-Vis spectra of particles that scatter light without absorbing it in the chosen wavelength window: lipid vesicles (liposomes) and solid spheres such as polystyrene latex size standards. It needs `scipy`.

- [The fields](#simfields)
- [The physical model](#simmodel)
- [Reading the results and accuracy](#simresults)

## What is needed before starting

- A spectrum measured against the solvent as blank, with no multiple scattering: an absorbance of about 0.1 to 0.5 at 500 nm is a suitable range.
- The **concentration** of the stock and the dilution in the cuvette. Without them only the shape of the spectrum carries information.
- The optical path of the cuvette.
- For vesicles, the lipid composition; for a latex standard, the certificate of the lot (diameter, solids content, index, density). The nominal size printed on a product may differ from the certified one.

## Procedure

- Select one spectrum in the list and press **Spectrum Simulator**. A separate window opens; the main window stays usable.
- Choose the **Sample type**.
- Enter concentration, dilution, loss and path.
- For vesicles, enter the number of lamellae and the composition.
- Restrict **λ from** and **λ to** to a window without absorption bands: below about 350-400 nm lipids and other components may absorb. At opening the window covers the whole spectrum.
- Press **Fit size** to find the diameter predicted by the concentration entered, or **Fit size + amplitude** to let the amplitude factor k vary too.
- Read the diameter, k, the residual (rms) and the shape of the difference curve, as explained in [Reading the results and accuracy](#simresults).

## The window

At the top are the fields, which are saved nowhere and start from their default values each time the window opens. The plot updates by itself about half a second after a field is edited. If a field holds a value that makes no physical sense (or no number), the plot is not updated. Resting the pointer on a field or button shows its explanation.

| Button | What it does |
| **Fit size** | tries diameters from 30 to 900 nm and keeps the one with the smallest residual, all the other fields (k included) staying as typed |
| **Fit size + amplitude** | the same, calculating for every diameter also the factor k that gives the smallest residual; writes both |
| **Update** | recalculates with the current values |

The width σ, the number of lamellae and the offset are never fitted: they are changed by hand. A fitted diameter close to 30 or 900 nm means that the best value lies outside the range searched.

The upper graph shows the measured spectrum and the theory, the lower graph their difference (measured minus theory). The text underneath repeats the conditions of the calculation, the values of the mixture when cholesterol or PEG-lipid are present, the rms residual and the factor k that would minimise it. The toolbar zooms the graphs and saves them as an image. The simulator creates no new spectrum and writes nothing in the metadata: results to be kept must be noted or saved as an image.

# simfields | Simulator: the fields

## Sample and concentration

| Field | Meaning | Default |
| **Sample type** | Lipid vesicles, or Solid spheres (latex). Changing it greys out the fields of the other type and sets usual values of concentration and width (10 mg/mL and 0.2 for vesicles, 4 % and 0.05 for spheres) | Lipid vesicles |
| **Lipid stock (mg/mL)** | total lipid of the stock suspension, cholesterol and PEG-lipid included | 10 |
| **Solids stock (% w/v)** | the same field for solid spheres: grams of particles per 100 mL of stock | 4 |
| **Dilution (1:x)** | total dilution in the cuvette: 40 means one part of stock in 40 parts in total; 1 is undiluted | 1 |
| **Loss (%)** | material lost in the preparation (extrusion, filtration, adsorption) | 0 |
| **Path (cm)** | optical path of the cuvette | 1 |

The concentration in the cuvette is `stock / dilution × (1 − loss/100)`.

## Size

| Field | Meaning | Default |
| **Diameter (nm)** | median outer diameter of the population, counted by number | 150 |
| **Width σ** | width of the log-normal distribution, the spread of ln(diameter): 0.2 is about 20 % relative standard deviation. For comparison with DLS, PDI is about σ² | 0.2 |
| **Half-angle (°)** | collection half-angle of the instrument | 10 |
| **Amplitude k** | factor multiplying the theory; 1 is the pure prediction | 1 |
| **Offset** | constant added to the theory, for an imperfect blank | 0 |
| **λ from (nm)** and **λ to (nm)** | wavelength window of the comparison and of the fit | whole spectrum |

## Vesicles

| Field | Meaning | Default |
| **Lamellae** | number of concentric bilayers; extruded vesicles after many passes are usually taken as 1 | 1 |
| **POPC bilayer (nm)** | thickness of the pure POPC bilayer | 4.5 |
| **Index excess** | refractive index of the bilayer minus that of water; 0.155 is the value for egg lecithin | 0.155 |
| **Repeat (nm)** | bilayer plus water gap, used with more than one lamella | 7 |
| **POPC MW** | molar mass of POPC, g/mol | 760.08 |
| **POPC area (nm²)** | area of one POPC molecule in the bilayer | 0.65 |
| **Cholesterol (mol%)** | mole fraction of cholesterol among all lipid molecules | 0 |
| **PEG-lipid (mol%)** | mole fraction of PEG-lipid, for example DSPE-PEG2000; the rest of the lipid is POPC | 0 |
| **PEG chain MW** | molar mass of the PEG chain | 2000 |
| **PEG-lipid MW** | molar mass of the whole PEG-lipid | 2805.5 |
| **PEG leaflets (0-2)** | leaflets carrying PEG: 2 if the PEG-lipid was mixed in before film formation, 1 for the outer leaflet only, 0 to ignore the PEG | 2 |

For a lipid other than POPC the bilayer thickness, index excess, molar mass and area are replaced with its own values.

## Solid spheres

| Field | Meaning | Default |
| **Particle index (589 nm)** | refractive index of the particles at 589 nm | 1.592 |
| **Density (g/mL)** | density of the particles; with the solids content it gives their number | 1.055 |

# simmodel | Simulator: the physical model

## From one particle to the absorbance

A spectrophotometer measures the light that does not reach the detector. For particles that do not absorb, that light is the scattered one, and the apparent absorbance is

`A(λ) = k · path · N · C(λ) / ln 10 + offset`

where N is the number of particles per unit volume and C(λ) the cross-section of one particle as seen by the instrument, averaged over the size distribution. The model assumes single scattering: it does not describe turbid samples in which light is scattered several times.

## Cross-section of one particle

C is calculated with Mie theory (Bohren and Huffman) for a coated sphere in water: for a vesicle the core is water and the coat is the lipid shell. The refractive index of water depends on wavelength (1.333 at 589 nm, 1.343 at 400 nm).

Light scattered at small angles still enters the detector. The part scattered within the **half-angle** is therefore subtracted from the total scattering: `C = total scattering − scattering inside the half-angle`. A half-angle of 0 gives the true extinction.

## Size distribution

The population is log-normal around the median diameter d with width σ, counted by number. The cross-section is averaged over 11 diameters between d·exp(−2.5σ) and d·exp(+2.5σ).

## Number of vesicles

The number of vesicles follows from the lipid concentration: lipid molecules per unit volume divided by the molecules in one vesicle. The latter is the total area of the inner and outer faces of all the bilayers divided by the area per molecule.

## Multilamellar vesicles

A vesicle with n bilayers is treated as a single shell of thickness `n × repeat − (repeat − bilayer)`, with the index excess averaged over the water gaps (`index excess × n × bilayer / thickness`). All n bilayers count in the number of molecules. The diameter must be large enough to contain them (n × repeat well below the radius).

## Cholesterol and PEG-lipid

These are estimates of order of magnitude:

- the mean molar mass follows from the mole fractions (cholesterol 386.65 g/mol);
- cholesterol reduces the area per molecule by 9 % and thickens the bilayer by 0.4 nm for every 10 mol%, without changing its index;
- the PEG chains are treated as a thin film of polymer (density 1.2 g/cm³, index excess 0.127 over water) whose scattering adds to the shell, on the number of leaflets chosen.

## Solid spheres

The number of particles is the solids concentration divided by the density and by the mean volume of the population. The index is the one entered at 589 nm, varying with wavelength as for polystyrene; for another material this is only an approximation.

# simresults | Simulator: results and accuracy

## The quantities

- **rms residual**: root mean square of measured minus theory, in absorbance units. A systematic trend in the difference curve shows that the model does not describe the sample, even when the rms is small.
- **k**: factor by which the theory must be multiplied to agree with the measurement. It is calculated by least squares, `k = Σ A·(measured − offset) / Σ A²`, where A is the theory with k = 1.

## Meaning of k

With a correct size, k close to 1 means that concentration and model are consistent. A different value absorbs:

- an error in the lipid or solids concentration (stock, dilution, loss);
- an error in the shell: the amplitude of a vesicle goes roughly as (thickness × index excess)², so that this is a factor of 2 to 3 of uncertainty;
- a number of lamellae different from the one assumed: at constant lipid, the amplitude grows with the number of lamellae.

For solid spheres of known index there is no shell, and k mainly checks the concentration and the diameter.

## Size, width and amplitude

> A smooth turbidity spectrum does not fix diameter and width at the same time. For a 130 nm latex, widening σ from 0.2 to 0.5 moves the best median from 123 to 58 nm while k goes from 1.2 to 1.5. A small residual alone does not prove that a size is right.

The known concentration is the main constraint: use **Fit size** with k = 1 (or with a k calibrated on a reference sample) when the concentration is reliable. A 5 % error in diameter corresponds to about 12 % in amplitude, so the concentration should be known within about 20 %.

**Fit size + amplitude** uses the shape only. The exponent of the shape depends on size for solid spheres up to about 180 nm and for vesicles up to about 130 nm; above that the spectra of different sizes look alike.

## Collection half-angle

The 10° value is an assumption: the half-angle depends on the instrument and is not in its specifications. Small particles scatter in all directions, so it hardly matters; large ones scatter forwards. At 532 nm, going from 10° to 5° changes the extinction of a sphere by +1 % (130 nm), +11 % (500 nm) and +28 % (800 nm); going to 20° by −5 %, −34 % and −61 %. Above about 300 nm vesicle size and half-angle cannot be separated. It can be determined with a certified standard of 500-1000 nm.

## Using k to count lamellae

- Measure an extruded unilamellar sample of the same lipid, at known concentration.
- Fit it with **Fit size + amplitude** and note k.
- On the unknown sample keep that k, change **Lamellae** and press **Fit size**; compare residuals and difference curves.

The result depends on the assumed shell index and should be confirmed independently (cryo-TEM, SAXS, phosphate assay).

## Comparison with DLS

The two techniques weight the distribution differently: DLS (Z-average) by scattered intensity, which favours the largest particles, while the diameter of the simulator is a number median. They agree best for narrow samples. A larger DLS value may reveal a tail of large particles or aggregates, which changes the turbidity spectrum little.

## Observed accuracy

| Sample | Result |
| Latex standard, certified 130 nm | at 500 nm absorbance 0.25-0.47: spectrum predicted from the certificate within 8 %, shape within 2 %; at absorbance 0.15: 26 % above the prediction (uncertain dilution) |
| Unilamellar liposomes, DLS 177 nm | 170 nm from the spectrum, k = 1.1 |
| Unilamellar liposomes, DLS 126 nm | 80 nm from the spectrum, k = 0.8: the two techniques disagree |
| Liposomes extruded 3 times through 450 nm, DLS about 300 nm (broad) | about 630 nm with 4 lamellae: model-dependent, size not determined by the spectrum alone |

These results refer to one spectrophotometer, POPC-cholesterol-PEG liposomes and one latex lot. For another instrument or composition the simulator should be checked on samples of known size.

## References

- C. F. Bohren, D. R. Huffman, Absorption and Scattering of Light by Small Particles, Wiley, 1983.
- N. G. Khlebtsov, L. A. Kovler, S. V. Zagirova, B. N. Khlebtsov, V. A. Bogatyrev, Spectroturbidimetry of liposome suspensions, Colloid Journal 63 (2001) 491-498.
- D. H. Melik, H. S. Fogler, Turbidimetric determination of particle size distributions of colloidal systems, J. Colloid Interface Sci. 92 (1983) 161.

# save | Saving, exporting and figures

## Sessions

`File > Save Session...` saves all the loaded spectra, including the calculated ones and which are hidden, in a `.lsmsession` file. `File > Open Session...` replaces the current contents with a saved session. Tool panels must be closed before saving, except Deconvolution.

> Open only session files from a trusted source: the format can contain executable code.

## Export CSV

`File > Export CSV` writes all the spectra, hidden ones included, with their metadata, in the layout of the Cary exports:

- a row with the names and a row with the axes;
- one pair of columns (X, Y) for each spectrum, so that spectra with different X values keep their own;
- after an empty line, one block for each spectrum with the acquisition parameters, the operations carried out and, for a fitted curve, function and parameters.

Opening the file restores spectra, metadata and fits. Another program reading it as a table has to take two header rows and stop at the first empty line.

## Figures

- The disk button of the graph toolbar saves an image.
- `File > Save Figure (pickle)` saves the graph as a figure that can be edited later.
- `File > Edit Figure...` opens the graph in the figure editor of PlotStyleKit (titles, labels, line styles, legend, export to PNG, PDF or SVG).
- `File > PlotStyleKit...` sets the folder of PlotStyleKit, an optional component that provides the plot style and the editor.

## Closing

`File > Exit` and the close button ask for confirmation when there are calculated or pasted spectra that have not been exported or saved in a session.

# updates | Updates and installation

## Updates

`Help > Check for updates...` compares this version ({VERSION}) with the latest published one. If a newer version exists, **Download...** saves it as `LabSpectrumManager_<version>.pyw` in the chosen folder. The running program is not replaced: close it and start the new file.

> A shortcut or file association that starts the old file must be pointed to the new one.

The check contacts GitHub only when chosen.

## Requirements

Python with `numpy`, `pandas` and `matplotlib`. Optional: `scipy` (fits and simulator), `tkinterdnd2` (drag and drop), PlotStyleKit (plot style and figure editor). The program is started with `pythonw LabSpectrumManager.pyw`, optionally followed by spectrum files.

The source code and the instructions for reporting a file that does not load are at github.com/milanone/LabSpectrumManager (MIT licence, Francesco Milano). The guide opens with `Help > Program guide` or the `F1` key.
""".replace("{SCATTER_FORM}", SCATTER_FORM).replace("{VERSION}", __version__)

HELP_TOOL_SECTIONS = ("append", "despike", "curvefit", "average","subtraction", "scattering", "normalize", "baseline", "adaptive", "linear", "smooth",
                      "derivative", "shift", "deconvolution", "trim", "simulator",
                      "simfields", "simmodel", "simresults")

_HELP_INLINE = re.compile(r"(\*\*.+?\*\*|`.+?`|\[[^\]]+\]\(#[\w-]+\))")


def help_runs(text):
    """Splits a line of the guide into (text, style, anchor) runs; style is '', 'b', 'code' or 'link'."""
    runs = []
    for part in _HELP_INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            runs.append((part[2:-2], "b", None))
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            runs.append((part[1:-1], "code", None))
        elif part.startswith("[") and "](#" in part:
            label, anchor = part[1:-1].split("](#")
            runs.append((label, "link", anchor))
        else:
            runs.append((part, "", None))
    return runs


def parse_help(text):
    """The guide as blocks: ('h1', title, anchor), ('h2'|'p'|'li'|'note', line, None), ('table', rows of cells, None)."""
    blocks = []
    for line in (ln.strip() for ln in text.splitlines()):
        if not line:
            continue
        if line.startswith("## "):
            blocks.append(("h2", line[3:], None))
        elif line.startswith("# "):
            anchor, title = (s.strip() for s in line[2:].split("|", 1))
            blocks.append(("h1", title, anchor))
        elif line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if blocks and blocks[-1][0] == "table":
                blocks[-1][1].append(cells)
            else:
                blocks.append(("table", [cells], None))
        elif line.startswith("- "):
            blocks.append(("li", line[2:], None))
        elif line.startswith("> "):
            blocks.append(("note", line[2:], None))
        else:
            blocks.append(("p", line, None))
    return blocks


class HelpWindow(tk.Toplevel):
    """The program guide in a window of the program: contents on the left, formatted text with links on the right,
    Back to the previous position and a text search."""

    def __init__(self, master, text=HELP_TEXT):
        super().__init__(master)
        self.title(f"LabSpectrumManager {__version__} - Program guide")
        self.geometry("1100x720")
        self.sections = []                       # anchors, in the order of the contents list
        self.history = []                        # scroll positions for Back
        bar = tk.Frame(self)
        bar.pack(fill=tk.X, padx=6, pady=(6, 0))
        self.back_button = tk.Button(bar, text="◀ Back", command=self.back, state=tk.DISABLED)
        self.back_button.pack(side=tk.LEFT)
        tk.Button(bar, text="Find next", command=self.find_next).pack(side=tk.RIGHT)
        self.search_var = tk.StringVar()
        self.search_entry = tk.Entry(bar, textvariable=self.search_var, width=28)
        self.search_entry.pack(side=tk.RIGHT, padx=6)
        self.search_entry.bind("<Return>", lambda e: self.find_next())
        self.search_status = tk.Label(bar, text="", fg="#c0392b")
        self.search_status.pack(side=tk.RIGHT)

        paned = tk.PanedWindow(self, orient=tk.HORIZONTAL, sashwidth=4)
        paned.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.contents = tk.Listbox(paned, width=38, activestyle="none", exportselection=False, font=("Segoe UI", 10),
                                   borderwidth=0, highlightthickness=0, background="#f0f4f7")
        paned.add(self.contents)
        right = tk.Frame(paned)
        paned.add(right, stretch="always")
        self.text = tk.Text(right, wrap="word", padx=18, pady=10, borderwidth=0, highlightthickness=0, cursor="arrow",
                            font=("Segoe UI", 10), spacing3=4, background="#ffffff", foreground="#1a1a1a")
        scroll = tk.Scrollbar(right, orient=tk.VERTICAL, command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._tags()
        self._render(parse_help(text))
        self.text.configure(state=tk.DISABLED)
        self.contents.bind("<<ListboxSelect>>", self._on_contents)
        self.text.bind("<Button-1>", lambda e: self.text.focus_set())
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Control-f>", lambda e: self.search_entry.focus_set())

    def _tags(self):
        t = self.text
        t.tag_configure("h1", font=("Segoe UI", 15, "bold"), foreground="#1f5fa8", spacing1=24, spacing3=8)
        t.tag_configure("h2", font=("Segoe UI", 11, "bold"), spacing1=10, spacing3=2)
        t.tag_configure("li", lmargin1=14, lmargin2=28)
        t.tag_configure("note", lmargin1=12, lmargin2=12, rmargin=12, background="#fff6d5", spacing1=6, spacing3=8)
        t.tag_configure("rowfirst", lmargin1=10, lmargin2=10, spacing1=6, spacing3=0)
        t.tag_configure("rowcell", lmargin1=28, lmargin2=28, spacing3=0)
        t.tag_configure("rowtitle", font=("Segoe UI", 9, "italic"), foreground="#5b6470")
        t.tag_configure("b", font=("Segoe UI", 10, "bold"))
        t.tag_configure("code", font=("Consolas", 10), background="#f0f2f5")
        t.tag_configure("link", foreground="#0563c1", underline=True)
        t.tag_configure("found", background="#ffd54f")
        for tag in ("b", "code", "link"):
            t.tag_raise(tag)                     # an inline style wins over the block's font
        t.tag_bind("link", "<Enter>", lambda e: t.configure(cursor="hand2"))
        t.tag_bind("link", "<Leave>", lambda e: t.configure(cursor="arrow"))

    def _insert(self, line, base):
        for part, style, anchor in help_runs(line):
            tags = [base]
            if style:
                tags.append(style)
            if anchor:
                name = "to_" + anchor
                self.text.tag_bind(name, "<Button-1>", lambda e, a=anchor: self.show(a))
                tags.append(name)
            self.text.insert(tk.END, part, tuple(tags))

    def _render(self, blocks):
        for kind, content, anchor in blocks:
            if kind == "table":
                self._table(content)
                continue
            if kind == "h1":
                self.text.mark_set("sec_" + anchor, "end-1c")
                self.text.mark_gravity("sec_" + anchor, "left")
                self.sections.append(anchor)
                tool = anchor in HELP_TOOL_SECTIONS      # indented under 'Processing tools'
                self.contents.insert(tk.END, "     " + content if tool else content)
            if kind == "li":
                self.text.insert(tk.END, "•  ", ("li",))
            self._insert(content, kind)
            self.text.insert(tk.END, "\n", (kind,))

    def _table(self, rows):
        """One row at a time (readable at any window width): the first cell, then the others under their titles."""
        head = rows[0]
        for row in rows[1:]:
            self._insert(row[0], "rowfirst")
            self.text.insert(tk.END, "\n", ("rowfirst",))
            for c, cell in enumerate(row[1:], 1):
                if not cell:
                    continue
                self.text.insert(tk.END, head[c] + ":  ", ("rowcell", "rowtitle"))
                self._insert(cell, "rowcell")
                self.text.insert(tk.END, "\n", ("rowcell",))
        self.text.insert(tk.END, "\n")

    def show(self, anchor, remember=True):
        """Scrolls to a section; the position left is kept for Back."""
        if remember:
            self.history.append(self.text.yview()[0])
            self.back_button.config(state=tk.NORMAL)
        self.text.yview("sec_" + anchor)
        i = self.sections.index(anchor)
        self.contents.selection_clear(0, tk.END)
        self.contents.selection_set(i)
        self.contents.see(i)

    def back(self):
        if self.history:
            self.text.yview_moveto(self.history.pop())
            self.contents.selection_clear(0, tk.END)
        if not self.history:
            self.back_button.config(state=tk.DISABLED)

    def _on_contents(self, _event=None):
        sel = self.contents.curselection()
        if sel:
            self.show(self.sections[sel[0]])

    def find_next(self):
        """Highlights the next occurrence after the last one found, starting again from the top at the end."""
        word = self.search_var.get().strip()
        old = self.text.tag_ranges("found")
        start = old[1] if old else "1.0"
        self.text.tag_remove("found", "1.0", tk.END)
        self.search_status.config(text="")
        if not word:
            return
        count = tk.IntVar(master=self)
        pos = self.text.search(word, start, nocase=True, count=count)
        if not pos:
            self.search_status.config(text="Not found")
            return
        self.text.tag_add("found", pos, f"{pos}+{count.get()}c")
        self.text.see(pos)


class LabSpectrumManager:
    def __init__(self, root):
        self.root = root
        self.root.title("Lab Spectrum Manager (UV-Vis + FTIR + Fluorescence)")
        # Dimensione iniziale commisurata allo schermo (non un fisso 1500x900, che su
        # schermi piccoli o con scaling elevato sporge sotto la taskbar): al più il
        # 90% della larghezza e l'80% dell'altezza disponibili (l'80%, non l'85%, per
        # lasciare margine alla barra delle applicazioni), finestra centrata.
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        win_w = min(1500, int(screen_w * 0.90))
        win_h = min(900, int(screen_h * 0.80))
        pos_x = (screen_w - win_w) // 2
        pos_y = (screen_h - win_h) // 2
        self.root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")

        # A Tk button does not take the keyboard focus when clicked (Windows), so a value typed in an entry and not
        # confirmed with Enter was never committed: its <FocusOut> did not fire before the button's command ran
        # (Trim, Fit range, baseline anchors, ... used the old value). Focusing the button on press fixes every panel.
        self.root.bind_class('Button', '<ButtonPress-1>', lambda e: e.widget.focus_set(), add='+')

        if psk is None and not _psk_config().get('declined'):
            self.root.after(400, lambda: self._offer_plotstylekit(PSK_PROBLEM))

        self.spectra = {}
        self._hidden_spectra = set()   # nomi nascosti dal grafico (restano in lista/tabella)
        self._dirty = False   # True se ci sono risultati calcolati non ancora esportati
        self.v_line = None
        self.v_text = None
        self.current_dir = os.getcwd()
        self._cursor_data = []   # cache (name, x_array, y_array) per il cursore
        self._cursor_box_pos = None   # (ax_x, ax_y, ha, va) se trascinato manualmente; None = posizione "best" automatica
        self._cursor_drag = False     # True mentre l'utente trascina il riquadro X/Y

        # Stato pannello scattering
        self._sc_name     = None
        self._sc_x        = None
        self._sc_y        = None
        self._sc_lines    = {}
        self._sc_vline_lo = None
        self._sc_vline_hi = None
        self._sc_drag     = None   # 'lo' | 'hi' | None
        self._sc_cids     = []     # canvas connection IDs
        self._sc_lim_cids   = []   # callback id per xlim/ylim_changed
        self._sc_user_zoomed = False   # True se l'utente ha zoomato/pannato
        self._sc_setting_lim = False   # guard: stiamo impostando noi i limiti

        # Stato pannello scaled subtraction
        self._sub_name_a = None
        self._sub_name_b = None
        self._sub_index_a = None  # pandas Index di A (usato per il DataFrame risultato)
        self._sub_x      = None   # asse x di A come numpy array (per il grafico)
        self._sub_y_a    = None
        self._sub_y_b    = None
        self._sub_lines  = {}

        # Stato pannello normalize
        self._norm_names = []
        self._norm_lines = {}

        # Stato pannello baseline FTIR
        self._bl_name    = None
        self._bl_x       = None
        self._bl_y       = None
        self._bl_lines   = {}
        self._bl_va      = None   # linea ancora 1 (trascinabile)
        self._bl_vb      = None   # linea ancora 2 (trascinabile)
        self._bl_drag    = None   # 'a' | 'b' | None
        self._bl_cids    = []
        self._bl_syncing = False

        # Stato pannello baseline adattiva
        self._ab_name  = None
        self._ab_x     = None
        self._ab_y     = None
        self._ab_lines = {}

        # Stato pannello smoothing
        self._sm_name  = None
        self._sm_x     = None
        self._sm_y     = None
        self._sm_lines = {}

        # Stato pannello derivata (Savitzky-Golay, 1a/2a)
        self._dv_name  = None
        self._dv_x     = None
        self._dv_y     = None
        self._dv_lines = {}

        # Stato pannello shift/scale (traslazione verticale e fattore moltiplicativo)
        self._ss_names = []
        self._ss_lines = {}
        self._ss_ref_y = []   # valori Y degli spettri di riferimento (per i limiti dell'asse)

        # Stato pannello deconvoluzione (lorentziane)
        self._dc_name   = None
        self._dc_x      = None
        self._dc_y      = None
        self._dc_peaks  = []      # lista di dict {'x0','A','w'}
        self._dc_offset = 0.0
        self._dc_fitted = False
        self._dc_cids   = []
        self._dc_range  = None    # [lo, hi] intervallo di fit
        self._dc_va     = None    # linea intervallo sinistra
        self._dc_vb     = None    # linea intervallo destra
        self._dc_drag   = None    # 'a' | 'b' | None
        self._dc_drag_moved = False   # distingue un click fermo (→ aggiungi picco) da un drag reale

        # Stato pannello trim (ritaglio di una porzione di spettro)
        self._tr_name     = None
        self._tr_x        = None
        self._tr_y        = None
        self._tr_lines    = {}
        self._tr_vline_lo = None
        self._tr_vline_hi = None
        self._tr_drag     = None   # 'lo' | 'hi' | None
        self._tr_cids     = []     # canvas connection IDs

        # Despike and curve fit panels
        self._ds_name = self._ds_x = self._ds_y = None
        self._ds_lines = {}
        self._ft_name = self._ft_x = self._ft_y = self._ft_line = self._ft_result = self._ft_editing = None

        # Linear baseline panel (a straight line drawn on the graph)
        self._lb_name  = None
        self._lb_x     = None
        self._lb_y     = None
        self._lb_lines = {}
        self._lb_pts   = None   # [[x1, y1], [x2, y2]]
        self._lb_shown = []     # texts last written in the four entries
        self._lb_drag  = None   # 0 | 1 (end being dragged) | None
        self._lb_press = None   # (pixel x, pixel y, data x, data y) of a press that may start a new line
        self._lb_cids  = []

        if HAS_DND:
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind('<<Drop>>', self.handle_drop)

        # --- MENU ---
        self.menu_bar = tk.Menu(root)
        self.file_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.file_menu.add_command(label="Open Files (.dsp, .dsw, .dti, .sp, .spc, .vspd, .csv, .txt)", command=self.carica_da_dialog)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Open Session...", command=self.apri_sessione)
        self.file_menu.add_command(label="Save Session...", command=self.salva_sessione)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Export CSV", command=self.esporta_csv)
        self.file_menu.add_command(label="Save Figure (pickle)", command=self.salva_figura_pickle)
        self.file_menu.add_command(label="Edit Figure...", command=self.apri_editor_figura)
        self.file_menu.add_command(label="PlotStyleKit...", command=self.plotstylekit_dialog)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Exit", command=self.on_exit)
        self.menu_bar.add_cascade(label="File", menu=self.file_menu)
        self.help_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.help_menu.add_command(label="Program guide", accelerator="F1", command=self.open_help)
        self.help_menu.add_separator()
        self.help_menu.add_command(label="Check for updates...", command=self.check_for_updates)
        self.menu_bar.add_cascade(label="Help", menu=self.help_menu)
        self._help_win = None
        self.root.bind('<F1>', lambda e: self.open_help())
        self.root.config(menu=self.menu_bar)
        self.root.protocol("WM_DELETE_WINDOW", self.on_exit)

        self.paned = tk.PanedWindow(root, orient=tk.HORIZONTAL, sashrelief=tk.RAISED, sashwidth=4)
        self.paned.pack(fill=tk.BOTH, expand=True)

        # 1. SINISTRA: DATA TABLE — Treeview invece di testo tab-separated: colonne
        # ridimensionabili trascinando i separatori (nativo di Treeview) e intestazione
        # sempre larga quanto la colonna (non può andare a capo su più righe, limite del
        # widget: il nome viene troncato solo se l'utente restringe la colonna sotto la
        # larghezza calcolata dal testo dell'intestazione).
        self.f_data = tk.Frame(self.paned, bg='#ffffff')
        tk.Label(self.f_data, text="DATA TABLE", font=('Arial', 10, 'bold'), bg='#ffffff').pack(pady=5)
        data_table_frame = tk.Frame(self.f_data, bg='#ffffff')
        data_table_frame.pack(padx=2, pady=2, fill=tk.BOTH, expand=True)
        data_vsb = tk.Scrollbar(data_table_frame, orient=tk.VERTICAL)
        data_hsb = tk.Scrollbar(data_table_frame, orient=tk.HORIZONTAL)
        self.data_table = ttk.Treeview(data_table_frame, show='headings',
                                       yscrollcommand=data_vsb.set, xscrollcommand=data_hsb.set)
        data_vsb.config(command=self.data_table.yview)
        data_hsb.config(command=self.data_table.xview)
        data_vsb.pack(side=tk.RIGHT, fill=tk.Y)
        data_hsb.pack(side=tk.BOTTOM, fill=tk.X)
        self.data_table.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        # Select + copy: Treeview non ha un "seleziona tutto e incolla" nativo come
        # il vecchio widget di testo, quindi lo ricreiamo con Ctrl+A / Ctrl+C (righe
        # selezionate, header incluso, tab-separated) e un menu contestuale per scoprirli.
        self.data_table.bind('<Control-c>', self._copia_tabella_dati)
        self.data_table.bind('<Control-C>', self._copia_tabella_dati)
        self.data_table.bind('<Control-a>', self._seleziona_tutto_tabella)
        self.data_table.bind('<Control-A>', self._seleziona_tutto_tabella)
        self.data_table.bind('<Button-3>', self._tabella_tasto_destro)
        self.paned.add(self.f_data, width=400)

        # 2. CENTRO: Grafico
        self.f_plot = tk.Frame(self.paned)
        self.fig, self.ax = plt.subplots(figsize=(6, 6))
        # Il margine superiore di default di matplotlib (12% dell'altezza) è pensato
        # per un titolo del grafico che qui non è mai impostato: ridotto per non
        # lasciare una fascia vuota sopra il grafico. Impostato una sola volta sulla
        # figura condivisa: resta valido per tutti i pannelli (ax.clear() non lo tocca).
        self.fig.subplots_adjust(top=0.96)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.f_plot)
        self.toolbar = NavigationToolbar2Tk(self.canvas, self.f_plot, pack_toolbar=False)
        self.toolbar.pack(side=tk.TOP, fill=tk.X)
        self.canvas.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.canvas.mpl_connect('motion_notify_event', self.on_mouse_move)
        self.canvas.mpl_connect('axes_leave_event', self.on_mouse_leave)
        self.canvas.mpl_connect('button_press_event', self._cursor_drag_start)
        self.canvas.mpl_connect('button_release_event', self._cursor_drag_stop)
        self.canvas.mpl_connect('button_press_event', self._pick_fit_curve)
        # Incolla dati x,y dalla clipboard: clic sul grafico per il focus, poi Ctrl+V
        plot_widget = self.canvas.get_tk_widget()
        plot_widget.bind('<Button-1>', lambda e: plot_widget.focus_set(), add='+')
        plot_widget.bind('<Control-v>', self._incolla_clipboard)
        plot_widget.bind('<Control-V>', self._incolla_clipboard)
        # add='+' è essenziale: senza, questa bind sostituirebbe quella interna di
        # FigureCanvasTk su <Button-3> (che genera il button_press_event di matplotlib),
        # e il tasto destro smetterebbe di funzionare in deconvoluzione (e ovunque)
        # tranne che con un doppio click, l'unico ancora instradato correttamente
        plot_widget.bind('<Button-3>', self._menu_grafico, add='+')
        self.paned.add(self.f_plot, width=700)

        # 3. DESTRA: Gestione File
        self.f_right = tk.Frame(self.paned, bg='#f0f4f7')
        # Contenuto scorrevole verticalmente (canvas + scrollbar): alcuni pannelli
        # operativi (Deconvolution soprattutto) hanno più controlli di quanti ne
        # entrino in altezza, e allargare la finestra non è sempre possibile.
        right_canvas = tk.Canvas(self.f_right, bg='#f0f4f7', highlightthickness=0)
        right_scroll = tk.Scrollbar(self.f_right, orient=tk.VERTICAL, command=right_canvas.yview)
        right_canvas.configure(yscrollcommand=right_scroll.set)
        right_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        right_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.f_right_inner = tk.Frame(right_canvas, bg='#f0f4f7')
        right_canvas_window = right_canvas.create_window((0, 0), window=self.f_right_inner, anchor='nw')
        self.f_right_inner.bind('<Configure>',
            lambda e: right_canvas.configure(scrollregion=right_canvas.bbox("all")))
        right_canvas.bind('<Configure>',
            lambda e: right_canvas.itemconfig(right_canvas_window, width=e.width))

        tk.Label(self.f_right_inner, text="LOADED SPECTRA", font=('Arial', 10, 'bold'), bg='#f0f4f7').pack(pady=5)
        self.file_listbox = Listbox(self.f_right_inner, selectmode=tk.MULTIPLE, height=8, font=('Arial', 9))
        self.file_listbox.pack(padx=10, pady=5, fill=tk.X)
        self.file_listbox.bind('<Button-3>', self._listbox_tasto_destro)
        self.file_listbox.bind('<<ListboxSelect>>', lambda e: self._on_list_select())
        self.file_listbox.bind('<Double-Button-1>', self._on_list_double_click)

        btn_frame = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        btn_frame.pack(fill=tk.X, padx=10)
        tk.Button(btn_frame, text="Remove Selected", command=self.remove_selected).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn_frame, text="Clear All", command=self.clear_all).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        btn_frame_vis = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        btn_frame_vis.pack(fill=tk.X, padx=10, pady=(2, 0))
        tk.Button(btn_frame_vis, text="Hide Selected", command=self.hide_selected).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn_frame_vis, text="Show Selected", command=self.show_selected).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        btn_frame2 = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        btn_frame2.pack(fill=tk.X, padx=10, pady=(2, 0))
        tk.Button(btn_frame2, text="Average Selected", command=self.media_selezionati,
                  bg='#e8f5e9', font=('Arial', 9)).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn_frame2, text="Scaled Subtraction", command=self.apri_sottrazione_scalata,
                  bg='#fff3e0', font=('Arial', 9)).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        # Operation buttons on two columns, like the rows above. A grid with uniform columns
        # (not one pack row per pair) keeps every button the same width, including the last
        # one when the count is odd, which stays on the left half instead of stretching.
        btn_frame_ops = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        btn_frame_ops.pack(fill=tk.X, padx=10, pady=(2, 0))
        btn_frame_ops.columnconfigure((0, 1), weight=1, uniform='ops')
        operazioni = [
            ("Scattering Correction", self.apri_correzione_scattering, '#dce8f5'),
            ("Normalize",             self.apri_normalizzazione,       '#f3e5f5'),
            ("Baseline (FTIR)",       self.apri_baseline,              '#d7ccc8'),
            ("Adaptive Baseline",     self.apri_baseline_adattiva,     '#c8e6c9'),
            ("Smoothing",             self.apri_smoothing,             '#ffe0b2'),
            ("Deconvolution",         self.apri_deconvoluzione,        '#b3e5fc'),
            ("Trim",                  self.apri_trim,                  '#cfd8dc'),
            ("Derivative",            self.apri_derivata,              '#d1c4e9'),
            ("Shift / Scale",         self.apri_shift_scale,           '#f8bbd0'),
            ("Linear Baseline",       self.open_linear_baseline,       '#ffecb3'),
            ("Spectrum Simulator",    self.open_simulator,             '#e1f5fe'),
            ("Append Kinetics",       self.append_kinetics,            '#dcedc8'),
            ("Despike",               self.open_despike,               '#ffccbc'),
            ("Curve Fit",             self.open_curve_fit,             '#b2dfdb'),
        ]
        for i, (testo, comando, colore) in enumerate(operazioni):
            tk.Button(btn_frame_ops, text=testo, command=comando, bg=colore,
                      font=('Arial', 9)).grid(row=i // 2, column=i % 2, sticky='ew',
                                              padx=2, pady=(2, 0))

        # --- PANNELLO METADATA (visibile per default) ---
        self.f_metadata = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        self.f_metadata.pack(fill=tk.BOTH, expand=True)
        tk.Label(self.f_metadata, text="METADATA", font=('Arial', 10, 'bold'), bg='#f0f4f7').pack(pady=(15, 5))
        self.param_box = scrolledtext.ScrolledText(self.f_metadata, width=45, height=15, font=('Consolas', 9), bg='#f0f4f7', bd=0)
        self.param_box.pack(padx=10, pady=5, fill=tk.BOTH, expand=True)

        # --- PANNELLO SCATTERING (nascosto per default) ---
        self.f_scattering = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        # non packed — appare solo quando attivato
        self._costruisci_pannello_scattering()

        # --- PANNELLO SCALED SUBTRACTION (nascosto per default) ---
        self.f_subtraction = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        # non packed — appare solo quando attivato
        self._costruisci_pannello_sottrazione()

        # --- PANNELLO NORMALIZE (nascosto per default) ---
        self.f_normalize = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        # non packed — appare solo quando attivato
        self._costruisci_pannello_normalizzazione()

        # --- PANNELLO BASELINE FTIR (nascosto per default) ---
        self.f_baseline = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        # non packed — appare solo quando attivato
        self._costruisci_pannello_baseline()

        # --- PANNELLO BASELINE ADATTIVA (nascosto per default) ---
        self.f_adaptive = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        # non packed — appare solo quando attivato
        self._costruisci_pannello_adattivo()

        # --- PANNELLO SMOOTHING (nascosto per default) ---
        self.f_smooth = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        # non packed — appare solo quando attivato
        self._costruisci_pannello_smoothing()

        # --- PANNELLO DECONVOLUZIONE (nascosto per default) ---
        self.f_deconv = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        # non packed — appare solo quando attivato
        self._costruisci_pannello_deconv()

        # --- PANNELLO TRIM (nascosto per default) ---
        self.f_trim = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        # non packed — appare solo quando attivato
        self._costruisci_pannello_trim()

        # --- PANNELLO DERIVATA (nascosto per default) ---
        self.f_derivative = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        # non packed — appare solo quando attivato
        self._costruisci_pannello_derivata()

        # --- PANNELLO SHIFT / SCALE (nascosto per default) ---
        self.f_shiftscale = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        # non packed — appare solo quando attivato
        self._costruisci_pannello_shift_scale()

        # --- linear baseline panel (hidden by default) ---
        self.f_linbase = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        self._build_linear_baseline_panel()

        # --- despike and curve fit panels (hidden by default) ---
        self.f_despike = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        self._build_despike_panel()
        self.f_fit = tk.Frame(self.f_right_inner, bg='#f0f4f7')
        self._build_fit_panel()

        self.paned.add(self.f_right, width=400)

        if len(sys.argv) > 1:
            self._open_files(sys.argv[1:])

    # --- PANNELLO SCATTERING: costruzione widget (una sola volta) ---
    def _costruisci_pannello_scattering(self):
        bg = '#f0f4f7'

        tk.Label(self.f_scattering, text="SCATTERING CORRECTION",
                 font=('Arial', 10, 'bold'), bg=bg).pack(pady=(15, 2))
        self._sc_label_nome = tk.Label(self.f_scattering, text="", font=('Consolas', 9, 'italic'), bg=bg)
        self._sc_label_nome.pack()

        ctrl = tk.Frame(self.f_scattering, bg=bg)
        ctrl.pack(fill=tk.X, padx=10, pady=6)

        # Tre parametri, ciascuno slider fine + casella editabile (valori a piacimento)
        self._sc_VS  = self._make_linked_row(ctrl, 'VS',        0.0,    1.0,   0.001,    '{:.6g}')
        self._sc_M   = self._make_linked_row(ctrl, 'Slope (m)', -0.001, 0.001, 0.000002, '{:.6f}')
        self._sc_M_lock = tk.BooleanVar(value=True)
        m_lock_row = tk.Frame(ctrl, bg=bg)
        m_lock_row.pack(fill=tk.X, pady=(0, 3))
        tk.Label(m_lock_row, text='', width=9, bg=bg).pack(side=tk.LEFT)   # allineamento
        tk.Checkbutton(m_lock_row, text='fix slope', variable=self._sc_M_lock, bg=bg,
                       font=('Consolas', 8)).pack(side=tk.LEFT, padx=(10, 0))
        self._sc_OFF = self._make_linked_row(ctrl, 'Offset',    -1.5,   1.5,   0.001,    '{:.3f}')
        # Offset fixed at 0: Auto then fits the pure power law VS*(λ/1000)^-P (with the slope fixed or free) by plain
        # least squares. For non-absorbing particles (liposomes) the exponent is then the true slope of the turbidity
        # and can be compared with the theoretical P(d) curve; a free offset absorbs part of the curvature.
        self._sc_OFF_lock = tk.BooleanVar(value=False)
        off_lock_row = tk.Frame(ctrl, bg=bg)
        off_lock_row.pack(fill=tk.X, pady=(0, 3))
        tk.Label(off_lock_row, text='', width=9, bg=bg).pack(side=tk.LEFT)   # alignment
        tk.Checkbutton(off_lock_row, text='fix offset = 0', variable=self._sc_OFF_lock, bg=bg,
                       font=('Consolas', 8),
                       command=lambda: self._sc_OFF_lock.get() and self._linked_set(self._sc_OFF, 0.0)
                       ).pack(side=tk.LEFT, padx=(10, 0))
        # With the offset fixed at 0 the fit is plain least squares; this flag forces the trace under the data anyway
        self._sc_UNDER = tk.BooleanVar(value=False)
        self._sc_under_cb = tk.Checkbutton(off_lock_row, text='keep under data', variable=self._sc_UNDER, bg=bg,
                                           font=('Consolas', 8), state=tk.DISABLED)
        self._sc_under_cb.pack(side=tk.LEFT, padx=(6, 0))
        self._sc_OFF_lock.trace_add('write', lambda *_: self._sc_under_cb.config(
            state=tk.NORMAL if self._sc_OFF_lock.get() else tk.DISABLED))

        # Esponente P: slider continuo + casella, con preset 1/2/3/4 e blocco "fix P"
        self._sc_P = self._make_linked_row(ctrl, 'P', 1.0, 5.0, 0.01, '{:.2f}')
        self._linked_set(self._sc_P, 2.0)
        preset = tk.Frame(ctrl, bg=bg)
        preset.pack(fill=tk.X, pady=(0, 3))
        tk.Label(preset, text='', width=9, bg=bg).pack(side=tk.LEFT)   # allineamento
        for p_val in (1, 2, 3, 4):
            tk.Button(preset, text=str(p_val), width=2, font=('Consolas', 8),
                      command=lambda v=p_val: self._linked_set(self._sc_P, float(v))).pack(side=tk.LEFT, padx=2)
        self._sc_P_lock = tk.BooleanVar(value=False)
        tk.Checkbutton(preset, text='fix P', variable=self._sc_P_lock, bg=bg,
                       font=('Consolas', 8)).pack(side=tk.LEFT, padx=(10, 0))

        # The equation: the form (what is subtracted) and the same with the current parameters
        tk.Label(self.f_scattering, text=SCATTER_FORM, font=('Consolas', 8), bg=bg,
                 wraplength=360, justify=tk.LEFT).pack(padx=10, pady=(6, 0), anchor='w')
        self._sc_eq_label = tk.Label(self.f_scattering, text="", font=('Consolas', 8), bg=bg, fg='#1f3b57',
                                     wraplength=360, justify=tk.LEFT)
        self._sc_eq_label.pack(padx=10, pady=(2, 0), anchor='w')
        self._sc_fit_label = tk.Label(self.f_scattering, text="", font=('Consolas', 8), bg=bg, fg='#555555',
                                      wraplength=360, justify=tk.LEFT)
        self._sc_fit_label.pack(padx=10, anchor='w')
        tk.Button(self.f_scattering, text="Copy equation", command=self._sc_copia_equazione,
                  font=('Arial', 8)).pack(padx=10, pady=(2, 0), anchor='w')

        # Range label + pulsante Auto
        self._sc_range_label = tk.Label(self.f_scattering, text="Fit range: —",
                                        font=('Consolas', 8), bg='#f0f4f7', fg='#555555')
        self._sc_range_label.pack(pady=(6, 0))
        tk.Button(self.f_scattering, text="Auto (fit window)",
                  command=self._sc_auto, bg='#fff9c4', font=('Arial', 9)).pack(fill=tk.X, padx=10, pady=(2, 0))

        # Pulsanti Apply / Cancel
        btn_sc = tk.Frame(self.f_scattering, bg=bg)
        btn_sc.pack(fill=tk.X, padx=10, pady=10)
        tk.Button(btn_sc, text="Apply", command=self._sc_applica,
                  bg='#2ecc71', fg='white', font=('Arial', 9, 'bold')).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn_sc, text="Cancel", command=self._sc_annulla).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

    # --- SCATTERING: riga parametro con slider fine + casella editabile ---
    def _make_linked_row(self, parent, label, lo, hi, res, fmt):
        """Crea una riga slider+Entry sincronizzati. La casella accetta valori
        a piacimento (anche oltre il range dello slider); lo slider resta clampato.
        Restituisce un dict di stato con chiavi 'value','slider','entry','lo','hi','fmt'."""
        bg = '#f0f4f7'
        st = {'syncing': False, 'lo': lo, 'hi': hi, 'fmt': fmt,
              'value':  tk.DoubleVar(value=0.0),
              'slider': tk.DoubleVar(value=0.0),
              'entry':  tk.StringVar(value=fmt.format(0.0))}
        row = tk.Frame(parent, bg=bg)
        row.pack(fill=tk.X, pady=3)
        tk.Label(row, text=label, width=9, anchor='w', bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
        sc = tk.Scale(row, variable=st['slider'], from_=lo, to=hi, resolution=res,
                      orient=tk.HORIZONTAL, length=185, bg=bg, font=('Consolas', 8),
                      showvalue=False,
                      command=lambda v, s=st: self._linked_from_slider(s, v))
        sc.pack(side=tk.LEFT)
        st['scale'] = sc
        e = tk.Entry(row, textvariable=st['entry'], width=8, font=('Consolas', 9))
        e.pack(side=tk.LEFT, padx=4)
        e.bind('<Return>',   lambda ev, s=st: self._linked_from_entry(s))
        e.bind('<FocusOut>', lambda ev, s=st: self._linked_from_entry(s))
        st['value'].trace_add('write', self._sc_aggiorna_preview)
        return st

    def _linked_set_range(self, st, lo, hi, res):
        """Ridimensiona il range dello slider (la casella resta comunque libera)."""
        st['lo'], st['hi'] = lo, hi
        st['scale'].config(from_=lo, to=hi, resolution=res)

    def _linked_set(self, st, value, origine=None):
        """Imposta il parametro allineando valore reale, slider (clampato) e casella."""
        st['syncing'] = True
        if origine != 'entry':
            st['entry'].set(st['fmt'].format(value))
        if origine != 'slider':
            st['slider'].set(min(max(value, st['lo']), st['hi']))
        st['value'].set(value)   # trace → preview
        st['syncing'] = False

    def _sc_set_VS(self, value):
        """Set VS (6 significant digits, not decimals: with a large P it is tiny). The slider range and step follow the
        value (a power of 10 above twice the value), so that the slider stays usable; the box is free anyway."""
        value = float(f"{value:.6g}")
        st = self._sc_VS
        if value > st['hi'] or (0 < value < 0.05 * st['hi']):
            hi = 10.0 ** np.ceil(np.log10(max(2.0 * value, 1e-15)))
            self._linked_set_range(st, 0.0, hi, hi / 1000.0)
        self._linked_set(st, value)

    def _sc_set_P(self, value):
        """Set the exponent P; the slider range grows when the fitted value is above it (P has no upper limit)."""
        if value > self._sc_P['hi']:
            self._linked_set_range(self._sc_P, self._sc_P['lo'], float(np.ceil(value * 1.2)), 0.01)
        self._linked_set(self._sc_P, value)

    def _linked_from_slider(self, st, val):
        if st['syncing']:
            return
        self._linked_set(st, float(val), origine='slider')

    def _linked_from_entry(self, st):
        if st['syncing']:
            return
        try:
            v = float(st['entry'].get().replace(',', '.'))
        except ValueError:
            return
        self._linked_set(st, v, origine='entry')

    # --- SCATTERING: apertura pannello ---
    def apri_correzione_scattering(self):
        if self._refuse_if_panel_open("Scattering Correction"):
            return
        sel = self._selezione_effettiva()
        if len(sel) != 1:
            messagebox.showwarning("Scattering Correction", "Seleziona esattamente uno spettro dalla lista.")
            return
        name = self.file_listbox.get(sel[0])
        if self.spectra[name]['info']['Type'] == 'FTIR':
            messagebox.showwarning("Scattering Correction", "La correzione scattering non è applicabile a spettri FTIR.")
            return

        self._sc_name = name
        self._sc_x = self.spectra[name]['df'].index.to_numpy(dtype=float)
        self._sc_y = self.spectra[name]['df'][name].to_numpy(dtype=float)

        # Range dei parametri commisurati all'ampiezza Y (e X per la pendenza):
        # offset e VS ~ ampiezza dello spettro; slope ~ ampiezza/estensione X
        span = float(self._sc_y.max() - self._sc_y.min())
        if span <= 0:
            span = max(abs(float(self._sc_y.max())), 0.1)
        x_absmax = max(abs(float(self._sc_x.min())), abs(float(self._sc_x.max())), 1.0)
        m_hi = span / x_absmax
        # VS è il valore a 1000; la correzione all'estremo di bassa λ è
        # VS·(λmin/1000)^-2. Scaliamo VS così che tale correzione arrivi a ~2·ampiezza,
        # tenendo conto dell'amplificazione (altrimenti il range risulta troppo ampio).
        lam_min = float(self._sc_x.min())
        # (stima automatica, non piu' usata per lo slider: ora il fondoscala di VS e' fisso a 1)
        vs_hi = 1.0
        self._linked_set_range(self._sc_VS,  0.0,    vs_hi, 0.001)
        self._linked_set_range(self._sc_M,  -m_hi,   m_hi,  2 * m_hi / 1000.0)
        self._linked_set_range(self._sc_OFF, -span,  span,  2 * span / 1000.0)

        # Reset slider ai valori di default
        self._linked_set(self._sc_VS,  0.0)
        self._linked_set(self._sc_M,   0.0)
        self._sc_M_lock.set(True)
        self._linked_set(self._sc_OFF, 0.0)
        self._linked_set_range(self._sc_P, 1.0, 5.0, 0.01)
        self._linked_set(self._sc_P, 2.0)
        self._sc_label_nome.config(text=name)

        # Prepara grafico principale con le tre linee di anteprima
        self.ax.clear()
        self.v_line = self.v_text = None
        tipo = self.spectra[name]['info']['Type']
        self.ax.set_xlabel("Raman shift (cm⁻¹)" if tipo == 'Raman' else "Wavelength (nm)")
        self._time_xlabel(tipo)
        self.ax.set_ylabel("Intensity (A.U.)" if tipo in ('Fluorescence', 'Raman') else "Absorbance")
        self.ax.grid(True, linestyle=':', alpha=0.6)

        self._sc_lines['orig'], = self.ax.plot(self._sc_x, self._sc_y,
                                               color='steelblue', alpha=0.5, lw=1.5, label=f'{name} (orig)')
        self._sc_lines['corr'], = self.ax.plot(self._sc_x, np.zeros_like(self._sc_y),
                                               color='orange', lw=1.2, ls='--', label='Scattering')
        self._sc_lines['res'],  = self.ax.plot(self._sc_x, self._sc_y.copy(),
                                               color='green', lw=2, label=f'{name}_corr')
        self.ax.legend(fontsize=8)

        # Linee verticali trascinabili per la finestra di fit: di default coprono
        # l'intero spettro (l'auto-fit vincolato è ormai robusto su tutta la banda)
        x_lo = self._sc_x.min()
        x_hi = self._sc_x.max()
        self._sc_vline_lo = self.ax.axvline(x=x_lo, color='purple', ls='--', lw=1.5, alpha=0.8)
        self._sc_vline_hi = self.ax.axvline(x=x_hi, color='purple', ls='--', lw=1.5, alpha=0.8)
        self._sc_drag = None
        self._sc_cids = [
            self.canvas.mpl_connect('button_press_event',   self._sc_drag_start),
            self.canvas.mpl_connect('motion_notify_event',  self._sc_drag_move),
            self.canvas.mpl_connect('button_release_event', self._sc_drag_stop),
        ]
        self._sc_aggiorna_range_label()
        self._sc_fit_label.config(text="")
        self._sc_aggiorna_preview()
        self.canvas.draw()

        # Rileva zoom/pan dell'utente per non sovrascriverlo durante la preview.
        # Connesso dopo il primo draw così l'autoscale iniziale non conta come zoom.
        self._sc_user_zoomed = False
        self._sc_lim_cids = [
            self.ax.callbacks.connect('xlim_changed', self._sc_on_lim_changed),
            self.ax.callbacks.connect('ylim_changed', self._sc_on_lim_changed),
        ]

        # Mostra pannello scattering, nascondi metadata
        self.f_metadata.pack_forget()
        self.f_scattering.pack(fill=tk.BOTH, expand=True)

    def _sc_on_lim_changed(self, ax=None):
        # Ignora i cambi di limiti che impostiamo noi (guard); gli altri = zoom utente
        if not self._sc_setting_lim:
            self._sc_user_zoomed = True

    # --- SCATTERING: aggiornamento preview live ---
    def _sc_aggiorna_preview(self, *_):
        if self._sc_x is None or 'corr' not in self._sc_lines:
            return
        VS, P, M, OFF = (self._sc_VS['value'].get(), self._sc_P['value'].get(),
                         self._sc_M['value'].get(), self._sc_OFF['value'].get())
        correction = VS * (self._sc_x / 1000.0) ** -P - M * self._sc_x + OFF
        y_corr = self._sc_y - correction
        self._sc_eq_label.config(text=scatter_equation(VS, P, M, OFF))
        self._sc_lines['corr'].set_ydata(correction)
        self._sc_lines['res'].set_ydata(y_corr)
        # Autoscale solo finché l'utente non ha zoomato: così lo zoom viene preservato
        if not self._sc_user_zoomed:
            y_all  = np.concatenate([self._sc_y, y_corr, correction])
            margin = (y_all.max() - y_all.min()) * 0.05 or 0.05
            self._sc_setting_lim = True
            self.ax.set_ylim(y_all.min() - margin, y_all.max() + margin)
            self._sc_setting_lim = False
        self.canvas.draw_idle()

    # --- SCATTERING: fit automatico sulla finestra definita dalle linee ---
    def _sc_auto(self):
        if self._sc_x is None or self._sc_vline_lo is None:
            return
        P0 = float(self._sc_P['value'].get())
        lock_P = self._sc_P_lock.get()
        M0_fixed = float(self._sc_M['value'].get())
        lock_M = self._sc_M_lock.get()
        x, y = self._sc_x, self._sc_y
        x_lo = self._sc_vline_lo.get_xdata()[0]
        x_hi = self._sc_vline_hi.get_xdata()[0]
        x_lo, x_hi = min(x_lo, x_hi), max(x_lo, x_hi)
        mask = (x >= x_lo) & (x <= x_hi)
        if mask.sum() < 3:
            messagebox.showwarning("Auto fit", "La finestra selezionata contiene meno di 3 punti.")
            return
        x_ref, y_ref = x[mask], y[mask]

        if self._sc_OFF_lock.get():
            # Offset fixed at 0: plain least squares of the pure power law. The "trace <= spectrum" constraint of the
            # general fit is dropped here by default (with no offset to lower, it pushes the trace below the data and
            # biases P); the "keep under data" flag puts it back, with VS giving way.
            keep_under = self._sc_UNDER.get()
            n_zero = int(np.sum(y <= 0)) if keep_under else 0
            VS_f, P_f, M_f, rmse = fit_power_law(x_ref, y_ref, P=P0 if lock_P else None,
                                                 m=M0_fixed if lock_M else None,
                                                 under=(x, y) if keep_under else None)
            self._sc_set_VS(max(VS_f, 0.0))
            self._linked_set(self._sc_OFF, 0.0)
            if not lock_M:
                self._linked_set(self._sc_M, round(M_f, 8))
            if not lock_P:
                self._sc_set_P(round(P_f, 3))
            self._sc_fit_label.config(
                text=f"Auto fit {x_lo:.1f}–{x_hi:.1f} nm, {len(x_ref)} points, rms residual {rmse:.3g}; "
                     f"offset fixed at 0 ({'least squares with the trace kept under the data' if keep_under else 'plain least squares'}"
                     f"{f'; {n_zero} points at or below zero left out of the constraint' if n_zero else ''}), "
                     f"P {'fixed' if lock_P else 'optimised'}, slope {'fixed' if lock_M else 'optimised'}")
            return

        if not lock_P:
            # Starting exponent from the plain power-law fit of the window (no offset): the optimiser then starts near
            # the answer whatever P is, also a very large one (VS is then tiny and the slider value far from it).
            P0 = float(min(fit_power_law(x_ref, y_ref, m=M0_fixed if lock_M else None)[1], 30.0))

        # Fit lineare iniziale a P fisso: VS*(x/1000)^-P - M*x + OFF = y (sulla finestra)
        A_ref = np.column_stack([
            (x_ref / 1000.0) ** -P0,
            -x_ref,
            np.ones_like(x_ref),
        ])
        if lock_M:
            coeffs, _, _, _ = np.linalg.lstsq(A_ref[:, [0, 2]], y_ref + M0_fixed * x_ref, rcond=None)
            VS0, M0, OFF0 = float(max(coeffs[0], 0.0)), M0_fixed, float(coeffs[1])
        else:
            coeffs, _, _, _ = np.linalg.lstsq(A_ref, y_ref, rcond=None)
            VS0, M0, OFF0 = float(max(coeffs[0], 0.0)), float(coeffs[1]), float(coeffs[2])

        # Punto di partenza ammissibile: abbassa l'offset finché la traccia è sotto lo spettro
        corr_full = VS0 * (x / 1000.0) ** -P0 - M0 * x + OFF0
        over = float(np.max(corr_full - y))
        if over > 0:
            OFF0 -= over

        VS_fit, M_fit, OFF_fit, P_fit = VS0, M0, OFF0, P0
        step = max(1, len(x) // 800)          # decima i vincoli (la traccia è liscia)
        xc, yc = x[::step], y[::step]
        # Scale per condizionare l'ottimizzazione (VS, M, x su ordini diversi)
        s = np.maximum(np.abs(A_ref).max(axis=0), 1e-12)

        # Rifinitura vincolata (traccia ≤ spettro in ogni punto). Richiede scipy;
        # senza scipy resta la soluzione ammissibile con solo l'offset abbassato.
        # Se lo slope è fissato, il suo bound collassa a un punto (M0*s[1]) e SLSQP
        # lo tiene bloccato pur restando nella stessa formulazione del fit libero
        m_bound = (M0 * s[1], M0 * s[1]) if lock_M else (None, None)

        try:
            from scipy.optimize import minimize
            if lock_P:
                # P fisso → modello lineare nei parametri: usa il jacobiano analitico
                Ac = np.column_stack([(xc / 1000.0) ** -P0, -xc, np.ones_like(xc)])
                Ars, Acs = A_ref / s, Ac / s
                cons = [{'type': 'ineq',
                         'fun': lambda q: yc - Acs @ q,
                         'jac': lambda q: -Acs}]
                res = minimize(lambda q: float((Ars @ q - y_ref) @ (Ars @ q - y_ref)),
                               np.array([VS0, M0, OFF0]) * s,
                               jac=lambda q: 2.0 * Ars.T @ (Ars @ q - y_ref),
                               method='SLSQP',
                               bounds=[(0.0, None), m_bound, (None, None)],
                               constraints=cons, options={'maxiter': 500, 'ftol': 1e-12})
                if np.all(np.isfinite(res.x)):
                    VS_fit, M_fit, OFF_fit = (res.x / s)
            else:
                # P libero → modello non lineare: ottimizza anche l'esponente (da 1 in su, senza limite superiore)
                def corr(q, xx):
                    vs, m, off, pp = q[0] / s[0], q[1] / s[1], q[2] / s[2], q[3]
                    return vs * (xx / 1000.0) ** -pp - m * xx + off
                cons = [{'type': 'ineq', 'fun': lambda q: yc - corr(q, xc)}]
                q0 = np.array([VS0 * s[0], M0 * s[1], OFF0 * s[2], P0])
                with np.errstate(over='ignore', invalid='ignore'):      # the optimiser may probe huge exponents
                    res = minimize(lambda q: float((corr(q, x_ref) - y_ref) @ (corr(q, x_ref) - y_ref)),
                                   q0, method='SLSQP',
                                   bounds=[(0.0, None), m_bound, (None, None), (1.0, None)],
                                   constraints=cons, options={'maxiter': 800, 'ftol': 1e-12})
                if np.all(np.isfinite(res.x)):
                    VS_fit = res.x[0] / s[0]
                    M_fit  = res.x[1] / s[1]
                    OFF_fit = res.x[2] / s[2]
                    P_fit  = float(res.x[3])
        except ImportError:
            pass

        # The values shown and stored are rounded (P to 3 decimals, VS to 6 significant digits): the guarantee below
        # is computed on the rounded ones, otherwise the trace could end above the spectrum by the rounding of P
        # (up to 1e-4 at the blue end for a large P)
        P_fit = round(P_fit, 3)
        VS_fit = float(f"{max(VS_fit, 0.0):.6g}")
        M_fit = round(float(M_fit), 8)

        # Garanzia finale su TUTTI i punti (il vincolo SLSQP era su griglia decimata)
        corr_full = VS_fit * (x / 1000.0) ** -P_fit - M_fit * x + OFF_fit
        over = float(np.max(corr_full - y))
        if over > 0:
            OFF_fit -= over
        OFF_fit = float(np.floor(OFF_fit * 1e6) / 1e6)        # rounded down, so that it never lifts the trace

        # Usa i valori reali del fit (VS ≥ 0); se eccedono il range dello slider
        # la casella li mostra comunque e lo slider resta agganciato al massimo
        self._sc_set_VS(VS_fit)
        self._linked_set(self._sc_OFF, round(float(OFF_fit), 6))
        if not lock_M:
            self._linked_set(self._sc_M, round(float(M_fit), 8))
        if not lock_P:
            self._sc_set_P(round(P_fit, 3))
        # how well the trace follows the spectrum in the window (the trace stays at or below it by construction)
        corr_win = VS_fit * (x_ref / 1000.0) ** -P_fit - M_fit * x_ref + OFF_fit
        rmse = float(np.sqrt(np.mean((y_ref - corr_win) ** 2)))
        self._sc_fit_label.config(
            text=f"Auto fit {x_lo:.1f}–{x_hi:.1f} nm, {len(x_ref)} points, rms residual {rmse:.3g}; "
                 f"P {'fixed' if lock_P else 'optimised'}, slope {'fixed' if lock_M else 'optimised'}")

    # --- SCATTERING: spectrum simulator (theory overlaid on the measurement, in absolute scale) ---
    def open_simulator(self):
        """Window that overlays the theoretical spectrum of a suspension of n-lamellar vesicles (Mie theory,
        vesicle_amplitude) on the measured one, in absolute scale: it is computed from the lipid concentration, the
        dilution, the cuvette path, the size and width of the population, the number of lamellae, the shell and the
        instrument collection half-angle, with no free scale. The residual (measured - theory) is drawn below and the
        agreement is summed up (rms, best amplitude factor). Every field updates the plot; 'Fit size' finds the diameter
        with the least rms at the given amplitude factor k, 'Fit size + amplitude' also solves k (k near 1 = the absolute
        scale agrees; k near n_true/n = the lamellae or the lipid differ from the assumed ones). The absolute scale
        depends on bilayer thickness x index (a factor 2-3): the shape is the robust part.
        It is a tool of its own, independent of the scattering-correction panel: it works on the spectrum selected in
        the list and has its own wavelength range."""
        sel = self._selezione_effettiva()
        if len(sel) != 1:
            messagebox.showwarning("Spectrum simulator", "Select exactly one spectrum in the list.")
            return
        name = self.file_listbox.get(sel[0])
        if self.spectra[name]['info']['Type'] == 'FTIR':
            messagebox.showwarning("Spectrum simulator", "The simulator applies to UV-Vis spectra, not to FTIR.")
            return
        try:
            import scipy.special  # noqa: F401  (needed by the Mie calculation)
        except ImportError:
            messagebox.showwarning("Spectrum simulator", "The Mie calculation needs scipy (pip install scipy).")
            return
        x = self.spectra[name]['df'].index.to_numpy(dtype=float)
        y = self.spectra[name]['df'][name].to_numpy(dtype=float)
        d0, sg0 = '150', '0.2'                 # starting size (nm) and width: 'Fit size' does not depend on them
        lo0, hi0 = float(x.min()), float(x.max())
        win = tk.Toplevel(self.root)
        win.title(f"Spectrum simulator - {name}")
        bg = '#f0f4f7'
        win.configure(bg=bg)
        fields = (("Lipid stock (mg/mL)", 'c', '10'), ("Dilution (1:x)", 'dil', '1'), ("Loss (%)", 'loss', '0'),
                  ("Path (cm)", 'path', '1'), ("Diameter (nm)", 'd', d0), ("Width σ", 'sg', sg0),
                  ("Lamellae", 'n', '1'), ("Half-angle (°)", 'acc', '10'), ("POPC bilayer (nm)", 't', '4.5'),
                  ("Index excess", 'dn', '0.155'), ("Repeat (nm)", 'rep', '7'), ("POPC MW", 'mw', '760.08'),
                  ("POPC area (nm²)", 'area', '0.65'), ("Amplitude k", 'k', '1'), ("Offset", 'off', '0'),
                  ("Cholesterol (mol%)", 'chol', '0'), ("PEG-lipid (mol%)", 'peg', '0'),
                  ("PEG chain MW", 'pegmw', '2000'), ("PEG-lipid MW", 'peglmw', '2805.5'),
                  ("PEG leaflets (0-2)", 'pegl', '2'),
                  ("Particle index (589 nm)", 'nsph', '1.592'), ("Density (g/mL)", 'rho', '1.055'),
                  ("λ from (nm)", 'lo', f'{lo0:.0f}'), ("λ to (nm)", 'hi', f'{hi0:.0f}'))
        # fields of each sample type: the others are greyed out
        ves_only = ('n', 't', 'dn', 'rep', 'mw', 'area', 'chol', 'peg', 'pegmw', 'peglmw', 'pegl')
        sph_only = ('nsph', 'rho')
        ctrl = tk.Frame(win, bg=bg)
        ctrl.pack(fill=tk.X, padx=8, pady=6)
        v = {}
        ents, lbls = {}, {}
        tips = []                                     # kept referenced: a ToolTip is only held by its bindings
        mode = tk.StringVar(value=SIM_MODES[0])
        lbl_mode = tk.Label(ctrl, text="Sample type", bg=bg, font=('Arial', 8, 'bold'))
        lbl_mode.grid(row=0, column=0, sticky='e', padx=(6, 2), pady=(0, 3))
        cmb_mode = ttk.Combobox(ctrl, textvariable=mode, values=SIM_MODES, state='readonly', width=22)
        cmb_mode.grid(row=0, column=1, columnspan=3, sticky='w', pady=(0, 3))
        tips.extend(ToolTip(w_, SIM_TIPS['mode']) for w_ in (lbl_mode, cmb_mode))
        for i, (lab, key, val) in enumerate(fields):
            r, c = divmod(i, 5)
            lbl = tk.Label(ctrl, text=lab, bg=bg, font=('Arial', 8))
            lbl.grid(row=r + 1, column=2 * c, sticky='e', padx=(6, 2), pady=1)
            v[key] = tk.StringVar(value=val)
            ent = tk.Entry(ctrl, textvariable=v[key], width=8)
            ent.grid(row=r + 1, column=2 * c + 1, sticky='w', pady=1)
            ents[key], lbls[key] = ent, lbl
            tips.extend(ToolTip(w_, SIM_TIPS[key]) for w_ in (lbl, ent))
        from matplotlib.figure import Figure
        fig = Figure(figsize=(8.0, 5.4), dpi=100)
        ax = fig.add_subplot(211)
        axr = fig.add_subplot(212, sharex=ax)
        cv = FigureCanvasTkAgg(fig, master=win)
        info = tk.Label(win, text="", bg=bg, font=('Consolas', 8), justify=tk.LEFT, wraplength=760)
        state = {'after': None, 'busy': False}

        def params():
            try:
                p = {k: float(s_.get().replace(',', '.')) for k, s_ in v.items()}
            except ValueError:
                return None
            p['n'] = int(round(p['n']))
            p['spheres'] = mode.get() == SIM_MODES[1]
            if (min(p['c'], p['dil'], p['path'], p['d']) <= 0 or p['sg'] < 0 or p['acc'] < 0 or p['hi'] <= p['lo']
                    or not 0 <= p['loss'] < 100):
                return None
            if p['spheres']:
                if p['nsph'] <= 1.0 or p['rho'] <= 0:
                    return None
                return p
            if (min(p['t'], p['rep'], p['mw'], p['area'], p['peglmw']) <= 0 or p['n'] < 1 or p['chol'] < 0
                    or p['peg'] < 0 or p['pegmw'] < 0 or not 0 <= p['pegl'] <= 2):
                return None
            try:
                p['mix'] = lipid_mixture(p['chol'], p['peg'], p['mw'], p['area'], p['t'], p['dn'], 386.65,
                                         p['peglmw'], p['pegmw'], p['pegl'])
            except ValueError:
                return None
            return p

        def grid(p):
            m = (x >= p['lo']) & (x <= p['hi'])
            xs = x[m]
            if len(xs) < 3:
                return None, None, None
            step = max(1, len(xs) // 60)             # <= ~60 wavelengths for the theory (smooth, and Mie is slow)
            return xs, y[m], xs[::step]

        def base(p, d, lamg):
            """Theoretical absorbance with k = 1 and no offset (absolute, from the lipid in the cuvette)."""
            conc = p['c'] / p['dil'] * (1 - p['loss'] / 100.0)
            if p['spheres']:                           # c is then % w/v of solids
                return solid_sphere_amplitude(lamg, d, p['sg'], conc, p['path'], p['nsph'], p['rho'], p['acc'])
            mx = p['mix']                              # POPC alone when cholesterol and PEG-lipid are 0
            return vesicle_amplitude(lamg, d, p['sg'], p['n'], conc, p['path'], mx['t'], mx['dn'], p['rep'],
                                     p['acc'], mx['mw'], mx['area'])

        def update(*_):
            state['after'] = None
            p = params()
            if p is None or state['busy']:
                return
            xs, ys, lamg = grid(p)
            if xs is None:
                return
            win.config(cursor='watch')
            win.update_idletasks()
            A = base(p, p['d'], lamg)
            ym = np.interp(lamg, xs, ys)
            th = p['k'] * A + p['off']
            rms = float(np.sqrt(np.mean((ym - th) ** 2)))
            kb = float(A @ (ym - p['off']) / (A @ A))
            rmsb = float(np.sqrt(np.mean((ym - p['off'] - kb * A) ** 2)))
            ax.clear()
            axr.clear()
            ax.plot(xs, ys, color='steelblue', lw=1.5, label='measured')
            ax.plot(lamg, th, color='crimson', lw=1.5, label='theory')
            ax.set_ylabel("Absorbance")
            ax.grid(True, ls=':', alpha=0.6)
            ax.legend(fontsize=8)
            axr.plot(lamg, ym - th, color='black', lw=1)
            axr.axhline(0, color='grey', lw=0.8)
            axr.set_xlabel("Wavelength (nm)")
            axr.set_ylabel("measured − theory")
            axr.grid(True, ls=':', alpha=0.6)
            fig.tight_layout()
            cv.draw()
            conc = p['c'] / p['dil'] * (1 - p['loss'] / 100.0)
            what = (f"Solid spheres in the cuvette {conc:.3g}% w/v (n = {p['nsph']:g} at 589 nm, density {p['rho']:g} g/mL), "
                    f"d = {p['d']:g} nm, " if p['spheres'] else
                    f"Lipid in the cuvette {conc:.3g} mg/mL; {p['n']} lamella{'e' if p['n'] > 1 else ''}, d = {p['d']:g} nm, ")
            info.config(text=(
                what
                + f"σ = {p['sg']:g}, half-angle {p['acc']:g}°.\n"
                + (f"Mixture {100 - p['chol'] - p['peg']:g}/{p['chol']:g}/{p['peg']:g} mol% POPC/cholesterol/PEG-lipid: "
                   f"mean molar mass {p['mix']['mw']:.0f}, area {p['mix']['area']:.3f} nm², bilayer {p['mix']['t']:.2f} nm, "
                   f"shell index excess {p['mix']['dn']:.3f} (PEG film {p['mix']['peg_film']:.2f} nm per leaflet).\n"
                   if (not p['spheres'] and (p['chol'] or p['peg'])) else "")
                + f"rms residual {rms:.4g}   |   amplitude factor that minimises it: k = {kb:.3g} (rms {rmsb:.4g}); "
                f"k = 1 means that the absolute scale agrees."))
            win.config(cursor='')

        def schedule(*_):
            if state['after'] is not None:
                win.after_cancel(state['after'])
            state['after'] = win.after(450, update)

        for s_ in v.values():
            s_.trace_add('write', schedule)

        def on_mode(*_):
            """Grey out the fields of the other sample type; switching also sets the usual starting values."""
            sph = mode.get() == SIM_MODES[1]
            for key in ves_only:
                ents[key].config(state='disabled' if sph else 'normal')
            for key in sph_only:
                ents[key].config(state='normal' if sph else 'disabled')
            lbls['c'].config(text="Solids stock (% w/v)" if sph else "Lipid stock (mg/mL)")
            if state.get('mode') != sph:                  # a real switch, not the first call
                if state.get('mode') is not None:
                    v['c'].set('4' if sph else '10')
                    v['sg'].set('0.05' if sph else sg0)
                state['mode'] = sph
            schedule()

        mode.trace_add('write', on_mode)

        def fit(free_k):
            p = params()
            if p is None:
                return
            xs, ys, lamg = grid(p)
            if xs is None:
                return
            ym = np.interp(lamg, xs, ys)
            state['busy'] = True
            win.config(cursor='watch')
            win.update_idletasks()
            cache = {}

            def obj(d):
                if d not in cache:
                    A = base(p, d, lamg)
                    kk = float(A @ (ym - p['off']) / (A @ A)) if free_k else p['k']
                    cache[d] = (float(np.sqrt(np.mean((ym - p['off'] - kk * A) ** 2))), kk)
                return cache[d][0]

            from scipy.optimize import minimize_scalar
            ds = np.geomspace(30, 900, 14)
            r = [obj(float(d)) for d in ds]
            i = int(np.argmin(r))
            res = minimize_scalar(lambda d: obj(float(d)), bounds=(ds[max(i - 1, 0)], ds[min(i + 1, len(ds) - 1)]),
                                  method='bounded', options={'xatol': 0.5})
            d_best = float(res.x)
            obj(d_best)
            state['busy'] = False
            v['d'].set(f"{d_best:.1f}")
            if free_k:
                v['k'].set(f"{cache[d_best][1]:.3f}")
            win.config(cursor='')
            update()

        bf = tk.Frame(ctrl, bg=bg)
        bf.grid(row=1, column=10, rowspan=3, padx=10)
        b1 = tk.Button(bf, text="Fit size", command=lambda: fit(False), bg='#fff9c4', font=('Arial', 9))
        b2 = tk.Button(bf, text="Fit size + amplitude", command=lambda: fit(True), bg='#fff9c4', font=('Arial', 9))
        b3 = tk.Button(bf, text="Update", command=update, font=('Arial', 9))
        for b_, key in ((b1, 'fit'), (b2, 'fitk'), (b3, 'update')):
            b_.pack(fill=tk.X, pady=1)
            tips.append(ToolTip(b_, SIM_BUTTON_TIPS[key]))
        tb = tk.Frame(win)
        tb.pack(side=tk.BOTTOM, fill=tk.X)
        NavigationToolbar2Tk(cv, tb)
        info.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=(0, 4))
        cv.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        win._sim_vars, win._sim_fit, win._sim_update, win._sim_tips = v, fit, update, tips      # handles for the tests
        win._sim_mode = mode
        on_mode()
        update()

    def _sc_copia_equazione(self):
        """Copy the form and the current parameters to the clipboard, ready to paste into a report."""
        VS, P, M, OFF = (self._sc_VS['value'].get(), self._sc_P['value'].get(),
                         self._sc_M['value'].get(), self._sc_OFF['value'].get())
        text = (f"{SCATTER_FORM}\n{scatter_equation(VS, P, M, OFF)}\n"
                f"VS = {VS:.6g}, P = {P:.4g}, m = {M:.6g}, Offset = {OFF:.6g}")
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()

    # --- SCATTERING: drag delle linee verticali ---
    def _sc_aggiorna_range_label(self):
        if self._sc_vline_lo is None:
            return
        lo = self._sc_vline_lo.get_xdata()[0]
        hi = self._sc_vline_hi.get_xdata()[0]
        lo, hi = min(lo, hi), max(lo, hi)
        self._sc_range_label.config(text=f"Fit range: {lo:.1f} – {hi:.1f}")

    def _sc_drag_start(self, event):
        if event.inaxes != self.ax or event.button != 1:
            return
        for key, line in [('lo', self._sc_vline_lo), ('hi', self._sc_vline_hi)]:
            x_disp = self.ax.transData.transform((line.get_xdata()[0], 0))[0]
            if abs(event.x - x_disp) < 8:
                self._sc_drag = key
                return

    def _sc_drag_move(self, event):
        if self._sc_drag is None or event.inaxes != self.ax or event.xdata is None:
            return
        xv = event.xdata
        lo = self._sc_vline_lo.get_xdata()[0]
        hi = self._sc_vline_hi.get_xdata()[0]
        if self._sc_drag == 'lo':
            xv = min(xv, hi - 1)
            self._sc_vline_lo.set_xdata([xv, xv])
        else:
            xv = max(xv, lo + 1)
            self._sc_vline_hi.set_xdata([xv, xv])
        self._sc_aggiorna_range_label()
        self.canvas.draw_idle()

    def _sc_drag_stop(self, event):
        self._sc_drag = None

    # --- SCATTERING: applica e torna alla vista normale ---
    def _sc_applica(self):
        VS, P, M, OFF = (self._sc_VS['value'].get(), self._sc_P['value'].get(),
                         self._sc_M['value'].get(), self._sc_OFF['value'].get())
        correction = VS * (self._sc_x / 1000.0) ** -P - M * self._sc_x + OFF
        y_corr   = self._sc_y - correction
        new_name = f"{self._sc_name}_corr"
        counter = 2
        while new_name in self.spectra:      # a second correction must not replace the first one
            new_name = f"{self._sc_name}_corr_{counter}"
            counter += 1
        new_info = dict(self.spectra[self._sc_name]['info'])
        new_info['Sample']         = new_name
        new_info['Derived from']   = self._sc_name
        new_info['Scatter VS']     = f"{VS:.6g}"
        new_info['Scatter P']      = str(P)
        new_info['Scatter Slope']  = f"{M:.6f}"
        new_info['Scatter Offset'] = f"{OFF:.3f}"
        new_info['Scatter equation'] = scatter_equation(VS, P, M, OFF)   # full precision, unlike the keys above
        self.spectra[new_name] = {
            'df':   pd.DataFrame({'x': self._sc_x, new_name: y_corr}).set_index('x'),
            'info': new_info,
        }
        self._dirty = True
        self._sc_chiudi_pannello()
        self.aggiorna_vista()

    # --- SCATTERING: annulla senza modifiche ---
    def _sc_annulla(self):
        self._sc_chiudi_pannello()
        self.aggiorna_vista()

    # --- SCATTERING: chiude il pannello e ripristina metadata ---
    def _sc_chiudi_pannello(self):
        for cid in self._sc_cids:
            self.canvas.mpl_disconnect(cid)
        self._sc_cids     = []
        for cid in self._sc_lim_cids:
            self.ax.callbacks.disconnect(cid)
        self._sc_lim_cids   = []
        self._sc_user_zoomed = False
        self._sc_drag     = None
        self._sc_vline_lo = None
        self._sc_vline_hi = None
        self._sc_name     = None
        self._sc_x        = None
        self._sc_y        = None
        self._sc_lines    = {}
        self.f_scattering.pack_forget()
        self.f_metadata.pack(fill=tk.BOTH, expand=True)

    # --- PANNELLO SCALED SUBTRACTION: costruzione widget ---
    def _costruisci_pannello_sottrazione(self):
        bg = '#f0f4f7'

        tk.Label(self.f_subtraction, text="SCALED SUBTRACTION",
                 font=('Arial', 10, 'bold'), bg=bg).pack(pady=(15, 2))

        # Etichetta con i nomi degli spettri coinvolti
        self._sub_label_ab = tk.Label(self.f_subtraction, text="", font=('Consolas', 9, 'italic'),
                                      bg=bg, wraplength=360, justify='left')
        self._sub_label_ab.pack(padx=10)

        ctrl = tk.Frame(self.f_subtraction, bg=bg)
        ctrl.pack(fill=tk.X, padx=10, pady=8)

        row = tk.Frame(ctrl, bg=bg)
        row.pack(fill=tk.X, pady=4)
        tk.Label(row, text='k', width=5, anchor='w', bg=bg, font=('Consolas', 10, 'bold')).pack(side=tk.LEFT)
        self._var_k = tk.DoubleVar(value=1.0)
        tk.Scale(row, variable=self._var_k, from_=-5.0, to=5.0, resolution=0.001,
                 orient=tk.HORIZONTAL, length=270, bg=bg,
                 font=('Consolas', 8), showvalue=True).pack(side=tk.LEFT)

        # Spettro di riferimento
        ref_row = tk.Frame(ctrl, bg=bg)
        ref_row.pack(fill=tk.X, pady=4)
        tk.Label(ref_row, text='Ref', width=5, anchor='w', bg=bg, font=('Consolas', 10)).pack(side=tk.LEFT)
        self._sub_ref_var = tk.StringVar(value='— none —')
        self._sub_ref_menu = tk.OptionMenu(ref_row, self._sub_ref_var, '— none —')
        self._sub_ref_menu.config(font=('Consolas', 8), width=28)
        self._sub_ref_menu.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._sub_ref_var.trace_add('write', self._sub_aggiorna_riferimento)

        # Formula display
        self._sub_formula = tk.Label(self.f_subtraction, text="Result = A − 1.000 × B",
                                     font=('Consolas', 9), bg=bg, fg='#555555')
        self._sub_formula.pack()

        self._var_k.trace_add('write', self._sub_aggiorna_preview)

        # Pulsante Swap
        tk.Button(self.f_subtraction, text="Swap A ↔ B", command=self._sub_scambia_ab,
                  bg='#e8eaf6', font=('Arial', 9)).pack(fill=tk.X, padx=10, pady=(0, 4))

        # Pulsanti Apply / Cancel
        btn_sub = tk.Frame(self.f_subtraction, bg=bg)
        btn_sub.pack(fill=tk.X, padx=10, pady=10)
        tk.Button(btn_sub, text="Apply", command=self._sub_applica,
                  bg='#2ecc71', fg='white', font=('Arial', 9, 'bold')).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn_sub, text="Cancel", command=self._sub_annulla).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

    # --- SCALED SUBTRACTION: apertura pannello ---
    def apri_sottrazione_scalata(self):
        if self._refuse_if_panel_open("Scaled Subtraction"):
            return
        sel = self.file_listbox.curselection()
        if len(sel) != 2:
            messagebox.showwarning("Scaled Subtraction", "Seleziona esattamente 2 spettri (A e B, in quest'ordine).")
            return
        name_a = self.file_listbox.get(sel[0])
        name_b = self.file_listbox.get(sel[1])

        types = {self.spectra[name_a]['info']['Type'], self.spectra[name_b]['info']['Type']}
        if len(types) > 1:
            messagebox.showwarning("Scaled Subtraction", f"Gli spettri hanno tipi diversi: {', '.join(types)}.")
            return

        self._sub_name_a = name_a
        self._sub_name_b = name_b

        # Asse x di A; B allineato per indice (stessa x garantita dall'utente)
        df_a = self.spectra[name_a]['df']
        df_b = self.spectra[name_b]['df']
        self._sub_index_a = df_a.index
        self._sub_x   = df_a.index.to_numpy(dtype=float)
        self._sub_y_a = df_a[name_a].to_numpy(dtype=float)
        self._sub_y_b = df_b[name_b].reindex(df_a.index).to_numpy(dtype=float)

        self._var_k.set(1.0)
        self._sub_label_ab.config(text=f"A: {name_a}\nB: {name_b}")

        # Aggiorna opzioni menu riferimento
        opts = ['— none —'] + [n for n in self.spectra if n not in (name_a, name_b)]
        m = self._sub_ref_menu['menu']
        m.delete(0, 'end')
        for opt in opts:
            m.add_command(label=opt, command=lambda v=opt: self._sub_ref_var.set(v))
        self._sub_ref_var.set('— none —')

        # Prepara grafico
        self.ax.clear()
        self.v_line = self.v_text = None
        tipo = self.spectra[name_a]['info']['Type']
        if tipo == 'FTIR':
            self.ax.set_xlabel("Wavenumber (cm⁻¹)")
            self.ax.set_ylabel(self._ftir_ylabel([self._sub_name_a, self._sub_name_b]))
        elif tipo == 'Raman':
            self.ax.set_xlabel("Raman shift (cm⁻¹)")
            self.ax.set_ylabel("Intensity (A.U.)")
        elif tipo == 'Fluorescence':
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Intensity (A.U.)")
        else:
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Absorbance")
        self._time_xlabel(tipo)
        self.ax.grid(True, linestyle=':', alpha=0.6)

        self._sub_lines['ref'],  = self.ax.plot([], [], color='gray', lw=1.2,
                                                ls=':', visible=False, label='_nolegend_')
        self._sub_lines['a'],    = self.ax.plot(self._sub_x, self._sub_y_a,
                                                color='steelblue', alpha=0.6, lw=1.5, label=f'{name_a} (A)')
        self._sub_lines['b'],    = self.ax.plot(self._sub_x, self._sub_y_b,
                                                color='tomato', alpha=0.3, lw=1.2, ls='--', label=f'{name_b} (B)')
        self._sub_lines['kb'],   = self.ax.plot(self._sub_x, self._sub_y_b,
                                                color='tomato', alpha=0.8, lw=1.5, label='k×B')
        self._sub_lines['res'],  = self.ax.plot(self._sub_x, self._sub_y_a - self._sub_y_b,
                                                color='green', lw=2, label='A − k×B')
        self.ax.legend(fontsize=8)
        if tipo == 'FTIR':
            self.ax.invert_xaxis()
        self._sub_aggiorna_preview()   # formula text and y limits for k = 1
        self.canvas.draw()

        self.f_metadata.pack_forget()
        self.f_subtraction.pack(fill=tk.BOTH, expand=True)
        self.root.bind('<Left>',  lambda e: self._sub_freccia(-0.001))
        self.root.bind('<Right>', lambda e: self._sub_freccia(+0.001))

    # --- SCALED SUBTRACTION: preview live ---
    def _sub_aggiorna_preview(self, *_):
        # The trace on k also fires while the panel is being opened, before the curves exist ('res' is the last one)
        if self._sub_x is None or 'res' not in self._sub_lines:
            return
        k = self._var_k.get()
        kb = k * self._sub_y_b
        result = self._sub_y_a - kb
        self._sub_lines['kb'].set_ydata(kb)
        self._sub_lines['res'].set_ydata(result)
        self._sub_formula.config(text=f"Result = A − {k:.3f} × B")
        y_all  = np.concatenate([self._sub_y_a, self._sub_y_b, kb, result])
        y_min, y_max = np.nanmin(y_all), np.nanmax(y_all)
        margin = (y_max - y_min) * 0.05 or 0.05
        self.ax.set_ylim(y_min - margin, y_max + margin)
        self.canvas.draw_idle()

    # --- SCALED SUBTRACTION: applica ---
    def _sub_applica(self):
        k      = self._var_k.get()
        result = self._round_sig(self._sub_y_a - k * self._sub_y_b, sig=6)
        label  = f"{self._sub_name_a}_minus_{k:.3f}x{self._sub_name_b}"
        # Evita collisioni
        final_label = label
        counter = 2
        while final_label in self.spectra:
            final_label = f"{label}_{counter}"
            counter += 1
        tipo = self.spectra[self._sub_name_a]['info']['Type']
        result_df = pd.DataFrame({final_label: result}, index=self._sub_index_a)
        self.spectra[final_label] = {
            'df': result_df,
            'info': {
                'Sample':    final_label,
                'Date':      'N/A',
                'Type':      tipo,
                'Operation': 'Scaled Subtraction',
                'A':         self._sub_name_a,
                'B':         self._sub_name_b,
                'k':         f"{k:.4f}",
                'Formula':   f"A − {k:.4f} × B",
            }
        }
        self._dirty = True
        self._sub_chiudi_pannello()
        self.aggiorna_vista()

    # --- SCALED SUBTRACTION: spettro di riferimento ---
    def _sub_aggiorna_riferimento(self, *_):
        line = self._sub_lines.get('ref')
        if line is None:
            return
        name = self._sub_ref_var.get()
        if name == '— none —' or name not in self.spectra:
            line.set_visible(False)
            line.set_label('_nolegend_')
        else:
            df = self.spectra[name]['df']
            line.set_xdata(df.index.to_numpy(dtype=float))
            line.set_ydata(df[name].to_numpy(dtype=float))
            line.set_visible(True)
            line.set_label(f'{name} (ref)')
        self.ax.legend(fontsize=8)
        self.canvas.draw_idle()

    # --- SCALED SUBTRACTION: aggiustamento fine con frecce ---
    def _sub_freccia(self, delta):
        if self._sub_x is None:
            return
        nuovo = round(self._var_k.get() + delta, 3)
        self._var_k.set(max(-5.0, min(5.0, nuovo)))

    # --- SCALED SUBTRACTION: inverti A e B ---
    def _sub_scambia_ab(self):
        if self._sub_x is None:
            return
        self._sub_name_a, self._sub_name_b = self._sub_name_b, self._sub_name_a
        df_a = self.spectra[self._sub_name_a]['df']
        df_b = self.spectra[self._sub_name_b]['df']
        self._sub_index_a = df_a.index
        self._sub_x   = df_a.index.to_numpy(dtype=float)
        self._sub_y_a = df_a[self._sub_name_a].to_numpy(dtype=float)
        self._sub_y_b = df_b[self._sub_name_b].reindex(df_a.index).to_numpy(dtype=float)
        self._sub_label_ab.config(text=f"A: {self._sub_name_a}\nB: {self._sub_name_b}")
        self._sub_lines['a'].set_xdata(self._sub_x)
        self._sub_lines['a'].set_ydata(self._sub_y_a)
        self._sub_lines['a'].set_label(f'{self._sub_name_a} (A)')
        self._sub_lines['b'].set_xdata(self._sub_x)
        self._sub_lines['b'].set_ydata(self._sub_y_b)
        self._sub_lines['b'].set_label(f'{self._sub_name_b} (B)')
        self._sub_lines['kb'].set_xdata(self._sub_x)
        self._sub_lines['res'].set_xdata(self._sub_x)
        self.ax.legend(fontsize=8)
        self._sub_aggiorna_preview()

    # --- SCALED SUBTRACTION: annulla ---
    def _sub_annulla(self):
        self._sub_chiudi_pannello()
        self.aggiorna_vista()

    # --- SCALED SUBTRACTION: chiude il pannello ---
    def _sub_chiudi_pannello(self):
        self.root.unbind('<Left>')
        self.root.unbind('<Right>')
        self._sub_name_a  = None
        self._sub_name_b  = None
        self._sub_index_a = None
        self._sub_x       = None
        self._sub_y_a     = None
        self._sub_y_b     = None
        self._sub_lines   = {}
        self.f_subtraction.pack_forget()
        self.f_metadata.pack(fill=tk.BOTH, expand=True)

    # --- PANNELLO NORMALIZE: costruzione widget ---
    def _costruisci_pannello_normalizzazione(self):
        bg = '#f0f4f7'

        tk.Label(self.f_normalize, text="NORMALIZE",
                 font=('Arial', 10, 'bold'), bg=bg).pack(pady=(15, 2))

        self._norm_label_nomi = tk.Label(self.f_normalize, text="",
                                         font=('Consolas', 9, 'italic'),
                                         bg=bg, wraplength=360, justify='left')
        self._norm_label_nomi.pack(padx=10)

        ctrl = tk.Frame(self.f_normalize, bg=bg)
        ctrl.pack(fill=tk.X, padx=10, pady=8)

        row = tk.Frame(ctrl, bg=bg)
        row.pack(fill=tk.X, pady=4)
        tk.Label(row, text='λ norm', width=7, anchor='w', bg=bg,
                 font=('Consolas', 10)).pack(side=tk.LEFT)
        self._norm_wl_var = tk.StringVar()
        tk.Entry(row, textvariable=self._norm_wl_var, width=10,
                 font=('Consolas', 10)).pack(side=tk.LEFT, padx=4)
        self._norm_unit_label = tk.Label(row, text='nm', font=('Consolas', 9),
                                         bg=bg, fg='#555555')
        self._norm_unit_label.pack(side=tk.LEFT)

        self._norm_wl_var.trace_add('write', self._norm_aggiorna_preview)

        self._norm_info_label = tk.Label(self.f_normalize, text="",
                                         font=('Consolas', 8), bg=bg, fg='#555555',
                                         wraplength=360, justify='left')
        self._norm_info_label.pack(padx=10, pady=(0, 4))

        btn_norm = tk.Frame(self.f_normalize, bg=bg)
        btn_norm.pack(fill=tk.X, padx=10, pady=10)
        tk.Button(btn_norm, text="Apply", command=self._norm_applica,
                  bg='#2ecc71', fg='white', font=('Arial', 9, 'bold')).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn_norm, text="Cancel", command=self._norm_annulla).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

    # --- NORMALIZE: apertura pannello ---
    def apri_normalizzazione(self):
        if self._refuse_if_panel_open("Normalize"):
            return
        sel = self._selezione_effettiva()
        if not sel:
            messagebox.showwarning("Normalize", "Seleziona almeno uno spettro.")
            return
        self._norm_names = [self.file_listbox.get(i) for i in sel]
        types = {self.spectra[n]['info']['Type'] for n in self._norm_names}
        if len(types) > 1:
            messagebox.showwarning("Normalize", f"Gli spettri selezionati hanno tipi diversi: {', '.join(types)}.")
            return

        tipo = next(iter(types))
        self._norm_label_nomi.config(text=', '.join(self._norm_names))
        self._norm_unit_label.config(text='cm⁻¹' if tipo == 'FTIR' else 'nm')

        # Prepara grafico
        self.ax.clear()
        self.v_line = self.v_text = None
        if tipo == 'FTIR':
            self.ax.set_xlabel("Wavenumber (cm⁻¹)")
            self.ax.set_ylabel(self._ftir_ylabel(self._norm_names))
            self.ax.invert_xaxis()
        elif tipo == 'Raman':
            self.ax.set_xlabel("Raman shift (cm⁻¹)")
            self.ax.set_ylabel("Intensity (A.U.)")
        elif tipo == 'Fluorescence':
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Intensity (A.U.)")
        else:
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Normalized Absorbance")
        self._time_xlabel(tipo)
        self.ax.grid(True, linestyle=':', alpha=0.6)

        colors = plt.rcParams['axes.prop_cycle'].by_key()['color']
        for i, name in enumerate(self._norm_names):
            color = colors[i % len(colors)]
            df = self.spectra[name]['df']
            x = df.index.to_numpy(dtype=float)
            y = df[name].to_numpy(dtype=float)
            self._norm_lines[f'{name}_orig'], = self.ax.plot(
                x, y, color=color, alpha=0.25, lw=1.2, ls='--')
            self._norm_lines[f'{name}_norm'], = self.ax.plot(
                x, y, color=color, lw=1.8, label=f'{name}_norm')

        default_wl = round((self.spectra[self._norm_names[0]]['df'].index.min() +
                            self.spectra[self._norm_names[0]]['df'].index.max()) / 2, 1)
        self._norm_lines['vline'] = self.ax.axvline(
            x=default_wl, color='red', ls=':', lw=1.0, alpha=0.7)
        self.ax.legend(fontsize=8)
        self.canvas.draw()

        self.f_metadata.pack_forget()
        self.f_normalize.pack(fill=tk.BOTH, expand=True)
        self._norm_wl_var.set(str(default_wl))

    # --- NORMALIZE: preview live ---
    def _norm_aggiorna_preview(self, *_):
        if not self._norm_names or 'vline' not in self._norm_lines:
            return
        try:
            wl = float(self._norm_wl_var.get())
        except ValueError:
            return

        info_lines = []
        all_y = []
        for name in self._norm_names:
            df = self.spectra[name]['df']
            x = df.index.to_numpy(dtype=float)
            y = df[name].to_numpy(dtype=float)
            idx = np.argmin(np.abs(x - wl))
            val = y[idx]
            if val == 0:
                info_lines.append(f"{name[:18]}: valore=0, saltato")
                continue
            y_norm = y / val
            self._norm_lines[f'{name}_norm'].set_ydata(y_norm)
            all_y.extend(y_norm[np.isfinite(y_norm)])
            info_lines.append(f"{name[:18]}: {val:.4f} @ {x[idx]:.1f}")

        self._norm_lines['vline'].set_xdata([wl, wl])
        self._norm_info_label.config(text='\n'.join(info_lines))

        if all_y:
            mn, mx = min(all_y), max(all_y)
            margin = (mx - mn) * 0.05 or 0.05
            self.ax.set_ylim(mn - margin, mx + margin)
        self.canvas.draw_idle()

    # --- NORMALIZE: applica e salva ---
    def _norm_applica(self):
        try:
            wl = float(self._norm_wl_var.get())
        except ValueError:
            messagebox.showwarning("Normalize", "Inserisci un valore numerico per la lunghezza d'onda.")
            return
        tipo = self.spectra[self._norm_names[0]]['info']['Type']
        for name in self._norm_names:
            df = self.spectra[name]['df']
            x = df.index.to_numpy(dtype=float)
            y = df[name].to_numpy(dtype=float)
            idx = np.argmin(np.abs(x - wl))
            val = y[idx]
            if val == 0:
                messagebox.showwarning("Normalize",
                    f"'{name}': valore 0 a {x[idx]:.1f}, spettro saltato.")
                continue
            y_norm = self._round_sig(y / val, sig=6)
            new_name = f"{name}_norm{wl:.0f}"
            final_name = new_name
            counter = 2
            while final_name in self.spectra:
                final_name = f"{new_name}_{counter}"
                counter += 1
            self.spectra[final_name] = {
                'df': pd.DataFrame({final_name: y_norm}, index=df.index),
                'info': {
                    'Sample':     final_name,
                    'Date':       'N/A',
                    'Type':       tipo,
                    'Operation':  'Normalize',
                    'Source':     name,
                    'Norm at':    f"{x[idx]:.2f}",
                    'Norm value': f"{val:.6f}",
                }
            }
            self._dirty = True
        self._norm_chiudi_pannello()
        self.aggiorna_vista()

    # --- NORMALIZE: annulla ---
    def _norm_annulla(self):
        self._norm_chiudi_pannello()
        self.aggiorna_vista()

    # --- NORMALIZE: chiude il pannello ---
    def _norm_chiudi_pannello(self):
        self._norm_names = []
        self._norm_lines = {}
        self.f_normalize.pack_forget()
        self.f_metadata.pack(fill=tk.BOTH, expand=True)

    # --- PANNELLO BASELINE FTIR: costruzione widget ---
    def _costruisci_pannello_baseline(self):
        bg = '#f0f4f7'

        tk.Label(self.f_baseline, text="BASELINE (FTIR)",
                 font=('Arial', 10, 'bold'), bg=bg).pack(pady=(15, 2))
        self._bl_label_nome = tk.Label(self.f_baseline, text="",
                                       font=('Consolas', 9, 'italic'), bg=bg,
                                       wraplength=360, justify='left')
        self._bl_label_nome.pack(padx=10)

        ctrl = tk.Frame(self.f_baseline, bg=bg)
        ctrl.pack(fill=tk.X, padx=10, pady=6)

        def anchor_row(label, var, default):
            row = tk.Frame(ctrl, bg=bg)
            row.pack(fill=tk.X, pady=3)
            tk.Label(row, text=label, width=9, anchor='w', bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
            var.set(default)
            e = tk.Entry(row, textvariable=var, width=8, font=('Consolas', 9))
            e.pack(side=tk.LEFT, padx=4)
            e.bind('<Return>',   lambda ev: self._bl_from_entry())
            e.bind('<FocusOut>', lambda ev: self._bl_from_entry())
            tk.Label(row, text='cm⁻¹', bg=bg, font=('Consolas', 8), fg='#555555').pack(side=tk.LEFT)

        self._bl_x1_var = tk.StringVar()
        self._bl_x2_var = tk.StringVar()
        anchor_row('Anchor 1', self._bl_x1_var, '4000')
        anchor_row('Anchor 2', self._bl_x2_var, '2000')

        self._bl_info = tk.Label(self.f_baseline, text="", font=('Consolas', 8),
                                 bg=bg, fg='#555555', justify='left')
        self._bl_info.pack(padx=10, pady=(0, 4))

        tk.Label(self.f_baseline, text="(trascina le linee o digita i valori)",
                 font=('Consolas', 8, 'italic'), bg=bg, fg='#888888').pack()

        btn_bl = tk.Frame(self.f_baseline, bg=bg)
        btn_bl.pack(fill=tk.X, padx=10, pady=10)
        tk.Button(btn_bl, text="Apply", command=self._bl_applica,
                  bg='#2ecc71', fg='white', font=('Arial', 9, 'bold')).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn_bl, text="Cancel", command=self._bl_annulla).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

    # --- BASELINE: apertura pannello ---
    def apri_baseline(self):
        if self._refuse_if_panel_open("Baseline"):
            return
        sel = self._selezione_effettiva()
        if len(sel) != 1:
            messagebox.showwarning("Baseline", "Seleziona esattamente uno spettro FTIR.")
            return
        name = self.file_listbox.get(sel[0])
        if self.spectra[name]['info']['Type'] != 'FTIR':
            messagebox.showwarning("Baseline", "La baseline lineare è pensata per spettri FTIR.")
            return

        self._bl_name = name
        self._bl_x = self.spectra[name]['df'].index.to_numpy(dtype=float)
        self._bl_y = self.spectra[name]['df'][name].to_numpy(dtype=float)
        self._bl_label_nome.config(text=name)

        # Ancore di default clampate al range reale dello spettro
        x_min, x_max = self._bl_x.min(), self._bl_x.max()
        a1 = min(4000.0, x_max)
        a2 = 2000.0 if x_min <= 2000.0 <= x_max else (x_min + x_max) / 2
        self._bl_syncing = True
        self._bl_x1_var.set(f"{a1:.0f}")
        self._bl_x2_var.set(f"{a2:.0f}")
        self._bl_syncing = False

        # Prepara grafico
        self.ax.clear()
        self.v_line = self.v_text = None
        self.ax.set_xlabel("Wavenumber (cm⁻¹)")
        self.ax.set_ylabel(self._ftir_ylabel([name]))
        self.ax.grid(True, linestyle=':', alpha=0.6)

        self._bl_lines['orig'], = self.ax.plot(self._bl_x, self._bl_y,
                                               color='steelblue', alpha=0.5, lw=1.5, label=f'{name} (orig)')
        self._bl_lines['base'], = self.ax.plot(self._bl_x, np.zeros_like(self._bl_y),
                                               color='orange', lw=1.2, ls='--', label='Baseline')
        self._bl_lines['res'],  = self.ax.plot(self._bl_x, self._bl_y.copy(),
                                               color='green', lw=2, label=f'{name}_blc')
        self.ax.legend(fontsize=8)

        # Linee d'ancoraggio trascinabili
        self._bl_va = self.ax.axvline(x=a1, color='purple', ls='--', lw=1.5, alpha=0.8)
        self._bl_vb = self.ax.axvline(x=a2, color='purple', ls='--', lw=1.5, alpha=0.8)
        self._bl_drag = None
        self._bl_cids = [
            self.canvas.mpl_connect('button_press_event',   self._bl_drag_start),
            self.canvas.mpl_connect('motion_notify_event',  self._bl_drag_move),
            self.canvas.mpl_connect('button_release_event', self._bl_drag_stop),
        ]
        self.ax.invert_xaxis()
        self._bl_aggiorna_preview(rescale=True)
        self.canvas.draw()

        self.f_metadata.pack_forget()
        self.f_baseline.pack(fill=tk.BOTH, expand=True)

    # --- BASELINE: calcolo retta passante per le due ancore ---
    def _bl_baseline_array(self):
        x, y = self._bl_x, self._bl_y
        xa = self._bl_va.get_xdata()[0]
        xb = self._bl_vb.get_xdata()[0]
        ia = int(np.argmin(np.abs(x - xa)))
        ib = int(np.argmin(np.abs(x - xb)))
        xa, ya = x[ia], y[ia]
        xb, yb = x[ib], y[ib]
        if xa == xb:
            base = np.full_like(y, ya)
        else:
            # Retta tra le due ancore; costante oltre ciascun estremo (niente
            # estrapolazione della pendenza, che distorcerebbe lo spettro)
            if xa < xb:
                base = np.interp(x, [xa, xb], [ya, yb])
            else:
                base = np.interp(x, [xb, xa], [yb, ya])
        return base, (xa, ya), (xb, yb)

    # --- BASELINE: preview live ---
    def _bl_aggiorna_preview(self, rescale=False):
        if self._bl_x is None or 'base' not in self._bl_lines:
            return
        base, (xa, ya), (xb, yb) = self._bl_baseline_array()
        corr = self._bl_y - base
        self._bl_lines['base'].set_ydata(base)
        self._bl_lines['res'].set_ydata(corr)
        self._bl_info.config(text=f"A1: {xa:.0f} = {ya:.4f}\nA2: {xb:.0f} = {yb:.4f}")
        if rescale:
            y_all  = np.concatenate([self._bl_y, corr, base])
            margin = (y_all.max() - y_all.min()) * 0.05 or 0.05
            self.ax.set_ylim(y_all.min() - margin, y_all.max() + margin)
        self.canvas.draw_idle()

    # --- BASELINE: sincronizzazione caselle → linee ---
    def _bl_from_entry(self):
        if self._bl_syncing or self._bl_x is None:
            return
        try:
            a1 = float(self._bl_x1_var.get().replace(',', '.'))
            a2 = float(self._bl_x2_var.get().replace(',', '.'))
        except ValueError:
            return
        self._bl_va.set_xdata([a1, a1])
        self._bl_vb.set_xdata([a2, a2])
        self._bl_aggiorna_preview()

    # --- BASELINE: drag delle linee d'ancoraggio ---
    def _bl_drag_start(self, event):
        if event.inaxes != self.ax or event.button != 1:
            return
        for key, line in [('a', self._bl_va), ('b', self._bl_vb)]:
            x_disp = self.ax.transData.transform((line.get_xdata()[0], 0))[0]
            if abs(event.x - x_disp) < 8:
                self._bl_drag = key
                return

    def _bl_drag_move(self, event):
        if self._bl_drag is None or event.inaxes != self.ax or event.xdata is None:
            return
        xv = event.xdata
        line = self._bl_va if self._bl_drag == 'a' else self._bl_vb
        var  = self._bl_x1_var if self._bl_drag == 'a' else self._bl_x2_var
        line.set_xdata([xv, xv])
        self._bl_syncing = True
        var.set(f"{xv:.0f}")
        self._bl_syncing = False
        self._bl_aggiorna_preview()

    def _bl_drag_stop(self, event):
        self._bl_drag = None

    # --- BASELINE: applica ---
    def _bl_applica(self):
        base, (xa, ya), (xb, yb) = self._bl_baseline_array()
        corr = self._round_sig(self._bl_y - base, sig=6)
        new_name = f"{self._bl_name}_blc"
        final_name = new_name
        counter = 2
        while final_name in self.spectra:
            final_name = f"{new_name}_{counter}"
            counter += 1
        new_info = dict(self.spectra[self._bl_name]['info'])
        new_info['Sample']          = final_name
        new_info['Derived from']    = self._bl_name
        new_info['Operation']       = 'Baseline (linear)'
        new_info['Baseline Anchor 1'] = f"{xa:.1f}"
        new_info['Baseline Anchor 2'] = f"{xb:.1f}"
        self.spectra[final_name] = {
            'df':   pd.DataFrame({final_name: corr}, index=self.spectra[self._bl_name]['df'].index),
            'info': new_info,
        }
        self._dirty = True
        self._bl_chiudi_pannello()
        self.aggiorna_vista()

    # --- BASELINE: annulla ---
    def _bl_annulla(self):
        self._bl_chiudi_pannello()
        self.aggiorna_vista()

    # --- BASELINE: chiude il pannello ---
    def _bl_chiudi_pannello(self):
        for cid in self._bl_cids:
            self.canvas.mpl_disconnect(cid)
        self._bl_cids  = []
        self._bl_drag  = None
        self._bl_va    = None
        self._bl_vb    = None
        self._bl_name  = None
        self._bl_x     = None
        self._bl_y     = None
        self._bl_lines = {}
        self.f_baseline.pack_forget()
        self.f_metadata.pack(fill=tk.BOTH, expand=True)

    # --- PANNELLO BASELINE ADATTIVA: costruzione widget ---
    def _costruisci_pannello_adattivo(self):
        bg = '#f0f4f7'

        tk.Label(self.f_adaptive, text="ADAPTIVE BASELINE",
                 font=('Arial', 10, 'bold'), bg=bg).pack(pady=(15, 2))
        self._ab_label_nome = tk.Label(self.f_adaptive, text="",
                                       font=('Consolas', 9, 'italic'), bg=bg,
                                       wraplength=360, justify='left')
        self._ab_label_nome.pack(padx=10)

        ctrl = tk.Frame(self.f_adaptive, bg=bg)
        ctrl.pack(fill=tk.X, padx=10, pady=8)
        row = tk.Frame(ctrl, bg=bg)
        row.pack(fill=tk.X, pady=4)
        tk.Label(row, text='Adapt', width=6, anchor='w', bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
        self._ab_s = tk.DoubleVar(value=0.0)
        tk.Scale(row, variable=self._ab_s, from_=0.0, to=1.0, resolution=0.01,
                 orient=tk.HORIZONTAL, length=250, bg=bg,
                 font=('Consolas', 8), showvalue=True).pack(side=tk.LEFT)
        self._ab_s.trace_add('write', self._ab_aggiorna_preview)

        tk.Label(self.f_adaptive, text="◀ piatta          aderente ▶",
                 font=('Consolas', 8), bg=bg, fg='#555555').pack()
        self._ab_info = tk.Label(self.f_adaptive, text="", font=('Consolas', 8),
                                 bg=bg, fg='#555555', justify='left')
        self._ab_info.pack(padx=10, pady=(2, 4))

        btn = tk.Frame(self.f_adaptive, bg=bg)
        btn.pack(fill=tk.X, padx=10, pady=10)
        tk.Button(btn, text="Apply", command=self._ab_applica,
                  bg='#2ecc71', fg='white', font=('Arial', 9, 'bold')).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn, text="Cancel", command=self._ab_annulla).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

    @staticmethod
    def _smooth_boxcar(y, window, passes=3):
        """Media mobile ripetuta (≈ gaussiana per il TLC) via cumsum, O(N).
        Padding riflesso per ridurre le distorsioni ai bordi."""
        n = len(y)
        window = int(max(1, min(window, n)))
        if window <= 1:
            return y.astype(float).copy()
        if window % 2 == 0:
            window += 1
        half = window // 2
        out = y.astype(float)
        for _ in range(passes):
            padded = np.pad(out, half, mode='reflect')
            csum = np.cumsum(np.insert(padded, 0, 0.0))
            out = (csum[window:] - csum[:-window]) / window
        return out

    @staticmethod
    def _savgol(y, window, polyorder=2, deriv=0, dx=1.0):
        """Filtro Savitzky-Golay puro numpy: fit polinomiale locale.
        deriv=0 (default) → valore filtrato, preserva altezza e forma dei picchi
        meglio della media mobile — usato da Smoothing. deriv=1/2 → derivata
        prima/seconda esatta del polinomio locale nel punto centrale, in unità
        reali (divisa per dx**deriv, dx = passo della x) — usato da Derivative.
        I coefficienti di convoluzione sono la riga `deriv` di (AᵀA)⁻¹Aᵀ, che dà
        il coefficiente c_deriv del polinomio fit; la sua derivata d-esima in
        j=0 è deriv!·c_deriv (derivata del monomio j**deriv)."""
        n = len(y)
        window = int(window)
        if window % 2 == 0:
            window += 1
        if window > n:
            window = n if n % 2 == 1 else n - 1
        if window < 3 or window <= polyorder + 1 or deriv > polyorder:
            return y.astype(float).copy() if deriv == 0 else np.zeros_like(y, dtype=float)
        half = window // 2
        j = np.arange(-half, half + 1)
        A = np.vander(j, polyorder + 1, increasing=True)   # colonne j^0 … j^p
        kernel = np.linalg.pinv(A)[deriv]                   # coeff. per il valore/derivata centrale
        if deriv:
            from math import factorial
            kernel = kernel * (factorial(deriv) / (dx ** deriv))
        # Riflessione "dispari": estende il trend lineare ai bordi senza gomiti
        padded = np.pad(y.astype(float), half, mode='reflect', reflect_type='odd')
        return np.convolve(padded, kernel[::-1], mode='valid')

    # --- BASELINE ADATTIVA: finestra dallo slider (log) ---
    def _ab_window(self):
        n = len(self._ab_y)
        s = self._ab_s.get()               # 0 → finestra n (piatta); 1 → finestra 1 (segue)
        return int(max(1, round(n ** (1.0 - s))))

    def _ab_baseline_array(self):
        n = len(self._ab_y)
        w = self._ab_window()
        y = self._ab_y
        if w >= n:
            # Estremo "piatta": retta orizzontale sotto lo spettro
            return np.full_like(y, y.min())
        # Vincolo riferito a una versione leggermente denoised dello spettro: così
        # la baseline sta sotto il segnale ma non insegue i minimi del rumore
        # (nelle zone piatte passa per il centro del rumore → il risultato può
        #  scendere sotto zero, che è rumore sperimentale legittimo).
        w_ref = max(1, w // 8)
        y_ref = self._smooth_boxcar(y, w_ref) if w_ref > 1 else y
        z = y_ref.copy()
        for _ in range(12):
            z = self._smooth_boxcar(z, w)
            z = np.minimum(z, y_ref)
        return z

    # --- BASELINE ADATTIVA: apertura pannello ---
    def apri_baseline_adattiva(self):
        if self._refuse_if_panel_open("Adaptive Baseline"):
            return
        sel = self._selezione_effettiva()
        if len(sel) != 1:
            messagebox.showwarning("Adaptive Baseline", "Seleziona esattamente uno spettro.")
            return
        name = self.file_listbox.get(sel[0])
        df = self.spectra[name]['df']
        self._ab_name = name
        self._ab_x = df.index.to_numpy(dtype=float)
        self._ab_y = df[name].to_numpy(dtype=float)
        self._ab_label_nome.config(text=name)
        self._ab_s.set(0.0)

        self.ax.clear()
        self.v_line = self.v_text = None
        tipo = self.spectra[name]['info']['Type']
        if tipo == 'FTIR':
            self.ax.set_xlabel("Wavenumber (cm⁻¹)")
            self.ax.set_ylabel(self._ftir_ylabel([name]))
        elif tipo == 'Raman':
            self.ax.set_xlabel("Raman shift (cm⁻¹)")
            self.ax.set_ylabel("Intensity (A.U.)")
        elif tipo == 'Fluorescence':
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Intensity (A.U.)")
        else:
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Absorbance")
        self._time_xlabel(tipo)
        self.ax.grid(True, linestyle=':', alpha=0.6)

        # In anteprima mostriamo solo originale + baseline (stessa scala):
        # il risultato corretto appare solo dopo Apply, per non schiacciare l'asse Y
        self._ab_lines['orig'], = self.ax.plot(self._ab_x, self._ab_y,
                                               color='steelblue', alpha=0.6, lw=1.5, label=f'{name} (orig)')
        self._ab_lines['base'], = self.ax.plot(self._ab_x, np.zeros_like(self._ab_y),
                                               color='orange', lw=1.5, ls='--', label='Baseline')
        self.ax.legend(fontsize=8)
        if tipo == 'FTIR':
            self.ax.invert_xaxis()
        self._ab_aggiorna_preview()
        # Fissa la scala Y su quella dello spettro originale (la baseline vi rientra)
        margin = (self._ab_y.max() - self._ab_y.min()) * 0.05 or 0.05
        self.ax.set_ylim(self._ab_y.min() - margin, self._ab_y.max() + margin)
        self.canvas.draw()

        self.f_metadata.pack_forget()
        self.f_adaptive.pack(fill=tk.BOTH, expand=True)

    # --- BASELINE ADATTIVA: preview live (solo originale + baseline) ---
    def _ab_aggiorna_preview(self, *_):
        if self._ab_x is None or 'base' not in self._ab_lines:
            return
        base = self._ab_baseline_array()
        self._ab_lines['base'].set_ydata(base)
        self._ab_info.config(text=f"finestra ≈ {self._ab_window()} punti")
        self.canvas.draw_idle()

    # --- BASELINE ADATTIVA: applica ---
    def _ab_applica(self):
        base = self._ab_baseline_array()
        corr = self._round_sig(self._ab_y - base, sig=6)
        new_name = f"{self._ab_name}_abl"
        final_name = new_name
        counter = 2
        while final_name in self.spectra:
            final_name = f"{new_name}_{counter}"
            counter += 1
        new_info = dict(self.spectra[self._ab_name]['info'])
        new_info['Sample']         = final_name
        new_info['Derived from']   = self._ab_name
        new_info['Operation']      = 'Adaptive Baseline'
        new_info['Adapt']          = f"{self._ab_s.get():.2f}"
        new_info['Baseline Window'] = f"{self._ab_window()} pts"
        self.spectra[final_name] = {
            'df':   pd.DataFrame({final_name: corr}, index=self.spectra[self._ab_name]['df'].index),
            'info': new_info,
        }
        self._dirty = True
        self._ab_chiudi_pannello()
        self.aggiorna_vista()

    # --- BASELINE ADATTIVA: annulla ---
    def _ab_annulla(self):
        self._ab_chiudi_pannello()
        self.aggiorna_vista()

    # --- BASELINE ADATTIVA: chiude il pannello ---
    def _ab_chiudi_pannello(self):
        self._ab_name  = None
        self._ab_x     = None
        self._ab_y     = None
        self._ab_lines = {}
        self.f_adaptive.pack_forget()
        self.f_metadata.pack(fill=tk.BOTH, expand=True)

    # --- PANNELLO SMOOTHING: costruzione widget ---
    def _costruisci_pannello_smoothing(self):
        bg = '#f0f4f7'

        tk.Label(self.f_smooth, text="SMOOTHING",
                 font=('Arial', 10, 'bold'), bg=bg).pack(pady=(15, 2))
        self._sm_label_nome = tk.Label(self.f_smooth, text="",
                                       font=('Consolas', 9, 'italic'), bg=bg,
                                       wraplength=360, justify='left')
        self._sm_label_nome.pack(padx=10)

        ctrl = tk.Frame(self.f_smooth, bg=bg)
        ctrl.pack(fill=tk.X, padx=10, pady=8)
        row = tk.Frame(ctrl, bg=bg)
        row.pack(fill=tk.X, pady=4)
        tk.Label(row, text='Amount', width=6, anchor='w', bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
        self._sm_s = tk.DoubleVar(value=0.0)
        tk.Scale(row, variable=self._sm_s, from_=0.0, to=1.0, resolution=0.01,
                 orient=tk.HORIZONTAL, length=250, bg=bg,
                 font=('Consolas', 8), showvalue=True).pack(side=tk.LEFT)
        self._sm_s.trace_add('write', self._sm_aggiorna_preview)

        tk.Label(self.f_smooth, text="◀ nessuno          forte ▶",
                 font=('Consolas', 8), bg=bg, fg='#555555').pack()

        # Metodo di smoothing
        met_row = tk.Frame(ctrl, bg=bg)
        met_row.pack(fill=tk.X, pady=(8, 2))
        tk.Label(met_row, text='Method', width=6, anchor='w', bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
        self._sm_method = tk.StringVar(value='movavg')
        tk.Radiobutton(met_row, text='Moving avg', variable=self._sm_method, value='movavg',
                       bg=bg, font=('Consolas', 8), command=self._sm_aggiorna_preview).pack(side=tk.LEFT)
        tk.Radiobutton(met_row, text='Sav-Golay', variable=self._sm_method, value='savgol',
                       bg=bg, font=('Consolas', 8), command=self._sm_aggiorna_preview).pack(side=tk.LEFT)

        # Ordine del polinomio (solo Savitzky-Golay)
        poly_row = tk.Frame(ctrl, bg=bg)
        poly_row.pack(fill=tk.X, pady=2)
        tk.Label(poly_row, text='Poly', width=6, anchor='w', bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
        self._sm_poly = tk.IntVar(value=2)
        for p_val in (2, 3, 4):
            tk.Radiobutton(poly_row, text=str(p_val), variable=self._sm_poly, value=p_val,
                           bg=bg, font=('Consolas', 8), command=self._sm_aggiorna_preview).pack(side=tk.LEFT, padx=4)

        self._sm_info = tk.Label(self.f_smooth, text="", font=('Consolas', 8),
                                 bg=bg, fg='#555555', justify='left')
        self._sm_info.pack(padx=10, pady=(2, 4))

        btn = tk.Frame(self.f_smooth, bg=bg)
        btn.pack(fill=tk.X, padx=10, pady=10)
        tk.Button(btn, text="Apply", command=self._sm_applica,
                  bg='#2ecc71', fg='white', font=('Arial', 9, 'bold')).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn, text="Cancel", command=self._sm_annulla).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

    # --- SMOOTHING: finestra dallo slider ---
    def _sm_window(self):
        n = len(self._sm_y)
        s = self._sm_s.get()
        maxw = max(5, n // 10)          # finestra massima ~10% dei punti
        return int(max(1, round(maxw ** s)))   # s=0 → 1 (nessuno); s=1 → maxw

    def _sm_smoothed(self):
        w = self._sm_window()
        if self._sm_method.get() == 'savgol':
            p = self._sm_poly.get()
            win = max(w, p + 2)
            if win % 2 == 0:
                win += 1
            return self._savgol(self._sm_y, win, p)
        if w <= 1:
            return self._sm_y.copy()
        return self._smooth_boxcar(self._sm_y, w)

    def _sm_window_effettiva(self):
        """Finestra realmente usata (per l'etichetta e i metadati)."""
        w = self._sm_window()
        if self._sm_method.get() == 'savgol':
            p = self._sm_poly.get()
            win = max(w, p + 2)
            if win % 2 == 0:
                win += 1
            return win
        return w

    # --- SMOOTHING: apertura pannello ---
    def apri_smoothing(self):
        if self._refuse_if_panel_open("Smoothing"):
            return
        sel = self._selezione_effettiva()
        if len(sel) != 1:
            messagebox.showwarning("Smoothing", "Seleziona esattamente uno spettro.")
            return
        name = self.file_listbox.get(sel[0])
        df = self.spectra[name]['df']
        self._sm_name = name
        self._sm_x = df.index.to_numpy(dtype=float)
        self._sm_y = df[name].to_numpy(dtype=float)
        self._sm_label_nome.config(text=name)
        self._sm_s.set(0.0)

        self.ax.clear()
        self.v_line = self.v_text = None
        tipo = self.spectra[name]['info']['Type']
        if tipo == 'FTIR':
            self.ax.set_xlabel("Wavenumber (cm⁻¹)")
            self.ax.set_ylabel(self._ftir_ylabel([name]))
        elif tipo == 'Raman':
            self.ax.set_xlabel("Raman shift (cm⁻¹)")
            self.ax.set_ylabel("Intensity (A.U.)")
        elif tipo == 'Fluorescence':
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Intensity (A.U.)")
        else:
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Absorbance")
        self._time_xlabel(tipo)
        self.ax.grid(True, linestyle=':', alpha=0.6)

        self._sm_lines['orig'], = self.ax.plot(self._sm_x, self._sm_y,
                                               color='steelblue', alpha=0.4, lw=1.2, label=f'{name} (orig)')
        self._sm_lines['smooth'], = self.ax.plot(self._sm_x, self._sm_y.copy(),
                                                 color='green', lw=1.8, label=f'{name}_smooth')
        self.ax.legend(fontsize=8)
        if tipo == 'FTIR':
            self.ax.invert_xaxis()
        self._sm_aggiorna_preview()
        # Scala Y fissa su quella dell'originale (lo smoothing vi rientra)
        margin = (self._sm_y.max() - self._sm_y.min()) * 0.05 or 0.05
        self.ax.set_ylim(self._sm_y.min() - margin, self._sm_y.max() + margin)
        self.canvas.draw()

        self.f_metadata.pack_forget()
        self.f_smooth.pack(fill=tk.BOTH, expand=True)

    # --- SMOOTHING: preview live ---
    def _sm_aggiorna_preview(self, *_):
        if self._sm_x is None or 'smooth' not in self._sm_lines:
            return
        self._sm_lines['smooth'].set_ydata(self._sm_smoothed())
        if self._sm_method.get() == 'savgol':
            self._sm_info.config(text=f"Sav-Golay: finestra {self._sm_window_effettiva()} pt, ordine {self._sm_poly.get()}")
        else:
            self._sm_info.config(text=f"Moving avg: finestra ≈ {self._sm_window_effettiva()} pt")
        self.canvas.draw_idle()

    # --- SMOOTHING: applica ---
    def _sm_applica(self):
        smoothed = self._round_sig(self._sm_smoothed(), sig=6)
        new_name = f"{self._sm_name}_smooth"
        final_name = new_name
        counter = 2
        while final_name in self.spectra:
            final_name = f"{new_name}_{counter}"
            counter += 1
        metodo = ('Savitzky-Golay' if self._sm_method.get() == 'savgol' else 'Moving average')
        new_info = dict(self.spectra[self._sm_name]['info'])
        new_info['Sample']         = final_name
        new_info['Derived from']   = self._sm_name
        new_info['Operation']      = 'Smoothing'
        new_info['Smooth Method']  = metodo
        new_info['Smooth Window']  = f"{self._sm_window_effettiva()} pts"
        if self._sm_method.get() == 'savgol':
            new_info['Smooth Poly'] = str(self._sm_poly.get())
        self.spectra[final_name] = {
            'df':   pd.DataFrame({final_name: smoothed}, index=self.spectra[self._sm_name]['df'].index),
            'info': new_info,
        }
        self._dirty = True
        self._sm_chiudi_pannello()
        self.aggiorna_vista()

    # --- SMOOTHING: annulla ---
    def _sm_annulla(self):
        self._sm_chiudi_pannello()
        self.aggiorna_vista()

    # --- SMOOTHING: chiude il pannello ---
    def _sm_chiudi_pannello(self):
        self._sm_name  = None
        self._sm_x     = None
        self._sm_y     = None
        self._sm_lines = {}
        self.f_smooth.pack_forget()
        self.f_metadata.pack(fill=tk.BOTH, expand=True)

    # --- PANNELLO DERIVATA: costruzione widget ---
    def _costruisci_pannello_derivata(self):
        bg = '#f0f4f7'

        tk.Label(self.f_derivative, text="DERIVATIVE",
                 font=('Arial', 10, 'bold'), bg=bg).pack(pady=(15, 2))
        self._dv_label_nome = tk.Label(self.f_derivative, text="",
                                       font=('Consolas', 9, 'italic'), bg=bg,
                                       wraplength=360, justify='left')
        self._dv_label_nome.pack(padx=10)

        ctrl = tk.Frame(self.f_derivative, bg=bg)
        ctrl.pack(fill=tk.X, padx=10, pady=8)

        # Ordine della derivata
        order_row = tk.Frame(ctrl, bg=bg)
        order_row.pack(fill=tk.X, pady=(0, 4))
        tk.Label(order_row, text='Order', width=6, anchor='w', bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
        self._dv_order = tk.IntVar(value=1)
        tk.Radiobutton(order_row, text='1st', variable=self._dv_order, value=1,
                       bg=bg, font=('Consolas', 8), command=self._dv_aggiorna_preview).pack(side=tk.LEFT)
        tk.Radiobutton(order_row, text='2nd', variable=self._dv_order, value=2,
                       bg=bg, font=('Consolas', 8), command=self._dv_aggiorna_preview).pack(side=tk.LEFT)

        # Smoothing (finestra Savitzky-Golay): una derivata "grezza" (finestra minima)
        # amplifica il rumore, per questo è sempre filtrata via fit polinomiale locale.
        row = tk.Frame(ctrl, bg=bg)
        row.pack(fill=tk.X, pady=4)
        tk.Label(row, text='Smooth', width=6, anchor='w', bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
        self._dv_s = tk.DoubleVar(value=0.6)   # una derivata "grezza" (finestra minima) è quasi solo rumore
        tk.Scale(row, variable=self._dv_s, from_=0.0, to=1.0, resolution=0.01,
                 orient=tk.HORIZONTAL, length=250, bg=bg,
                 font=('Consolas', 8), showvalue=True).pack(side=tk.LEFT)
        self._dv_s.trace_add('write', self._dv_aggiorna_preview)

        tk.Label(self.f_derivative, text="◀ noisy          smooth ▶",
                 font=('Consolas', 8), bg=bg, fg='#555555').pack()

        # Ordine del polinomio Savitzky-Golay
        poly_row = tk.Frame(ctrl, bg=bg)
        poly_row.pack(fill=tk.X, pady=(8, 2))
        tk.Label(poly_row, text='Poly', width=6, anchor='w', bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
        self._dv_poly = tk.IntVar(value=2)
        for p_val in (2, 3, 4):
            tk.Radiobutton(poly_row, text=str(p_val), variable=self._dv_poly, value=p_val,
                           bg=bg, font=('Consolas', 8), command=self._dv_aggiorna_preview).pack(side=tk.LEFT, padx=4)

        self._dv_info = tk.Label(self.f_derivative, text="", font=('Consolas', 8),
                                 bg=bg, fg='#555555', justify='left')
        self._dv_info.pack(padx=10, pady=(2, 4))

        btn = tk.Frame(self.f_derivative, bg=bg)
        btn.pack(fill=tk.X, padx=10, pady=10)
        tk.Button(btn, text="Apply", command=self._dv_applica,
                  bg='#2ecc71', fg='white', font=('Arial', 9, 'bold')).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn, text="Cancel", command=self._dv_annulla).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

    # --- DERIVATA: finestra Savitzky-Golay dallo slider ---
    def _dv_window(self):
        n = len(self._dv_y)
        s = self._dv_s.get()
        maxw = max(5, n // 10)          # finestra massima ~10% dei punti
        return int(max(1, round(maxw ** s)))   # s=0 → 1 (minima); s=1 → maxw

    def _dv_poly_effettivo(self):
        """Il polinomio deve avere grado ≥ ordine della derivata, altrimenti
        la derivata richiesta è identicamente nulla."""
        return max(self._dv_poly.get(), self._dv_order.get())

    def _dv_window_effettiva(self):
        p = self._dv_poly_effettivo()
        win = max(self._dv_window(), p + 2)
        if win % 2 == 0:
            win += 1
        return win

    def _dv_derivata(self):
        order = self._dv_order.get()
        poly = self._dv_poly_effettivo()
        win = self._dv_window_effettiva()
        dx = float(np.median(np.abs(np.diff(self._dv_x))))
        return self._savgol(self._dv_y, win, poly, deriv=order, dx=dx)

    # --- DERIVATA: apertura pannello ---
    def apri_derivata(self):
        if self._refuse_if_panel_open("Derivative"):
            return
        sel = self._selezione_effettiva()
        if len(sel) != 1:
            messagebox.showwarning("Derivative", "Seleziona esattamente uno spettro.")
            return
        name = self.file_listbox.get(sel[0])
        df = self.spectra[name]['df']
        self._dv_name = name
        self._dv_x = df.index.to_numpy(dtype=float)
        self._dv_y = df[name].to_numpy(dtype=float)
        self._dv_label_nome.config(text=name)
        self._dv_order.set(1)
        self._dv_poly.set(2)
        self._dv_s.set(0.6)

        self.ax.clear()
        self.v_line = self.v_text = None
        tipo = self.spectra[name]['info']['Type']
        if tipo == 'FTIR':
            self.ax.set_xlabel("Wavenumber (cm⁻¹)")
        elif tipo == 'Raman':
            self.ax.set_xlabel("Raman shift (cm⁻¹)")
        else:
            self.ax.set_xlabel("Wavelength (nm)")
        self._time_xlabel(tipo)
        self.ax.set_ylabel("d/dx")
        self.ax.grid(True, linestyle=':', alpha=0.6)
        self.ax.axhline(0, color='gray', lw=0.8, ls=':')

        self._dv_lines['deriv'], = self.ax.plot(self._dv_x, np.zeros_like(self._dv_y),
                                                color='purple', lw=1.5, label=f'{name}_deriv')
        self.ax.legend(fontsize=8)
        if tipo == 'FTIR':
            self.ax.invert_xaxis()
        self._dv_aggiorna_preview()
        self.canvas.draw()

        self.f_metadata.pack_forget()
        self.f_derivative.pack(fill=tk.BOTH, expand=True)

    # --- DERIVATA: preview live ---
    def _dv_aggiorna_preview(self, *_):
        if self._dv_x is None or 'deriv' not in self._dv_lines:
            return
        y = self._dv_derivata()
        self._dv_lines['deriv'].set_ydata(y)
        margin = (y.max() - y.min()) * 0.05 or 0.05
        self.ax.set_ylim(y.min() - margin, y.max() + margin)
        ordinale = '1st' if self._dv_order.get() == 1 else '2nd'
        self._dv_info.config(
            text=f"{ordinale} derivative — Sav-Golay: window {self._dv_window_effettiva()} pt, poly {self._dv_poly_effettivo()}")
        self.canvas.draw_idle()

    # --- DERIVATA: applica ---
    def _dv_applica(self):
        deriv = self._round_sig(self._dv_derivata(), sig=6)
        order = self._dv_order.get()
        new_name = f"{self._dv_name}_d{order}"
        final_name = new_name
        counter = 2
        while final_name in self.spectra:
            final_name = f"{new_name}_{counter}"
            counter += 1
        new_info = dict(self.spectra[self._dv_name]['info'])
        new_info['Sample']         = final_name
        new_info['Derived from']   = self._dv_name
        new_info['Operation']      = f"{'1st' if order == 1 else '2nd'} derivative"
        new_info['Deriv Method']   = 'Savitzky-Golay'
        new_info['Deriv Window']   = f"{self._dv_window_effettiva()} pts"
        new_info['Deriv Poly']     = str(self._dv_poly_effettivo())
        self.spectra[final_name] = {
            'df':   pd.DataFrame({final_name: deriv}, index=self.spectra[self._dv_name]['df'].index),
            'info': new_info,
        }
        self._dirty = True
        self._dv_chiudi_pannello()
        self.aggiorna_vista()

    # --- DERIVATA: annulla ---
    def _dv_annulla(self):
        self._dv_chiudi_pannello()
        self.aggiorna_vista()

    # --- DERIVATA: chiude il pannello ---
    def _dv_chiudi_pannello(self):
        self._dv_name  = None
        self._dv_x     = None
        self._dv_y     = None
        self._dv_lines = {}
        self.f_derivative.pack_forget()
        self.f_metadata.pack(fill=tk.BOTH, expand=True)

    # --- PANNELLO SHIFT / SCALE: costruzione widget ---
    def _costruisci_pannello_shift_scale(self):
        bg = '#f0f4f7'

        tk.Label(self.f_shiftscale, text="SHIFT / SCALE",
                 font=('Arial', 10, 'bold'), bg=bg).pack(pady=(15, 2))
        self._ss_label_nomi = tk.Label(self.f_shiftscale, text="",
                                       font=('Consolas', 9, 'italic'),
                                       bg=bg, wraplength=360, justify='left')
        self._ss_label_nomi.pack(padx=10)

        ctrl = tk.Frame(self.f_shiftscale, bg=bg)
        ctrl.pack(fill=tk.X, padx=10, pady=8)
        self._ss_factor_var = tk.StringVar(value='1')
        self._ss_offset_var = tk.StringVar(value='0')
        for label, var in (('Factor', self._ss_factor_var), ('Offset', self._ss_offset_var)):
            row = tk.Frame(ctrl, bg=bg)
            row.pack(fill=tk.X, pady=4)
            tk.Label(row, text=label, width=7, anchor='w', bg=bg,
                     font=('Consolas', 10)).pack(side=tk.LEFT)
            tk.Entry(row, textvariable=var, width=12,
                     font=('Consolas', 10)).pack(side=tk.LEFT, padx=4)
            var.trace_add('write', self._ss_aggiorna_preview)

        tk.Label(self.f_shiftscale, text="Y_new = Y × Factor + Offset",
                 font=('Consolas', 8), bg=bg, fg='#555555').pack(padx=10)
        self._ss_info = tk.Label(self.f_shiftscale, text="", font=('Consolas', 8),
                                 bg=bg, fg='#555555', wraplength=360, justify='left')
        self._ss_info.pack(padx=10, pady=(2, 4))

        btn = tk.Frame(self.f_shiftscale, bg=bg)
        btn.pack(fill=tk.X, padx=10, pady=10)
        tk.Button(btn, text="Apply", command=self._ss_applica,
                  bg='#2ecc71', fg='white', font=('Arial', 9, 'bold')).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn, text="Cancel", command=self._ss_annulla).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

    # --- SHIFT / SCALE: apertura pannello ---
    def apri_shift_scale(self):
        if self._refuse_if_panel_open("Shift / Scale"):
            return
        sel = self._selezione_effettiva()
        if not sel:
            messagebox.showwarning("Shift / Scale", "Select at least one spectrum.")
            return
        names = [self.file_listbox.get(i) for i in sel]
        types = {self.spectra[n]['info']['Type'] for n in names}
        if len(types) > 1:
            messagebox.showwarning("Shift / Scale", f"The selected spectra have different types: {', '.join(types)}.")
            return
        tipo = next(iter(types))
        self._ss_names = names
        self._ss_label_nomi.config(text=', '.join(names))
        self._ss_factor_var.set('1')
        self._ss_offset_var.set('0')

        self.ax.clear()
        self.v_line = self.v_text = None
        if tipo == 'FTIR':
            self.ax.set_xlabel("Wavenumber (cm⁻¹)")
            self.ax.set_ylabel(self._ftir_ylabel(names))
        elif tipo == 'Raman':
            self.ax.set_xlabel("Raman shift (cm⁻¹)")
            self.ax.set_ylabel("Intensity (A.U.)")
        elif tipo == 'Fluorescence':
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Intensity (A.U.)")
        else:
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Absorbance")
        self._time_xlabel(tipo)
        self.ax.grid(True, linestyle=':', alpha=0.6)

        # Gli altri spettri visibili (stesso tipo) restano disegnati fermi come riferimento, con il
        # colore che hanno nella vista normale: lo scopo è riscalare uno spettro rispetto a un altro.
        colors = plt.rcParams['axes.prop_cycle'].by_key()['color']
        visibili = [n for n in self.spectra if n not in self._hidden_spectra]
        self._ss_ref_y = []
        for i, name in enumerate(visibili):
            if name in names or self.spectra[name]['info']['Type'] != tipo:
                continue
            df = self.spectra[name]['df']
            y = df[name].to_numpy(dtype=float)
            self.ax.plot(df.index.to_numpy(dtype=float), y, color=colors[i % len(colors)],
                         lw=1.5, label=name)
            self._ss_ref_y.extend(y[np.isfinite(y)])
        for name in names:
            color = colors[visibili.index(name) % len(colors)] if name in visibili else colors[0]
            df = self.spectra[name]['df']
            x = df.index.to_numpy(dtype=float)
            y = df[name].to_numpy(dtype=float)
            self._ss_lines[f'{name}_orig'], = self.ax.plot(x, y, color=color, alpha=0.25, lw=1.2, ls='--')
            self._ss_lines[f'{name}_new'], = self.ax.plot(x, y, color=color, lw=1.8, label=f'{name}_ss')
        self.ax.legend(fontsize=8)
        if tipo == 'FTIR':
            self.ax.invert_xaxis()
        self.canvas.draw()

        self.f_metadata.pack_forget()
        self.f_shiftscale.pack(fill=tk.BOTH, expand=True)

    # --- SHIFT / SCALE: legge i parametri (None se non numerici) ---
    def _ss_parametri(self):
        try:
            factor = float(self._ss_factor_var.get().replace(',', '.'))
            offset = float(self._ss_offset_var.get().replace(',', '.'))
        except ValueError:
            return None
        return factor, offset

    # --- SHIFT / SCALE: preview live ---
    def _ss_aggiorna_preview(self, *_):
        if not self._ss_names or not self._ss_lines:
            return
        par = self._ss_parametri()
        if par is None:
            return
        factor, offset = par
        all_y = list(self._ss_ref_y)
        for name in self._ss_names:
            y = self.spectra[name]['df'][name].to_numpy(dtype=float) * factor + offset
            self._ss_lines[f'{name}_new'].set_ydata(y)
            orig = self._ss_lines[f'{name}_orig'].get_ydata()
            all_y.extend(y[np.isfinite(y)])
            all_y.extend(orig[np.isfinite(orig)])
        self._ss_info.config(text=f"Factor {factor:g}, offset {offset:g}")
        if all_y:
            mn, mx = min(all_y), max(all_y)
            margin = (mx - mn) * 0.05 or 0.05
            self.ax.set_ylim(mn - margin, mx + margin)
        self.canvas.draw_idle()

    # --- SHIFT / SCALE: applica (nuovi spettri, gli originali restano intatti) ---
    def _ss_applica(self):
        par = self._ss_parametri()
        if par is None:
            messagebox.showwarning("Shift / Scale", "Enter numeric values for Factor and Offset.")
            return
        factor, offset = par
        if factor == 1 and offset == 0:
            messagebox.showwarning("Shift / Scale", "Factor 1 and offset 0 leave the spectrum unchanged.")
            return
        for name in self._ss_names:
            df = self.spectra[name]['df']
            y = self._round_sig(df[name].to_numpy(dtype=float) * factor + offset, sig=6)
            new_name = f"{name}_ss"
            final_name = new_name
            counter = 2
            while final_name in self.spectra:
                final_name = f"{new_name}_{counter}"
                counter += 1
            new_info = dict(self.spectra[name]['info'])
            new_info['Sample']    = final_name
            new_info['Source']    = name
            new_info['Operation'] = 'Shift / Scale'
            new_info['Factor']    = f"{factor:g}"
            new_info['Offset']    = f"{offset:g}"
            self.spectra[final_name] = {
                'df':   pd.DataFrame({final_name: y}, index=df.index),
                'info': new_info,
            }
            self._dirty = True
        self._ss_chiudi_pannello()
        self.aggiorna_vista()

    # --- SHIFT / SCALE: annulla ---
    def _ss_annulla(self):
        self._ss_chiudi_pannello()
        self.aggiorna_vista()

    # --- SHIFT / SCALE: chiude il pannello ---
    def _ss_chiudi_pannello(self):
        self._ss_names = []
        self._ss_lines = {}
        self.f_shiftscale.pack_forget()
        self.f_metadata.pack(fill=tk.BOTH, expand=True)

    # --- PANNELLO DECONVOLUZIONE: costruzione widget ---
    @staticmethod
    def _lorentzian(x, A, x0, w):
        """Lorentziana: A = altezza del picco, x0 = centro, w = FWHM."""
        hw = w / 2.0
        return A * hw * hw / ((x - x0) ** 2 + hw * hw)

    @staticmethod
    def _pseudovoigt(x, A, x0, w, eta):
        """pseudo-Voigt (altezza-normalizzata): A[η·Lorentz + (1−η)·Gauss].
        η=1 → lorentziana pura; η=0 → gaussiana pura. Stessa FWHM w, stessa altezza A."""
        hw = w / 2.0
        lor = hw * hw / ((x - x0) ** 2 + hw * hw)
        gau = np.exp(-4.0 * np.log(2.0) * (x - x0) ** 2 / (w * w))
        return A * (eta * lor + (1.0 - eta) * gau)

    @staticmethod
    def _pv_area(A, w, eta):
        """Area analitica di una pseudo-Voigt altezza-normalizzata."""
        lor = np.pi * w / 2.0
        gau = 0.5 * w * np.sqrt(np.pi / np.log(2.0))
        return A * (eta * lor + (1.0 - eta) * gau)

    def _costruisci_pannello_deconv(self):
        bg = '#f0f4f7'

        tk.Label(self.f_deconv, text="DECONVOLUTION (Lorentzian)",
                 font=('Arial', 10, 'bold'), bg=bg).pack(pady=(15, 2))
        self._dc_label_nome = tk.Label(self.f_deconv, text="",
                                       font=('Consolas', 9, 'italic'), bg=bg,
                                       wraplength=360, justify='left')
        self._dc_label_nome.pack(padx=10)

        # Modalità aggiunta/rimozione picchi: un tasto dedicato invece di un click
        # sempre "armato", così si può guardare/zoomare il grafico senza piazzare
        # picchi per sbaglio, ed è un punto naturale per sbloccare pan/zoom della
        # toolbar se erano rimasti attivi (altrimenti il click risulta silenziosamente
        # ignorato e sembra che "non succeda nulla").
        self._dc_add_mode = tk.BooleanVar(value=True)
        tk.Checkbutton(self.f_deconv, text="✏ Add/remove peaks (click on the graph)",
                       variable=self._dc_add_mode, bg=bg, font=('Consolas', 9),
                       command=self._dc_disattiva_toolbar_mode).pack(padx=10, pady=(4, 0), anchor='w')
        tk.Label(self.f_deconv,
                 text="Left click: add peak   •   Right click: remove nearest",
                 font=('Consolas', 8), bg=bg, fg='#555555', justify='left').pack(padx=10, pady=(0, 2))

        # Zona di interesse per il fit: due linee trascinabili sul grafico,
        # oppure inserimento diretto dei valori (stesso pattern del pannello Trim)
        tk.Label(self.f_deconv, text="Fit range:",
                 font=('Consolas', 8), bg=bg, fg='#555555', justify='left').pack(padx=10, anchor='w')
        dc_range_row = tk.Frame(self.f_deconv, bg=bg)
        dc_range_row.pack(padx=10, pady=(2, 0))
        tk.Label(dc_range_row, text="From", bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
        self._dc_entry_lo = tk.Entry(dc_range_row, width=9, font=('Consolas', 9), justify='center')
        self._dc_entry_lo.pack(side=tk.LEFT, padx=(4, 12))
        tk.Label(dc_range_row, text="To", bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
        self._dc_entry_hi = tk.Entry(dc_range_row, width=9, font=('Consolas', 9), justify='center')
        self._dc_entry_hi.pack(side=tk.LEFT, padx=(4, 0))
        for entry in (self._dc_entry_lo, self._dc_entry_hi):
            entry.bind('<Return>', self._dc_entry_commit)
            entry.bind('<FocusOut>', self._dc_entry_commit)
        self._dc_range_label = tk.Label(self.f_deconv, text="—",
                                        font=('Consolas', 8), bg=bg, fg='#555555')
        self._dc_range_label.pack(pady=(2, 0))

        # Profilo di forma
        shape_row = tk.Frame(self.f_deconv, bg=bg)
        shape_row.pack(fill=tk.X, padx=10, pady=(2, 0))
        tk.Label(shape_row, text='Profile', width=7, anchor='w', bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
        self._dc_shape = tk.StringVar(value='pv')
        for lbl, val in [('Lorentz', 'lorentz'), ('Gauss', 'gauss'), ('p-Voigt', 'pv')]:
            tk.Radiobutton(shape_row, text=lbl, variable=self._dc_shape, value=val,
                           bg=bg, font=('Consolas', 8),
                           command=self._dc_cambia_shape).pack(side=tk.LEFT)

        btn1 = tk.Frame(self.f_deconv, bg=bg)
        btn1.pack(fill=tk.X, padx=10, pady=(2, 0))
        tk.Button(btn1, text="Fit", command=self._dc_fit,
                  bg='#42a5f5', fg='white', font=('Arial', 9, 'bold')).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn1, text="Clear peaks", command=self._dc_clear).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        # Risultati: Text selezionabile + copia in clipboard
        self._dc_info = tk.Text(self.f_deconv, height=8, font=('Consolas', 8),
                                bg='#ffffff', fg='#333333', wrap='none', bd=1, relief='solid')
        self._dc_info.pack(padx=10, pady=(6, 2), fill=tk.X)
        self._dc_set_info("Nessun picco.")
        tk.Button(self.f_deconv, text="Copy results", command=self._dc_copia_risultati,
                  font=('Arial', 8)).pack(padx=10, pady=(0, 4), anchor='e')

        btn2 = tk.Frame(self.f_deconv, bg=bg)
        btn2.pack(fill=tk.X, padx=10, pady=10)
        tk.Button(btn2, text="Apply", command=self._dc_applica,
                  bg='#2ecc71', fg='white', font=('Arial', 9, 'bold')).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn2, text="Cancel", command=self._dc_annulla).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

    # --- DECONVOLUZIONE: apertura pannello ---
    def apri_deconvoluzione(self, restore=None):
        """Apre il pannello sullo spettro selezionato con picchi vuoti (uso normale, da
        menu/pulsante), oppure - se 'restore' è passato (da apri_sessione, per riprendere
        un fit sospeso salvato con Save Session) - sullo spettro e con lo stato (picchi,
        range, forma, offset) che aveva al momento del salvataggio, senza richiedere una
        selezione in lista."""
        if self._refuse_if_panel_open("Deconvolution"):
            return
        if restore is None:
            sel = self._selezione_effettiva()
            if len(sel) != 1:
                messagebox.showwarning("Deconvolution", "Seleziona esattamente uno spettro.")
                return
            name = self.file_listbox.get(sel[0])
        else:
            name = restore['spectrum']
            if name not in self.spectra:
                messagebox.showwarning(
                    "Deconvolution",
                    f"Lo spettro '{name}' del fit sospeso salvato non è più presente.")
                return
        df = self.spectra[name]['df']
        self._dc_name = name
        self._dc_x = df.index.to_numpy(dtype=float)
        self._dc_y = df[name].to_numpy(dtype=float)
        if restore is None:
            self._dc_peaks  = []
            self._dc_offset = 0.0
            self._dc_fitted = False
            self._dc_range  = [float(self._dc_x.min()), float(self._dc_x.max())]
        else:
            self._dc_peaks  = [dict(pk) for pk in restore['peaks']]
            self._dc_offset = restore['offset']
            self._dc_fitted = restore['fitted']
            self._dc_range  = list(restore['range'])
        self._dc_drag   = None
        self._dc_drag_moved = False
        self._dc_add_mode.set(True)
        self._dc_label_nome.config(text=name)
        self._dc_disattiva_toolbar_mode()   # pan/zoom rimasto attivo da un altro pannello bloccherebbe i click

        self._dc_cids = [
            self.canvas.mpl_connect('button_press_event',   self._dc_press),
            self.canvas.mpl_connect('motion_notify_event',  self._dc_drag_move),
            self.canvas.mpl_connect('button_release_event', self._dc_drag_stop),
        ]
        if restore is not None:
            # .set() da codice non invoca il -command del Radiobutton (parte solo dal
            # click utente): aggiorna solo quale forma appare selezionata, senza toccare
            # gli η già ripristinati sopra per ciascun picco.
            self._dc_shape.set(restore['shape'])
        self._dc_ridisegna()

        self.f_metadata.pack_forget()
        self.f_deconv.pack(fill=tk.BOTH, expand=True)

    # --- DECONVOLUZIONE: gestione mouse (linee intervallo + picchi) ---
    def _dc_disattiva_toolbar_mode(self):
        """Spegne pan/zoom della toolbar se attivi: altrimenti il primo click sul grafico
        viene ignorato in silenzio (matplotlib lo intercetta per il pan/zoom) e sembra che
        il click 'non faccia nulla' — capita spesso dopo aver usato lo zoom per ispezionare
        lo spettro prima di piazzare i picchi."""
        mode = getattr(self.toolbar.mode, 'value', self.toolbar.mode)
        if mode == 'pan/zoom':
            self.toolbar.pan()
        elif mode == 'zoom rect':
            self.toolbar.zoom()

    def _dc_aggiungi_picco(self, x0):
        x0 = float(x0)
        idx = int(np.argmin(np.abs(self._dc_x - x0)))
        A = max(float(self._dc_y[idx]) - self._dc_offset, 1e-6)
        w = (self._dc_x.max() - self._dc_x.min()) * 0.02
        self._dc_peaks.append({'x0': x0, 'A': A, 'w': w, 'eta': self._dc_eta_default()})
        self._dc_fitted = False
        self._dc_ridisegna()

    def _dc_press(self, event):
        if event.inaxes != self.ax or event.xdata is None:
            return
        if self.toolbar.mode:        # ignora se zoom/pan attivo
            return
        # Priorità: se vicino a una linea dell'intervallo, inizia il trascinamento (ma se il
        # mouse non si sposta prima del rilascio, _dc_drag_stop lo tratta come un click e
        # aggiunge comunque un picco lì — altrimenti un peak vicino al bordo del range,
        # ora esteso di default a tutto lo spettro, non sarebbe mai selezionabile)
        if event.button == 1:
            for key, line in [('a', self._dc_va), ('b', self._dc_vb)]:
                if line is not None:
                    x_disp = self.ax.transData.transform((line.get_xdata()[0], 0))[0]
                    if abs(event.x - x_disp) < 8:
                        self._dc_drag = key
                        self._dc_drag_moved = False
                        return
            # altrimenti aggiungi un picco (se la modalità è attiva)
            if self._dc_add_mode.get():
                self._dc_aggiungi_picco(event.xdata)
        elif event.button == 3 and self._dc_peaks and self._dc_add_mode.get():
            centers = np.array([pk['x0'] for pk in self._dc_peaks])
            i = int(np.argmin(np.abs(centers - event.xdata)))
            del self._dc_peaks[i]
            self._dc_fitted = False
            self._dc_ridisegna()

    def _dc_drag_move(self, event):
        if self._dc_drag is None or event.inaxes != self.ax or event.xdata is None:
            return
        xv = self._dc_snap(event.xdata)
        lo, hi = min(self._dc_range), max(self._dc_range)
        if self._dc_drag == 'a':
            if xv >= hi:
                return
            self._dc_range[0] = xv
            self._dc_va.set_xdata([xv, xv])
        else:
            if xv <= lo:
                return
            self._dc_range[1] = xv
            self._dc_vb.set_xdata([xv, xv])
        self._dc_drag_moved = True
        self._dc_aggiorna_range_label()
        self.canvas.draw_idle()

    def _dc_drag_stop(self, event):
        # Click fermo vicino a una linea (nessun trascinamento effettivo): trattalo come
        # un normale click per aggiungere un picco, invece di non fare nulla.
        if (self._dc_drag is not None and not self._dc_drag_moved and self._dc_add_mode.get()
                and event is not None and event.inaxes == self.ax and event.xdata is not None):
            self._dc_aggiungi_picco(event.xdata)
        self._dc_drag = None
        self._dc_drag_moved = False

    def _dc_snap(self, xv):
        """Aggancia un valore x al punto dati più vicino (come nel pannello Trim):
        la zona di interesse per il fit cade sempre su un campione reale."""
        idx = int(np.argmin(np.abs(self._dc_x - xv)))
        return float(self._dc_x[idx])

    def _dc_aggiorna_range_label(self):
        if self._dc_range is None:
            return
        lo, hi = min(self._dc_range), max(self._dc_range)
        for entry, val in ((self._dc_entry_lo, lo), (self._dc_entry_hi, hi)):
            entry.delete(0, tk.END)
            entry.insert(0, f"{val:.4g}")
        n = int(np.sum((self._dc_x >= lo) & (self._dc_x <= hi)))
        self._dc_range_label.config(text=f"{n} points in fit range")

    # --- DECONVOLUZIONE: inserimento diretto della zona di interesse da tastiera ---
    def _dc_entry_commit(self, event=None):
        if self._dc_range is None:
            return
        try:
            lo_val = float(self._dc_entry_lo.get())
            hi_val = float(self._dc_entry_hi.get())
        except ValueError:
            self._dc_aggiorna_range_label()   # testo non numerico: ripristina i valori correnti
            return
        lo_val, hi_val = self._dc_snap(min(lo_val, hi_val)), self._dc_snap(max(lo_val, hi_val))
        if lo_val == hi_val:
            idx = int(np.argmin(np.abs(self._dc_x - lo_val)))
            if idx < len(self._dc_x) - 1:
                hi_val = float(self._dc_x[idx + 1])
            elif idx > 0:
                lo_val = float(self._dc_x[idx - 1])
        self._dc_range = [lo_val, hi_val]
        self._dc_ridisegna()

    def _dc_eta_default(self):
        return {'lorentz': 1.0, 'gauss': 0.0, 'pv': 0.5}[self._dc_shape.get()]

    def _dc_set_info(self, txt):
        self._dc_info.delete('1.0', 'end')
        self._dc_info.insert('1.0', txt)

    def _dc_copia_risultati(self):
        txt = self._dc_info.get('1.0', 'end').strip()
        if txt:
            self.root.clipboard_clear()
            self.root.clipboard_append(txt)

    def _dc_cambia_shape(self):
        # Reimposta η dei picchi al default della forma scelta e invalida il fit
        eta = self._dc_eta_default()
        for pk in self._dc_peaks:
            pk['eta'] = eta
        self._dc_fitted = False
        self._dc_ridisegna()

    # --- DECONVOLUZIONE: fit non-lineare (scipy) ---
    def _dc_fit(self):
        if not self._dc_peaks:
            messagebox.showwarning("Deconvolution", "Aggiungi almeno un picco (clic sul grafico).")
            return
        try:
            from scipy.optimize import curve_fit
        except ImportError:
            messagebox.showerror("Deconvolution",
                "Il fit richiede scipy, che non risulta installato.\n"
                "Installa con:  pip install scipy")
            return

        # Restringi il fit all'intervallo selezionato
        lo_r, hi_r = min(self._dc_range), max(self._dc_range)
        mask = (self._dc_x >= lo_r) & (self._dc_x <= hi_r)
        shape = self._dc_shape.get()
        fit_eta = (shape == 'pv')
        per = 4 if fit_eta else 3     # parametri per picco
        eta_fisso = 1.0 if shape == 'lorentz' else 0.0
        if mask.sum() < per * len(self._dc_peaks) + 1:
            messagebox.showwarning("Deconvolution",
                "L'intervallo selezionato ha troppi pochi punti per il numero di picchi.")
            return
        x, y = self._dc_x[mask], self._dc_y[mask]
        npk = len(self._dc_peaks)
        xr = x.max() - x.min()
        p0, lo, hi = [], [], []
        for pk in self._dc_peaks:
            A0  = max(pk['A'], 0.0)
            x00 = min(max(pk['x0'], x.min()), x.max())
            w0  = min(max(pk['w'], xr * 1e-4), xr)
            p0 += [A0, x00, w0]
            lo += [0.0,    x.min(), xr * 1e-4]
            hi += [np.inf, x.max(), xr]
            if fit_eta:
                e0 = min(max(pk.get('eta', 0.5), 0.0), 1.0)
                p0.append(e0); lo.append(0.0); hi.append(1.0)
        p0.append(max(self._dc_offset, 0.0)); lo.append(0.0); hi.append(np.inf)  # offset ≥ 0

        def model(xx, *p):
            s = np.full_like(xx, p[-1], dtype=float)
            for i in range(npk):
                b = i * per
                A, x0, w = p[b:b+3]
                eta = p[b+3] if fit_eta else eta_fisso
                s += self._pseudovoigt(xx, A, x0, w, eta)
            return s

        try:
            popt, _ = curve_fit(model, x, y, p0=p0, bounds=(lo, hi), maxfev=20000)
        except Exception as e:
            messagebox.showerror("Deconvolution", f"Fit non riuscito: {e}")
            return

        nuovi = []
        for i in range(npk):
            b = i * per
            eta = popt[b+3] if fit_eta else eta_fisso
            nuovi.append({'A': popt[b], 'x0': popt[b+1], 'w': abs(popt[b+2]), 'eta': eta})
        self._dc_peaks = nuovi
        self._dc_offset = float(popt[-1])
        self._dc_fitted = True
        self._dc_ridisegna()

    # --- DECONVOLUZIONE: (ri)disegna spettro, componenti e somma ---
    def _dc_ridisegna(self):
        self.ax.clear()
        self.v_line = self.v_text = None
        x, y = self._dc_x, self._dc_y
        tipo = self.spectra[self._dc_name]['info']['Type']
        if tipo == 'FTIR':
            self.ax.set_xlabel("Wavenumber (cm⁻¹)")
            self.ax.set_ylabel(self._ftir_ylabel([self._dc_name]))
        elif tipo == 'Raman':
            self.ax.set_xlabel("Raman shift (cm⁻¹)")
            self.ax.set_ylabel("Intensity (A.U.)")
        elif tipo == 'Fluorescence':
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Intensity (A.U.)")
        else:
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Absorbance")
        self._time_xlabel(tipo)
        self.ax.grid(True, linestyle=':', alpha=0.6)

        self.ax.plot(x, y, color='steelblue', alpha=0.5, lw=1.5, label=f'{self._dc_name}')

        # Il fit (somma e componenti) viene disegnato solo dentro la zona di interesse:
        # è lì che curve_fit ottimizza i parametri, fuori da quella finestra la curva non
        # ha significato ed estenderla a tutto lo spettro sarebbe fuorviante.
        lo_r, hi_r = min(self._dc_range), max(self._dc_range)
        mask = (x >= lo_r) & (x <= hi_r)

        total = np.full_like(x, self._dc_offset, dtype=float)
        colors = plt.rcParams['axes.prop_cycle'].by_key()['color']
        righe = []
        for i, pk in enumerate(self._dc_peaks):
            eta = pk.get('eta', 1.0)
            comp = self._pseudovoigt(x, pk['A'], pk['x0'], pk['w'], eta)
            total = total + comp
            # Componente = profilo puro (sempre ≥ 0), disegnato da zero
            self.ax.plot(x[mask], comp[mask], color=colors[i % len(colors)],
                         lw=1.0, ls='--', alpha=0.8)
            self.ax.axvline(pk['x0'], color=colors[i % len(colors)], lw=0.6, alpha=0.4)
            area = self._pv_area(pk['A'], pk['w'], eta)
            eta_txt = f"  η={eta:.2f}" if self._dc_shape.get() == 'pv' else ""
            righe.append(f"P{i+1}: x0={pk['x0']:.1f}  FWHM={pk['w']:.1f}  A={pk['A']:.3f}  area={area:.2f}{eta_txt}")

        if self._dc_peaks:
            self.ax.plot(x[mask], total[mask], color='red', lw=1.8,
                         label='fit' if self._dc_fitted else 'guess')

        if self._dc_peaks and self._dc_fitted:
            ss_res = np.sum((y[mask] - total[mask]) ** 2)
            ss_tot = np.sum((y[mask] - y[mask].mean()) ** 2)
            r2 = 1 - ss_res / ss_tot if ss_tot else 0.0
            righe.append(f"offset={self._dc_offset:.3f}   R²={r2:.4f}")

        # Linee dell'intervallo di fit (trascinabili, o inseribile da tastiera)
        lo_r, hi_r = self._dc_range
        self._dc_va = self.ax.axvline(lo_r, color='purple', ls='--', lw=1.5, alpha=0.8)
        self._dc_vb = self.ax.axvline(hi_r, color='purple', ls='--', lw=1.5, alpha=0.8)
        self._dc_aggiorna_range_label()

        self.ax.legend(fontsize=8)
        if tipo == 'FTIR':
            self.ax.invert_xaxis()
        self.canvas.draw()
        righe.append(f"range: {min(self._dc_range):.0f} – {max(self._dc_range):.0f}")

        stato = "" if self._dc_fitted else "  (guess — premi Fit)"
        self._dc_set_info(('\n'.join(righe) + stato) if righe else "Nessun picco.")

    # --- DECONVOLUZIONE: azzera i picchi ---
    def _dc_clear(self):
        self._dc_peaks = []
        self._dc_offset = 0.0
        self._dc_fitted = False
        self._dc_ridisegna()

    # --- DECONVOLUZIONE: applica (salva fit + componenti) ---
    def _dc_applica(self):
        if not self._dc_peaks:
            messagebox.showwarning("Deconvolution", "Nessun picco da salvare.")
            return
        if not self._dc_fitted:
            if not messagebox.askyesno("Deconvolution",
                    "Il fit non è stato eseguito: salvo comunque i valori attuali (guess)?"):
                return
        x = self._dc_x
        idx = self.spectra[self._dc_name]['df'].index
        tipo = self.spectra[self._dc_name]['info']['Type']

        def salva(suffix, y_arr, extra):
            base = f"{self._dc_name}_{suffix}"
            final = base
            c = 2
            while final in self.spectra:
                final = f"{base}_{c}"; c += 1
            shape_nome = {'lorentz': 'Lorentzian', 'gauss': 'Gaussian',
                          'pv': 'pseudo-Voigt'}[self._dc_shape.get()]
            info = {'Sample': final, 'Date': 'N/A', 'Type': tipo,
                    'Operation': f'Deconvolution ({shape_nome})', 'Derived from': self._dc_name}
            info.update(extra)
            self.spectra[final] = {
                'df': pd.DataFrame({final: self._round_sig(y_arr, sig=6)}, index=idx),
                'info': info,
            }

        # Somma (fit totale) + ciascuna componente
        total = np.full_like(x, self._dc_offset, dtype=float)
        for pk in self._dc_peaks:
            total = total + self._pseudovoigt(x, pk['A'], pk['x0'], pk['w'], pk.get('eta', 1.0))
        salva('fit', total, {'Components': str(len(self._dc_peaks)),
                             'Offset': f"{self._dc_offset:.4f}"})
        for i, pk in enumerate(self._dc_peaks):
            eta = pk.get('eta', 1.0)
            comp = self._pseudovoigt(x, pk['A'], pk['x0'], pk['w'], eta)   # profilo puro (≥ 0)
            extra = {
                'Center':    f"{pk['x0']:.2f}",
                'FWHM':      f"{pk['w']:.2f}",
                'Amplitude': f"{pk['A']:.4f}",
                'Area':      f"{self._pv_area(pk['A'], pk['w'], eta):.3f}",
            }
            if self._dc_shape.get() == 'pv':
                extra['eta (L/G)'] = f"{eta:.3f}"
            salva(f'L{i+1}', comp, extra)

        self._dirty = True
        self._dc_chiudi_pannello()
        self.aggiorna_vista()

    # --- DECONVOLUZIONE: annulla ---
    def _dc_annulla(self):
        self._dc_chiudi_pannello()
        self.aggiorna_vista()

    # --- DECONVOLUZIONE: chiude il pannello ---
    def _dc_chiudi_pannello(self):
        for cid in self._dc_cids:
            self.canvas.mpl_disconnect(cid)
        self._dc_cids   = []
        self._dc_drag   = None
        self._dc_va     = None
        self._dc_vb     = None
        self._dc_range  = None
        self._dc_name   = None
        self._dc_x      = None
        self._dc_y      = None
        self._dc_peaks  = []
        self._dc_fitted = False
        self.f_deconv.pack_forget()
        self.f_metadata.pack(fill=tk.BOTH, expand=True)

    # --- PANNELLO TRIM: costruzione widget (una sola volta) ---
    def _costruisci_pannello_trim(self):
        bg = '#f0f4f7'

        tk.Label(self.f_trim, text="TRIM SPECTRUM",
                 font=('Arial', 10, 'bold'), bg=bg).pack(pady=(15, 2))
        self._tr_label_nome = tk.Label(self.f_trim, text="", font=('Consolas', 9, 'italic'), bg=bg)
        self._tr_label_nome.pack()

        tk.Label(self.f_trim,
                 text="Drag the two vertical lines, or type the\nstart/end values directly (Enter to confirm).",
                 font=('Consolas', 8), bg=bg, fg='#555555', justify='left').pack(padx=10, pady=(6, 2))

        range_row = tk.Frame(self.f_trim, bg=bg)
        range_row.pack(padx=10, pady=(4, 0))
        tk.Label(range_row, text="From", bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
        self._tr_entry_lo = tk.Entry(range_row, width=9, font=('Consolas', 9), justify='center')
        self._tr_entry_lo.pack(side=tk.LEFT, padx=(4, 12))
        tk.Label(range_row, text="To", bg=bg, font=('Consolas', 9)).pack(side=tk.LEFT)
        self._tr_entry_hi = tk.Entry(range_row, width=9, font=('Consolas', 9), justify='center')
        self._tr_entry_hi.pack(side=tk.LEFT, padx=(4, 0))
        for entry in (self._tr_entry_lo, self._tr_entry_hi):
            entry.bind('<Return>', self._tr_entry_commit)
            entry.bind('<FocusOut>', self._tr_entry_commit)

        self._tr_range_label = tk.Label(self.f_trim, text="—",
                                        font=('Consolas', 8), bg=bg, fg='#555555')
        self._tr_range_label.pack(pady=(4, 0))

        btn = tk.Frame(self.f_trim, bg=bg)
        btn.pack(fill=tk.X, padx=10, pady=10)
        tk.Button(btn, text="Apply", command=self._tr_applica,
                  bg='#2ecc71', fg='white', font=('Arial', 9, 'bold')).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn, text="Cancel", command=self._tr_annulla).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

    # --- TRIM: apertura pannello ---
    def apri_trim(self):
        if self._refuse_if_panel_open("Trim"):
            return
        sel = self._selezione_effettiva()
        if len(sel) != 1:
            messagebox.showwarning("Trim", "Seleziona esattamente uno spettro.")
            return
        name = self.file_listbox.get(sel[0])
        df = self.spectra[name]['df']
        self._tr_name = name
        self._tr_x = df.index.to_numpy(dtype=float)
        self._tr_y = df[name].to_numpy(dtype=float)
        self._tr_label_nome.config(text=name)

        self.ax.clear()
        self.v_line = self.v_text = None
        tipo = self.spectra[name]['info']['Type']
        if tipo == 'FTIR':
            self.ax.set_xlabel("Wavenumber (cm⁻¹)")
            self.ax.set_ylabel(self._ftir_ylabel([name]))
        elif tipo == 'Raman':
            self.ax.set_xlabel("Raman shift (cm⁻¹)")
            self.ax.set_ylabel("Intensity (A.U.)")
        elif tipo == 'Fluorescence':
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Intensity (A.U.)")
        else:
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Absorbance")
        self._time_xlabel(tipo)
        self.ax.grid(True, linestyle=':', alpha=0.6)

        self._tr_lines['orig'], = self.ax.plot(self._tr_x, self._tr_y,
                                               color='steelblue', alpha=0.4, lw=1.2, label=f'{name} (orig)')
        self._tr_lines['sel'],  = self.ax.plot(self._tr_x, self._tr_y.copy(),
                                               color='green', lw=1.8, label=f'{name}_trim')
        self.ax.legend(fontsize=8)
        if tipo == 'FTIR':
            self.ax.invert_xaxis()

        x_lo, x_hi = float(self._tr_x.min()), float(self._tr_x.max())
        self._tr_vline_lo = self.ax.axvline(x=x_lo, color='purple', ls='--', lw=1.5, alpha=0.8)
        self._tr_vline_hi = self.ax.axvline(x=x_hi, color='purple', ls='--', lw=1.5, alpha=0.8)
        self._tr_drag = None
        self._tr_cids = [
            self.canvas.mpl_connect('button_press_event',   self._tr_drag_start),
            self.canvas.mpl_connect('motion_notify_event',  self._tr_drag_move),
            self.canvas.mpl_connect('button_release_event', self._tr_drag_stop),
        ]
        self._tr_aggiorna_range_label()
        self._tr_aggiorna_preview()
        self.canvas.draw()

        self.f_metadata.pack_forget()
        self.f_trim.pack(fill=tk.BOTH, expand=True)

    # --- TRIM: preview live (evidenzia in verde solo la porzione selezionata) ---
    def _tr_aggiorna_preview(self, *_):
        if self._tr_x is None or 'sel' not in self._tr_lines:
            return
        lo = self._tr_vline_lo.get_xdata()[0]
        hi = self._tr_vline_hi.get_xdata()[0]
        lo, hi = min(lo, hi), max(lo, hi)
        y_sel = np.where((self._tr_x >= lo) & (self._tr_x <= hi), self._tr_y, np.nan)
        self._tr_lines['sel'].set_ydata(y_sel)
        self.canvas.draw_idle()

    def _tr_aggiorna_range_label(self):
        if self._tr_vline_lo is None:
            return
        lo = self._tr_vline_lo.get_xdata()[0]
        hi = self._tr_vline_hi.get_xdata()[0]
        lo, hi = min(lo, hi), max(lo, hi)
        for entry, val in ((self._tr_entry_lo, lo), (self._tr_entry_hi, hi)):
            entry.delete(0, tk.END)
            entry.insert(0, f"{val:.4g}")
        n = int(np.sum((self._tr_x >= lo) & (self._tr_x <= hi)))
        self._tr_range_label.config(text=f"{n} points selected")

    def _tr_snap(self, xv):
        """Aggancia un valore x al punto dati più vicino: i limiti del trim cadono
        sempre su un campione reale dello spettro, mai su un valore interpolato."""
        idx = int(np.argmin(np.abs(self._tr_x - xv)))
        return float(self._tr_x[idx])

    # --- TRIM: inserimento diretto del range da tastiera ---
    def _tr_entry_commit(self, event=None):
        if self._tr_x is None:
            return
        try:
            lo_val = float(self._tr_entry_lo.get())
            hi_val = float(self._tr_entry_hi.get())
        except ValueError:
            self._tr_aggiorna_range_label()   # testo non numerico: ripristina i valori correnti
            return
        lo_val, hi_val = self._tr_snap(min(lo_val, hi_val)), self._tr_snap(max(lo_val, hi_val))
        if lo_val == hi_val:
            idx = int(np.argmin(np.abs(self._tr_x - lo_val)))
            if idx < len(self._tr_x) - 1:
                hi_val = float(self._tr_x[idx + 1])
            elif idx > 0:
                lo_val = float(self._tr_x[idx - 1])
        self._tr_vline_lo.set_xdata([lo_val, lo_val])
        self._tr_vline_hi.set_xdata([hi_val, hi_val])
        self._tr_aggiorna_range_label()
        self._tr_aggiorna_preview()
        self.canvas.draw_idle()

    # --- TRIM: drag delle linee verticali (agganciate al passo reale dei dati) ---
    def _tr_drag_start(self, event):
        if event.inaxes != self.ax or event.button != 1:
            return
        for key, line in [('lo', self._tr_vline_lo), ('hi', self._tr_vline_hi)]:
            x_disp = self.ax.transData.transform((line.get_xdata()[0], 0))[0]
            if abs(event.x - x_disp) < 8:
                self._tr_drag = key
                return

    def _tr_drag_move(self, event):
        if self._tr_drag is None or event.inaxes != self.ax or event.xdata is None:
            return
        xv = self._tr_snap(event.xdata)
        lo = self._tr_vline_lo.get_xdata()[0]
        hi = self._tr_vline_hi.get_xdata()[0]
        if self._tr_drag == 'lo':
            if xv >= hi:
                return
            self._tr_vline_lo.set_xdata([xv, xv])
        else:
            if xv <= lo:
                return
            self._tr_vline_hi.set_xdata([xv, xv])
        self._tr_aggiorna_range_label()
        self._tr_aggiorna_preview()
        self.canvas.draw_idle()

    def _tr_drag_stop(self, event):
        self._tr_drag = None

    # --- TRIM: applica (crea una nuova traccia con la sola porzione selezionata) ---
    def _tr_applica(self):
        lo = self._tr_vline_lo.get_xdata()[0]
        hi = self._tr_vline_hi.get_xdata()[0]
        lo, hi = min(lo, hi), max(lo, hi)
        mask = (self._tr_x >= lo) & (self._tr_x <= hi)
        if mask.sum() < 2:
            messagebox.showwarning("Trim", "La selezione contiene meno di 2 punti.")
            return
        new_name = f"{self._tr_name}_trim"
        final_name = new_name
        counter = 2
        while final_name in self.spectra:
            final_name = f"{new_name}_{counter}"
            counter += 1
        new_info = dict(self.spectra[self._tr_name]['info'])
        new_info['Sample']       = final_name
        new_info['Derived from'] = self._tr_name
        new_info['Operation']    = 'Trim'
        new_info['Trim Range']   = f"{lo:.2f} – {hi:.2f}"
        orig_index = self.spectra[self._tr_name]['df'].index
        self.spectra[final_name] = {
            'df':   pd.DataFrame({final_name: self._tr_y[mask]}, index=orig_index[mask]),
            'info': new_info,
        }
        self._dirty = True
        self._tr_chiudi_pannello()
        self.aggiorna_vista()

    # --- TRIM: annulla senza modifiche ---
    def _tr_annulla(self):
        self._tr_chiudi_pannello()
        self.aggiorna_vista()

    # --- TRIM: chiude il pannello e ripristina metadata ---
    def _tr_chiudi_pannello(self):
        for cid in self._tr_cids:
            self.canvas.mpl_disconnect(cid)
        self._tr_cids     = []
        self._tr_drag     = None
        self._tr_vline_lo = None
        self._tr_vline_hi = None
        self._tr_name     = None
        self._tr_x        = None
        self._tr_y        = None
        self._tr_lines    = {}
        self.f_trim.pack_forget()
        self.f_metadata.pack(fill=tk.BOTH, expand=True)

    # --- DESPIKE AND CURVE FIT PANELS ---
    def _setup_preview_axes(self, name):
        """Axes of a panel preview for the type of the spectrum `name`."""
        self.ax.clear()
        self.v_line = self.v_text = None
        x_long, x_unit, y_long, y_unit = self._origin_headers(name)
        kind = self.spectra[name]['info']['Type']
        if kind == 'FTIR':
            y_long, y_unit = self._ftir_ylabel([name]), ''
        self.ax.set_xlabel(f"{x_long} ({x_unit.replace('cm-1', 'cm⁻¹')})")
        self.ax.set_ylabel(f"{y_long} ({y_unit})" if y_unit else y_long)
        self.ax.grid(True, linestyle=':', alpha=0.6)
        if kind == 'FTIR':
            self.ax.invert_xaxis()

    def _view_snapshot(self):
        """Limits of the graph if the user zoomed or panned, else None."""
        if self.toolbar._nav_stack() is None:
            return None
        return self.ax.get_xlim(), self.ax.get_ylim()

    def _view_restore(self, view):
        """Applies the limits of _view_snapshot() to a freshly drawn graph; Home goes back to the full view."""
        self.toolbar.update()
        if view is None:
            return
        self.toolbar.push_current()
        self.ax.set_xlim(view[0])
        self.ax.set_ylim(view[1])
        self.toolbar.push_current()
        self.canvas.draw_idle()

    def _single_trace(self, title, name=None):
        """(name, x, y) of `name`, else of the one selected spectrum, without missing values, or None."""
        if name is None:
            sel = self._selezione_effettiva()
            if len(sel) != 1:
                messagebox.showwarning(title, "Selezionare un solo spettro.")
                return None
            name = self.file_listbox.get(sel[0])
        series = self.spectra[name]['df'][name].dropna()
        if len(series) < 5:
            messagebox.showwarning(title, "La traccia contiene meno di 5 punti.")
            return None
        return name, series.index.to_numpy(dtype=float), series.to_numpy(dtype=float)

    def _store_derived(self, source, suffix, x, y, extra, replace=None):
        """Adds `<source>_<suffix>` (numbered if taken), or rewrites the entry `replace` in its place."""
        label = f"{source}_{suffix}"
        final, counter = replace or label, 2
        while replace is None and final in self.spectra:
            final = f"{label}_{counter}"
            counter += 1
        info = dict(self.spectra[source]['info'])
        info.update({'Sample': final, 'Derived from': source}, **extra)
        index = pd.Index(x, name=self.spectra[source]['df'].index.name)
        self.spectra[final] = {'df': pd.DataFrame({final: y}, index=index), 'info': info}
        self._dirty = True
        return final

    def _build_despike_panel(self):
        bg = '#f0f4f7'
        tk.Label(self.f_despike, text="DESPIKE", font=('Arial', 10, 'bold'), bg=bg).pack(pady=(15, 2))
        self._ds_label_name = tk.Label(self.f_despike, text="", font=('Consolas', 9, 'italic'), bg=bg,
                                       wraplength=360, justify='left')
        self._ds_label_name.pack(padx=10)
        tk.Label(self.f_despike,
                 text="Only the interval between the two vertical lines\n"
                      "is treated. Drag them or type the values.",
                 font=('Consolas', 8), bg=bg, fg='#555555', justify='left').pack(padx=10, pady=(6, 2))
        self._ds_range = RangeCursors(self, self.f_despike, lambda final: self._ds_preview(final))
        self._ds_mode = tk.StringVar(value='spikes')
        for value, text in (('spikes', "Detect spikes"), ('range', "Whole interval")):
            tk.Radiobutton(self.f_despike, text=text, variable=self._ds_mode, value=value, bg=bg,
                           command=lambda: self._ds_preview(True)).pack(anchor='w', padx=20)
        grid = tk.Frame(self.f_despike, bg=bg)
        grid.pack(padx=10, pady=(4, 0))
        self._ds_window = tk.StringVar(value='11')
        self._ds_threshold = tk.StringVar(value='5')
        for row, (text, var, lo, hi, step) in enumerate((("Window (points)", self._ds_window, 3, 999, 2),
                                                         ("Threshold (x noise)", self._ds_threshold, 1, 100, 0.5))):
            tk.Label(grid, text=text, bg=bg, font=('Consolas', 9)).grid(row=row, column=0, sticky='w')
            box = tk.Spinbox(grid, textvariable=var, from_=lo, to=hi, increment=step, width=7,
                             command=lambda: self._ds_preview(True))
            box.grid(row=row, column=1, padx=(8, 0), pady=2)
            box.bind('<Return>', lambda e: self._ds_preview(True))
            box.bind('<FocusOut>', lambda e: self._ds_preview(True))
        self._ds_remove = tk.BooleanVar(value=False)
        tk.Checkbutton(self.f_despike, text="Remove the points (instead of interpolating)", variable=self._ds_remove,
                       bg=bg, command=lambda: self._ds_preview(True)).pack(anchor='w', padx=20, pady=(4, 0))
        self._ds_info = tk.Label(self.f_despike, text="", font=('Consolas', 8), bg=bg, fg='#555555',
                                 wraplength=360, justify='left')
        self._ds_info.pack(padx=10, pady=(4, 0))
        buttons = tk.Frame(self.f_despike, bg=bg)
        buttons.pack(fill=tk.X, padx=10, pady=10)
        tk.Button(buttons, text="Apply", command=self._ds_apply, bg='#2ecc71', fg='white',
                  font=('Arial', 9, 'bold')).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(buttons, text="Cancel", command=self._ds_cancel).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

    def open_despike(self):
        if self._refuse_if_panel_open("Despike"):
            return
        trace = self._single_trace("Despike")
        if trace is None:
            return
        if 'fit' in self.spectra[trace[0]]:
            messagebox.showwarning("Despike", "La traccia selezionata è una curva di fit, non una misura.")
            return
        self._ds_name, self._ds_x, self._ds_y = trace
        self._ds_label_name.config(text=self._ds_name)
        view = self._view_snapshot()
        self._setup_preview_axes(self._ds_name)
        self._ds_lines = {
            'orig': self.ax.plot(self._ds_x, self._ds_y, color='steelblue', alpha=0.5, lw=1.0, label='original')[0],
            'new': self.ax.plot(self._ds_x, self._ds_y, color='black', lw=1.2, label=f'{self._ds_name}_despike')[0],
            'bad': self.ax.plot([], [], 'o', color='red', ms=3, label='treated points')[0],
        }
        self.ax.legend(fontsize=8)
        self._ds_range.attach(self._ds_x)
        self.f_metadata.pack_forget()
        self.f_despike.pack(fill=tk.BOTH, expand=True)
        self.canvas.draw()
        self._view_restore(view)
        if view is not None:
            self._ds_range.into_view()
        self._ds_preview(True)

    def _ds_compute(self):
        window = int(float(self._ds_window.get()))
        threshold = float(self._ds_threshold.get())
        if window < 3 or threshold <= 0:
            raise ValueError("the window needs at least 3 points and the threshold a positive value")
        lo, hi = self._ds_range.limits()
        x, y, flagged = despike(self._ds_x, self._ds_y, window, threshold, lo, hi,
                                whole_range=self._ds_mode.get() == 'range', remove=self._ds_remove.get())
        return x, y, flagged, (lo, hi, window, threshold)

    def _ds_preview(self, final=True):
        if self._ds_name is None or not final:
            self.canvas.draw_idle()
            return
        try:
            x, y, flagged, _ = self._ds_compute()
        except ValueError as e:
            self._ds_lines['new'].set_data([], [])
            self._ds_lines['bad'].set_data([], [])
            self._ds_info.config(text=str(e))
        else:
            self._ds_lines['new'].set_data(x, y)
            self._ds_lines['bad'].set_data(self._ds_x[flagged], self._ds_y[flagged])
            self._ds_info.config(text=f"{int(flagged.sum())} points treated")
        self.canvas.draw_idle()

    def _ds_apply(self):
        self._ds_range.commit()
        try:
            x, y, flagged, (lo, hi, window, threshold) = self._ds_compute()
        except ValueError as e:
            messagebox.showwarning("Despike", str(e))
            return
        if not flagged.any():
            messagebox.showwarning("Despike", "Nessun punto da trattare con queste impostazioni.")
            return
        how = 'whole interval' if self._ds_mode.get() == 'range' \
            else f'spikes, window {window}, threshold {threshold:g}'
        extra = {'Operation': 'Despike', 'Despike Range': f"{lo:.6g} to {hi:.6g}",
                 'Despike Method': how,
                 'Despike Points': f"{int(flagged.sum())} {'removed' if self._ds_remove.get() else 'interpolated'}"}
        self._store_derived(self._ds_name, 'despike', x, y, extra)
        self._ds_finish()

    def _ds_cancel(self):
        self._ds_finish()

    def _ds_finish(self):
        view = self._view_snapshot()
        self._ds_close()
        self.aggiorna_vista()
        self._view_restore(view)

    def _ds_close(self):
        self._ds_range.detach()
        self._ds_name = self._ds_x = self._ds_y = None
        self._ds_lines = {}
        self.f_despike.pack_forget()
        self.f_metadata.pack(fill=tk.BOTH, expand=True)

    def _build_fit_panel(self):
        bg = '#f0f4f7'
        tk.Label(self.f_fit, text="CURVE FIT", font=('Arial', 10, 'bold'), bg=bg).pack(pady=(15, 2))
        self._ft_label_name = tk.Label(self.f_fit, text="", font=('Consolas', 9, 'italic'), bg=bg,
                                       wraplength=360, justify='left')
        self._ft_label_name.pack(padx=10)
        self._ft_model = tk.StringVar(value='Exponential')
        box = ttk.Combobox(self.f_fit, textvariable=self._ft_model, values=list(FIT_MODELS), state='readonly',
                           width=32)
        box.pack(padx=10, pady=(6, 2))
        box.bind('<<ComboboxSelected>>', lambda e: self._ft_run())
        tk.Label(self.f_fit,
                 text="The fit uses the interval between the two\nvertical lines. Drag them or type the values.",
                 font=('Consolas', 8), bg=bg, fg='#555555', justify='left').pack(padx=10, pady=(4, 2))
        self._ft_range = RangeCursors(self, self.f_fit, lambda final: self._ft_changed(final))
        self._ft_text = tk.Text(self.f_fit, width=48, height=14, font=('Consolas', 9), wrap='word')
        self._ft_text.pack(padx=10, pady=(6, 2))
        self._ft_keep_res = tk.BooleanVar(value=False)
        tk.Checkbutton(self.f_fit, text="Store the residuals as well", variable=self._ft_keep_res,
                       bg=bg).pack(anchor='w', padx=20)
        buttons = tk.Frame(self.f_fit, bg=bg)
        buttons.pack(fill=tk.X, padx=10, pady=(8, 2))
        self._ft_buttons = buttons
        self._ft_as_new = tk.Button(self.f_fit, text="Apply as a new fit",
                                    command=lambda: self._ft_apply(as_new=True))      # shown when resuming a fit
        tk.Button(buttons, text="Apply", command=self._ft_apply, bg='#2ecc71', fg='white',
                  font=('Arial', 9, 'bold')).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(buttons, text="Cancel", command=self._ft_cancel).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        self._ft_copy_button = tk.Button(self.f_fit, text="Copy results", command=self._ft_copy)
        self._ft_copy_button.pack(fill=tk.X, padx=12, pady=(0, 10))

    def open_curve_fit(self, name=None):
        """Opens the panel on the selected trace. On a fitted curve it resumes that fit (model and interval, on the
        trace it was fitted on) and Apply rewrites it; on a trace that has fits, the last one gives the starting
        model and interval and Apply adds a new one."""
        if self._refuse_if_panel_open("Curve Fit"):
            return
        if name is None:
            name = self._clicked_fit()
        if name is None:
            trace = self._single_trace("Curve Fit")
            if trace is None:
                return
            name = trace[0]
        editing = name if 'fit' in self.spectra[name] else None
        if editing:
            previous = self.spectra[editing]['fit']
            name = previous['source']
            if name not in self.spectra:
                messagebox.showwarning("Curve Fit", f"La traccia '{name}' su cui è stato fatto il fit non c'è più.")
                return
        else:
            previous = next((d['fit'] for d in reversed(list(self.spectra.values()))
                             if d.get('fit', {}).get('source') == name), None)
        trace = self._single_trace("Curve Fit", name)
        if trace is None:
            return
        self._ft_name, self._ft_x, self._ft_y = trace
        self._ft_editing = editing
        self._ft_label_name.config(text=f"{name}\nresuming {editing}" if editing else name)
        residuals = any(d.get('residual_of') == editing for d in self.spectra.values()) if editing else False
        self._ft_keep_res.set(residuals)
        if previous and previous['model'] in FIT_MODELS:
            self._ft_model.set(previous['model'])
        if editing:
            self._ft_as_new.pack(fill=tk.X, padx=12, pady=(0, 2), before=self._ft_copy_button)
        else:
            self._ft_as_new.pack_forget()
        view = self._view_snapshot()
        self._setup_preview_axes(self._ft_name)
        self.ax.plot(self._ft_x, self._ft_y, color='steelblue', lw=1.2, label=self._ft_name)
        self._ft_line = self.ax.plot([], [], color='red', lw=1.8, label='fit')[0]
        self.ax.legend(fontsize=8)
        self._ft_range.attach(self._ft_x)
        self.f_metadata.pack_forget()
        self.f_fit.pack(fill=tk.BOTH, expand=True)
        self.canvas.draw()
        self._view_restore(view)
        if previous:
            self._ft_range.set(previous['lo'], previous['hi'])
            self._ft_run()
        elif view is not None:
            self._ft_range.into_view()
        else:
            self._ft_run()

    def _ft_changed(self, final):
        if final:
            self._ft_run()
        else:
            self._ft_forget()       # the curve shown belongs to the previous interval
            self.canvas.draw_idle()

    def _ft_forget(self):
        self._ft_result = None
        self._ft_line.set_data([], [])

    def _ft_show(self, text):
        self._ft_text.delete('1.0', tk.END)
        self._ft_text.insert('1.0', text)

    def _ft_run(self):
        if self._ft_name is None:
            return
        lo, hi = self._ft_range.limits()
        inside = (self._ft_x >= lo) & (self._ft_x <= hi)
        self._ft_forget()
        try:
            result = fit_model(self._ft_model.get(), self._ft_x[inside], self._ft_y[inside])
        except ImportError:
            self._ft_show("This model needs scipy (pip install scipy).")
        except (ValueError, np.linalg.LinAlgError) as e:
            self._ft_show(f"No fit: {e}")
        else:
            self._ft_result = result
            self._ft_inside = inside
            self._ft_limits = (lo, hi)
            xs = np.sort(self._ft_x[inside])
            self._ft_line.set_data(xs, result['curve'](xs))
            self._ft_show(fit_report(result, lo, hi))
        self.canvas.draw_idle()

    def _ft_copy(self):
        if self._ft_result is None:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(f"{self._ft_name}\n{fit_report(self._ft_result, *self._ft_limits)}")

    def _ft_apply(self, as_new=False):
        self._ft_range.commit()
        result = self._ft_result
        if result is None:
            messagebox.showwarning("Curve Fit", "Non c'è un fit valido da salvare.")
            return
        x = self._ft_x[self._ft_inside]
        y = result['curve'](x)
        lo, hi = self._ft_limits
        extra = {'Operation': 'Curve fit', 'Fit Model': f"{result['model']}: {result['formula']}",
                 'Fit Range': f"{lo:.6g} to {hi:.6g}"}
        if result['x0'] is not None:
            extra['Fit t origin'] = f"{result['x0']:.6g}"
        for name, value, error in result['params']:
            extra[f"Fit {name}"] = f"{value:.6g} ± {error:.2g}"
        extra['Fit R²'] = f"{result['r2']:.6f}"
        extra['Fit rms'] = f"{result['rms']:.4g}"
        source = self._ft_name
        editing = None if as_new else self._ft_editing
        fitted = self._store_derived(source, 'fit', x, y, extra, replace=editing)
        self.spectra[fitted]['fit'] = {'source': source, 'model': result['model'], 'lo': lo, 'hi': hi,
                                       'report': fit_report(result, lo, hi)}
        residuals = next((n for n, d in self.spectra.items() if d.get('residual_of') == fitted), None)
        if residuals or self._ft_keep_res.get():
            residuals = self._store_derived(source, 'res', x, self._ft_y[self._ft_inside] - y,
                                            dict(extra, Operation='Curve fit residuals'), replace=residuals)
            self.spectra[residuals]['residual_of'] = fitted
        self._ft_finish()
        self._select_only(fitted)

    def _ft_cancel(self):
        self._ft_finish()

    def _ft_finish(self):
        view = self._view_snapshot()
        self._ft_close()
        self.aggiorna_vista()
        self._view_restore(view)

    def _ft_close(self):
        self._ft_range.detach()
        self._ft_name = self._ft_x = self._ft_y = self._ft_line = self._ft_result = self._ft_editing = None
        self.f_fit.pack_forget()
        self.f_metadata.pack(fill=tk.BOTH, expand=True)

    # --- LINEAR BASELINE PANEL: a straight line drawn on the graph, subtracted over the whole spectrum ---
    # Unlike "Baseline (FTIR)", the ends are free points (not tied to the data) and the line is
    # extrapolated beyond them, which is what a linear drift needs.
    def _build_linear_baseline_panel(self):
        bg = '#f0f4f7'
        tk.Label(self.f_linbase, text="LINEAR BASELINE",
                 font=('Arial', 10, 'bold'), bg=bg).pack(pady=(15, 2))
        self._lb_label_name = tk.Label(self.f_linbase, text="", font=('Consolas', 9, 'italic'),
                                       bg=bg, wraplength=360, justify='left')
        self._lb_label_name.pack(padx=10)
        tk.Label(self.f_linbase,
                 text="Drag across the graph to draw the line, drag its ends\n"
                      "to adjust it, or type the values (Enter to confirm).\n"
                      "The line is extended over the whole spectrum.",
                 font=('Consolas', 8), bg=bg, fg='#555555', justify='left').pack(padx=10, pady=(6, 2))

        grid = tk.Frame(self.f_linbase, bg=bg)
        grid.pack(padx=10, pady=(4, 0))
        self._lb_entries = []   # x1, y1, x2, y2
        for i in range(2):
            tk.Label(grid, text=f"Point {i + 1}", bg=bg, font=('Consolas', 9)).grid(row=i, column=0, sticky='w')
            for j, axis in enumerate(('X', 'Y')):
                tk.Label(grid, text=axis, bg=bg, font=('Consolas', 9)).grid(row=i, column=1 + 2 * j, padx=(8, 2))
                e = tk.Entry(grid, width=11, font=('Consolas', 9), justify='center')
                e.grid(row=i, column=2 + 2 * j, pady=2)
                e.bind('<Return>', self._lb_entry_commit)
                e.bind('<FocusOut>', self._lb_entry_commit)
                self._lb_entries.append(e)

        self._lb_equation = tk.Label(self.f_linbase, text="", font=('Consolas', 8), bg=bg,
                                     fg='#555555', wraplength=360, justify='left')
        self._lb_equation.pack(padx=10, pady=(4, 0))
        self._lb_status = tk.Label(self.f_linbase, text="", font=('Consolas', 8), bg=bg,
                                   fg='#c0392b', wraplength=360, justify='left')
        self._lb_status.pack(padx=10)

        btn = tk.Frame(self.f_linbase, bg=bg)
        btn.pack(fill=tk.X, padx=10, pady=10)
        tk.Button(btn, text="Apply", command=self._lb_apply,
                  bg='#2ecc71', fg='white', font=('Arial', 9, 'bold')).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(btn, text="Cancel", command=self._lb_cancel).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

    def open_linear_baseline(self):
        if self._refuse_if_panel_open("Linear Baseline"):
            return
        sel = self._selezione_effettiva()
        if len(sel) != 1:
            messagebox.showwarning("Linear Baseline", "Select exactly one spectrum.")
            return
        name = self.file_listbox.get(sel[0])
        df = self.spectra[name]['df']
        x = df.index.to_numpy(dtype=float)
        y = df[name].to_numpy(dtype=float)
        finite = np.flatnonzero(np.isfinite(x) & np.isfinite(y))
        if len(finite) < 2 or np.ptp(x[finite]) == 0:
            messagebox.showwarning("Linear Baseline", "The spectrum has fewer than 2 usable points.")
            return
        self._lb_name, self._lb_x, self._lb_y = name, x, y
        self._lb_label_name.config(text=name)

        self.ax.clear()
        self.v_line = self.v_text = None
        kind = self.spectra[name]['info']['Type']
        if kind == 'FTIR':
            self.ax.set_xlabel("Wavenumber (cm⁻¹)")
            self.ax.set_ylabel(self._ftir_ylabel([name]))
        elif kind == 'Raman':
            self.ax.set_xlabel("Raman shift (cm⁻¹)")
            self.ax.set_ylabel("Intensity (A.U.)")
        elif kind == 'Fluorescence':
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Intensity (A.U.)")
        else:
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Absorbance")
        self._time_xlabel(kind)
        self.ax.grid(True, linestyle=':', alpha=0.6)

        # Initial line: through the two ends of the spectrum
        i_lo = finite[np.argmin(x[finite])]
        i_hi = finite[np.argmax(x[finite])]
        self._lb_pts = [[float(x[i_lo]), float(y[i_lo])], [float(x[i_hi]), float(y[i_hi])]]
        self._lb_lines['orig'], = self.ax.plot(x, y, color='steelblue', alpha=0.6, lw=1.5, label=f'{name} (orig)')
        self._lb_lines['base'], = self.ax.plot(x, np.zeros_like(y), color='orange', lw=1.2, ls='--', label='Baseline')
        self._lb_lines['res'],  = self.ax.plot(x, y.copy(), color='green', lw=1.8, label=f'{name}_linbl')
        self._lb_lines['ends'], = self.ax.plot([p[0] for p in self._lb_pts], [p[1] for p in self._lb_pts],
                                               color='purple', lw=1.5, marker='o', ms=8, label='_ends')
        self.ax.axhline(0, color='gray', lw=0.8, alpha=0.6)
        if kind == 'FTIR':
            self.ax.invert_xaxis()

        # The limits are fixed here once: later edits must not move the view (nor undo a zoom)
        base = linear_baseline(x, *self._lb_pts)[0]
        values = np.concatenate([y[finite], (y - base)[finite], base[finite], [0.0]])
        margin = (values.max() - values.min()) * 0.08 or 0.05
        self.ax.set_ylim(values.min() - margin, values.max() + margin)

        self._lb_drag = self._lb_press = None
        self._lb_status.config(text="")
        self._lb_refresh()
        self.ax.legend(handles=[self._lb_lines[k] for k in ('orig', 'base', 'res')], fontsize=8)
        self._dc_disattiva_toolbar_mode()   # an active zoom/pan would take the first drag
        self.toolbar.update()               # Home goes back to this view, not to an earlier plot
        self._lb_cids = [
            self.canvas.mpl_connect('button_press_event',   self._lb_drag_start),
            self.canvas.mpl_connect('motion_notify_event',  self._lb_drag_move),
            self.canvas.mpl_connect('button_release_event', self._lb_drag_stop),
        ]
        self.canvas.draw()

        self.f_metadata.pack_forget()
        self.f_linbase.pack(fill=tk.BOTH, expand=True)

    def _lb_refresh(self):
        """Redraws line, ends and corrected trace and rewrites the entries from self._lb_pts."""
        base, slope, intercept = linear_baseline(self._lb_x, *self._lb_pts)
        self._lb_lines['base'].set_ydata(base)
        self._lb_lines['res'].set_ydata(self._lb_y - base)
        (x1, y1), (x2, y2) = self._lb_pts
        self._lb_lines['ends'].set_data([x1, x2], [y1, y2])
        self._lb_shown = [f"{v:.6g}" for v in (x1, y1, x2, y2)]
        for entry, text in zip(self._lb_entries, self._lb_shown):
            entry.delete(0, tk.END)
            entry.insert(0, text)
        self._lb_equation.config(text=linear_equation(slope, intercept))
        self.canvas.draw_idle()

    def _lb_snap(self, xv):
        """Nearest real data point: the ends never sit on an interpolated x."""
        return float(self._lb_x[int(np.nanargmin(np.abs(self._lb_x - xv)))])

    def _lb_entry_commit(self, event=None):
        if self._lb_name is None:
            return
        texts = [e.get().strip() for e in self._lb_entries]
        if texts == self._lb_shown:
            return   # nothing typed: keep the exact values, not their rounded text
        new = [list(p) for p in self._lb_pts]
        try:
            for k, (text, shown) in enumerate(zip(texts, self._lb_shown)):
                if text != shown:
                    value = float(text.replace(',', '.'))
                    if not np.isfinite(value):
                        raise ValueError
                    new[k // 2][k % 2] = self._lb_snap(value) if k % 2 == 0 else value
        except ValueError:
            self._lb_status.config(text="Not a number: previous values restored.")
            self._lb_refresh()
            return
        if new[0][0] == new[1][0]:
            self._lb_status.config(text="The two ends need different X values: previous values restored.")
        else:
            self._lb_pts = new
            self._lb_status.config(text="")
        self._lb_refresh()

    def _lb_drag_start(self, event):
        if event.inaxes != self.ax or event.button != 1:
            return
        if self.toolbar.mode:
            self._lb_status.config(text="Zoom/pan is active: switch it off in the toolbar to edit the line.")
            return
        self._lb_status.config(text="")
        dist = [np.hypot(*(self.ax.transData.transform(p) - (event.x, event.y))) for p in self._lb_pts]
        i = int(np.argmin(dist))
        if dist[i] <= 10:
            self._lb_drag = i
        else:
            self._lb_press = (event.x, event.y, event.xdata, event.ydata)

    def _lb_drag_move(self, event):
        if (self._lb_drag is None and self._lb_press is None) or event.inaxes != self.ax or event.xdata is None:
            return
        if self._lb_press is not None:
            # A new line starts only after a real drag, so that a plain click changes nothing
            px, py, xv, yv = self._lb_press
            if np.hypot(event.x - px, event.y - py) < 6:
                return
            first, second = self._lb_snap(xv), self._lb_snap(event.xdata)
            if first == second:
                return
            self._lb_pts = [[first, float(yv)], [second, float(event.ydata)]]
            self._lb_press, self._lb_drag = None, 1
        else:
            xv = self._lb_snap(event.xdata)
            if xv == self._lb_pts[1 - self._lb_drag][0]:
                return   # both ends on the same x do not define a line
            self._lb_pts[self._lb_drag] = [xv, float(event.ydata)]
        self._lb_refresh()

    def _lb_drag_stop(self, event):
        self._lb_drag = self._lb_press = None

    def _lb_apply(self):
        self._lb_entry_commit()
        base, slope, intercept = linear_baseline(self._lb_x, *self._lb_pts)
        corrected = self._round_sig(self._lb_y - base, sig=6)
        new_name = f"{self._lb_name}_linbl"
        final_name = new_name
        counter = 2
        while final_name in self.spectra:
            final_name = f"{new_name}_{counter}"
            counter += 1
        new_info = dict(self.spectra[self._lb_name]['info'])
        new_info['Sample']       = final_name
        new_info['Derived from'] = self._lb_name
        new_info['Operation']    = 'Linear Baseline (drawn line)'
        for i, (xv, yv) in enumerate(self._lb_pts):
            new_info[f'Linear Baseline Point {i + 1}'] = f"X = {xv:.8g}, Y = {yv:.8g}"
        new_info['Linear Baseline Slope']     = f"{slope:.8g}"
        new_info['Linear Baseline Intercept'] = f"{intercept:.8g}"
        self.spectra[final_name] = {
            'df':   pd.DataFrame({final_name: corrected}, index=self.spectra[self._lb_name]['df'].index),
            'info': new_info,
        }
        self._dirty = True
        self._lb_close_panel()
        self.aggiorna_vista()

    def _lb_cancel(self):
        self._lb_close_panel()
        self.aggiorna_vista()

    def _lb_close_panel(self):
        for cid in self._lb_cids:
            self.canvas.mpl_disconnect(cid)
        self._lb_cids  = []
        self._lb_drag  = self._lb_press = None
        self._lb_name  = self._lb_x = self._lb_y = self._lb_pts = None
        self._lb_lines = {}
        self.toolbar.update()
        self.f_linbase.pack_forget()
        self.f_metadata.pack(fill=tk.BOTH, expand=True)

    # --- CURSORE ---
    def _cursor_panel_attivo(self):
        return (self._sc_name is not None or self._sub_name_a is not None or self._norm_names
                or self._bl_name is not None or self._ab_name is not None
                or self._sm_name is not None or self._dc_name is not None
                or self._tr_name is not None or self._dv_name is not None
                or self._ss_names or self._lb_name is not None
                or self._ds_name is not None or self._ft_name is not None)

    def _cursor_best_position(self):
        """Sceglie l'angolo del grafico con minor densità di punti tracciati nelle
        vicinanze, per evitare che il riquadro X/Y copra i dati (stile 'best' delle
        legende di matplotlib). Restituisce (ax_x, ax_y, ha, va) in coordinate assi."""
        corners = [(0.02, 0.98, 'left', 'top'), (0.98, 0.98, 'right', 'top'),
                   (0.02, 0.02, 'left', 'bottom'), (0.98, 0.02, 'right', 'bottom')]
        xlim, ylim = self.ax.get_xlim(), self.ax.get_ylim()
        dx, dy = xlim[1] - xlim[0], ylim[1] - ylim[0]
        if dx <= 0 or dy <= 0 or not self._cursor_data:
            return corners[0]
        best, best_count = corners[0], None
        for cx, cy, ha, va in corners:
            x0, x1 = (xlim[0], xlim[0] + 0.35 * dx) if cx < 0.5 else (xlim[1] - 0.35 * dx, xlim[1])
            y0, y1 = (ylim[0], ylim[0] + 0.35 * dy) if cy < 0.5 else (ylim[1] - 0.35 * dy, ylim[1])
            count = sum(int(np.count_nonzero((xs >= x0) & (xs <= x1) & (ys >= y0) & (ys <= y1)))
                        for _, xs, ys in self._cursor_data)
            if best_count is None or count < best_count:
                best, best_count = (cx, cy, ha, va), count
        return best

    def _cursor_drag_start(self, event):
        if self.v_text is None or event.button != 1 or self._cursor_panel_attivo():
            return
        renderer = self.canvas.get_renderer()
        if renderer is None:
            return
        if self.v_text.get_window_extent(renderer).contains(event.x, event.y):
            self._cursor_drag = True

    def _cursor_drag_stop(self, event):
        self._cursor_drag = False

    def on_mouse_move(self, event):
        if self._cursor_drag:
            if self.v_text is not None and event.x is not None and event.y is not None:
                ax_x, ax_y = self.ax.transAxes.inverted().transform((event.x, event.y))
                ha = 'left' if ax_x <= 0.5 else 'right'
                va = 'bottom' if ax_y <= 0.5 else 'top'
                self._cursor_box_pos = (ax_x, ax_y, ha, va)
                self.v_text.set_position((ax_x, ax_y))
                self.v_text.set_ha(ha)
                self.v_text.set_va(va)
                self.canvas.draw_idle()
            return
        if not event.inaxes or not self.spectra or self._cursor_panel_attivo():
            return
        x = event.xdata
        if self.v_line: self.v_line.remove()
        if self.v_text: self.v_text.remove()
        self.v_line = self.ax.axvline(x=x, color='red', linestyle='--', lw=0.7)
        cursor_txt = f"X: {x:.2f}\n"
        for name, xs, ys in self._cursor_data:
            idx = np.argmin(np.abs(xs - x))
            cursor_txt += f"{name[:15]}: {ys[idx]:.4f}\n"
        ax_x, ax_y, ha, va = self._cursor_box_pos or self._cursor_best_position()
        self.v_text = self.ax.text(
            ax_x, ax_y, cursor_txt, transform=self.ax.transAxes,
            horizontalalignment=ha, verticalalignment=va, fontsize=8,
            bbox=dict(facecolor='white', alpha=0.7)
        )
        self.canvas.draw_idle()

    def on_mouse_leave(self, event):
        if self._cursor_drag:
            return
        if self.v_line: self.v_line.remove(); self.v_line = None
        if self.v_text: self.v_text.remove(); self.v_text = None
        self.canvas.draw_idle()

    # --- FILE I/O ---
    def handle_drop(self, event):
        files = [f.strip('{}') for f in self.root.tk.splitlist(event.data)]
        self.current_dir = os.path.dirname(files[-1])
        self._open_files(files)

    def carica_da_dialog(self):
        paths = filedialog.askopenfilenames(initialdir=self.current_dir,
                                            filetypes=[("Spectra Files", "*.dsp *.dsw *.dti *.sp *.csv *.spc *.SPC *.vspd *.txt *.lsmsession"), ("All Files", "*.*")])
        if paths:
            self.current_dir = os.path.dirname(paths[-1])
            self._open_files(paths)

    def _open_files(self, paths):
        """Opens files chosen, dropped or given on the command line. A session replaces what is loaded, so it
        goes first (only one of them) and the spectrum files are added to it."""
        sessions = [p for p in paths if p.lower().endswith('.lsmsession')]
        others = [p for p in paths if not p.lower().endswith('.lsmsession')]
        if sessions:
            self.apri_sessione(sessions[0])     # redraws by itself, and may reopen a suspended deconvolution
        for p in others:
            self.processa_file(p)
        if others:
            self.aggiorna_vista()

    def _menu_grafico(self, event):
        """Menu contestuale sul grafico (tasto destro)."""
        if self._dc_name is not None:
            return   # in deconvoluzione il tasto destro rimuove i picchi
        menu = tk.Menu(self.root, tearoff=0)
        stato = tk.DISABLED if self._pannello_attivo() else tk.NORMAL
        menu.add_command(label="Paste from clipboard   (Ctrl+V)",
                         command=self._incolla_clipboard, state=stato)
        menu.tk_popup(event.x_root, event.y_root)

    def _deduci_tipo_incolla(self, header_x):
        """Deduce il tipo dall'intestazione X; None se non chiaro (→ chiedi).
        Nota: il numero d'onda (cm⁻¹) è usato sia da FTIR che da Raman, quindi
        da solo NON è discriminante → si chiede all'utente."""
        h = (header_x or '').lower()
        if 'raman' in h:
            return 'Raman'
        if 'ftir' in h:
            return 'FTIR'
        if 'wavelength' in h or 'nm' in h:
            return 'UV-Vis'
        return None

    def _chiedi_tipo_spettro(self):
        """Dialogo modale: chiede il tipo di spettro. Restituisce il tipo o None."""
        win = tk.Toplevel(self.root)
        win.title("Tipo di spettro")
        win.transient(self.root)
        win.resizable(False, False)
        tk.Label(win, text="Tipo dello spettro incollato:",
                 font=('Arial', 10)).pack(padx=20, pady=(15, 10))
        scelta = {'val': None}

        def pick(t):
            scelta['val'] = t
            win.destroy()

        fr = tk.Frame(win)
        fr.pack(padx=20, pady=(0, 15))
        for t in ('UV-Vis', 'FTIR', 'Raman'):
            tk.Button(fr, text=t, width=9, command=lambda tt=t: pick(tt)).pack(side=tk.LEFT, padx=4)
        win.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_width()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_height()) // 2
        win.geometry(f"+{x}+{y}")
        win.grab_set()
        self.root.wait_window(win)
        return scelta['val']

    def _incolla_clipboard(self, event=None):
        """Incolla due colonne x,y dalla clipboard come nuovo spettro (Ctrl+V sul grafico)."""
        if self._pannello_attivo():
            return
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            return
        lines = [ln for ln in text.splitlines() if ln.strip()]
        if not lines:
            return

        # Rileva separatore: tab (Origin/Excel) → ; (europeo, decimale virgola) → spazi → ,
        sample = lines[0]
        if '\t' in text:
            sep, dec_comma = '\t', False
        elif ';' in sample:
            sep, dec_comma = ';', True
        elif re.search(r'\S\s+\S', sample):
            sep, dec_comma = None, False   # split su spazi
        else:
            sep, dec_comma = ',', False

        def to_float(s):
            return float(s.replace(',', '.') if dec_comma else s)

        # Intestazione: se la prima riga non è numerica, usala per nome ed etichetta X
        header_x = header_name = None
        fparts = [p for p in (lines[0].split(sep) if sep else lines[0].split()) if p != '']
        if len(fparts) >= 2:
            try:
                to_float(fparts[0]); to_float(fparts[1])
            except ValueError:
                header_x, header_name = fparts[0].strip(), fparts[1].strip()

        xs, ys = [], []
        for ln in lines:
            parts = ln.split(sep) if sep else ln.split()
            parts = [p for p in parts if p != '']
            if len(parts) < 2:
                continue
            try:
                xv, yv = to_float(parts[0]), to_float(parts[1])
            except ValueError:
                continue   # riga di intestazione o non numerica → saltata
            xs.append(xv)
            ys.append(yv)

        if len(xs) < 2:
            messagebox.showwarning("Paste", "La clipboard non contiene due colonne numeriche valide.")
            return

        x = np.array(xs)
        y = self._round_sig(np.array(ys))
        # Tipo: dall'intestazione se chiaro, altrimenti chiedi all'utente
        tipo = self._deduci_tipo_incolla(header_x)
        if tipo is None:
            tipo = self._chiedi_tipo_spettro()
            if tipo is None:
                return   # annullato
        base = header_name if header_name else 'pasted'
        final = base
        counter = 2
        while final in self.spectra:
            final = f"{base}_{counter}"
            counter += 1
        info = {'Sample': final, 'Date': 'N/A', 'Type': tipo, 'Source': 'Clipboard'}
        if header_x:
            info['X Axis'] = header_x
        self.spectra[final] = {
            'df':   pd.DataFrame({final: y}, index=x),
            'info': info,
        }
        self._dirty = True   # incollato dalla clipboard: non esiste su disco, perderlo sarebbe definitivo
        self.aggiorna_vista()

    def processa_file(self, path):
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == '.dsp':
                self.leggi_dsp(path)
            elif ext == '.dsw':
                self.leggi_dsw(path)
            elif ext == '.dti':
                self.leggi_dti(path)
            elif ext == '.sp':
                self.leggi_sp(path)
            elif ext == '.csv':
                self.leggi_csv(path)
            elif ext == '.spc':
                self.leggi_spc(path)
            elif ext == '.vspd':
                self.leggi_vspd(path)
            elif ext == '.txt':
                self.leggi_txt(path)
            elif os.path.isfile(path):     # other command-line words are not files
                messagebox.showerror("Error", f"Formato non riconosciuto: {os.path.basename(path)}")
        except Exception as e:
            traceback.print_exc()
            messagebox.showerror("Error", f"Could not read {os.path.basename(path)}: {e}")

    @staticmethod
    def _round_sig(arr, sig=4):
        """Arrotonda un array numpy a `sig` cifre significative (vettorizzato)."""
        arr = np.asarray(arr, dtype=float)
        out = arr.copy()
        mask = np.isfinite(arr) & (arr != 0)
        vals = arr[mask]
        scale = 10.0 ** (sig - 1 - np.floor(np.log10(np.abs(vals))))
        out[mask] = np.round(vals * scale) / scale
        return out

    def leggi_dti(self, path):
        """Thermo GENESYS 180 kinetics (.dti, written by VISIONlite Rate): a text file with one value per line.
        Header lines used (0-based): 0 magic 'sinacsa', 1 'Time', 4 time unit, 5 start, 6 end, 7 interval,
        8 number of points, 9 ordinate ('A'), 12 wavelength, 15 start date, 19 log of the run; the values follow
        '#DATA'. The file stores no times: they are the nominal ones, evenly spaced from start to end."""
        with open(path, 'r', encoding='cp1252', errors='replace') as f:
            lines = [line.strip() for line in f.read().splitlines()]
        if len(lines) < 20 or lines[0] != 'sinacsa' or lines[1] != 'Time':
            raise ValueError("not a GENESYS kinetics .dti file (header 'sinacsa' / 'Time' missing)")
        unit = lines[4]
        start, end, n_points = float(lines[5]), float(lines[6]), int(lines[8])
        values = [v for v in lines[lines.index('#DATA') + 1:] if v]
        if len(values) < n_points:
            raise ValueError(f"file truncated: {len(values)} values instead of {n_points}")
        y = np.array([float(v) for v in values[:n_points]])
        name = os.path.splitext(os.path.basename(path))[0]
        info = {'Sample': name, 'File': os.path.basename(path), 'Date': lines[15], 'Type': 'Kinetics',
                'X Axis': f'Time ({unit})', 'Wavelength': f'{lines[12]} nm',
                'Interval': f'{float(lines[7]):.6g} {unit}'}
        if lines[9] != 'A':
            info['Y Axis'] = lines[9]
        info.update(self._genesys_header(lines))
        log = [part for part in lines[19].split('|')[1::3] if part]
        if log:
            info['Instrument log'] = ' '.join(log)      # also for a header too short for the other fields
        self.spectra[name] = {
            'df': pd.DataFrame({name: y}, index=pd.Index(self._time_grid(start, end, float(lines[7]), n_points),
                                                         name=info['X Axis'])),
            'info': info,
        }

    @staticmethod
    def _genesys_header(lines):
        """Metadata at fixed positions in the header of the GENESYS (VISIONlite) .dsp and .dti files. Only the
        fields whose meaning is evident from the files seen are read."""
        head = lines[:lines.index('#DATA')] if '#DATA' in lines else lines
        if len(head) < 43 or head[0] != 'sinacsa':
            return {}
        fields = (('User', 13), ('Started', 15), ('Saved', 16), ('Method', 20), ('Instrument', 28),
                  ('Serial Number', 30), ('Accessory', 38), ('Software Version', 42))
        meta = {key: head[i].strip() for key, i in fields if head[i].strip()}
        log = [part for part in head[19].split('|')[1::3] if part]    # 'Versione n, ...: |message||' per entry
        if log:
            meta['Instrument log'] = ' '.join(log)
        return meta

    @staticmethod
    def _time_grid(start, end, interval, n):
        """Times of a run. They are built from the interval when it agrees with start and end (the end is written
        with 6 decimals only, so spacing from it would give two runs with the same interval slightly different
        times, and each its own rows in the data table), else evenly between start and end."""
        times = start + np.arange(n) * interval
        if n < 2 or abs(times[-1] - end) > interval / 2:
            times = np.linspace(start, end, n)
        return np.round(times, 6)

    def _time_axis_label(self):
        return next((d['info'].get('X Axis', 'Time (min)') for d in self.spectra.values()
                     if d['info']['Type'] == 'Kinetics'), 'Time (min)')

    def _time_xlabel(self, kind):
        """Pannelli operazione: per le cinetiche l'asse X è il tempo, non la lunghezza d'onda."""
        if kind == 'Kinetics':
            self.ax.set_xlabel(self._time_axis_label())

    def leggi_dsp(self, path):
        with open(path, 'r', encoding='latin-1') as f:
            lines = [line.strip() for line in f.readlines()]
        name = os.path.basename(path).replace('.dsp', '')
        wl_start, wl_end, n_punti = float(lines[5]), float(lines[6]), int(lines[8])
        idx_data = lines.index("#DATA") + 1
        y_vals = self._round_sig([float(lines[i]) for i in range(idx_data, idx_data + n_punti)])
        x_vals = np.linspace(wl_start, wl_end, n_punti)
        self.spectra[name] = {
            'df': pd.DataFrame({'x': x_vals, name: y_vals}).set_index('x'),
            'info': {'Sample': name, 'File': os.path.basename(path), 'Date': lines[16], 'Type': 'UV-Vis',
                     'Start (nm)': lines[5], 'Stop (nm)': lines[6], 'Data Interval (nm)': lines[7],
                     **self._genesys_header(lines)}
        }

    def leggi_dsw(self, path):
        """Varian/Agilent Cary WinUV .DSW (MFC-serialized 'TContinuumStore').

        The scan is stored as consecutive (X, Y) float32 pairs, X in scan order (here
        descending). The text block 'Parameter List' gives Start/Stop/Data Interval, from
        which the number of points is computed; the data block is located by searching for
        the Start value as float32 and validating that the following X values step by the
        interval. Verified on one Cary 500 absorbance scan only (Y values checked against
        the peak labels stored in the same file); files with several cycles/traces are
        untested and only the first trace is read."""
        with open(path, 'rb') as f:
            raw = f.read()
        if b'Varian' not in raw[:32] or b'TContinuumStore' not in raw[:128]:
            raise ValueError("File .DSW non riconosciuto (firma Varian/TContinuumStore mancante)")

        text = raw.decode('latin-1')
        params = {}
        # no newlines in the file: each entry is 'key<spaces>value<spaces>' preceded by a
        # non-printable length byte; an empty value leaves a stray 'f' (the next length byte)
        pat = r'(?<![ -~])([A-Za-z][A-Za-z0-9 .()/-]*?) {2,}([!-~](?:[ -~]*?[!-~])?)(?= {2,}|[^ -~]|$)'
        for m in re.finditer(pat, text):
            if m.group(2) != 'f':
                params.setdefault(m.group(1).strip(), m.group(2).strip())
        try:
            # files saved on a machine with a decimal-comma locale write '1000,000'
            start = float(params['Start (nm)'].replace(',', '.'))
            stop = float(params['Stop (nm)'].replace(',', '.'))
            step = float(params['UV-Vis Data Interval (nm)'].replace(',', '.'))
        except (KeyError, ValueError):
            raise ValueError("Parametri Start/Stop/Data Interval non trovati nel file .DSW")
        n = int(round(abs(stop - start) / step)) + 1
        sign = -1.0 if stop < start else 1.0

        pos = -1
        key = struct.pack('<f', start)
        while True:
            pos = raw.find(key, pos + 1)
            if pos < 0:
                raise ValueError("Blocco dati non trovato nel file .DSW")
            if pos + n * 8 > len(raw):
                continue
            pairs = np.frombuffer(raw[pos:pos + n * 8], dtype='<f4').reshape(-1, 2)
            if np.allclose(pairs[:, 0], start + sign * step * np.arange(n), atol=1e-3):
                break
        x = pairs[:, 0].astype(float)
        # all the digits of the stored float32, as the shortest decimal that gives it back (a plain cast to
        # float64 would append digits that were never in the file)
        y = np.array([float(str(v)) for v in pairs[:, 1]])
        order = np.argsort(x)
        x, y = x[order], y[order]

        coll = re.search(r'Collection Time:\s*(\d{2})[./](\d{2})[./](\d{2})\s+(\d{2}:\d{2})', text)
        name = os.path.splitext(os.path.basename(path))[0]
        info = {
            'Sample':     name,
            'File':       os.path.basename(path),
            'Date':       f"{coll.group(4)} {coll.group(1)}/{coll.group(2)}/{coll.group(3)}" if coll else 'N/D',
            'Type':       'UV-Vis',
            'Instrument': 'Varian ' + params.get('Instrument', 'Cary'),
            'Y Mode':     params.get('Y Mode', 'N/D'),
            'Scan Range': f"{x.min():.1f} - {x.max():.1f} nm",
        }
        for src, dst in (('UV-Vis Scan Rate (nm/min)', 'Scan Rate (nm/min)'),
                         ('UV-Vis Data Interval (nm)', 'Data Interval (nm)'),
                         ('UV-Vis Ave. Time (sec)', 'Average Time (s)'),
                         ('UV-Vis SBW (nm)', 'SBW (nm)'),
                         ('Beam Mode', 'Beam Mode'),
                         ('Baseline Correction', 'Baseline Correction'),
                         ('Comments', 'Comments')):
            if params.get(src):
                info[dst] = params[src].replace(',', '.') if src != 'Comments' else params[src]
        self.spectra[name] = {'df': pd.DataFrame({'x': x, name: y}).set_index('x'), 'info': info}

    def leggi_sp(self, path):
        """Parser nativo per file binari .SP di PerkinElmer FTIR.

        Struttura file: magic "PEPE" (4B) + descrizione (40B) + blocchi top-level.
        Il blocco id=120 (DSet2DC1DI) contiene member-block con i dati spettrali.
        Member id rilevanti (int16 little-endian, negativi):
          -29838  AbscissaRange        : 2 double → StartX, EndX
          -29835  NumPoints            : Int32    → numero punti
          -29833  XAxisLabel           : stringa  → unità asse X
          -29832  YAxisLabel           : stringa  → tipo misura (A/T/R)
          -29828  DataSetData          : Int32 (byte) + n double Y
          -29827  DataSetName          : stringa  → percorso file originale
          -29825  DataSetHistoryRecord : testo    → data, operatore, strumento, …
        """
        with open(path, 'rb') as f:
            raw = f.read()

        if raw[:4] != b'PEPE':
            raise ValueError("File .SP non valido: magic 'PEPE' mancante")

        DSET2DC1DI     = 120
        ABSCISSA_RANGE = -29838
        NUM_POINTS     = -29835
        X_LABEL        = -29833
        Y_LABEL        = -29832
        DATA           = -29828
        ORIG_NAME      = -29827
        HISTORY        = -29825

        x_start = x_end = n_points = None
        y_data    = None
        x_label   = None
        y_label   = None
        orig_name = None
        meta      = {}

        pos = 44  # salta magic (4B) + descrizione (40B)
        while pos + 6 <= len(raw):
            block_id  = struct.unpack_from('<h', raw, pos)[0]
            block_len = struct.unpack_from('<i', raw, pos + 2)[0]
            pos += 6
            block_data = raw[pos:pos + block_len]
            pos += block_len

            if block_id != DSET2DC1DI:
                continue

            mpos = 0
            while mpos + 8 <= len(block_data):
                m_id  = struct.unpack_from('<h', block_data, mpos)[0]
                m_len = struct.unpack_from('<i', block_data, mpos + 2)[0]
                mpos += 6
                m_data = block_data[mpos + 2:mpos + m_len]  # salta TypeCode (2B)
                mpos  += m_len

                if m_id == HISTORY:
                    meta = self._sp_extract_metadata(m_data)
                elif m_id == ABSCISSA_RANGE and len(m_data) >= 16:
                    x_start = struct.unpack_from('<d', m_data, 0)[0]
                    x_end   = struct.unpack_from('<d', m_data, 8)[0]
                elif m_id == NUM_POINTS and len(m_data) >= 4:
                    n_points = struct.unpack_from('<i', m_data, 0)[0]
                elif m_id == DATA and len(m_data) >= 4:
                    byte_len = struct.unpack_from('<i', m_data, 0)[0]
                    n_elem   = byte_len // 8
                    y_data   = np.array(struct.unpack_from(f'<{n_elem}d', m_data, 4))
                elif m_id == X_LABEL:
                    x_label = self._sp_read_string(m_data)
                elif m_id == Y_LABEL:
                    y_label = self._sp_read_string(m_data)
                elif m_id == ORIG_NAME:
                    orig_name = self._sp_read_string(m_data)
            break

        if x_start is None or x_end is None or y_data is None:
            raise ValueError("Struttura .SP non riconosciuta: campi dati mancanti")

        if n_points is None:
            n_points = len(y_data)

        Y_LABEL_MAP = {
            'A': 'Absorbance', 'T': 'Transmittance', 'R': 'Reflectance',
            '%T': 'Transmittance %', '%R': 'Reflectance %', 'ATR': 'ATR',
        }

        x_vals = np.linspace(x_start, x_end, n_points)
        name   = os.path.splitext(os.path.basename(path))[0]
        info = {
            'Sample':     name,
            'Date':       meta.get('Date', 'N/A'),
            'Type':       'FTIR',
            'Y Axis':     Y_LABEL_MAP.get(y_label, y_label or 'N/A'),
            'X Axis':     x_label or 'cm-1',
        }
        for key in ('Operator', 'Instrument', 'Detector', 'Apodization', 'Firmware', 'Processing'):
            if key in meta:
                info[key] = meta[key]
        if orig_name:
            info['Original File'] = os.path.basename(orig_name)

        self.spectra[name] = {
            'df':   pd.DataFrame({'x': x_vals, name: self._round_sig(y_data)}).set_index('x'),
            'info': info
        }

    def _ftir_ylabel(self, names=None):
        """Restituisce l'etichetta asse Y per spettri FTIR basandosi sui metadati.

        Se tutti gli spettri FTIR selezionati hanno la stessa unità Y la usa;
        altrimenti cade su 'Transmittance / Absorbance'.
        """
        UNITS = {
            'Absorbance':     'Absorbance',
            'Transmittance':  'Transmittance (T)',
            'Transmittance %':'Transmittance (%T)',
            'Reflectance':    'Reflectance (R)',
            'Reflectance %':  'Reflectance (%R)',
            'ATR':            'ATR Absorbance',
        }
        if names is None:
            names = list(self.spectra.keys())
        labels = {
            self.spectra[n]['info'].get('Y Axis', '')
            for n in names
            if self.spectra.get(n, {}).get('info', {}).get('Type') == 'FTIR'
        } - {'', 'N/A'}
        if len(labels) == 1:
            return UNITS.get(labels.pop(), 'Transmittance / Absorbance')
        return 'Transmittance / Absorbance'

    @staticmethod
    def _sp_read_string(data):
        """Legge una stringa in formato PerkinElmer: Int16 length + bytes ASCII."""
        if len(data) < 2:
            return None
        slen = struct.unpack_from('<h', data, 0)[0]
        if slen <= 0 or len(data) < 2 + slen:
            return None
        return data[2:2 + slen].decode('ascii', errors='replace').strip()

    @staticmethod
    def _sp_extract_metadata(history_data):
        """Estrae metadati dal DataSetHistoryRecord.

        Il blocco contiene una sequenza di record (operatore, operazione, timestamp,
        parametri) separati da byte-tipo (0x73/0x74/0x75/0x76). Ogni stringa leggibile
        è in formato latin-1 e i campi utili sono estratti con regex mirate.
        """
        meta = {}
        try:
            text = history_data.decode('latin-1', errors='replace')

            # Data originale: voce "Created by Instrument" + timestamp ctime
            m = re.search(
                r'Created by Instrument.{1,10}([A-Za-z]{3} [A-Za-z]{3} {1,2}\d{1,2} \d{2}:\d{2}:\d{2} \d{4})',
                text, re.DOTALL
            )
            if m:
                try:
                    dt = datetime.datetime.strptime(m.group(1).strip(), '%a %b %d %H:%M:%S %Y')
                    meta['Date'] = dt.strftime('%Y-%m-%d %H:%M')
                except Exception:
                    pass

            # Operatore: stringa leggibile subito prima di "Created by Instrument"
            ci_idx = text.find('Created by Instrument')
            if ci_idx > 0:
                before = text[max(0, ci_idx - 60):ci_idx]
                words = re.findall(r'[A-Za-z][A-Za-z0-9 _.-]{1,28}', before)
                if words:
                    meta['Operator'] = words[-1].strip()

            # Modello strumento (es. "Spectrum Series FTIR", "Spectrum Two")
            m = re.search(
                r'(Spectrum(?:\s+Series)?\s+(?:FTIR|UV|GX|One|Two|100|65|400|BX)[\w\s]{0,20})',
                text
            )
            if m:
                meta['Instrument'] = m.group(1).strip()

            # Firmware / versione software
            m = re.search(r'(CPU\d+\s+\w+\s+[\d.]+\s+[\d\w-]+\s+[\d:]+)', text)
            if m:
                meta['Firmware'] = m.group(1).strip()

            # Detector
            for det in ['MIR TGS', 'MIR MCT', 'NIR InGaAs', 'MCT/A', 'DTGS', 'MCT', 'TGS', 'InGaAs']:
                if det in text:
                    meta['Detector'] = det
                    break

            # Apodizzazione
            for apod in ['Norton-Beer Strong', 'Norton-Beer Medium', 'Norton-Beer Weak',
                         'Happ-Genzel', 'Blackman-Harris', 'Strong', 'Medium', 'Weak',
                         'Cosine', 'Triangular', 'Boxcar']:
                if apod in text:
                    meta['Apodization'] = apod
                    break

            # Storia elaborazioni (ordine di comparsa, senza duplicati)
            ops = re.findall(
                r'(Absorbance|Transmittance|Reflectance|ATR Correction|'
                r'Atmospheric Correction|Baseline Correction|Normalize|Smooth|'
                r'Add|Subtract|Div|Multiply)',
                text
            )
            seen = set()
            unique = [x for x in ops if not (x in seen or seen.add(x))]
            if unique:
                meta['Processing'] = ' → '.join(unique)

        except Exception:
            pass
        return meta

    # Pattern per riconoscere intestazioni che sono sole unità di misura
    _UNIT_RE = re.compile(
        r'^(nm|cm\s*[-–^]?\s*1|a\.?u\.?|abs(orbance)?|transmittance|'
        r'intensity|int|wavelength|wavenumber|[atr])$',
        re.IGNORECASE
    )

    def leggi_csv(self, path):
        with open(path, 'r', encoding='latin-1') as f:
            head = f.read(4096)
        first_lines = head.splitlines()

        # one pair of columns per spectrum: Cary exports and the files written by this program
        if len(first_lines) > 1 and is_pair_header(first_lines[1]):
            self._leggi_csv_cary(path)
            return

        # Report Cary di soli parametri (nessun dato spettrale)
        if 'Scan Analysis Report' in head:
            messagebox.showinfo(
                "Cary Report",
                f"'{os.path.basename(path)}' è un report di soli parametri Cary "
                "(Scan Analysis Report): contiene i metadati strumentali ma nessuno "
                "spettro. I dati numerici vanno esportati con 'File Storage' attivo.")
            return

        # Export di un lettore di micropiastre BMG (spettri di assorbanza per pozzetto):
        # la prima riga contiene sempre "Test run no.:"
        if 'Test run no.' in head:
            self._leggi_csv_bmg(path)
            return

        df = pd.read_csv(path, index_col=0)
        # a time axis (kinetics exported by this program) must not be taken for wavelengths
        time_axis = self._time_header(df.index.name)
        if time_axis:
            tipo = 'Kinetics'
            df.index = pd.Index(np.round(df.index.to_numpy(dtype=float), 6), name=time_axis)
        else:
            tipo = 'FTIR' if df.index.max() > 2000 else 'UV-Vis'
        filename_base = os.path.splitext(os.path.basename(path))[0]

        # Se tutte le colonne hanno nomi che sono solo unità di misura,
        # usa il nome del file come etichetta base
        all_units = all(self._UNIT_RE.match(str(c).strip()) for c in df.columns)

        for col in df.columns:
            serie = df[[col]].dropna()

            if all_units:
                label = filename_base if len(df.columns) == 1 else f"{filename_base}_{col}"
            else:
                label = str(col)

            # Evita collisioni con spettri già caricati
            final_label = label
            counter = 2
            while final_label in self.spectra:
                final_label = f"{label}_{counter}"
                counter += 1

            # Il nome della colonna nel DataFrame deve coincidere con la chiave
            serie = serie.rename(columns={col: final_label})
            serie[final_label] = self._round_sig(serie[final_label].to_numpy())

            info = {'Sample': final_label, 'Date': 'N/A', 'Type': tipo}
            if time_axis:
                info['X Axis'] = time_axis
            self.spectra[final_label] = {'df': serie, 'info': info}

    _time_header = staticmethod(time_header)

    def leggi_txt(self, path):
        """Text table of numbers: X in the first column and one spectrum per further column, separated by tabs,
        semicolons (decimal comma accepted), commas or spaces; an optional header line names the columns. This is the
        form of the PhotochemCAD spectra ('Wavelength (nm)<TAB>Beta-carotene (acetone)', values normalised to 1) and of a
        table copied from a spreadsheet. Lines before the data that are not numbers are comments; the last of them is
        the header. The type comes from the header of X (nm, cm-1, Raman, fluorescence), else from the size of X as for
        the CSV files."""
        try:
            with open(path, 'r', encoding='utf-8-sig') as f:
                lines = [ln.strip() for ln in f.read().splitlines()]
        except UnicodeDecodeError:
            with open(path, 'r', encoding='latin-1') as f:
                lines = [ln.strip() for ln in f.read().splitlines()]
        lines = [ln for ln in lines if ln]

        def split(line, sep, dec_comma):
            parts = [p.strip() for p in (line.split(sep) if sep else line.split())]
            if sep in (',', ';', '\t') and parts and parts[-1] == '':
                parts.pop()                                    # a trailing separator
            try:
                return [float(p.replace(',', '.') if dec_comma else p) for p in parts]
            except ValueError:
                return None

        # separator: tab, then semicolon (decimal comma), then comma if it splits the first numeric line into numbers,
        # else white space
        probe = ' '.join(lines[:50])
        if '\t' in probe:
            sep, dec_comma = '\t', False
        elif ';' in probe:
            sep, dec_comma = ';', True
        elif any((split(ln, ',', False) or [0])[1:] for ln in lines[:50]):
            sep, dec_comma = ',', False
        else:
            sep, dec_comma = None, False
        rows, header = [], None
        for ln in lines:
            vals = split(ln, sep, dec_comma)
            if vals is not None and len(vals) >= 2:
                if rows and len(vals) != len(rows[0]):
                    continue                                   # a row of another width (a footer) is not data
                rows.append(vals)
            elif not rows:
                header = ln                                    # text before the data: the last line is the header
        if len(rows) < 2:
            raise ValueError("no two columns of numbers (X and Y) found in the file")
        data = np.array(rows, dtype=float)
        x = data[:, 0]
        names = [c.strip() for c in (header.split(sep) if sep else header.split('\t'))] if header else []
        if sep is None and header and len(names) < data.shape[1]:
            names = [header]                                   # a header with spaces inside its names: keep it whole
        x_label = names[0] if names else ''
        filename_base = os.path.splitext(os.path.basename(path))[0]

        h = ' '.join(names).lower()
        time_axis = self._time_header(x_label)
        if time_axis:
            tipo, x_label = 'Kinetics', time_axis
            x = np.round(x, 6)
        elif 'raman' in h:
            tipo = 'Raman'
        elif any(w in h for w in ('fluoresc', 'emission', 'excitation')):
            tipo = 'Fluorescence'
        elif 'wavenumber' in h or 'cm-1' in h or 'cm⁻¹' in h or 'cm^-1' in h or '1/cm' in h:
            tipo = 'FTIR'
        elif 'wavelength' in h or re.search(r'\bnm\b', h):
            tipo = 'UV-Vis'
        else:
            tipo = 'FTIR' if np.nanmax(x) > 2000 else 'UV-Vis'

        for j in range(1, data.shape[1]):
            col = names[j] if j < len(names) and names[j] else ''
            if not col or self._UNIT_RE.match(col):
                label = filename_base if data.shape[1] == 2 else f"{filename_base}_{j}"
            else:
                label = col
            final_label = label
            counter = 2
            while final_label in self.spectra:
                final_label = f"{label}_{counter}"
                counter += 1
            serie = pd.DataFrame({final_label: data[:, j]}, index=x).dropna()
            serie[final_label] = self._round_sig(serie[final_label].to_numpy())
            info = {'Sample': final_label, 'File': os.path.basename(path), 'Date': 'N/A', 'Type': tipo}
            if x_label:
                info['X Axis'] = x_label
            self.spectra[final_label] = {'df': serie, 'info': info}

    def _leggi_csv_cary(self, path):
        """Table with one pair of columns per spectrum followed by the metadata blocks: Cary exports, and the
        files written by Export CSV, which are loaded back as they were (no rounding, same info and fit)."""
        with open(path, 'rb') as f:
            raw = f.read()
        text = raw.decode('utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'latin-1')
        lines = text.replace('\r\n', '\n').replace('\r', '\n').split('\n')

        # Rileva il separatore dalla riga di intestazione
        sep = ';' if ';' in lines[1] else ','

        # Riga 0: nomi campioni — ogni spettro occupa 2 colonne, quindi i nomi
        # sono separati da doppio separatore; le virgole nel nome sopravvivono
        raw_names = [s.strip() for s in lines[0].split(sep * 2) if s.strip()]
        filename_base = os.path.splitext(os.path.basename(path))[0]

        # Riga 1: intestazioni, una coppia (X, Y) per spettro
        headers = [s.strip() for s in lines[1].split(sep)]
        while headers and not headers[-1]:
            headers.pop()
        n_spectra = max(len(headers) // 2, 1)

        # Parsing riga per riga — accesso posizionale alle colonne, così spettri
        # di lunghezza diversa (celle vuote intermedie) non slittano di posto
        columns = [[] for _ in range(n_spectra * 2)]
        end = 2
        while end < len(lines) and lines[end].strip(sep + ' \t'):     # the data stop at the first empty line
            parts = [s.strip() for s in lines[end].split(sep)]
            for i in range(n_spectra):
                xi, yi = i * 2, i * 2 + 1
                if yi < len(parts) and parts[xi] and parts[yi]:
                    try:
                        x_value, y_value = float(parts[xi]), float(parts[yi])
                    except ValueError:
                        continue
                    columns[xi].append(x_value)
                    columns[yi].append(y_value)
            end += 1

        names = [raw_names[i] if i < len(raw_names) else
                 (filename_base if n_spectra == 1 else f"{filename_base}_{i+1}") for i in range(n_spectra)]
        blocks = split_metadata_blocks(lines[end:], names, sep)

        loaded, renamed = [], {}
        for i in range(n_spectra):
            x = np.array(columns[i * 2])
            y = np.array(columns[i * 2 + 1])
            if len(x) == 0:
                continue
            block = blocks[i] or []
            state_line = next((ln for ln in block if ln.startswith(CSV_STATE)), None)
            state = json.loads(state_line[len(CSV_STATE):]) if state_line else None
            record = block[:block.index(CSV_SECTION)] if CSV_SECTION in block else block

            label = state['name'] if state else names[i]
            final_label = label
            counter = 2
            while final_label in self.spectra:
                final_label = f"{label}_{counter}"
                counter += 1
            renamed[label] = final_label

            time_axis = time_header(headers[i * 2]) if i * 2 < len(headers) else None
            if state:
                info = state['info']
                if info.get('Sample') == label:
                    info['Sample'] = final_label
            else:
                tipo = 'Kinetics' if time_axis else 'FTIR' if x.max() > 2000 else 'UV-Vis'
                info = {'Sample': final_label, 'File': os.path.basename(path), 'Date': 'N/A', 'Type': tipo}
                if time_axis:
                    info['X Axis'] = time_axis
                info.update(parse_cary_record(record))
            if record:
                info[CARY_RECORD] = record
            index = pd.Index(np.round(x, 6) if time_axis else x, name=time_axis)
            entry = {'df': pd.DataFrame({final_label: y}, index=index), 'info': info}
            if state:
                entry.update({k: state[k] for k in ('fit', 'residual_of') if k in state})
            self.spectra[final_label] = entry
            loaded.append(entry)

        # a fit and its residuals keep pointing to each other when a name was already taken
        for entry in loaded:
            if 'fit' in entry:
                entry['fit']['source'] = renamed.get(entry['fit']['source'], entry['fit']['source'])
            if 'residual_of' in entry:
                entry['residual_of'] = renamed.get(entry['residual_of'], entry['residual_of'])

    def _leggi_csv_bmg(self, path, sottrai_bianco=None):
        """Parser per l'export CSV di un lettore di micropiastre BMG (spettri di assorbanza).

        Formato (separatore ';', una riga per pozzetto):
          - intestazione di metadati (utente/percorso/"Test run no.", nome test, data e ora,
            "ID1:" con il nome dell'esperimento, tipo di misura, e una riga che dice se i
            dati sono "Raw Data" o "Blank corrected based on Raw Data")
          - riga " Well; Content; 1 - 1; ..." (etichette delle misure, ignorata)
          - riga ";Wavelength [nm];350;351;..." con le lunghezze d'onda
          - una riga per pozzetto: id pozzetto (A01), contenuto (Sample X1 / Blank B), valori
        Nel file "blank corrected" le righe dei bianchi sono vuote e ogni campione vale
        campione - media dei bianchi (verificato entro 0.001 su un export reale).

        sottrai_bianco: True/False per decidere se sottrarre la media dei pozzetti "Blank"
        (solo file grezzi con bianchi); None = chiede all'utente.
        """
        with open(path, 'r', encoding='latin-1') as f:
            lines = f.read().splitlines()

        idx_wl = next((i for i, l in enumerate(lines) if l.startswith(';Wavelength [nm]')), None)
        if idx_wl is None:
            raise ValueError("File BMG non valido: riga ';Wavelength [nm]' non trovata")

        def num(s):
            # l'export segue le impostazioni regionali: accetta anche la virgola decimale
            try:
                return float(s.strip().replace(',', '.'))
            except ValueError:
                return np.nan

        header = lines[:idx_wl]
        meta = {}
        for chiave, pattern in [('Run', 'Test run no.:'), ('Test', 'Test name:'),
                                ('Experiment', 'ID1:')]:
            for l in header:
                pos = l.find(pattern)
                if pos != -1:
                    meta[chiave] = l[pos + len(pattern):].split(';')[0].strip()
                    break
        data = re.search(r'Date:[ \t]*([^;\r\n]+)', '\n'.join(header))
        ora = re.search(r'Time:[ \t]*([^;\r\n]+)', '\n'.join(header))
        data_ora = ' '.join(m.group(1).strip() for m in (data, ora) if m) or 'N/A'
        tipo_dati = next((l.strip().rstrip('#').strip() for l in header
                          if l.strip().startswith(('Raw Data', 'Blank corrected'))), '')
        if tipo_dati:
            meta['Data'] = tipo_dati
        if 'BMG' in '\n'.join(header):
            meta['Instrument'] = 'BMG plate reader'

        wl = np.array([num(v) for v in lines[idx_wl].split(';')[2:]])
        wl = wl[~np.isnan(wl)]
        n = len(wl)
        if n == 0:
            raise ValueError("File BMG non valido: nessuna lunghezza d'onda")

        pozzetti = []   # (well, content, valori, è_bianco)
        for l in lines[idx_wl + 1:]:
            parts = l.split(';')
            if len(parts) < 3 or not parts[0].strip():
                continue
            vals = np.array([num(v) for v in parts[2:2 + n]])
            if len(vals) < n:
                vals = np.concatenate([vals, np.full(n - len(vals), np.nan)])
            if np.isnan(vals).all():
                continue   # bianco già sottratto dal software: riga vuota
            content = parts[1].strip()
            pozzetti.append((parts[0].strip(), content, vals, content.lower().startswith('blank')))

        campioni = [p for p in pozzetti if not p[3]]
        bianchi = [p for p in pozzetti if p[3]]
        if not campioni:
            campioni, bianchi = bianchi, []   # solo bianchi: si caricano come spettri normali
        if not campioni:
            raise ValueError("nessun pozzetto con dati nel file BMG")

        media_bianchi = None
        if bianchi and sottrai_bianco is None:
            sottrai_bianco = messagebox.askyesno(
                "BMG - pozzetti Blank",
                f"'{os.path.basename(path)}' contiene {len(bianchi)} pozzetti 'Blank' con dati "
                "grezzi.\n\nSottrarre la media dei bianchi dai campioni?\n"
                "(No: i campioni e i bianchi vengono caricati come sono.)")
        if bianchi and sottrai_bianco:
            media_bianchi = np.nanmean([p[2] for p in bianchi], axis=0)
            da_caricare = campioni
        else:
            da_caricare = campioni + bianchi

        filename_base = os.path.splitext(os.path.basename(path))[0]
        for well, content, vals, _ in da_caricare:
            y = vals - media_bianchi if media_bianchi is not None else vals
            label = f"{filename_base}_{well}"
            final_label = label
            counter = 2
            while final_label in self.spectra:
                final_label = f"{label}_{counter}"
                counter += 1

            serie = pd.DataFrame({final_label: self._round_sig(y)}, index=wl).dropna()
            info = {'Sample': final_label, 'Date': data_ora, 'Type': 'UV-Vis',
                    'Well': well, 'Content': content}
            info.update(meta)
            if media_bianchi is not None:
                info['Blank'] = f"media di {len(bianchi)} pozzetti sottratta"
            self.spectra[final_label] = {'df': serie, 'info': info}

    def leggi_spc(self, path):
        """Parser per file binari .SPC (Shimadzu RF-5301 fluorescence spectrometer).

        Lo stesso suffisso e' usato anche dagli UV-Vis Shimadzu UV-1900 (UVProbe), che
        scrivono un contenitore OLE2 invece del binario piatto dell'RF-5301: si distingue
        dalla firma D0CF11E0 e si passa a leggi_spc_uvprobe()."""
        with open(path, 'rb') as f:
            raw = f.read()
        if raw[:8] == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
            return self.leggi_spc_uvprobe(path, raw)

        name = os.path.splitext(os.path.basename(path))[0]
        header_text = raw[:512].decode('latin-1', errors='ignore')

        # Dati numerici
        x_start, x_end = struct.unpack('<ff', raw[79:87])
        y_segment = raw[235:]
        n_points = len(y_segment) // 4
        y_data = self._round_sig(np.frombuffer(y_segment[:n_points * 4], dtype=np.float32).copy())
        x_data = np.linspace(x_start, x_end, len(y_data))
        pitch = abs(x_data[1] - x_data[0]) if len(x_data) > 1 else 0.0

        # Wavelength fissa (eccitazione o emissione)
        wl_fissa = 0.0
        for i in range(40, 160):
            try:
                val = struct.unpack('<f', raw[i:i + 4])[0]
                if 200.0 <= val <= 900.0 and val % 1 == 0:
                    wl_fissa = val
                    break
            except:
                continue

        # Fenditure (Ex e Em slit width)
        slits = []
        for i in range(40, 180):
            try:
                val = struct.unpack('<f', raw[i:i + 4])[0]
                if val in [1.5, 3.0, 5.0, 10.0, 15.0, 20.0]:
                    slits.append(val)
            except:
                continue

        # Metadati testuali
        modo = "EM" if "EM" in header_text else "EX" if "EX" in header_text else "N/D"
        campione = raw[154:210].decode('latin-1', errors='ignore').split('\x00')[0].strip()
        if not campione:
            campione = name

        # Data/ora
        area_data = raw[210:245].decode('latin-1', errors='ignore')
        ora = re.search(r'(\d{2}:\d{2})', area_data)
        giorno = re.search(r'(\d{2}/\d{2}/\d{2})', area_data)
        data_str = f"{ora.group(1) if ora else 'N/D'} {giorno.group(1) if giorno else 'N/D'}"

        scan_range = f"{min(x_data):.1f} - {max(x_data):.1f} nm"
        wl_label = "Excitation WL" if modo == "EM" else "Emission WL"

        self.spectra[name] = {
            'df': pd.DataFrame({'x': x_data, name: y_data}).set_index('x'),
            'info': {
                'Sample':          campione,
                'File':            os.path.basename(path),
                'Date':            data_str,
                'Type':            'Fluorescence',
                'Instrument':      'Shimadzu RF-5301',
                'Scan Type':       modo,
                'Scan Range':      scan_range,
                'Sample Pitch':    f"{pitch:.1f} nm",
                'Ex Slit Width':   f"{slits[0] if len(slits) > 0 else 5.0} nm",
                'Em Slit Width':   f"{slits[1] if len(slits) > 1 else 5.0} nm",
                wl_label:          f"{wl_fissa:.1f} nm",
                'Scan Speed':      next((s for s in ["Very Fast", "Fast", "Medium", "Slow", "Super"] if s in header_text), "N/D"),
                'Sensitivity':     "High" if "High" in header_text else "Low",
                'Response Time':   "Auto" if "Auto" in header_text else "N/D",
                'Shutter':         ("Manual" if "Manual" in header_text else "Auto") +
                                   " / " + ("Open" if "Open" in header_text else "Closed"),
            }
        }

    @staticmethod
    def _ole_streams(raw):
        """Minimal OLE2 (compound file) reader: returns {'Storage/Stream': bytes}.
        Written natively (like the other parsers) to avoid depending on olefile."""
        sec_size = 1 << struct.unpack_from('<H', raw, 30)[0]
        mini_size = 1 << struct.unpack_from('<H', raw, 32)[0]
        n_fat, dir_start, _, cutoff, minifat_start, n_minifat, difat_start, n_difat =             struct.unpack_from('<IIIIIIII', raw, 44)
        sector = lambda i: raw[(i + 1) * sec_size:(i + 2) * sec_size]
        difat = list(struct.unpack_from('<109I', raw, 76))
        sid = difat_start
        for _ in range(n_difat):
            vals = struct.unpack_from('<%dI' % (sec_size // 4), sector(sid))
            difat += vals[:-1]
            sid = vals[-1]
        fat = []
        for sid in difat[:n_fat]:
            fat += struct.unpack_from('<%dI' % (sec_size // 4), sector(sid))

        def chain(start):
            out, seen = [], set()
            while start < 0xFFFFFFFA and start not in seen:
                seen.add(start)
                out.append(start)
                start = fat[start]
            return out

        def read_big(start, size=None):
            data = b''.join(sector(i) for i in chain(start))
            return data if size is None else data[:size]

        directory = read_big(dir_start)
        entries = []
        for off in range(0, len(directory), 128):
            e = directory[off:off + 128]
            if len(e) < 128:
                break
            nlen = struct.unpack_from('<H', e, 64)[0]
            name = e[:max(nlen - 2, 0)].decode('utf-16le', errors='ignore')
            left, right, child = struct.unpack_from('<III', e, 68)
            kind = e[66]
            start, size = struct.unpack_from('<IQ', e, 116)
            entries.append((name, kind, left, right, child, start, size))

        ministream = read_big(entries[0][5], entries[0][6])
        minifat = []
        for sid in chain(minifat_start) if n_minifat else []:
            minifat += struct.unpack_from('<%dI' % (sec_size // 4), sector(sid))

        def read_stream(start, size):
            if size >= cutoff:
                return read_big(start, size)
            out, seen = [], set()
            while start < 0xFFFFFFFA and start not in seen:
                seen.add(start)
                out.append(ministream[start * mini_size:(start + 1) * mini_size])
                start = minifat[start]
            return b''.join(out)[:size]

        streams = {}

        def walk(idx, prefix):
            if idx >= len(entries):
                return
            name, kind, left, right, child, start, size = entries[idx]
            walk(left, prefix)
            walk(right, prefix)
            if kind == 2:
                streams[prefix + name] = read_stream(start, size)
            elif kind == 1:
                walk(child, prefix + name + '/')

        walk(entries[0][4], '')
        return streams

    def leggi_vspd(self, path):
        """Shimadzu UV-1900 (LabSolutions UV-Vis) .vspd: the same OLE2 container and the
        same X/Y float64 streams as the UVProbe .SPC, so it shares leggi_spc_uvprobe()."""
        with open(path, 'rb') as f:
            raw = f.read()
        if raw[:8] != b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
            raise ValueError("not an OLE2 .vspd file (signature D0CF11E0 missing)")
        self.leggi_spc_uvprobe(path, raw)

    def leggi_spc_uvprobe(self, path, raw):
        """Shimadzu UV-1900 (UVProbe) .SPC: an OLE2 container. The spectrum is in
        DataSpectrumStorage/Data/{X,Y} Data.1 as little-endian float64 arrays (X is
        stored in scan order, i.e. descending); acquisition parameters are length-prefixed
        'Key:' / 'value' strings in MethodStorage/PageTexts*. Verified on one UV-1900
        absorbance file only; other UVProbe modes (transmittance, multiple datasets)
        are untested."""
        streams = self._ole_streams(raw)
        xs = [k for k in streams if k.endswith('DataSpectrumStorage/Data/X Data.1')]
        if not xs:
            raise ValueError("OLE .SPC without spectral data (X Data.1 stream not found)")
        base = xs[0][:-len('X Data.1')]
        x = np.frombuffer(streams[base + 'X Data.1'], dtype='<f8')
        y = np.frombuffer(streams[base + 'Y Data.1'], dtype='<f8')
        n = min(len(x), len(y))
        x, y = x[:n], self._round_sig(y[:n].copy())
        order = np.argsort(x)
        x, y = x[order], y[order]

        # Method pages: sequence of length-prefixed ASCII strings; keys end with ':'.
        params = {}
        for k, data in streams.items():
            if '/MethodStorage/PageTexts' not in k:
                continue
            strings, i = [], 8
            while i < len(data):
                ln = data[i]
                chunk = data[i + 1:i + 1 + ln]
                if ln and len(chunk) == ln and all(32 <= c < 127 for c in chunk):
                    strings.append(chunk.decode('ascii'))
                    i += 1 + ln
                else:
                    i += 1
            for a, b in zip(strings, strings[1:]):
                if a.endswith(':') and not b.endswith(':'):
                    params[a[:-1].replace(' (nm.)', '').strip()] = b

        # Acquisition date: OLE date (days since 1899-12-30) as float64 in DataSetHeaderInfo,
        # after a length-prefixed string ('RawData' in .vspd, 'Manipulated' in .SPC) and 4
        # bytes: its offset is 1 + len + 4, not fixed (16 only for 'Manipulated').
        date_str = 'N/D'
        hdr = next((v for k, v in streams.items() if k.endswith('/DataSetHeaderInfo')), b'')
        if len(hdr) >= 24:
            try:
                days = struct.unpack_from('<d', hdr, 1 + hdr[0] + 4)[0]
                if 30000 < days < 80000:
                    dt = datetime.datetime(1899, 12, 30) + datetime.timedelta(days=days)
                    date_str = dt.strftime('%d/%m/%y')  # time part of the stored value does not match the file name's timestamp, so omitted
            except Exception:
                pass

        # .vspd has no PageTexts: the instrument name is a length-prefixed string after a
        # 4-byte field in MethodStorage/InstrumentNameStream ('UV-1900 Series').
        if 'Instrument Type' not in params:
            ins = next((v for k, v in streams.items() if k.endswith('/InstrumentNameStream')), b'')
            if len(ins) > 5 and 0 < ins[4] <= len(ins) - 5:
                params['Instrument Type'] = 'Shimadzu ' + ins[5:5 + ins[4]].decode('latin-1')

        name = os.path.splitext(os.path.basename(path))[0]
        mode = params.get('Measuring Mode', 'Absorbance')
        info = {
            'Sample':     name,
            'File':       os.path.basename(path),
            'Date':       date_str,
            'Type':       'UV-Vis',
            'Instrument': params.get('Instrument Type', 'Shimadzu UV-1900'),
            'Measuring Mode': mode,
            'Scan Range': f"{x.min():.1f} - {x.max():.1f} nm",
        }
        for key in ('Scan Speed', 'Sampling Interval', 'Slit Width'):
            if key in params:
                info[key] = params[key]
        self.spectra[name] = {'df': pd.DataFrame({'x': x, name: y}).set_index('x'), 'info': info}

    # --- VISTA ---
    def _popola_tabella_dati(self, table_df):
        """Ricostruisce le colonne del Treeview Data Table (X + una per spettro) e
        inserisce i dati. Larghezza iniziale delle colonne commisurata al testo
        dell'intestazione, poi liberamente ridimensionabile trascinando i separatori
        (comportamento nativo di Treeview)."""
        x_label = table_df.index.name or 'X'
        cols = [x_label] + list(table_df.columns)
        self.data_table['columns'] = cols
        for c in cols:
            self.data_table.heading(c, text=c)
            width = max(90, min(200, 8 * len(str(c)) + 24))
            self.data_table.column(c, width=width, minwidth=50, anchor='center', stretch=False)
        rounded = table_df.round(4)
        for idx_val, row in zip(rounded.index, rounded.itertuples(index=False)):
            values = [round(float(idx_val), 4)] + ['' if pd.isna(v) else v for v in row]
            self.data_table.insert('', tk.END, values=values)

    def _seleziona_tutto_tabella(self, event=None):
        self.data_table.selection_set(self.data_table.get_children())
        return 'break'

    def _copia_tabella_dati(self, event=None):
        """Copia le righe selezionate della Data Table (intestazione inclusa,
        tab-separated) — compensa l'assenza, in Treeview, del "seleziona tutto e
        incolla" che aveva il vecchio widget di testo."""
        sel = set(self.data_table.selection())
        if not sel:
            return
        righe = ['\t'.join(str(c) for c in self.data_table['columns'])]
        for item in self.data_table.get_children():
            if item in sel:
                righe.append('\t'.join(str(v) for v in self.data_table.item(item, 'values')))
        self.root.clipboard_clear()
        self.root.clipboard_append('\n'.join(righe))

    def _tabella_tasto_destro(self, event):
        row = self.data_table.identify_row(event.y)
        if row and row not in self.data_table.selection():
            self.data_table.selection_set(row)
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="Copy selected rows   (Ctrl+C)", command=self._copia_tabella_dati)
        menu.add_command(label="Select All   (Ctrl+A)", command=self._seleziona_tutto_tabella)
        menu.tk_popup(event.x_root, event.y_root)

    def aggiorna_vista(self, keep_zoom=False):
        # keep_zoom (nascondi/mostra): se l'utente ha zoomato/pannato con la toolbar
        # (lo stack di navigazione non è vuoto) si riapplicano gli stessi limiti dopo
        # il ridisegno, invece di tornare alla vista completa.
        saved_view = None
        if keep_zoom and self.spectra:
            try:
                if self.toolbar._nav_stack() is not None:
                    saved_view = (self.ax.get_xlim(), self.ax.get_ylim())
            except Exception:
                saved_view = None
        self.file_listbox.delete(0, tk.END)
        self.data_table.delete(*self.data_table.get_children())
        self.param_box.delete(1.0, tk.END)
        self.ax.clear()
        self.v_line = self.v_text = None

        if not self.spectra:
            self._cursor_data = []
            self.canvas.draw()
            return

        for idx, sname in enumerate(self.spectra.keys()):
            self.file_listbox.insert(tk.END, sname)
            if sname in self._hidden_spectra:
                self.file_listbox.itemconfig(idx, fg='#aaaaaa')
            elif 'fit' in self.spectra[sname]:
                self.file_listbox.itemconfig(idx, fg='#b71c1c')     # a fitted function, not a measurement

        # Con un solo spettro caricato, selezionalo subito: evita di dover cliccare
        # sull'unica voce prima di usare i pulsanti che richiedono una selezione.
        if len(self.spectra) == 1:
            self.file_listbox.selection_set(0)

        # Cache array numpy per il cursore (evita overhead pandas a ogni mouse move);
        # gli spettri nascosti non compaiono nel grafico quindi neanche nel cursore.
        self._cursor_data = [
            (name, d['df'].index.to_numpy(dtype=float), d['df'][name].to_numpy(dtype=float))
            for name, d in self.spectra.items() if name not in self._hidden_spectra
        ]

        master_df = pd.concat([s['df'] for s in self.spectra.values()], axis=1).sort_index()

        # Plotting — rilevamento tipo dal campo 'Type'
        types = {d['info']['Type'] for d in self.spectra.values()}

        # Tabella tabulata — etichetta asse X coerente col tipo di spettro
        if types == {'Kinetics'}:
            x_index_label = self._time_axis_label()
        elif 'Kinetics' in types:
            x_index_label = 'X'
        elif 'FTIR' in types:
            x_index_label = 'Wavenumber (cm-1)'
        elif 'Raman' in types:
            x_index_label = 'Raman shift (cm-1)'
        else:
            x_index_label = 'Wavelength (nm)'
        table_df = master_df.copy()
        table_df.index.name = x_index_label
        self._popola_tabella_dati(table_df)

        visible_cols = [c for c in master_df.columns if c not in self._hidden_spectra]
        for col in visible_cols:
            valid = master_df[col].dropna()
            ln, = self.ax.plot(valid.index, valid.values, label=col, lw=1.5,
                               ls='--' if 'fit' in self.spectra[col] else '-')
            ln._lsm_main = True   # riconosce le tracce principali (non quelle dei pannelli operazione)

        if visible_cols:
            self.ax.set_xlim(min(self.spectra[c]['df'].index.min() for c in visible_cols),
                             max(self.spectra[c]['df'].index.max() for c in visible_cols))
        else:
            self.ax.set_xlim(master_df.index.min(), master_df.index.max())

        if 'Kinetics' in types:
            # cinetiche insieme a spettri: l'asse X non ha un'unica grandezza
            self.ax.set_xlabel(self._time_axis_label() if types == {'Kinetics'} else "X")
            self.ax.set_ylabel("Absorbance")
        elif 'FTIR' in types:
            self.ax.set_xlabel("Wavenumber (cm⁻¹)")
            self.ax.set_ylabel(self._ftir_ylabel())
            self.ax.invert_xaxis()
        elif 'Raman' in types:
            self.ax.set_xlabel("Raman shift (cm⁻¹)")
            self.ax.set_ylabel("Intensity (A.U.)")
        elif 'Fluorescence' in types:
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Intensity (A.U.)")
        else:
            self.ax.set_xlabel("Wavelength (nm)")
            self.ax.set_ylabel("Absorbance")

        if visible_cols:
            self.ax.legend(fontsize='8', loc='best')
        self.ax.grid(True, linestyle=':', alpha=0.6)
        self._evidenzia_selezionati()   # selection_set() non genera <<ListboxSelect>>
        if saved_view is not None:
            self.ax.set_xlim(saved_view[0])
            self.ax.set_ylim(saved_view[1])
        self.canvas.draw()

        self._write_metadata()

    def _write_metadata(self):
        """Metadata panel: the function and parameters of the fit when the entry last clicked is a fitted curve,
        else a generic list of the info keys of every spectrum."""
        self.param_box.delete(1.0, tk.END)
        name = self._clicked_fit()
        if name is not None:
            fit = self.spectra[name]['fit']
            self.param_box.insert(tk.END, f"FITTED CURVE: {name}\nFitted on: {fit['source']}\n\n{fit['report']}\n\n"
                                          "Curve Fit (or a double click on the name)\nresumes this fit.\n")
            return
        for name, data in self.spectra.items():
            self.param_box.insert(tk.END, f"{'='*38}\n")
            for k, v in data['info'].items():
                if k == CARY_RECORD:        # its content is already listed key by key
                    continue
                self.param_box.insert(tk.END, f"{k:<20}: {v}\n")
            self.param_box.insert(tk.END, "\n")

    def _clicked_fit(self):
        """Name of the selected fitted curve the user is pointing at: the entry last clicked if it is selected,
        or the only selected entry; None if that is not a fit."""
        selected = self.file_listbox.curselection()
        if not selected:
            return None
        active = self.file_listbox.index(tk.ACTIVE)
        if active not in selected:
            if len(selected) != 1:
                return None
            active = selected[0]
        name = self.file_listbox.get(active)
        return name if 'fit' in self.spectra.get(name, {}) else None

    def _on_list_select(self):
        self._evidenzia_selezionati()
        self._write_metadata()

    def _on_list_double_click(self, event):
        index = self.file_listbox.nearest(event.y)
        if not 0 <= index < self.file_listbox.size():
            return None
        name = self.file_listbox.get(index)
        if 'fit' not in self.spectra.get(name, {}) or self._pannello_attivo():
            return None
        self.open_curve_fit(name)
        return 'break'

    def _select_only(self, name):
        index = list(self.spectra).index(name)
        self.file_listbox.selection_clear(0, tk.END)
        self.file_listbox.selection_set(index)
        self.file_listbox.activate(index)
        self.file_listbox.see(index)
        self._on_list_select()

    def _pick_fit_curve(self, event):
        """A click on a fitted curve in the graph selects it, which shows its function and parameters."""
        if event.button != 1 or event.inaxes != self.ax or self.toolbar.mode or self._pannello_attivo():
            return
        for line in self.ax.lines:
            name = line.get_label()
            if getattr(line, '_lsm_main', False) and 'fit' in self.spectra.get(name, {}) and line.contains(event)[0]:
                self._select_only(name)
                return

    def _evidenzia_selezionati(self):
        """Ispessisce nel grafico le tracce selezionate in lista (senza ridisegnare tutto)."""
        try:
            selected = {self.file_listbox.get(i) for i in self.file_listbox.curselection()}
            changed = False
            for ln in self.ax.lines:
                if getattr(ln, '_lsm_main', False):
                    lw = 2.6 if ln.get_label() in selected else 1.5
                    if ln.get_linewidth() != lw:
                        ln.set_linewidth(lw)
                        changed = True
            if changed:
                self.canvas.draw_idle()
        except Exception:
            traceback.print_exc()

    # --- OPERAZIONI ARITMETICHE ---
    def media_selezionati(self):
        sel = self.file_listbox.curselection()
        if len(sel) < 2:
            messagebox.showwarning("Average", "Seleziona almeno 2 spettri.")
            return
        names = [self.file_listbox.get(i) for i in sel]

        # Verifica che i tipi siano compatibili
        types = {self.spectra[n]['info']['Type'] for n in names}
        if len(types) > 1:
            messagebox.showwarning("Average", f"Gli spettri selezionati hanno tipi diversi: {', '.join(types)}.")
            return

        # Calcola la media interpolando sull'indice comune (unione)
        dfs = [self.spectra[n]['df'].rename(columns={n: n}) for n in names]
        combined = pd.concat(dfs, axis=1)
        mean_series = combined.mean(axis=1)

        # Nome del risultato
        short_names = '_'.join(n[:8] for n in names)
        avg_label = f"avg({short_names})"
        # Evita collisioni
        final_label = avg_label
        counter = 2
        while final_label in self.spectra:
            final_label = f"{avg_label}_{counter}"
            counter += 1

        avg_df = pd.DataFrame({final_label: mean_series})
        avg_df.index.name = combined.index.name

        self.spectra[final_label] = {
            'df': avg_df,
            'info': {
                'Sample':      final_label,
                'Date':        'N/A',
                'Type':        next(iter(types)),
                'Operation':   'Average',
                'Source':      ', '.join(names),
            }
        }
        self._dirty = True
        self.aggiorna_vista()

    def append_kinetics(self):
        """Join the selected kinetic runs (a run stopped and started again) into a new one. The runs are ordered
        and placed by their start dates, so the dead time between them stays in the time axis; without usable dates
        (or if they would make the runs overlap) a run starts one interval after the previous one ends, in list
        order. The values are not shifted and the sources are kept."""
        if self._refuse_if_panel_open("Append"):
            return
        names = [self.file_listbox.get(i) for i in self.file_listbox.curselection()]
        if len(names) < 2:
            messagebox.showwarning("Append", "Selezionare almeno 2 cinetiche.")
            return
        infos = [self.spectra[n]['info'] for n in names]
        if any(i['Type'] != 'Kinetics' for i in infos):
            messagebox.showwarning("Append", "Si possono accodare soltanto cinetiche.")
            return
        for key, what in (('Wavelength', "lunghezze d'onda"), ('X Axis', "unità di tempo"), ('Y Axis', "ordinate")):
            if len({i.get(key) for i in infos}) > 1:
                messagebox.showwarning("Append", f"Le cinetiche selezionate hanno {what} diverse.")
                return

        def started(name):
            try:
                return datetime.datetime.strptime(self.spectra[name]['info'].get('Date', ''), '%d/%m/%Y %H:%M:%S')
            except ValueError:
                return None

        unit = infos[0].get('X Axis', 'Time (min)').partition('(')[2].rstrip(')')
        seconds = {'min': 60.0, 'sec': 1.0, 's': 1.0, 'h': 3600.0}.get(unit)
        dates = {n: started(n) for n in names}
        use_dates = seconds is not None and all(dates.values())
        if use_dates:
            names.sort(key=dates.get)

        parts, junctions, end = [], [], None
        for name in names:
            series = self.spectra[name]['df'][name].dropna()
            x = series.index.to_numpy(dtype=float)
            if end is not None:
                shift, how = None, 'start dates'
                if use_dates:
                    shift = (dates[name] - dates[names[0]]).total_seconds() / seconds
                if shift is None or x[0] + shift <= end:
                    step = float(np.median(np.diff(x))) if len(x) > 1 else 0.0
                    shift, how = end + step - x[0], 'placed right after the previous run'
                x = x + shift
                junctions.append(f"{name} from {x[0]:.4g} {unit}, gap {x[0] - end:.3g} {unit} ({how})")
            parts.append((x, series.to_numpy(dtype=float)))
            end = x[-1]

        label = f"{names[0]}_app"
        final, counter = label, 2
        while final in self.spectra:
            final = f"{label}_{counter}"
            counter += 1
        first = self.spectra[names[0]]['info']
        info = {k: first[k] for k in ('Date', 'Type', 'X Axis', 'Y Axis', 'Wavelength', 'Interval') if k in first}
        info.update({'Sample': final, 'Operation': 'Append', 'Source': ', '.join(names),
                     'Junctions': '; '.join(junctions)})
        index = pd.Index(np.round(np.concatenate([p[0] for p in parts]), 6), name=first.get('X Axis', 'Time (min)'))
        self.spectra[final] = {'df': pd.DataFrame({final: np.concatenate([p[1] for p in parts])}, index=index),
                               'info': info}
        self._dirty = True
        self.aggiorna_vista()

    # --- CONTEXT MENU LISTBOX ---
    def _listbox_tasto_destro(self, event):
        idx = self.file_listbox.nearest(event.y)
        if idx < 0 or idx >= self.file_listbox.size():
            return
        name = self.file_listbox.get(idx)
        # Se l'elemento cliccato fa parte di una selezione multipla, opera su tutta
        sel = self.file_listbox.curselection()
        names = [self.file_listbox.get(i) for i in sel] if idx in sel else [name]

        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="Copy X,Y values to clipboard",
                         command=lambda: self._copia_xy_clipboard(name))
        etichetta = "Copy for Origin (Long Name/Units/Comment)" if len(names) == 1 \
            else f"Copy {len(names)} spectra for Origin"
        menu.add_command(label=etichetta,
                         command=lambda: self._copia_origin(names))
        menu.add_separator()
        menu.add_command(label="Hide" if len(names) == 1 else f"Hide {len(names)} spectra",
                         command=lambda: self._nascondi_spettri(names))
        menu.add_command(label="Show" if len(names) == 1 else f"Show {len(names)} spectra",
                         command=lambda: self._mostra_spettri(names))
        menu.add_separator()
        menu.add_command(label="Rename...", state=tk.NORMAL if len(names) == 1 else tk.DISABLED,
                         command=lambda: self._rinomina_spettro(names[0]))
        menu.add_command(label="Move up", command=lambda: self._sposta_spettri(names, 'up'))
        menu.add_command(label="Move down", command=lambda: self._sposta_spettri(names, 'down'))
        menu.add_command(label="Move to top", command=lambda: self._sposta_spettri(names, 'top'))
        menu.add_command(label="Move to bottom", command=lambda: self._sposta_spettri(names, 'bottom'))
        menu.tk_popup(event.x_root, event.y_root)

    def _chiedi_nome(self, titolo, prompt, iniziale):
        """Finestra modale con un campo di testo largo (simpledialog.askstring ha un campo di
        ~20 caratteri fisso, troppo stretto per i nomi degli spettri). Restituisce None se annullata."""
        dlg = tk.Toplevel(self.root)
        dlg.title(titolo)
        dlg.transient(self.root)
        dlg.resizable(True, False)
        risultato = []
        tk.Label(dlg, text=prompt, anchor='w').pack(fill=tk.X, padx=12, pady=(12, 2))
        var = tk.StringVar(value=iniziale)
        entry = tk.Entry(dlg, textvariable=var, width=70)
        entry.pack(fill=tk.X, padx=12, pady=2)

        def ok(*_):
            risultato.append(var.get())
            dlg.destroy()

        btn = tk.Frame(dlg)
        btn.pack(fill=tk.X, padx=12, pady=12)
        tk.Button(btn, text="Cancel", width=10, command=dlg.destroy).pack(side=tk.RIGHT, padx=(6, 0))
        tk.Button(btn, text="OK", width=10, command=ok).pack(side=tk.RIGHT)
        dlg.bind('<Return>', ok)
        dlg.bind('<Escape>', lambda e: dlg.destroy())
        dlg.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - dlg.winfo_reqwidth()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - dlg.winfo_reqheight()) // 3
        dlg.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        entry.focus_set()
        entry.select_range(0, tk.END)
        dlg.grab_set()
        self.root.wait_window(dlg)
        return risultato[0] if risultato else None

    def _rinomina_spettro(self, old):
        pannello = self._pannello_attivo()
        if pannello:
            messagebox.showwarning("Rename", f"Chiudi prima il pannello {pannello} (Apply o Cancel).")
            return
        new = self._chiedi_nome("Rename", "New name:", old)
        if new is None:
            return
        new = new.strip()
        if not new or new == old:
            return
        if new in self.spectra:
            messagebox.showwarning("Rename", f"Esiste già uno spettro chiamato '{new}'.")
            return
        # Ricostruisce il dizionario per non cambiare la posizione dello spettro (l'ordine
        # è quello dell'export CSV); il nome è anche l'intestazione della colonna del DataFrame.
        rinominato = {}
        for name, d in self.spectra.items():
            if name == old:
                d['df'] = d['df'].rename(columns={old: new})
                if d['info'].get('Sample') == old:
                    d['info']['Sample'] = new
                rinominato[new] = d
            else:
                rinominato[name] = d
        self.spectra = rinominato
        for d in self.spectra.values():
            if d.get('fit', {}).get('source') == old:
                d['fit']['source'] = new
            if d.get('residual_of') == old:
                d['residual_of'] = new
        if old in self._hidden_spectra:
            self._hidden_spectra.discard(old)
            self._hidden_spectra.add(new)
        self._dirty = True
        self.aggiorna_vista()
        self._seleziona_nomi([new])

    def _sposta_spettri(self, names, direzione):
        """Riordina self.spectra (l'ordine è quello di lista, grafico ed export CSV). Con più
        spettri selezionati si spostano insieme, mantenendo il loro ordine relativo."""
        pannello = self._pannello_attivo()
        if pannello:
            messagebox.showwarning("Move", f"Chiudi prima il pannello {pannello} (Apply o Cancel).")
            return
        items = list(self.spectra)
        sel = set(names)
        if direzione == 'top':
            items = [n for n in items if n in sel] + [n for n in items if n not in sel]
        elif direzione == 'bottom':
            items = [n for n in items if n not in sel] + [n for n in items if n in sel]
        elif direzione == 'up':
            for i in range(1, len(items)):
                if items[i] in sel and items[i - 1] not in sel:
                    items[i - 1], items[i] = items[i], items[i - 1]
        else:
            for i in range(len(items) - 2, -1, -1):
                if items[i] in sel and items[i + 1] not in sel:
                    items[i + 1], items[i] = items[i], items[i + 1]
        if items == list(self.spectra):
            return
        self.spectra = {n: self.spectra[n] for n in items}
        self._dirty = True
        self.aggiorna_vista()
        self._seleziona_nomi(names)

    def _seleziona_nomi(self, names):
        """Riseleziona in lista gli spettri indicati (aggiorna_vista() azzera la selezione)."""
        self.file_listbox.selection_clear(0, tk.END)
        for i in range(self.file_listbox.size()):
            if self.file_listbox.get(i) in names:
                self.file_listbox.selection_set(i)

    def _nascondi_spettri(self, names):
        self._hidden_spectra.update(names)
        self.aggiorna_vista()

    def _mostra_spettri(self, names):
        self._hidden_spectra.difference_update(names)
        self.aggiorna_vista()

    def _copia_xy_clipboard(self, name):
        df = self.spectra[name]['df']
        testo = "\n".join(f"{x}\t{y}" for x, y in zip(df.index, df[name]))
        self.root.clipboard_clear()
        self.root.clipboard_append(testo)

    def _origin_headers(self, name):
        """Restituisce (x_long, x_unit, y_long, y_unit) secondo il tipo di spettro."""
        info = self.spectra[name]['info']
        tipo = info.get('Type', 'UV-Vis')
        if tipo == 'FTIR':
            y_long = info.get('Y Axis', 'Absorbance')
            y_unit = {'Transmittance': '%T', 'Transmittance %': '%T',
                      'Reflectance': '%R', 'Reflectance %': '%R'}.get(y_long, '')
            return 'Wavenumber', 'cm-1', y_long, y_unit
        if tipo == 'Raman':
            return 'Raman shift', 'cm-1', 'Intensity', 'A.U.'
        if tipo == 'Fluorescence':
            return 'Wavelength', 'nm', 'Intensity', 'A.U.'
        if tipo == 'Kinetics':
            unit = info.get('X Axis', 'Time (min)').partition('(')[2].rstrip(')')
            return 'Time', unit, info.get('Y Axis', 'Absorbance'), ''
        return 'Wavelength', 'nm', 'Absorbance', ''

    def _copia_origin(self, names):
        if isinstance(names, str):
            names = [names]

        # Allinea per indice: se la X è identica risulta una sola colonna condivisa,
        # altrimenti l'unione degli indici con celle vuote dove un dato manca
        merged = pd.concat([self.spectra[n]['df'] for n in names], axis=1).sort_index()

        # Intestazioni: X dal primo spettro, poi una Y per ogni spettro
        x_long, x_unit, _, _ = self._origin_headers(names[0])
        long_row = [x_long]
        unit_row = [x_unit]
        comm_row = ['']
        for n in names:
            _, _, y_long, y_unit = self._origin_headers(n)
            info = self.spectra[n]['info']
            # FTIR: usa 'Sample' (il 'Original File' interno è troncato in 8.3 DOS)
            if info.get('Type') == 'FTIR':
                comment = info.get('Sample') or n
            else:
                comment = info.get('File') or info.get('Original File') or n
            long_row.append(y_long)
            unit_row.append(y_unit)
            comm_row.append(comment)

        righe = ['\t'.join(long_row), '\t'.join(unit_row), '\t'.join(comm_row)]
        for idx, row in zip(merged.index, merged[names].to_numpy()):
            celle = [f"{v}" if pd.notna(v) else '' for v in row]
            righe.append(f"{idx}\t" + '\t'.join(celle))

        self.root.clipboard_clear()
        self.root.clipboard_append("\n".join(righe))

    # --- GESTIONE LISTA ---
    def _selezione_effettiva(self):
        """Selezione corrente; se nulla ma c'è un solo spettro, lo auto-seleziona."""
        sel = self.file_listbox.curselection()
        if not sel and self.file_listbox.size() == 1:
            self.file_listbox.selection_set(0)
            return (0,)
        return sel

    def _refuse_if_panel_open(self, title):
        """True (with a warning) while an operation panel is open. Two panels would share the graph and its
        mouse events, and applying one would redraw the plot under the other. Closing the open one here
        instead would silently discard unapplied work (e.g. the peaks of a deconvolution)."""
        panel = self._pannello_attivo()
        if panel:
            messagebox.showwarning(title, f"Close the {panel} panel first (Apply or Cancel).")
        return panel is not None

    def _pannello_attivo(self):
        """Restituisce il nome del pannello operativo aperto, o None."""
        if self._sc_name is not None:
            return "Scattering Correction"
        if self._sub_name_a is not None:
            return "Scaled Subtraction"
        if self._norm_names:
            return "Normalize"
        if self._bl_name is not None:
            return "Baseline (FTIR)"
        if self._ab_name is not None:
            return "Adaptive Baseline"
        if self._sm_name is not None:
            return "Smoothing"
        if self._dc_name is not None:
            return "Deconvolution"
        if self._tr_name is not None:
            return "Trim"
        if self._dv_name is not None:
            return "Derivative"
        if self._ss_names:
            return "Shift / Scale"
        if self._lb_name is not None:
            return "Linear Baseline"
        if self._ds_name is not None:
            return "Despike"
        if self._ft_name is not None:
            return "Curve Fit"
        return None

    def remove_selected(self):
        pannello = self._pannello_attivo()
        if pannello:
            messagebox.showwarning("Remove", f"Chiudi prima il pannello {pannello} (Apply o Cancel).")
            return
        selected = self.file_listbox.curselection()
        for i in reversed(selected):
            name = self.file_listbox.get(i)
            if name in self.spectra: del self.spectra[name]
            self._hidden_spectra.discard(name)
        self.aggiorna_vista()

    def clear_all(self):
        pannello = self._pannello_attivo()
        if pannello:
            messagebox.showwarning("Clear All", f"Chiudi prima il pannello {pannello} (Apply o Cancel).")
            return
        self.spectra = {}
        self._hidden_spectra = set()
        self._dirty = False
        self.aggiorna_vista()

    # --- MOSTRA/NASCONDI: escludono uno spettro dal grafico senza rimuoverlo ---
    def hide_selected(self):
        sel = self.file_listbox.curselection()
        if not sel:
            return
        for i in sel:
            self._hidden_spectra.add(self.file_listbox.get(i))
        self.aggiorna_vista(keep_zoom=True)

    def show_selected(self):
        sel = self.file_listbox.curselection()
        if not sel:
            return
        for i in sel:
            self._hidden_spectra.discard(self.file_listbox.get(i))
        self.aggiorna_vista(keep_zoom=True)

    def esporta_csv(self):
        if not self.spectra: return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialdir=self.current_dir,
                                            filetypes=[("CSV with metadata", "*.csv"), ("All Files", "*.*")])
        if path:
            try:
                write_spectra_csv(path, self.spectra)
            except OSError as err:
                messagebox.showerror("Error", f"Impossibile scrivere il file:\n{err}")
                return
            self._dirty = False

    def salva_sessione(self):
        """Salva l'intero stato degli spettri caricati (self.spectra) in un unico file
        pickle, così i risultati di operazioni in sequenza (smoothing, fit, trim, medie,
        ecc. - già 'cotti' nei DataFrame risultanti) si possono riprendere più avanti
        senza dover ripetere ogni passaggio. Include anche quali spettri erano nascosti.
        Eccezione: se il pannello aperto è la Deconvoluzione, il salvataggio è comunque
        permesso e porta con sé anche il fit non ancora applicato (picchi, range, forma,
        offset) così da poterlo riprendere esattamente dove l'hai lasciato - per tutti
        gli altri pannelli va prima chiuso con Apply o Cancel, perché il loro risultato
        (o le sue modifiche) esiste solo come DataFrame finale, non come stato riprendibile."""
        pannello = self._pannello_attivo()
        if pannello and self._dc_name is None:
            messagebox.showwarning("Save Session", f"Chiudi prima il pannello {pannello} (Apply o Cancel).")
            return
        if not self.spectra:
            messagebox.showwarning("Save Session", "Nessuno spettro caricato.")
            return
        path = filedialog.asksaveasfilename(
            initialdir=self.current_dir, defaultextension='.lsmsession',
            filetypes=[("Lab Spectrum Manager Session", "*.lsmsession"), ("All Files", "*.*")])
        if not path:
            return
        data = {
            'version': 2,
            'spectra': self.spectra,
            'hidden': list(self._hidden_spectra),
        }
        if self._dc_name is not None:
            data['pending_deconv'] = {
                'spectrum': self._dc_name,
                'peaks':    [dict(pk) for pk in self._dc_peaks],
                'range':    list(self._dc_range),
                'shape':    self._dc_shape.get(),
                'offset':   self._dc_offset,
                'fitted':   self._dc_fitted,
            }
        try:
            with open(path, 'wb') as f:
                pickle.dump(data, f)
        except Exception as e:
            traceback.print_exc()
            messagebox.showerror("Save Session", f"Salvataggio fallito:\n{e}")
            return
        self._dirty = False
        messagebox.showinfo("Save Session", f"Sessione salvata:\n{path}")

    def apri_sessione(self, path=None):
        """Carica una sessione salvata con Save Session, sostituendo tutto quanto
        attualmente caricato (spettri e stato mostra/nascondi)."""
        pannello = self._pannello_attivo()
        if pannello:
            messagebox.showwarning("Open Session", f"Chiudi prima il pannello {pannello} (Apply o Cancel).")
            return
        if self._dirty and not messagebox.askyesno(
                "Open Session",
                "You have unsaved calculated results (not exported or saved as a session). "
                "Discard and open session anyway?"):
            return
        path = path or filedialog.askopenfilename(
            initialdir=self.current_dir,
            filetypes=[("Lab Spectrum Manager Session", "*.lsmsession"), ("All Files", "*.*")])
        if not path:
            return
        try:
            with open(path, 'rb') as f:
                data = pickle.load(f)
            self.spectra = data['spectra']
            self._hidden_spectra = set(data.get('hidden', []))
            pending_deconv = data.get('pending_deconv')
        except Exception as e:
            traceback.print_exc()
            messagebox.showerror("Open Session", f"Apertura sessione fallita:\n{e}")
            return
        self.current_dir = os.path.dirname(path)
        self._dirty = False
        self.aggiorna_vista()
        if pending_deconv is not None:
            self.apri_deconvoluzione(restore=pending_deconv)

    def on_exit(self):
        """Chiude l'app, avvisando se ci sono risultati calcolati (scattering, fit,
        medie, trim, ...) non ancora esportati con 'Export CSV' o salvati con 'Save Session'."""
        if self._dirty and not messagebox.askyesno(
                "Exit",
                "You have unsaved calculated results (not exported or saved as a session). Exit anyway?"):
            return
        self.root.destroy()

    def _pulisci_cursore(self):
        """Rimuove l'overlay interattivo del cursore (linea verticale + testo) dagli
        assi, così non finisce incollato nella figura salvata/passata all'editor."""
        if self.v_line is not None:
            self.v_line.remove()
            self.v_line = None
        if self.v_text is not None:
            self.v_text.remove()
            self.v_text = None

    def salva_figura_pickle(self):
        """Salva la figura matplotlib corrente come pickle: riapribile con
        plot_editor.pyw come oggetto Figure/Axes live (non un raster congelato)."""
        if not self.spectra:
            messagebox.showwarning("Save Figure", "Nessuno spettro caricato.")
            return
        self._pulisci_cursore()   # rimuove l'overlay del cursore prima di copiare
        if psk is not None:       # copy at the Origin 'single' 4:3 preset, not the panel-stretched live figure
            psk.save_pickle_dialog(self.fig, self.root, initialdir=self.current_dir, unpin=False)
            return
        path = filedialog.asksaveasfilename(
            initialdir=self.current_dir, defaultextension='.fig.pickle',
            filetypes=[("Matplotlib Figure (pickle)", "*.pickle *.pkl"), ("All Files", "*.*")])
        if not path:
            return
        try:
            with open(path, 'wb') as f:
                pickle.dump(pickle.loads(pickle.dumps(self.fig)), f)
        except Exception as e:
            traceback.print_exc()
            messagebox.showerror("Save Figure", f"Salvataggio fallito:\n{e}")
            return
        messagebox.showinfo("Save Figure", f"Figura salvata (non ristilizzata: PlotStyleKit non è in uso):\n{path}")

    def apri_editor_figura(self):
        """Apre il Plot Editor direttamente sulla figura corrente, in una nuova finestra, su una copia
        indipendente (così può salvarla/esportarla senza interferire con la vista live)."""
        if not self.spectra:
            messagebox.showwarning("Edit Figure", "Nessuno spettro caricato.")
            return
        if not self._need_plotstylekit("Edit Figure"):
            return
        self._pulisci_cursore()   # rimuove l'overlay del cursore prima di copiare
        psk.edit_dialog(self.fig, self.root, title="figura corrente", unpin=False)

    # ---- PlotStyleKit: the Origin look and the figure editor (a fallback without it for each) ----
    def _adopt_plotstylekit(self, mod):
        """Start a PlotStyleKit that was just located (at start-up or from File > PlotStyleKit...)."""
        global psk, PSK_PROBLEM
        try:
            mod.setup()
        except Exception as e:
            messagebox.showwarning("PlotStyleKit", f"PlotStyleKit failed to start:\n{e}", parent=self.root)
            return False
        psk, PSK_PROBLEM = mod, None
        self.aggiorna_vista()
        messagebox.showinfo("PlotStyleKit", f"PlotStyleKit {mod.VERSION} is in use:\n{os.path.dirname(mod.__file__)}",
                            parent=self.root)
        return True

    def _offer_plotstylekit(self, problem):
        """The warning that asks for the folder of PlotStyleKit, with a Cancel for going without it."""
        mod = _ask_plotstylekit_folder(self.root, problem)
        if mod is not None:
            self._adopt_plotstylekit(mod)

    def plotstylekit_dialog(self):
        """File > PlotStyleKit...: locate it (when it is not in use) or pick another copy (when it is)."""
        if psk is None:
            _psk_save(declined=False)
            self._offer_plotstylekit(PSK_PROBLEM or "PlotStyleKit is not in use")
            return
        folder = filedialog.askdirectory(parent=self.root, title="Folder of PlotStyleKit (now in use: "
                                         f"{os.path.dirname(psk.__file__)})")
        if not folder:
            return
        mod, why = _psk_try(folder, PSK_MIN_API)
        if mod is None:
            messagebox.showwarning("PlotStyleKit", why + ".", parent=self.root)
            return
        _psk_save(path=folder, declined=False)
        self._adopt_plotstylekit(mod)

    def _need_plotstylekit(self, what):
        """For what only PlotStyleKit does (the figure editor): offer to find it. True if it is in use afterwards."""
        if psk is None and messagebox.askyesno(
                what, f"{what} belongs to PlotStyleKit, which is not in use.\n\nLocate PlotStyleKit now?",
                parent=self.root):
            self.plotstylekit_dialog()
        return psk is not None

    # ---- Help > Program guide ---------------------------------------------------------------------------------------
    def open_help(self):
        """The guide window; a second request brings the open one to the front."""
        if self._help_win is None or not self._help_win.winfo_exists():
            self._help_win = HelpWindow(self.root)
        self._help_win.deiconify()
        self._help_win.lift()
        self._help_win.focus_set()
        return self._help_win

    # ---- Help > Check for updates ----------------------------------------------------------------------------------
    def check_for_updates(self):
        """Ask GitHub for the latest version (in a thread, so the window does not freeze) and show the result."""
        import threading

        def work():
            try:
                out, err = fetch_latest_release(), None
            except Exception as e:                     # no network, rate limit, proxy...: reported, never raised
                out, err = None, e
            try:
                self.root.after(0, lambda: self._update_result(out, err))
            except RuntimeError:                       # the window was closed meanwhile
                pass

        self.root.config(cursor="watch")
        threading.Thread(target=work, daemon=True).start()

    def _update_result(self, rel, err):
        """Show what the check found: an error, 'up to date', or the new version with its notes and the buttons."""
        self.root.config(cursor="")
        if err is not None:
            messagebox.showwarning("Check for updates", f"GitHub could not be queried:\n{err}", parent=self.root)
            return
        if rel is None:
            messagebox.showinfo("Check for updates", f"No published version was found for {GITHUB_REPO}.", parent=self.root)
            return
        if parse_version(rel["tag"]) <= parse_version(__version__):
            messagebox.showinfo("Check for updates", f"LabSpectrumManager {__version__} is up to date "
                                f"(latest published version: {rel['tag']}).", parent=self.root)
            return
        win = tk.Toplevel(self.root)
        win.title("Update available")
        win.transient(self.root)
        tk.Label(win, text=f"Version {rel['tag']} is available (this is {__version__}).",
                 font=('Segoe UI', 10, 'bold')).pack(anchor='w', padx=12, pady=(12, 4))
        notes = scrolledtext.ScrolledText(win, width=70, height=12, wrap=tk.WORD)
        notes.insert('1.0', rel['notes'].strip() or "No release notes.")
        notes.config(state=tk.DISABLED)
        notes.pack(padx=12, pady=4)
        tk.Label(win, text="Download saves the new file in the chosen folder (the program's own folder is proposed); "
                 "the running program is not replaced. Close it and start the new file when ready.",
                 wraplength=520, justify='left',
                 fg='#555555').pack(anchor='w', padx=12, pady=(0, 4))
        row = tk.Frame(win)
        row.pack(pady=(4, 12))
        win._update_rel = rel                            # test handle
        tk.Button(row, text="Download...", command=lambda: self._update_download(rel['tag'], win)).pack(side=tk.LEFT, padx=4)
        tk.Button(row, text="Open on GitHub", command=lambda: self._open_url(rel['url'])).pack(side=tk.LEFT, padx=4)
        tk.Button(row, text="Close", command=win.destroy).pack(side=tk.LEFT, padx=4)

    def _open_url(self, url):
        import webbrowser
        webbrowser.open(url)

    def _update_download(self, tag, win):
        """Choose a folder and save the new program file there; the running file is never touched."""
        folder = filedialog.askdirectory(parent=win, title="Folder for the new version",
                                         initialdir=os.path.dirname(os.path.abspath(__file__)))
        if not folder:
            return
        try:
            win.config(cursor="watch")
            win.update_idletasks()
            path = download_release(tag, folder)
        except Exception as e:
            messagebox.showwarning("Download", f"The new version could not be downloaded:\n{e}", parent=win)
            return
        finally:
            win.config(cursor="")
        messagebox.showinfo("Download", f"Saved as:\n{path}\n\nThe running program was not changed. Close it and start "
                            "the new file to use it.",
                            parent=win)


if __name__ == "__main__":
    root = TkinterDnD.Tk() if HAS_DND else tk.Tk()
    app = LabSpectrumManager(root)
    root.mainloop()

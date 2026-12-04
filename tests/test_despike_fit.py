"""Despike and curve fit: pure functions on synthetic traces, then both panels in a real (off screen) window.

    python -m unittest tests.test_despike_fit -v
"""
import importlib.util
import os
import tempfile
import tkinter as tk
import unittest
from unittest import mock

import numpy as np
from matplotlib.backend_bases import MouseButton, MouseEvent

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("lsm_fit", os.path.join(HERE, "..", "LabSpectrumManager.pyw"))
lsm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lsm)

try:
    import scipy  # noqa: F401
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False

RNG = np.random.default_rng(1)


class TestDespike(unittest.TestCase):
    def setUp(self):
        self.x = np.linspace(0, 100, 1001)
        self.clean = 1 + 0.01 * self.x + RNG.normal(0, 0.001, self.x.size)
        self.y = self.clean.copy()
        self.y[[100, 500, 501, 502, 800]] += [1.0, -0.8, -0.9, -0.7, 0.5]

    def test_spikes_are_found_and_interpolated(self):
        x, y, flagged = lsm.despike(self.x, self.y)
        self.assertTrue(flagged[[100, 500, 501, 502, 800]].all())
        self.assertLess(flagged.sum(), 15)
        self.assertLess(np.abs(y - self.clean).max(), 0.01)
        self.assertEqual(len(x), len(self.x))

    def test_only_the_interval_is_treated_and_points_can_be_removed(self):
        x, y, flagged = lsm.despike(self.x, self.y, lo=40, hi=60, remove=True)
        self.assertTrue(flagged[[500, 501, 502]].all())
        self.assertFalse(flagged[100] or flagged[800])
        self.assertEqual(len(x), len(self.x) - flagged.sum())

    def test_whole_interval(self):
        _, y, flagged = lsm.despike(self.x, self.y, lo=45, hi=55, whole_range=True)
        self.assertEqual(flagged.sum(), 101)
        self.assertLess(np.abs(y[450:551] - self.clean[450:551]).max(), 0.01)
        with self.assertRaises(ValueError):
            lsm.despike(self.x, self.y, whole_range=True)

    def test_a_quantised_flat_trace_is_left_alone(self):
        y = np.zeros(200)
        y[::17] = 0.0001
        self.assertFalse(lsm.despike(np.arange(200), y)[2].any())


class TestFitModels(unittest.TestCase):
    def check(self, name, x, truth, formula, rel=0.05, noise=0.0005):
        y = formula(x) + RNG.normal(0, noise, x.size)
        result = lsm.fit_model(name, x, y)
        got = {n: v for n, v, _ in result['params']}
        for key, value in truth.items():
            self.assertAlmostEqual(got[key], value, delta=abs(value) * rel + 1e-9, msg=f"{name} {key} {got}")
        self.assertLess(result['rms'], 3 * noise + 1e-9)
        self.assertEqual(result['at_limit'], [])
        return result

    def test_linear_models(self):
        x = np.linspace(1, 10, 200)
        self.check('Linear', x, {'a': 2, 'b': -0.5}, lambda x: 2 - 0.5 * x)
        self.check('Polynomial, 2nd degree', x, {'a': 1, 'b': 2, 'c': 0.3}, lambda x: 1 + 2 * x + 0.3 * x ** 2)
        self.check('Polynomial, 3rd degree', x, {'d': 0.05}, lambda x: 1 + x + 0.1 * x ** 2 + 0.05 * x ** 3)

    @unittest.skipUnless(HAS_SCIPY, 'scipy not installed')
    def test_kinetic_models(self):
        x = np.linspace(5, 105, 2000)
        t = x - 5
        r = self.check('Exponential', x, {'y0': -0.15, 'A': 0.1, 'tau': 30},
                       lambda x: -0.15 + 0.1 * np.exp(-t / 30))
        self.assertEqual(r['x0'], 5)
        self.assertAlmostEqual(r['curve']([5])[0], -0.05, delta=0.001)
        self.check('Exponential + linear drift', x, {'tau': 8, 'm': -0.001},
                   lambda x: 0.2 + 0.1 * np.exp(-t / 8) - 0.001 * t)
        self.check('Double exponential', x, {'tau1': 3, 'tau2': 40, 'A1': 0.2, 'A2': 0.1},
                   lambda x: 0.1 + 0.2 * np.exp(-t / 3) + 0.1 * np.exp(-t / 40))
        self.check('Stretched exponential', x, {'tau': 20, 'beta': 0.6},
                   lambda x: 0.1 + 0.5 * np.exp(-(t / 20) ** 0.6))
        self.check('Second order', x, {'y0': 0.1, 'A': 0.5, 'tau': 12}, lambda x: 0.1 + 0.5 / (1 + t / 12))

    @unittest.skipUnless(HAS_SCIPY, 'scipy not installed')
    def test_peak_and_shape_models(self):
        x = np.linspace(400, 600, 400)
        self.check('Gaussian + offset', x, {'xc': 480, 'w': 15, 'A': 0.8},
                   lambda x: 0.1 + 0.8 * np.exp(-0.5 * ((x - 480) / 15) ** 2))
        self.check('Lorentzian + offset', x, {'xc': 530, 'w': 10}, lambda x: 0.1 + 0.8 / (1 + ((x - 530) / 10) ** 2))
        self.check('Sigmoid (logistic)', x, {'xc': 500, 'w': 12, 'A': 1}, lambda x: 0.2 + 1 / (1 + np.exp(-(x - 500) / 12)))
        self.check('Power law', x, {'a': 3, 'b': -2.5}, lambda x: 3 * x ** -2.5, noise=1e-10)

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            lsm.fit_model('Linear', [1, 2], [1, 2])
        with self.assertRaises(ValueError):
            lsm.fit_model('Power law', np.arange(10), np.arange(10))


class TestPanels(unittest.TestCase):
    def setUp(self):
        try:
            self.root = lsm.TkinterDnD.Tk() if lsm.HAS_DND else tk.Tk()
        except tk.TclError as e:
            raise unittest.SkipTest("Tk not available: %s" % e)
        self.addCleanup(self.root.destroy)
        self.root.geometry("1500x800+3000+3000")          # mapped but off screen
        patcher = mock.patch.object(lsm.messagebox, "showwarning")
        self.warning = patcher.start()
        self.addCleanup(patcher.stop)
        self.app = lsm.LabSpectrumManager(self.root)
        self.addCleanup(lsm.plt.close, self.app.fig)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "k.csv")
        with open(path, "w") as f:
            f.write("Wavelength [nm],k\n")
            for i in range(300):
                f.write(f"{i},{0.1 + 0.5 * np.exp(-i / 60) + (0.4 if i == 150 else 0):.4f}\n")
        self.app.processa_file(path)
        self.app.aggiorna_vista()
        self.root.update()

    def drag(self, start, end):
        (y0, y1) = self.app.ax.get_ylim()
        # pixels fixed before the drag (a pan moves the axes under the mouse); a diagonal path, so that the zoom
        # tool gets a box; the pressed button is reported on motion, otherwise matplotlib cancels the zoom
        points = [self.app.ax.transData.transform((x, y0 + f * (y1 - y0))) for x, f in ((start, 0.3), (end, 0.7))]
        for name, (px, py) in (('button_press_event', points[0]), ('motion_notify_event', points[1]),
                               ('button_release_event', points[1])):
            extra = {'buttons': {MouseButton.LEFT}} if name == 'motion_notify_event' else {'button': MouseButton.LEFT}
            self.app.canvas.callbacks.process(name, MouseEvent(name, self.app.canvas, px, py, **extra))

    def test_despike_panel(self):
        self.app.open_despike()
        self.root.update()
        self.drag(0, 100)                                   # left cursor
        self.assertAlmostEqual(self.app._ds_range.limits()[0], 100, delta=1)
        self.app._ds_apply()
        out = self.app.spectra['k_despike']
        self.assertLess(out['df'].loc[150.0, 'k_despike'], 0.2)
        self.assertEqual(out['info']['Despike Points'], '1 interpolated')
        self.assertIsNone(self.app._pannello_attivo())

    @unittest.skipUnless(HAS_SCIPY, 'scipy not installed')
    def test_a_fit_is_shown_resumed_and_rewritten(self):
        app = self.app
        app.open_curve_fit()
        app._ft_range.set(0, 140)
        app._ft_model.set('Second order')
        app._ft_run()
        app._ft_keep_res.set(True)
        app._ft_apply()
        self.assertEqual(list(app.spectra), ['k', 'k_fit', 'k_res'])
        # the new fit is selected and the panel shows function and parameters
        shown = app.param_box.get('1.0', 'end')
        self.assertIn('y = y0 + A/(1 + t/tau)', shown)
        self.assertIn('FITTED CURVE: k_fit', shown)
        self.assertNotIn('Sample', shown)
        self.assertEqual([ln.get_linestyle() for ln in app.ax.lines if ln.get_label() == 'k_fit'], ['--'])
        # a click on the measured trace shows the ordinary metadata again
        app._select_only('k')
        self.assertIn('Sample', app.param_box.get('1.0', 'end'))
        # a click on the curve in the graph selects it (a point where only the fit is on top)
        line = next(ln for ln in app.ax.lines if ln.get_label() == 'k_fit')
        px, py = app.ax.transData.transform((line.get_xdata()[70], line.get_ydata()[70]))
        app.canvas.callbacks.process('button_press_event', MouseEvent('button_press_event', app.canvas, px, py,
                                                                      button=MouseButton.LEFT))
        self.assertEqual(app._clicked_fit(), 'k_fit')
        # resume: same trace, model and interval; Apply rewrites the same entries
        app._ft_model.set('Linear')
        app.open_curve_fit()
        self.assertEqual((app._ft_name, app._ft_editing, app._ft_model.get()), ('k', 'k_fit', 'Second order'))
        self.assertEqual(app._ft_range.limits(), (0, 140))
        app._ft_range.set(0, 120)
        app._ft_model.set('Exponential')
        app._ft_run()
        app._ft_apply()
        self.assertEqual(list(app.spectra), ['k', 'k_fit', 'k_res'])
        self.assertEqual(app.spectra['k_fit']['fit']['model'], 'Exponential')
        self.assertEqual(app.spectra['k_res']['df'].index.max(), 120)
        # from the source trace the last fit is the starting point and Apply adds one
        app._select_only('k')
        app._ft_model.set('Linear')
        app.open_curve_fit()
        self.assertEqual((app._ft_editing, app._ft_model.get(), app._ft_range.limits()), (None, 'Exponential', (0, 120)))
        app._ft_apply()
        self.assertIn('k_fit_2', app.spectra)
        # resume and keep the old one
        app.open_curve_fit('k_fit')
        app._ft_apply(as_new=True)
        self.assertIn('k_fit_3', app.spectra)
        # a fit is not despiked; renaming the source keeps the link
        app.open_despike()
        self.assertIsNone(app._pannello_attivo())
        with mock.patch.object(app, '_chiedi_nome', return_value='run'):
            app._rinomina_spettro('k')
        self.assertEqual(app.spectra['k_fit']['fit']['source'], 'run')

    def zoom_to(self, x0, x1):
        self.app.toolbar.push_current()
        self.app.ax.set_xlim(x0, x1)
        self.app.toolbar.push_current()

    def test_zoom_is_kept_and_cursors_move_with_zoom_or_pan_active(self):
        for tool in ('zoom', 'pan'):
            with self.subTest(tool=tool):
                self.app.aggiorna_vista()
                self.app.toolbar.update()
                self.app.file_listbox.selection_set(0)
                self.zoom_to(100, 200)
                getattr(self.app.toolbar, tool)()               # the tool stays active
                self.app.open_despike()
                self.root.update()
                self.assertEqual(tuple(self.app.ax.get_xlim()), (100, 200))
                self.assertEqual(self.app._ds_range.limits(), (110, 190))
                self.drag(110, 130)
                self.assertAlmostEqual(self.app._ds_range.limits()[0], 130, delta=1)
                self.assertEqual(tuple(self.app.ax.get_xlim()), (100, 200))
                self.assertIsNone(self.app.toolbar._zoom_info)
                self.assertIsNone(self.app.toolbar._pan_info)
                before = self.app.ax.get_xlim()
                self.drag(150, 175)                             # away from the lines: the tool works
                self.assertEqual(self.app._ds_range.limits()[1], 190)
                if tool == 'zoom':
                    self.assertAlmostEqual(self.app.ax.get_xlim()[0], 150, delta=1)
                else:
                    self.assertNotEqual(tuple(self.app.ax.get_xlim()), tuple(before))
                kept = tuple(self.app.ax.get_xlim())
                self.app._ds_apply()
                self.assertEqual(tuple(self.app.ax.get_xlim()), kept)
                self.app.toolbar.home()
                self.assertLess(self.app.ax.get_xlim()[0], 50)
                getattr(self.app.toolbar, tool)()

    @unittest.skipUnless(HAS_SCIPY, 'scipy not installed')
    def test_fit_panel_uses_the_cursors(self):
        self.app.open_curve_fit()
        self.root.update()
        self.drag(299, 140)                                 # right cursor: the spike stays outside
        self.assertAlmostEqual(self.app._ft_range.limits()[1], 140, delta=1)
        params = {n: v for n, v, _ in self.app._ft_result['params']}
        self.assertAlmostEqual(params['tau'], 60, delta=1)
        self.app._ft_keep_res.set(True)
        self.app._ft_apply()
        self.assertIn('Fit tau', self.app.spectra['k_fit']['info'])
        self.assertLessEqual(self.app.spectra['k_res']['df'].index.max(), 141)
        self.warning.assert_not_called()


if __name__ == "__main__":
    unittest.main()

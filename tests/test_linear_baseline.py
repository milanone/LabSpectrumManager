"""Linear baseline: the line itself, and the panel driven with mouse events on a synthetic spectrum.

    python -m unittest discover -s tests -v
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
spec = importlib.util.spec_from_file_location("lsm_linbase", os.path.join(HERE, "..", "LabSpectrumManager.pyw"))
lsm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lsm)


class TestLine(unittest.TestCase):
    def test_line_is_extrapolated_beyond_the_two_points(self):
        x = np.array([0.0, 1.0, 2.0, 3.0, 4.0])
        line, slope, intercept = lsm.linear_baseline(x, (1.0, 3.0), (3.0, 7.0))
        np.testing.assert_allclose(line, 2 * x + 1)
        self.assertEqual((slope, intercept), (2.0, 1.0))
        np.testing.assert_allclose(lsm.linear_baseline(x, (3.0, 7.0), (1.0, 3.0))[0], line)

    def test_same_x_is_refused(self):
        with self.assertRaises(ValueError):
            lsm.linear_baseline([0, 1], (1.0, 0.0), (1.0, 2.0))


class TestPanel(unittest.TestCase):
    def setUp(self):
        try:
            self.root = lsm.TkinterDnD.Tk() if lsm.HAS_DND else tk.Tk()
        except tk.TclError as e:
            raise unittest.SkipTest("Tk not available: %s" % e)
        self.addCleanup(self.root.destroy)
        self.root.geometry("1500x800+3000+3000")          # mapped but off screen
        with mock.patch.object(lsm.messagebox, "showwarning"), mock.patch.object(lsm.messagebox, "askokcancel"):
            self.app = lsm.LabSpectrumManager(self.root)
        self.addCleanup(lsm.plt.close, self.app.fig)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "s.csv")
        # a band at 300 nm on a linear drift 0.001*x - 0.1
        self.x = np.arange(250, 401, dtype=float)
        self.band = np.exp(-((self.x - 300) / 8) ** 2)
        self.y = self.band + 0.001 * self.x - 0.1
        with open(path, "w") as f:
            f.write("Wavelength [nm],S\n" + "".join(f"{a:.0f},{b:.6f}\n" for a, b in zip(self.x, self.y)))
        self.app.processa_file(path)
        self.app.aggiorna_vista()
        self.root.update()
        self.app.open_linear_baseline()
        self.root.update()

    def mouse(self, name, xdata, ydata):
        px, py = self.app.ax.transData.transform((xdata, ydata))
        button = None if name == 'motion_notify_event' else MouseButton.LEFT
        event = MouseEvent(name, self.app.canvas, px, py, button=button)
        self.app.canvas.callbacks.process(name, event)

    def drag(self, start, end):
        self.mouse('button_press_event', *start)
        self.mouse('motion_notify_event', *end)
        self.mouse('button_release_event', *end)

    def test_drawn_line_is_subtracted_and_the_original_is_kept(self):
        original = self.app.spectra['S']['df']['S'].to_numpy().copy()
        self.drag((260, 0.16), (380, 0.28))                # a new line, away from the initial ends
        (x1, y1), (x2, y2) = self.app._lb_pts
        self.assertEqual((x1, x2), (260.0, 380.0))         # x snapped to data points
        self.assertAlmostEqual(y1, 0.16, delta=0.01)       # y free, where the mouse was
        self.drag((x1, y1), (270, 0.17))                   # drag one end
        self.assertEqual(self.app._lb_pts[0][0], 270.0)
        self.assertEqual(self.app._lb_pts[1], [x2, y2])
        line, slope, _ = lsm.linear_baseline(self.x, *self.app._lb_pts)
        self.app._lb_apply()
        result = self.app.spectra['S_linbl']
        np.testing.assert_allclose(result['df']['S_linbl'].to_numpy(), original - line, atol=1e-5)
        np.testing.assert_array_equal(self.app.spectra['S']['df']['S'].to_numpy(), original)
        self.assertEqual(result['info']['Derived from'], 'S')
        self.assertEqual(result['info']['Linear Baseline Slope'], f"{slope:.8g}")
        self.assertIn("X = 270,", result['info']['Linear Baseline Point 1'])
        self.assertTrue(self.app._dirty)
        self.assertIsNone(self.app._pannello_attivo())

    def test_typed_values(self):
        entries = self.app._lb_entries
        for entry, text in zip(entries, ('260,2', '0.16', '380', '0.28')):    # comma accepted, x snapped
            entry.delete(0, 'end')
            entry.insert(0, text)
        self.app._lb_apply()                                                  # without Enter
        result = self.app.spectra['S_linbl']['df']['S_linbl'].to_numpy()
        np.testing.assert_allclose(result, self.band, atol=1e-3)    # the CSV reader rounds Y

    def test_invalid_values_and_plain_click_change_nothing(self):
        before = [list(p) for p in self.app._lb_pts]
        self.app._lb_entries[0].delete(0, 'end')
        self.app._lb_entries[0].insert(0, "abc")
        self.app._lb_entry_commit()
        self.assertEqual(self.app._lb_pts, before)
        self.mouse('button_press_event', 320, 0.5)
        self.mouse('button_release_event', 320, 0.5)
        self.assertEqual(self.app._lb_pts, before)

    def test_zoom_is_kept_and_an_active_zoom_tool_does_not_draw(self):
        before = [list(p) for p in self.app._lb_pts]
        self.app.toolbar.zoom()
        self.drag((280, 0.5), (340, 0.6))
        self.assertEqual(self.app._lb_pts, before)
        self.app.toolbar.zoom()
        self.app.ax.set_xlim(270, 330)
        self.app.ax.set_ylim(0.0, 0.5)
        self.drag((280, 0.18), (320, 0.22))
        self.assertEqual([p[0] for p in self.app._lb_pts], [280.0, 320.0])
        self.assertEqual(tuple(self.app.ax.get_xlim()), (270, 330))
        self.assertEqual(tuple(self.app.ax.get_ylim()), (0.0, 0.5))

    def test_cancel_adds_nothing(self):
        self.app._lb_cancel()
        self.assertEqual(list(self.app.spectra), ['S'])
        self.assertFalse(self.app._dirty)
        self.assertEqual(self.app._lb_cids, [])


if __name__ == "__main__":
    unittest.main()

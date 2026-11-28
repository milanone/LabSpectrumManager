"""Opening Scaled Subtraction: no error from the early trace on k, and the preview matches k = 1.

    python -m unittest discover -s tests -v
"""
import importlib.util
import os
import tempfile
import tkinter as tk
import unittest
from unittest import mock

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("lsm_sub", os.path.join(HERE, "..", "LabSpectrumManager.pyw"))
lsm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lsm)


class TestOpening(unittest.TestCase):
    def setUp(self):
        try:
            self.root = lsm.TkinterDnD.Tk() if lsm.HAS_DND else tk.Tk()
        except tk.TclError as e:
            raise unittest.SkipTest("Tk not available: %s" % e)
        self.addCleanup(self.root.destroy)
        self.root.geometry("1500x800+3000+3000")          # mapped but off screen
        self.errors = []                                  # exceptions inside Tk callbacks are only printed
        self.root.report_callback_exception = lambda *exc: self.errors.append(exc[1])
        with mock.patch.object(lsm.messagebox, "showwarning"), mock.patch.object(lsm.messagebox, "askokcancel"):
            self.app = lsm.LabSpectrumManager(self.root)
        self.addCleanup(lsm.plt.close, self.app.fig)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, level in (("a", 0.9), ("b", 0.2)):
            path = os.path.join(tmp.name, name + ".csv")
            with open(path, "w") as f:
                f.write(f"Wavelength [nm],{name}\n" + "".join(f"{w},{level}\n" for w in range(250, 300)))
            self.app.processa_file(path)
        self.app.aggiorna_vista()
        self.root.update()

    def open(self):
        self.app.file_listbox.selection_set(0, 1)
        self.app.apri_sottrazione_scalata()
        self.root.update()

    def test_reopening_after_another_k(self):
        self.open()
        self.app._var_k.set(0.5)
        self.root.update()
        self.app._sub_annulla()
        self.open()
        self.assertEqual(self.errors, [])
        self.assertEqual(self.app._var_k.get(), 1.0)
        self.assertIn("1.000", self.app._sub_formula.cget("text"))
        np.testing.assert_allclose(self.app._sub_lines['res'].get_ydata(), 0.7)


if __name__ == "__main__":
    unittest.main()

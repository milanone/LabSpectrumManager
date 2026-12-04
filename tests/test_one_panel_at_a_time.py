"""Only one operation panel can be open: every tool refuses to open over another one.

    python -m unittest discover -s tests -v
"""
import importlib.util
import os
import tempfile
import tkinter as tk
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("lsm_panels", os.path.join(HERE, "..", "LabSpectrumManager.pyw"))
lsm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lsm)

# opener, cancel method, spectra to select
TOOLS = [
    ("apri_correzione_scattering", "_sc_annulla", 1),
    ("apri_sottrazione_scalata", "_sub_annulla", 2),
    ("apri_normalizzazione", "_norm_annulla", 1),
    ("apri_baseline", "_bl_annulla", 1),
    ("apri_baseline_adattiva", "_ab_annulla", 1),
    ("apri_smoothing", "_sm_annulla", 1),
    ("apri_deconvoluzione", "_dc_annulla", 1),
    ("apri_trim", "_tr_annulla", 1),
    ("apri_derivata", "_dv_annulla", 1),
    ("apri_shift_scale", "_ss_annulla", 1),
    ("open_linear_baseline", "_lb_cancel", 1),
    ("open_despike", "_ds_cancel", 1),
    ("open_curve_fit", "_ft_cancel", 1),
]


class TestOnePanelAtATime(unittest.TestCase):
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
        for name in ("a", "b"):
            path = os.path.join(tmp.name, name + ".csv")
            with open(path, "w") as f:
                f.write(f"Wavelength [nm],{name}\n" + "".join(f"{w},{0.1 + w / 1000:.4f}\n" for w in range(250, 400)))
            self.app.processa_file(path)
        self.app.spectra["a"]["info"]["Type"] = "UV-Vis"
        self.app.aggiorna_vista()
        self.root.update()

    def open(self, opener, how_many):
        # "Baseline (FTIR)" only takes FTIR spectra
        self.app.spectra["a"]["info"]["Type"] = "FTIR" if opener == "apri_baseline" else "UV-Vis"
        self.app.file_listbox.selection_clear(0, "end")
        self.app.file_listbox.selection_set(0, how_many - 1)
        getattr(self.app, opener)()

    def test_every_tool_opens_alone_and_blocks_every_other_one(self):
        for opener, cancel, how_many in TOOLS:
            with self.subTest(open=opener):
                self.warning.reset_mock()
                self.open(opener, how_many)
                panel = self.app._pannello_attivo()
                self.assertIsNotNone(panel)
                self.warning.assert_not_called()
                for other, _, n in TOOLS:                  # including the same tool again
                    self.warning.reset_mock()
                    self.app.file_listbox.selection_clear(0, "end")
                    self.app.file_listbox.selection_set(0, n - 1)
                    getattr(self.app, other)()
                    self.assertEqual(self.app._pannello_attivo(), panel, other)
                    self.assertIn(f"Close the {panel} panel first", self.warning.call_args[0][1], other)
                getattr(self.app, cancel)()
                self.assertIsNone(self.app._pannello_attivo())


if __name__ == "__main__":
    unittest.main()

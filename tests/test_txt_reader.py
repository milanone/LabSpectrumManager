"""Text tables of numbers (.txt): the PhotochemCAD form and the other usual separators.

    python -m unittest discover -s tests -v
"""
import importlib.util
import os
import tempfile
import unittest
from unittest import mock

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("lsm_txt", os.path.join(HERE, "..", "LabSpectrumManager.pyw"))
lsm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lsm)

# a PhotochemCAD spectrum the author uses, kept outside the repository
REAL = os.path.join(os.path.expanduser("~"), "OneDrive - CNR", "Ricerca Lecce", "Uovo astaxantina", "20261201 uovo",
                    "luteina standard", "CAR005a-2_betacarotene_acetone_PhotochemCAD.txt")


class TestReader(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        # the reader needs no window: only the dictionary of spectra and the helper methods
        self.app = lsm.LabSpectrumManager.__new__(lsm.LabSpectrumManager)
        self.app.spectra = {}

    def read(self, text, name="t.txt", encoding="utf-8"):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w", encoding=encoding, newline="") as f:
            f.write(text)
        with mock.patch.object(lsm.messagebox, "showerror") as err:
            self.app.processa_file(path)
        return err

    def test_photochemcad_form(self):
        text = "Wavelength (nm)\tBeta-carotene (acetone)\n325.00\t0.086322\n325.50\t0.085725\n326.00\t0.085128\n"
        self.assertFalse(self.read(text).called)
        s = self.app.spectra["Beta-carotene (acetone)"]
        self.assertEqual(s["info"]["Type"], "UV-Vis")
        self.assertEqual(s["info"]["File"], "t.txt")
        np.testing.assert_allclose(s["df"].index.to_numpy(), [325.0, 325.5, 326.0])
        np.testing.assert_allclose(s["df"].iloc[:, 0].to_numpy(), [0.086322, 0.085725, 0.085128], rtol=1e-3)

    def test_several_columns_semicolons_and_decimal_comma(self):
        self.read("Wavenumber (cm-1);First;Second\n4000,0;0,5;1,5\n3999,0;0,6;1,6\n3998,0;0,7;1,7\n")
        self.assertEqual(sorted(self.app.spectra), ["First", "Second"])
        self.assertEqual(self.app.spectra["First"]["info"]["Type"], "FTIR")
        np.testing.assert_allclose(self.app.spectra["Second"]["df"].iloc[:, 0].to_numpy(), [1.5, 1.6, 1.7])
        np.testing.assert_allclose(self.app.spectra["Second"]["df"].index.to_numpy(), [4000.0, 3999.0, 3998.0])

    def test_no_header_comments_spaces_and_a_footer(self):
        self.read("# exported by something\n# second comment\n300 0.1\n310 0.2\n320 0.3\nend of file\n", "plain.txt")
        s = self.app.spectra["plain"]                                  # named after the file, no header names it
        self.assertEqual(s["info"]["Type"], "UV-Vis")
        self.assertEqual(len(s["df"]), 3)

    def test_type_from_the_header_and_from_the_size_of_x(self):
        self.read("Raman shift (cm-1)\tSignal\n100\t1\n200\t2\n", "r.txt")
        self.assertEqual(self.app.spectra["Signal"]["info"]["Type"], "Raman")
        self.read("X\tBig\n500\t1\n3000\t2\n", "big.txt")
        self.assertEqual(self.app.spectra["Big"]["info"]["Type"], "FTIR")
        self.read("X\tSmall\n250\t1\n300\t2\n", "small.txt")
        self.assertEqual(self.app.spectra["Small"]["info"]["Type"], "UV-Vis")

    def test_two_files_with_the_same_column_name_do_not_replace_each_other(self):
        text = "Wavelength (nm)\tSample\n300\t1\n310\t2\n"
        self.read(text, "a.txt")
        self.read(text, "b.txt")
        self.assertEqual(sorted(self.app.spectra), ["Sample", "Sample_2"])
        self.assertEqual(self.app.spectra["Sample_2"]["info"]["Sample"], "Sample_2")

    def test_a_file_without_numbers_is_reported_not_ignored(self):
        err = self.read("just some words\nand more words\n", "words.txt")
        self.assertTrue(err.called)
        self.assertEqual(self.app.spectra, {})

    def test_latin1_text_is_read(self):
        self.read("Lunghezza d'onda (nm)\tCampione \xe0\n300\t1\n310\t2\n", "it.txt", encoding="latin-1")
        self.assertIn("Campione \xe0", self.app.spectra)

    @unittest.skipUnless(os.path.exists(REAL), "the PhotochemCAD sample is not on this computer")
    def test_the_real_photochemcad_file(self):
        self.app.processa_file(REAL)
        s = self.app.spectra["Beta-carotene (acetone)"]
        x, y = s["df"].index.to_numpy(), s["df"].iloc[:, 0].to_numpy()
        self.assertEqual((x[0], x[-1], len(x)), (325.0, 700.0, 751))
        self.assertAlmostEqual(float(y.max()), 1.0, places=3)
        self.assertEqual(x[int(np.argmax(y))], 454.5)                       # the main band of beta-carotene in acetone
        self.assertEqual(s["info"]["Type"], "UV-Vis")


if __name__ == "__main__":
    unittest.main()

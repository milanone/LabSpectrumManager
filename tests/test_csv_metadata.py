"""CSV in the Cary layout: reading the exports with their metadata, writing and reading back, Genesys headers.

    python -m unittest tests.test_csv_metadata -v
"""
import glob
import importlib.util
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("lsm_csv", os.path.join(HERE, "..", "LabSpectrumManager.pyw"))
lsm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lsm)

SAMPLES = os.path.join(HERE, "..", "spettri di esempio")


def real_cary_export():
    """A Cary export among the local sample files (not in the repository), or None."""
    for path in glob.glob(os.path.join(SAMPLES, "*.csv")):
        with open(path, encoding="latin-1") as f:
            text = f.read()
        lines = text.splitlines()
        if (len(lines) > 1 and lsm.is_pair_header(lines[1]) and "Scan Software Version" in text
                and lsm.CSV_STATE not in text):
            return path
    return None


REAL = real_cary_export()


def record(name, time):
    return [f"{name},", name, f"Collection Time: {time}", "Operator Name  :",
            "Scan Software Version: 02.00(25)", "Parameter List :",
            "Instrument                        Cary 500", "UV-Vis SBW (nm)                   2.000",
            "Baseline File Name", "Comments                          Buffer 15 mM",
            "Method Log     :", "Method Name    : C:\\cary\\long.MSW", "Method Modifications:",
            "Zero Mode Changed: 01/02/03 09:50:00, Old:ON, New:OFF", "End Method Modifications",
            "<Energy> , 25.12", ""]


CARY = '\r\n'.join(["dark,,light,,", "Wavelength (nm),Abs,Wavelength (nm),Abs,",
                    "1100,0.000123456789,1100,0.002345678912,", "1099,0.0001357924681,1099,0.002468135791,",
                    "1098,0.000147258369,,,", ""] + record("dark", "01/02/03 10:00:00")
                   + record("light", "01/02/03 10:05:00")) + '\r\n'


def app():
    a = lsm.LabSpectrumManager.__new__(lsm.LabSpectrumManager)
    a.spectra = {}
    return a


class TestCsvMetadata(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name

    def write(self, name, text):
        path = os.path.join(self.folder, name)
        with open(path, 'w', encoding='latin-1', newline='') as f:
            f.write(text)
        return path

    def test_a_cary_export_keeps_all_its_metadata(self):
        a = app()
        a.leggi_csv(self.write('two.csv', CARY))
        self.assertEqual(list(a.spectra), ['dark', 'light'])
        self.assertEqual((len(a.spectra['dark']['df']), len(a.spectra['light']['df'])), (3, 2))
        self.assertEqual(a.spectra['dark']['df']['dark'].iloc[0], 0.000123456789)     # no rounding
        info = a.spectra['light']['info']
        self.assertEqual(info['Date'], '01/02/03 10:05:00')
        self.assertEqual(info['Instrument'], 'Cary 500')
        self.assertEqual(info['UV-Vis SBW (nm)'], '2.000')
        self.assertEqual(info['Comments'], 'Buffer 15 mM')
        self.assertEqual(info['Method'], 'C:\\cary\\long.MSW')
        self.assertIn('Zero Mode Changed', info['Method Log'])
        self.assertEqual(info['Energy'], '25.12')
        self.assertNotIn('Operator', info)
        self.assertEqual(info[lsm.CARY_RECORD][0], 'Collection Time: 01/02/03 10:05:00')

    def test_export_and_reload(self):
        a = app()
        a.leggi_csv(self.write('two.csv', CARY))
        times = lsm.pd.Index([0.0, 0.016667, 0.033333], name='Time (min)')
        a.spectra['run, 734'] = {'df': lsm.pd.DataFrame({'run, 734': [0.123456789, 0.00001234, -0.2]}, index=times),
                                 'info': {'Sample': 'run, 734', 'Type': 'Kinetics', 'X Axis': 'Time (min)',
                                          'Trim Range': '1 – 2'}}
        a.spectra['fit'] = {'df': lsm.pd.DataFrame({'fit': [1.0, 2.0]}, index=times[:2]),
                            'info': {'Sample': 'fit', 'Type': 'Kinetics', 'X Axis': 'Time (min)'},
                            'fit': {'source': 'run, 734', 'model': 'Linear', 'lo': 0.0, 'hi': 1.0,
                                    'report': 'Linear\n\nslope = 1'}}
        out = os.path.join(self.folder, 'out.csv')
        lsm.write_spectra_csv(out, a.spectra)
        with open(out, encoding='utf-8-sig') as f:
            text = f.read()
        self.assertIn('Collection Time: 01/02/03 10:00:00', text)
        self.assertIn('slope = 1', text)

        b = app()
        b.leggi_csv(out)
        self.assertEqual(list(b.spectra), list(a.spectra))
        for name in a.spectra:
            old, new = a.spectra[name], b.spectra[name]
            self.assertEqual(new['info'], old['info'])
            lsm.np.testing.assert_allclose(new['df'].index, old['df'].index)
            lsm.np.testing.assert_allclose(new['df'].iloc[:, 0], old['df'].iloc[:, 0], rtol=1e-11)
        self.assertEqual(b.spectra['fit']['fit'], a.spectra['fit']['fit'])
        self.assertEqual(b.spectra['run, 734']['df'].index.name, 'Time (min)')

        b.leggi_csv(out)                       # names already taken: the copy of the fit points to the copy
        self.assertEqual(b.spectra['fit_2']['fit']['source'], 'run, 734_2')

    def test_a_plain_table_is_not_taken_for_pairs(self):
        a = app()
        a.leggi_csv(self.write('plain.csv', "x,s1\n400.0,0.5\n401.0,0.6\n"))
        self.assertEqual(list(a.spectra), ['s1'])

    def test_a_genesys_header_is_listed(self):
        head = [''] * 43
        head[:10] = ['sinacsa', 'Scan', '1.2', 'a.dsp', 'nm', '400', '402', '1', '3', 'A']
        head[13], head[15], head[16] = 'lab\\user', '01/01/2026 10:00:00', '01/01/2026 10:01:00'
        head[19] = 'Versione 1, x: |Created||'
        head[20], head[28], head[30], head[42] = 'm.msc', 'GENESYS 180', 'SERIAL0', 'VISIONlite Scan 5.4'
        a = app()
        a.leggi_dsp(self.write('a.dsp', '\n'.join(head + ['#DATA', '0.1', '0.2', '0.3']) + '\n'))
        info = a.spectra['a']['info']
        self.assertEqual((info['Instrument'], info['Method'], info['Instrument log'], info['Date']),
                         ('GENESYS 180', 'm.msc', 'Created', '01/01/2026 10:01:00'))
        self.assertEqual((info['Started'], info['Data Interval (nm)']), ('01/01/2026 10:00:00', '1'))
        self.assertNotIn('Accessory', info)

    @unittest.skipUnless(REAL, "sample file not available")
    def test_a_real_cary_file(self):
        a = app()
        a.leggi_csv(REAL)
        self.assertTrue(a.spectra)
        for entry in a.spectra.values():
            self.assertGreater(len(entry['df']), 1)
            self.assertIn('Instrument', entry['info'])
        out = os.path.join(self.folder, 'real.csv')
        lsm.write_spectra_csv(out, a.spectra)
        with open(REAL, 'rb') as f:
            original = f.read().decode('latin-1').splitlines()
        with open(out, 'rb') as f:
            written = set(f.read().decode('utf-8-sig').splitlines())
        tail = original[original.index(''):]
        self.assertEqual([ln for ln in tail if ln not in written], [])


if __name__ == "__main__":
    unittest.main()

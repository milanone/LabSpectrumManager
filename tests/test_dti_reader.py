"""GENESYS 180 kinetics (.dti): synthetic file without a window, plus the real samples when present.

    python -m unittest tests.test_dti_reader -v
"""
import importlib.util
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("lsm_dti", os.path.join(HERE, "..", "LabSpectrumManager.pyw"))
lsm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lsm)

SAMPLES = os.path.join(HERE, "..", "spettri di esempio")


def synthetic(values, declared=None):
    head = [''] * 20
    head[0], head[1], head[4] = 'sinacsa', 'Time', 'min'
    head[5], head[6], head[7] = '0', '0.05', '1.66666666666667E-02'
    head[8], head[9], head[12] = str(declared or len(values)), 'A', '734'
    head[15] = '01/01/2026 10:00:00'
    head[19] = "Versione 0, x: |Non si è potuto mantenere l'intervallo||Versione 1, x: |Stop||"
    return '\r\n'.join(head + ['#DATA'] + [str(v) for v in values]) + '\r\n'


class TestDtiReader(unittest.TestCase):
    def read(self, text):
        app = lsm.LabSpectrumManager.__new__(lsm.LabSpectrumManager)
        app.spectra = {}
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'run.dti')
            with open(path, 'w', encoding='cp1252', newline='') as f:
                f.write(text)
            app.leggi_dti(path)
        return app

    def test_values_time_axis_and_metadata(self):
        app = self.read(synthetic([0.1, 0.2, -0.3, 0.4]))
        entry = app.spectra['run']
        self.assertEqual(list(entry['df']['run']), [0.1, 0.2, -0.3, 0.4])
        for got, expected in zip(entry['df'].index, [0, 1 / 60, 2 / 60, 0.05]):
            self.assertAlmostEqual(got, expected, delta=1e-6)
        info = entry['info']
        self.assertEqual((info['Type'], info['X Axis'], info['Wavelength']), ('Kinetics', 'Time (min)', '734 nm'))
        self.assertEqual(info["Instrument log"], "Non si è potuto mantenere l'intervallo Stop")
        self.assertEqual(app._origin_headers('run'), ('Time', 'min', 'Absorbance', ''))

    def test_truncated_and_foreign_files_are_refused(self):
        with self.assertRaises(ValueError):
            self.read(synthetic([0.1, 0.2], declared=5))
        with self.assertRaises(ValueError):
            self.read('something else\r\n' * 30)

    @unittest.skipUnless(os.path.exists(os.path.join(SAMPLES, 'corsa2.dti')), 'real samples not present')
    def test_real_files(self):
        for name, n, end in (('corsa', 1356, 22.583333), ('corsa2', 5157, 85.933333)):
            app = lsm.LabSpectrumManager.__new__(lsm.LabSpectrumManager)
            app.spectra = {}
            app.leggi_dti(os.path.join(SAMPLES, name + '.dti'))
            df = app.spectra[name]['df']
            self.assertEqual(len(df), n)
            self.assertAlmostEqual(df.index[-1], end)


class TestTimeAxis(unittest.TestCase):
    def reader(self):
        app = lsm.LabSpectrumManager.__new__(lsm.LabSpectrumManager)
        app.spectra = {}
        return app

    def test_an_exported_csv_or_txt_comes_back_as_kinetics(self):
        for ext, sep in (('csv', ','), ('txt', '\t')):
            with self.subTest(ext=ext), tempfile.TemporaryDirectory() as folder:
                path = os.path.join(folder, 'joined.' + ext)
                with open(path, 'w') as f:
                    f.write(f"Time (min){sep}run\n0.0{sep}0.1\n0.016666666420664205{sep}0.2\n")
                app = self.reader()
                getattr(app, 'leggi_' + ext)(path)
                entry = app.spectra['run']
                self.assertEqual((entry['info']['Type'], entry['info']['X Axis']), ('Kinetics', 'Time (min)'))
                self.assertEqual(list(entry['df'].index), [0.0, 0.016667])

    def test_runs_with_the_same_interval_share_their_times(self):
        step = 1.66666666666667E-02
        short = lsm.LabSpectrumManager._time_grid(0, 22.583333, step, 1356)
        long = lsm.LabSpectrumManager._time_grid(0, 85.933333, step, 5157)
        self.assertEqual(list(short), list(long[:1356]))
        # an end that contradicts the interval wins
        self.assertEqual(lsm.LabSpectrumManager._time_grid(0, 10, step, 3)[-1], 10)


class TestAppendKinetics(unittest.TestCase):
    def run_append(self, dates, order=('late', 'early'), kinds=('Kinetics', 'Kinetics')):
        app = lsm.LabSpectrumManager.__new__(lsm.LabSpectrumManager)
        app.spectra = {}
        for name, kind in zip(order, kinds):
            app.spectra[name] = {'df': lsm.pd.DataFrame({name: [1.0, 2.0, 3.0]}, index=[0.0, 0.5, 1.0]),
                                 'info': {'Sample': name, 'Date': dates[name], 'Type': kind, 'X Axis': 'Time (min)'}}
        names = list(order)
        app.file_listbox = mock.Mock(curselection=lambda: tuple(range(len(names))), get=lambda i: names[i])
        app._refuse_if_panel_open = lambda title: False
        app.aggiorna_vista = lambda: None
        with mock.patch.object(lsm.messagebox, 'showwarning') as warning:
            app.append_kinetics()
        return app, warning

    def test_ordered_and_spaced_by_the_start_dates(self):
        app, warning = self.run_append({'early': '01/01/2026 10:00:00', 'late': '01/01/2026 10:03:00'})
        warning.assert_not_called()
        joined = app.spectra['early_app']
        self.assertEqual(list(joined['df'].index), [0.0, 0.5, 1.0, 3.0, 3.5, 4.0])
        self.assertEqual(joined['info']['Source'], 'early, late')
        self.assertIn('gap 2 min (start dates)', joined['info']['Junctions'])
        self.assertTrue(app._dirty)
        self.assertEqual(len(app.spectra), 3)

    def test_without_dates_or_with_overlap_the_run_follows_at_once(self):
        for dates in ({'early': 'N/A', 'late': 'N/A'},
                      {'early': '01/01/2026 10:00:00', 'late': '01/01/2026 10:00:30'}):
            with self.subTest(dates=dates):
                app, _ = self.run_append(dates, order=('early', 'late'))
                self.assertEqual(list(app.spectra['early_app']['df'].index), [0.0, 0.5, 1.0, 1.5, 2.0, 2.5])

    def test_spectra_are_refused(self):
        app, warning = self.run_append({'early': 'N/A', 'late': 'N/A'}, kinds=('Kinetics', 'UV-Vis'))
        warning.assert_called_once()
        self.assertEqual(len(app.spectra), 2)


if __name__ == "__main__":
    unittest.main()

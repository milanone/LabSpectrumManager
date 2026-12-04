"""A saved session opens like any file (drop, Open Files, command line); unknown files are reported.

    python -m unittest tests.test_open_session -v
"""
import importlib.util
import os
import pickle
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("lsm_session", os.path.join(HERE, "..", "LabSpectrumManager.pyw"))
lsm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lsm)


class TestOpenSession(unittest.TestCase):
    def setUp(self):
        self.app = app = lsm.LabSpectrumManager.__new__(lsm.LabSpectrumManager)
        app.spectra, app._hidden_spectra, app._dirty, app.current_dir = {}, set(), False, '.'
        app._pannello_attivo = lambda: None
        app.aggiorna_vista = mock.Mock()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name
        self.session = os.path.join(tmp.name, 'run.lsmsession')
        entry = {'df': lsm.pd.DataFrame({'k': [1.0, 2.0]}, index=[0.0, 1.0]), 'info': {'Type': 'Kinetics'}}
        with open(self.session, 'wb') as f:
            pickle.dump({'version': 2, 'spectra': {'k': entry}, 'hidden': ['k']}, f)

    def test_a_dropped_session_is_loaded(self):
        self.app.root = mock.Mock()
        self.app.root.tk.splitlist.return_value = ('{%s}' % self.session,)
        self.app.handle_drop(mock.Mock())
        self.assertEqual((list(self.app.spectra), self.app._hidden_spectra), (['k'], {'k'}))
        self.app.aggiorna_vista.assert_called_once()

    def test_spectra_are_added_to_the_session(self):
        text = os.path.join(self.folder, 'extra.txt')
        with open(text, 'w') as f:
            f.write("Time (min)\textra\n0\t1\n1\t2\n")
        self.app._open_files([text, self.session])
        self.assertEqual(list(self.app.spectra), ['k', 'extra'])

    def test_an_unknown_file_is_reported(self):
        unknown = os.path.join(self.folder, 'a.xyz')
        open(unknown, 'w').close()
        with mock.patch.object(lsm.messagebox, 'showerror') as error:
            self.app._open_files(['not.a.file', unknown])
        error.assert_called_once()


if __name__ == "__main__":
    unittest.main()

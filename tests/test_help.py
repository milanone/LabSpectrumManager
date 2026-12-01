"""Help > Program guide: links, coverage of buttons and menus, and the window.

    python -m unittest discover -s tests -v
"""
import importlib.util
import os
import tkinter as tk
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("lsm_help", os.path.join(HERE, "..", "LabSpectrumManager.pyw"))
lsm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lsm)


def runs(blocks):
    for kind, content, _ in blocks:
        lines = [cell for row in content for cell in row] if kind == "table" else [content]
        for line in lines:
            yield from lsm.help_runs(line)


class TestText(unittest.TestCase):
    def test_every_link_points_to_a_section(self):
        blocks = lsm.parse_help(lsm.HELP_TEXT)
        anchors = [a for kind, _, a in blocks if kind == "h1"]
        self.assertEqual(len(anchors), len(set(anchors)))
        targets = {a for _, style, a in runs(blocks) if style == "link"}
        self.assertTrue(targets)
        self.assertEqual(targets - set(anchors), set())

    def test_tables_are_regular_and_no_placeholder_is_left(self):
        for kind, rows, _ in lsm.parse_help(lsm.HELP_TEXT):
            if kind == "table":
                self.assertEqual(len({len(r) for r in rows}), 1, rows[0])
        self.assertNotIn("{", lsm.HELP_TEXT)
        self.assertIn(lsm.__version__, lsm.HELP_TEXT)


class TestWindow(unittest.TestCase):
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

    def labels(self, widget):
        for child in widget.winfo_children():
            if isinstance(child, tk.Button):
                yield child.cget("text")
            yield from self.labels(child)

    def test_every_main_button_and_file_command_is_named(self):
        self.root.update()
        menu = self.app.file_menu
        entries = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1) if menu.type(i) == "command"]
        # the buttons of the right panel above the metadata (the operation panels are built but not shown)
        main = [t for w in self.app.f_right_inner.winfo_children()
                if w.winfo_class() == "Frame" and w.winfo_ismapped() and w is not self.app.f_metadata
                for t in self.labels(w)]
        self.assertGreaterEqual(len(main), 16)
        for label in entries + main:
            self.assertIn(label, lsm.HELP_TEXT, label)

    def test_every_simulator_field_and_button_is_explained(self):
        wl = lsm.np.arange(400, 700)
        self.app.spectra["s"] = {"df": lsm.pd.DataFrame({"s": (wl / 500.0) ** -3 * 0.2}, index=wl),
                                 "info": {"Sample": "s", "Type": "UV-Vis"}}
        self.app.aggiorna_vista()
        try:
            import scipy.special  # noqa: F401
        except ImportError:
            self.skipTest("scipy not installed")
        self.app.open_simulator()
        win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
        self.addCleanup(win.destroy)

        def texts(widget):
            for child in widget.winfo_children():
                if isinstance(child, (tk.Button, tk.Label)) and child.master.winfo_class() == "Frame":
                    yield child.cget("text")
                yield from texts(child)

        names = [t for t in texts(win.winfo_children()[0]) if t]
        self.assertGreaterEqual(len(names), 28)
        for name in names:
            self.assertIn(name, lsm.HELP_TEXT, name)

    def test_menu_opens_one_window_with_contents_links_back_and_search(self):
        self.app.help_menu.invoke("Program guide")
        win = self.app._help_win
        self.root.update()
        self.assertIs(self.app.open_help(), win)
        self.assertEqual(win.contents.size(), len(win.sections))
        top = win.text.yview()[0]
        win.contents.selection_set(win.sections.index("trim"))
        win.contents.event_generate("<<ListboxSelect>>")
        self.root.update()
        self.assertGreater(win.text.yview()[0], top)
        win.back()
        self.root.update()
        self.assertAlmostEqual(win.text.yview()[0], top, places=3)
        win.search_var.set("savitzky")
        win.find_next()
        first = str(win.text.tag_ranges("found")[0])
        win.find_next()
        self.assertNotEqual(str(win.text.tag_ranges("found")[0]), first)
        win.search_var.set("zzzz")
        win.find_next()
        self.assertEqual(win.search_status.cget("text"), "Not found")
        self.assertNotIn("**", win.text.get("1.0", "end"))
        win.destroy()
        self.assertIsNot(self.app.open_help(), win)


if __name__ == "__main__":
    unittest.main()

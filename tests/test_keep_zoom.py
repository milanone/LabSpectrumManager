"""Hide/Show Selected keep a zoom made with the toolbar; without zoom the full view is drawn.

    python -m unittest tests.test_keep_zoom -v
"""
import importlib.util
import os
import tempfile
import tkinter as tk
import unittest

from matplotlib.backend_bases import MouseButton, MouseEvent

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("lsm_keepzoom", os.path.join(HERE, "..", "LabSpectrumManager.pyw"))
lsm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lsm)


class TestKeepZoom(unittest.TestCase):
    def setUp(self):
        try:
            self.root = lsm.TkinterDnD.Tk() if lsm.HAS_DND else tk.Tk()
        except tk.TclError as e:
            raise unittest.SkipTest("Tk not available: %s" % e)
        self.addCleanup(self.root.destroy)
        self.root.geometry("1500x800+3000+3000")          # mapped but off screen
        self.app = lsm.LabSpectrumManager(self.root)
        self.addCleanup(lsm.plt.close, self.app.fig)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name in ("a", "b"):
            path = os.path.join(tmp.name, name + ".csv")
            with open(path, "w") as f:
                f.write(f"Wavelength [nm],{name}\n" + "".join(f"{w},{0.1 + w / 1000:.4f}\n" for w in range(250, 400)))
            self.app.processa_file(path)
        self.app.aggiorna_vista()
        self.root.update()

    def mouse(self, name, x, y):
        px, py = self.app.ax.transData.transform((x, y))
        button = None if name == 'motion_notify_event' else MouseButton.LEFT
        self.app.canvas.callbacks.process(name, MouseEvent(name, self.app.canvas, px, py, button=button))

    def zoom_box(self):
        """Zoom with the toolbar's zoom tool, dragging a box as a user does."""
        self.app.toolbar.zoom()
        self.mouse('button_press_event', 300, 0.5)
        self.mouse('button_release_event', 350, 0.4)
        self.app.toolbar.zoom()           # leave the tool
        self.root.update()

    def test_hide_and_show_keep_the_zoom(self):
        self.zoom_box()
        zoomed = (self.app.ax.get_xlim(), self.app.ax.get_ylim())
        self.assertAlmostEqual(zoomed[0][0], 300, delta=1)
        self.assertAlmostEqual(zoomed[0][1], 350, delta=1)
        self.app.file_listbox.selection_clear(0, "end")
        self.app.file_listbox.selection_set(0)
        self.app.hide_selected()
        self.assertEqual((self.app.ax.get_xlim(), self.app.ax.get_ylim()), zoomed)
        self.assertEqual(len(self.app._cursor_data), 1)
        self.app.file_listbox.selection_set(0)    # the list is rebuilt, the selection is lost
        self.app.show_selected()
        self.assertEqual((self.app.ax.get_xlim(), self.app.ax.get_ylim()), zoomed)
        self.assertEqual(len(self.app._cursor_data), 2)

    def test_without_zoom_the_full_view_is_drawn(self):
        full = self.app.ax.get_xlim()
        self.app.file_listbox.selection_set(0)
        self.app.hide_selected()
        self.assertEqual(self.app.ax.get_xlim(), full)


if __name__ == "__main__":
    unittest.main()

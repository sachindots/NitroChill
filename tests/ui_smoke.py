# SPDX-License-Identifier: GPL-2.0-only
"""Run on an isolated display with xvfb-run -a python3 tests/ui_smoke.py."""
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import chill
import gui
from gi.repository import Gtk


def exercise(app, folder):
    gui.PREFS = folder / 'appearance.json'
    state = dict(gui.demo(), timestamp=100, thermal_slowdown=True, warning='Hot')
    with (patch.object(chill, 'status', return_value=state),
          patch.object(chill, 'history', return_value=[]),
          patch.object(chill, 'request') as send):
        panel = gui.Window(app)
        for name in gui.PAGES:
            panel.nav[name].emit('clicked')
            assert panel.stack.get_visible_child_name() == name
        for command in ('auto', 'smart', 'turbo'):
            panel.mode_groups[0][command].emit('clicked')
            send.assert_called_with(command)
        panel.curve_btn.emit('clicked')
        send.assert_called_with('curve off')
        panel.theme(True)
        panel.change_start(True)
        panel.set_metric(True)
        for seconds in gui.graphs.PERIODS:
            panel.periods[seconds].emit('clicked')
            assert panel.chart.seconds == seconds
        assert json.loads(gui.PREFS.read_text()) == dict(widget=True, dark=True, period=3600)
        assert panel.chart.rpm and panel.chart.dark
        # Simulate a save dialog and inspect the exported data.
        target = folder / 'test.csv'
        dialog = Mock()
        dialog.save_finish.return_value.get_path.return_value = str(target)
        dialog.save.side_effect = lambda win, cancel, callback: callback(dialog, None)
        with patch.object(Gtk, 'FileDialog', return_value=dialog):
            panel.export.emit('clicked')
        with target.open() as file:
            rows = list(csv.DictReader(file))
        assert len(rows) == 1 and rows[0]['cpu'] == '74.3'
        assert 'lighting' not in rows[0]
        for i in range(len(chill.EFFECTS)):
            panel.effect.set_selected(i)
            assert panel.direction.get_visible() == (i in (3, 4))
            assert panel.zones[0].get_sensitive() == (i not in (2, 3))
            assert panel.speed.get_sensitive() == (i != 0)
        panel.effect.set_selected(0)
        panel.hexes[0].set_text('bad')
        panel.bright.set_value(60)
        assert not panel.apply.get_sensitive()
        panel.hexes[0].set_text('#Ffa00B')
        panel.uniform.emit('clicked')
        assert panel.apply.get_sensitive()
        panel.apply.emit('clicked')
        send.assert_called_with('rgb 0 4 60 1 FFA00B FFA00B FFA00B FFA00B')
        panel.open_widget()
        assert panel.widget_warning.get_visible()
        panel.quick.emit('clicked')
        send.assert_called_with('turbo')
        state.update(remaining=271, mode='auto')
        panel.update()
        assert panel.quick.get_label() == 'Cancel 4:31'
        panel.quick.emit('clicked')
        send.assert_called_with('auto')
        state.update(remaining=0, trip='Check fans', native=True)
        panel.page('Keyboard')
        panel.update()
        assert not panel.quick.get_sensitive()
        assert not panel.nav['Keyboard'].get_visible()
        assert not panel.curve_panel.get_visible()
        assert panel.heading.get_text() == 'Overview'
        for key in ('version', 'curve_supported', 'native', 'trip'):
            del state[key]
        state.update(timestamp=103, gpu=None, gpu_state='asleep')
        panel.update()
        assert not panel.curve_btn.get_sensitive()
        assert panel.widget_items['gpu'][0].get_text() == 'Asleep'
        assert len(panel.samples) == 2
        send.reset_mock()
        observer = gui.Window(app, observe=True)
        assert observer.widget and not observer.win.get_visible()
        assert observer.dark and observer.chart.seconds == 3600
        assert not observer.quick.get_sensitive()
        assert not observer.apply.get_sensitive()
        observer.send('auto')
        send.assert_not_called()
        state.clear()
        panel.update()
        assert not panel.quick.get_sensitive()
        assert not panel.samples and not panel.export.get_sensitive()
        assert panel.close() and not panel.win.get_visible()
        panel.win.present()
        panel.widget.close()
        assert panel.widget is None
        print('GTK navigation, preferences, CSV, RGB, widget, service compatibility and safety checks passed')


if __name__ == '__main__':
    app = Gtk.Application()
    app.register(None)
    with TemporaryDirectory() as folder:
        exercise(app, Path(folder))

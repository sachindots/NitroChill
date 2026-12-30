# SPDX-License-Identifier: GPL-2.0-only
import math
from pathlib import Path
import sys
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
from gi.repository import Gdk, Gio, GLib, Gtk
import chill

STYLE = b"""
window.main { background: #10151d; color: #f0f4fb; font: 14px sans-serif; }
.main headerbar { background: #10151d; color: #f0f4fb; box-shadow: none; border: none; }
.main button, .main dropdown button { background: #273344; border: none; box-shadow: none;
  color: #ebf3fa; font-weight: 600; border-radius: 9px; padding: 9px 15px; }
.main button:hover { background: #344660; }
.main button:disabled { opacity: .6; }
.main headerbar button { min-width: 22px; min-height: 22px; padding: 3px; border-radius: 12px; background: #1a2330; }
.main headerbar button:hover { background: #344660; }
.main .title { font-size: 21px; font-weight: 800; letter-spacing: -0.6px; }
.main .subtitle { font-size: 12px; font-weight: 600; color: #a3b1c3; }
.main .hint { font-size: 13px; color: #b0bdce; }
.main .panel { border-radius: 16px; background: #19222f; padding: 17px 18px; }
.main .reading { font-size: 29px; font-weight: 700; font-feature-settings: "tnum"; }
.main .section { font-size: 17px; font-weight: bold; }
.main .ok { color: #4aebcc; font-weight: bold; }
.main .warn { color: #ffba7a; font-weight: bold; }
.main .modes button.selected { background: #234b50; color: #62f5da; }
.main button.turbo { background: #492e27; color: #ffb87d; }
.main button.hot { background: #ffac62; color: #251606; }
.main button.apply { background: #45e1c6; color: #10272b; }
.main button.apply:hover { background: #82f7db; }
.main progressbar trough, .main scale trough { border: none; box-shadow: none; background: #334153; min-height: 5px; border-radius: 4px; }
.main progressbar progress, .main scale highlight { min-width: 0; margin: 0; border: none; background: #44e4c7; min-height: 5px; border-radius: 4px; }
.main progressbar.gpu progress { background: #7cb2ff; }
.main progressbar.igpu progress { background: #bf9afa; }
.main scale slider { background: #eef6ff; }
.main scale { padding: 7px; }
.main .keycap { background: transparent; padding: 0; border-radius: 8px; }
.main .keycap:hover { background: #34465b; }
.main .keycap:disabled { opacity: 1; }
.main .chip { border-radius: 8px; font-size: 12px; padding: 6px; }
"""

def row(spacing=10):
    return Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=spacing)


def column(spacing=10, style=None):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    if style:
        box.add_css_class(style)
    return box


def label(text, style='hint', expand=False):
    widget = Gtk.Label(label=text, xalign=0, hexpand=expand)
    widget.add_css_class(style)
    return widget


def button(title, action, style=None):
    widget = Gtk.Button(label=title)
    widget.connect('clicked', lambda *_: action())
    if style:
        widget.add_css_class(style)
    return widget


def slider(low, high, value):
    widget = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, 1)
    widget.set_value(value)
    widget.set_hexpand(True)
    return widget


def demo():
    return dict(cpu=74.3, cpu_load=59, gpu=72, gpu_load=97, igpu=64.1, igpu_load=18,
                cpu_rpm=5460, gpu_rpm=6080, mode='smart', remaining=0, requested='turbo',
                reason='NVIDIA load', gpu_state='active', lighting='', trip='', light_error='')


class Window:
    def __init__(self, app, preview):
        self.preview = preview
        self.win = Gtk.ApplicationWindow(application=app, title='NitroChill', default_width=730)
        self.win.add_css_class('main')
        self.win.set_default_size(730, 660)
        self.win.set_icon_name('nitrochill')
        header = Gtk.HeaderBar()
        brand = row(8)
        icon_path = Path(__file__).resolve().parents[1] / 'packaging/nitrochill.svg'
        if not icon_path.exists():
            icon_path = Path('/usr/share/icons/hicolor/scalable/apps/nitrochill.svg')
        logo = Gtk.Image.new_from_file(str(icon_path))
        logo.set_pixel_size(32)
        brand.append(logo)
        brand.append(label('NitroChill', 'title'))
        header.set_title_widget(brand)
        header.pack_start(label('NITRO  /  AN515-45', 'subtitle'))
        self.badge = label('', 'ok')
        header.pack_end(self.badge)
        self.win.set_titlebar(header)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.win.set_child(scroll)
        content = column(14)
        scroll.set_child(content)
        content.set_margin_start(22)
        content.set_margin_end(22)
        content.set_margin_top(6)
        content.set_margin_bottom(16)
        top = row(12)
        top.set_homogeneous(True)
        self.cards = {}
        for key, name in [('cpu', 'CPU'), ('gpu', 'NVIDIA GPU'), ('igpu', 'RADEON GPU')]:
            panel = column(7, 'panel')
            heading = row()
            heading.append(label(name, 'subtitle', True))
            load = label('—', 'subtitle')
            heading.append(load)
            panel.append(heading)
            value = label('—', 'reading')
            panel.append(value)
            bar = Gtk.ProgressBar()
            bar.add_css_class(key)
            panel.append(bar)
            self.cards[key] = value, bar, load
            top.append(panel)
        content.append(top)
        fans = column(11, 'panel')
        line = row()
        line.append(label('Cooling', 'section', True))
        self.rpm = label('—')
        line.append(self.rpm)
        fans.append(line)
        modes = row()
        modes.add_css_class('modes')
        modes.set_homogeneous(True)
        self.buttons = {}
        for key, name in [('smart', 'Smart Fan'), ('auto', 'Acer Auto'), ('turbo', 'Turbo  ·  5 min')]:
            btn = button(name, lambda k=key: self.send(k), key)
            modes.append(btn)
            self.buttons[key] = btn
        fans.append(modes)
        self.fan_status = label('')
        self.fan_status.set_wrap(True)
        fans.append(self.fan_status)
        self.warning = label('', 'warn')
        self.warning.set_wrap(True)
        self.warning.set_max_width_chars(80)
        fans.append(self.warning)
        content.append(fans)
        keyboard = column(11, 'panel')
        title = row()
        title.append(label('Keyboard', 'section', True))
        self.effect = Gtk.DropDown.new_from_strings(chill.EFFECTS)
        self.effect.set_tooltip_text('Lighting effect')
        self.direction = Gtk.DropDown.new_from_strings(['Left', 'Right'])
        self.direction.set_tooltip_text('Wave or shifting direction')
        title.append(self.effect)
        title.append(self.direction)
        keyboard.append(title)
        self.colors = chill.COLORS.copy()
        self.zones = []
        keys = row(4)
        keys.set_homogeneous(True)
        for i in range(4):
            zone = Gtk.Button()
            zone.add_css_class('keycap')
            zone.set_tooltip_text(f'Choose zone {i + 1} color')
            zone.connect('clicked', lambda _, n=i: self.pick(n))
            canvas = Gtk.DrawingArea(content_height=76, content_width=110)
            canvas.set_draw_func(self.draw_zone, i)
            zone.set_child(canvas)
            keys.append(zone)
            self.zones.append(zone)
        keyboard.append(keys)
        self.info = label('')
        keyboard.append(self.info)
        controls = row()
        controls.append(label('Brightness', 'subtitle'))
        self.bright = slider(0, 100, 85)
        controls.append(self.bright)
        self.percent = label('85%')
        self.percent.set_width_chars(4)
        controls.append(self.percent)
        controls.append(label('Speed', 'subtitle'))
        self.speed = slider(1, 9, 4)
        controls.append(self.speed)
        self.apply = button('Apply lighting', self.apply_rgb, 'apply')
        controls.append(self.apply)
        keyboard.append(controls)
        content.append(keyboard)
        self.message = label('Smart Fan watches heat trends, processor load and NVIDIA thermal limits.')
        self.message.set_wrap(True)
        self.message.set_max_width_chars(85)
        content.append(self.message)
        self.effect.connect('notify::selected', self.refresh)
        self.bright.connect('value-changed', self.refresh)
        self.initialized = False
        self.update()
        self.refresh()
        self.win.present()
        GLib.timeout_add_seconds(1, self.update)

    def refresh(self, *_):
        mode = self.effect.get_selected()
        self.direction.set_sensitive(mode in (3, 4))
        self.speed.set_sensitive(mode != 0)
        self.percent.set_text(f'{int(self.bright.get_value())}%')
        if mode == 0:
            self.info.set_text('Click any keyboard zone to choose its color.')
        elif mode in (2, 3):
            self.info.set_text('Acer cycles through the colors for this effect.')
        else:
            self.info.set_text('Click the keyboard to choose one color for the effect.')
        for z in self.zones:
            z.set_sensitive(mode not in (2, 3))
            z.get_child().queue_draw()

    def draw_zone(self, widget, cr, width, height, index):
        mode = self.effect.get_selected()
        color = (chill.COLORS[index] if mode in (2, 3) else
                 self.colors[0] if mode else self.colors[index])
        r, g, b = [v / 255 for v in bytes.fromhex(color)]
        a = self.bright.get_value() / 100
        cr.set_source_rgba(r, g, b, .13 * a)
        cr.paint()
        cr.set_source_rgba(r, g, b, .15 + .85 * a)
        for j in range(5):
            widths = [1] * 5
            if j in (2, 3):
                widths = [1.5, 1, 1, 1.5] if index in (0, 3) else widths
            if j == 4 and index in (1, 2):
                widths = [1, 4] if index == 1 else [4, 1]
            x = 4
            for span in widths:
                w, h = span * (width - 6) / 5, (height - 6) / 5
                y = j * h + 4
                cr.new_sub_path()
                for px, py, ang in [(x+w-5,y+2,-1),(x+w-5,y+h-5,0),
                                    (x+2,y+h-5,1),(x+2,y+2,2)]:
                    cr.arc(px, py, 2, ang * math.pi/2, (ang+1) * math.pi/2)
                cr.close_path()
                cr.fill()
                x += w

    def pick(self, index):
        if self.effect.get_selected():
            index = 0
        dialog = Gtk.ColorDialog(title='Choose a color', with_alpha=False)
        current = Gdk.RGBA()
        current.parse('#' + self.colors[index])

        def finish(source, task):
            try:
                c = source.choose_rgba_finish(task)
                self.colors[index] = ''.join(f'{round(x*255):02X}' for x in (c.red,c.green,c.blue))
                self.refresh()
            except GLib.Error:
                pass
        dialog.choose_rgba(self.win, current, None, finish)

    def apply_rgb(self):
        fields = [self.effect.get_selected(), int(self.speed.get_value()),
                  int(self.bright.get_value()), self.direction.get_selected()+1]
        self.send(' '.join(['rgb', *map(str, fields), *self.colors]))

    def send(self, command):
        if self.preview:
            self.message.set_text('Preview only. No hardware commands are sent.')
            return
        try:
            chill.request(command)
            self.message.set_text('Lighting sent and saved.' if command.startswith('rgb')
                                  else 'Cooling mode updated.')
            self.update()
        except (ValueError, OSError) as err:
            self.message.set_text(f'Could not apply change. {err}')

    def update(self):
        s = demo() if self.preview else chill.status()
        self.badge.set_text('Preview' if self.preview else 'Live' if s else 'Offline')
        self.warning.set_text(s.get('warning', ''))
        self.warning.set_visible(bool(s.get('warning')))
        for btn in [*self.buttons.values(), self.apply]:
            btn.set_sensitive(bool(s))
        for key, (value, bar, load) in self.cards.items():
            t, pct = s.get(key), s.get(key + '_load')
            asleep = key == 'gpu' and s.get('gpu_state') == 'asleep'
            value.set_text(f'{t:.0f}°C' if t is not None else 'Asleep' if asleep else '—')
            bar.set_fraction((pct or 0) / 100)
            load.set_text(f'{pct}%' if pct is not None else '—')
        if not s:
            self.rpm.set_text('RPM unavailable')
            self.fan_status.set_text('Service unavailable. Run nitrochill check in a terminal.')
            return True
        if not self.initialized:
            self.initialized = True
            if s['lighting']:
                fields = s['lighting'].split()
                self.colors = fields[5:]
                self.effect.set_selected(int(fields[1]))
                self.speed.set_value(int(fields[2]))
                self.bright.set_value(int(fields[3]))
                self.direction.set_selected(int(fields[4])-1)
                self.refresh()
            if s['light_error']:
                self.message.set_text(s['light_error'])
        rpm = lambda k: '—' if s[k] is None else f'{s[k]:,}'
        self.rpm.set_text(f"CPU   {rpm('cpu_rpm')} rpm     /     GPU   {rpm('gpu_rpm')} rpm")
        remaining = s['remaining']
        for k, widget in self.buttons.items():
            widget.remove_css_class('selected')
            widget.remove_css_class('hot')
            if k == 'turbo':
                widget.set_label(f'Turbo  ·  {remaining//60}:{remaining%60:02d}' if remaining else 'Turbo  ·  5 min')
                if remaining:
                    widget.add_css_class('hot')
            elif k == ('smart' if s['mode'] == 'adaptive' else s['mode']) and not remaining:
                widget.add_css_class('selected')
        state = 'Max requested' if s['requested'] == 'turbo' else 'Acer Auto'
        if remaining:
            state += f'  ·  {remaining//60}:{remaining%60:02d} remaining'
        self.fan_status.set_text(state + '  —  ' + s['reason'])
        if s['requested'] == 'turbo':
            self.fan_status.add_css_class('ok')
        else:
            self.fan_status.remove_css_class('ok')
        return True


def run(preview):
    app = Gtk.Application(application_id='io.github.sachindots.NitroChill',
                          flags=Gio.ApplicationFlags.NON_UNIQUE)
    Gtk.Window.set_default_icon_name('nitrochill')
    def activate(application):
        style = Gtk.CssProvider()
        style.load_from_data(STYLE)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), style, 800)
        application.window = Window(application, preview)
    app.connect('activate', activate)
    return app.run([])


if __name__ == '__main__':
    sys.exit(run('--preview' in sys.argv))

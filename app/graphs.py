# SPDX-License-Identifier: GPL-2.0-only
"""GTK/Cairo charts. No network, GPU polls or hardware writes."""
import math
from gi.repository import Gtk
import chill

def palette(dark):
    return ('62acff','40d5b5','c195ff') if dark else ('0873ee','009d80','9144db')

TEMPS = [('cpu', 'CPU'), ('gpu', 'NVIDIA'), ('igpu', 'Radeon')]
FANS = [('cpu_rpm', 'CPU fan'), ('gpu_rpm', 'GPU fan')]
PERIODS = (60, 300, 900, 3600)


def ink(cr, rgb, alpha=1):
    cr.set_source_rgba(*[b / 255 for b in bytes.fromhex(rgb)], alpha)


def text(cr, x, y, label, color='a6b8cd', align=0, size=11):
    cr.set_font_size(size)
    ink(cr, color)
    cr.move_to(x - align * cr.text_extents(label).x_advance, y)
    cr.show_text(label)


def duration(t):
    t = int(round(t))
    return f'{t//60}m' if t >= 60 and t % 60 == 0 else f'{t}s' if t < 60 else f'{t//60}m {t%60}s'


def simulated():
    rows = []
    for i in range(1201):
        x = i / 100
        load = .47 + .34 * math.sin(10*x) + .11 * math.sin(28*x)
        rows.append(dict(timestamp=i*3, cpu=round(54 + 33*load + 2*math.sin(i), 1),
                         gpu=round(52+26*load + 5*math.cos(14*x), 1),
                         igpu=round(45 + 25*load + 3*math.sin(19*x), 1),
                         cpu_rpm=round(1850 + 3970*load), gpu_rpm=round(2020 + 3850*load),
                         thermal_slowdown=False))
    return rows


class Chart(Gtk.DrawingArea):
    def __init__(self, curve=False):
        super().__init__(content_height=166, content_width=300, hexpand=True)
        self.dark = False
        self.curve = curve
        self.samples = []
        self.seconds = 300
        self.rpm = False
        self.hover = None
        self.set_draw_func(self.paint)
        motion = Gtk.EventControllerMotion()
        motion.connect('motion', self.point)
        motion.connect('leave', lambda *_: self.point(None, None, None))
        self.add_controller(motion)

    def point(self, _, x, y):
        self.hover = x
        self.queue_draw()

    def paint(self, _, cr, w, h):
        left, right, top, base = 41, w-13, 32, h-21
        muted='abb9d0' if self.dark else '637289'
        def caption(x,y,label,align=0):
            text(cr,x,y,label,muted,align)

        if right <= left or base <= top:
            return
        cr.select_font_face('DejaVu Sans')
        cr.set_line_join(1)
        cr.set_line_cap(1)
        if self.curve:
            rows = [dict(timestamp=t/2, **{k:chill.Curve.target(lim-t/2)
                    for k, lim in chill.LIMITS.items()}) for t in range(100, 181)]
            start, end = 50, 90
            ticks = [65, 70, 80, 90, 100]
            suffix = '%'
        else:
            if not self.samples:
                caption(w/2, h/2, 'Waiting for sensor readings…', align=.5)
                return
            end = self.samples[-1]['timestamp']
            start = max(end-self.seconds, min(end-12, self.samples[0]['timestamp']))
            rows = [s for s in self.samples if s['timestamp'] >= start]
            if self.rpm:
                peak = max((s.get(k) or 0 for s in rows for k,_ in FANS), default=0)
                step = max(1000, math.ceil(peak/2000)*500)
                ticks = [step*i for i in range(5)]
                suffix = ''
            else:
                valid = [s[k] for s in rows for k,_ in TEMPS if s.get(k) is not None]
                low = min(valid or [40])
                high = max(valid or [100])
                step = max(5, math.ceil((high-low+5)/20)*5)
                bottom = max(0, math.floor((low+high)/10)*5 - 2*step)
                ticks = [bottom+i*step for i in range(5)]
                suffix = '°'
        x = lambda t: left+(t-start)/(end-start)*(right-left)
        y = lambda v: base-(base-top)*(v-ticks[0])/(ticks[-1]-ticks[0])
        for tick in ticks:
            cr.set_line_width(1)
            ink(cr, '424955' if self.dark else 'e6ebf1')
            cr.move_to(left, y(tick))
            cr.line_to(right, y(tick))
            cr.stroke()
            label = 'Auto' if self.curve and tick == 65 else f'{tick}{suffix}'
            caption(left-9, y(tick)+4, label, align=1)
        for i in range(5):
            t = start+(end-start)*i/4
            label = f'{int(t)}°C' if self.curve else 'Now' if i == 4 else '-'+duration(end-t)
            caption(x(t), h-3, label, align=.5 if i in (1,2,3) else i/4)
        if not self.curve:
            for s in rows:
                if s.get('thermal_slowdown'):
                    ink(cr, 'ff9d69', .85)
                    px = x(s['timestamp'])
                    cr.rectangle(px, top-5, min(right-px, max(1, x(start+3)-left)), 2)
                    cr.fill()
        index = len(rows)-1
        if self.hover is not None and left <= self.hover <= right:
            index = min(range(len(rows)), key=lambda j: abs(x(rows[j]['timestamp'])-self.hover))
            px = x(rows[index]['timestamp'])
            ink(cr, 'a6b8cd', .55)
            cr.move_to(px, top)
            cr.line_to(px, base)
            cr.stroke()
            if not self.curve:
                caption(right, 15, duration(end-rows[index]['timestamp'])+' ago', align=1)
            else:
                caption(right, 15, f"{rows[index]['timestamp']:g}°C", align=1)
        for col, (key,name) in enumerate(FANS if self.rpm else TEMPS):
            color = palette(self.dark)[col]
            previous = None
            ink(cr, color)
            cr.set_line_width(1.9)
            for s in rows:
                v = s.get(key)
                if v is None:
                    previous = None
                    continue
                if self.curve and v == 0:
                    v = 65
                t = s['timestamp']
                if previous is None or t-previous[0] > 7:
                    cr.move_to(x(t), y(v))
                else:
                    if self.curve:
                        cr.line_to(x(t), y(previous[1]))
                    cr.line_to(x(t), y(v))
                previous = (t,v)
            cr.stroke()
            selected = rows[index].get(key)
            value = '—'
            if selected is not None:
                if self.curve:
                    value = f'{selected}%' if selected else 'Auto'
                else:
                    value = f'{selected:,} rpm' if self.rpm else f'{selected:g}°C'
                cr.arc(x(rows[index]['timestamp']), y(selected if selected or not self.curve else 65),
                       3, 0, 2*math.pi)
                cr.fill()
            offset = col * ((right-65) / (2 if self.rpm else 3))
            cr.arc(offset+5, 11, 4, 0, 2*math.pi)
            cr.fill()
            text(cr, offset+16, 15, name+'  '+value, color, size=11)

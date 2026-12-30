# SPDX-License-Identifier: GPL-2.0-only
"""Native GTK dashboard and independent compact widget."""
import csv
import json
import math
import os
import pkgutil
import re
from pathlib import Path
import sys
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk
import chill
import graphs

PREFS = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')/'nitrochill'/'appearance.json'
PAGES = ('Overview', 'Cooling', 'History', 'Keyboard', 'Settings')
TINTS = ('2879ef','16ae9a','9553e7','f39139','778397')
LIGHT = ('f7f8fb','e6ebf3','ffffff','192033','637084','dce2ea','e9edf4','ffffff','006ce8','e7f1ff','087656','fff0da','99460d')
DARK = ('20232b','181b22','2c303a','f1f4fa','b1b9cb','404553','20242d','424957','79b6ff','243e5d','62e4c0','493224','ffbc80')


def css(scheme):
    bg,side,card,ink,muted,edge,track,thumb,blue,pale,green,amber,warn = scheme
    return f"""
    window.nc {{background: transparent; font-family: "Lato","Ubuntu Sans",sans-serif; font-size: 14px; color: #{ink};}}
    .nc .shell {{background: #{bg}; border-radius:16px; border:1px solid #{edge};}}
    .nc .rail {{background: linear-gradient(to bottom, #{side}, #{side}e6); border-right:1px solid #{edge};
           padding: 15px 11px 14px; border-radius:15px 0 0 15px;}}
    .nc .body {{padding: 16px 19px 15px;}}
    .nc .panel {{background: #{card}; border:1px solid #{edge}; border-radius:13px; padding:13px 15px;
           box-shadow: 0 1px 2px rgba(10,25,48,0.035);}}
    .nc .inset {{background: #{track}; border-radius:8px; padding:3px;}}
    .nc .tile {{padding: 10px 12px;}}
    .nc .h1 {{font-size:22px;font-weight:800;letter-spacing:-0.65px;}}
    .nc .brand {{font-size:17px; font-weight:800;letter-spacing:-0.45px;}}
    .nc .h2 {{font-size:15px;font-weight:700;}}
    .nc .number {{font-size:28px;font-weight:800;letter-spacing:-0.9px;font-feature-settings:"tnum";}}
    .nc .rpm {{font-weight:700; font-feature-settings:"tnum";}}
    .nc .minor {{color: #{muted};font-size:13px;}}
    .nc .small {{color: #{muted};font-size:12px;font-weight:600;}}
    .nc .online {{color: #{green};font-size:12px;font-weight:700;}}
    .nc .warning {{color: #{warn};background: #{amber}; padding:7px 10px;border-radius:8px;font-weight:600;font-size:13px;}}
    .nc .blue {{color: #{blue}; font-weight:700;}}
    .nc .railgroup {{padding: 0 5px;}}
    .nc button {{color: #{ink}; background: #{card}; box-shadow:0 1px 2px rgba(20,35,70,.055);
       border:1px solid #{edge}; border-radius:8px; padding:6px 11px; min-height:18px; min-width:0;
       font-size:13px;font-weight:600;}}
    .nc button:hover {{background: #{pale}; color: #{blue};}}
    .nc button:disabled {{opacity:.55;}}
    .nc button:focus-visible {{outline: 2px solid #499afa;outline-offset:1px;}}
    .nc button.primary {{background:linear-gradient(to bottom,#218afd,#0872e9); color:white; border-color:#0876f2;}}
    .nc button.primary:hover {{background:#0067da;}}
    .nc button.quiet, .nc button.nav, .nc button.segment, .nc button.keys {{background:transparent; border:none; box-shadow:none;}}
    .nc button.quiet {{padding:3px 6px;color:#{blue};}}
    .nc button.nav {{padding:7px 9px; font-size:14px; font-weight:500; border-radius:8px;}}
    .nc button.nav:hover, .nc button.quiet:hover, .nc button.keys:hover {{background:rgba(116,138,170,.13);}}
    .nc button.nav.selected {{background:#1879ee; color:white;font-weight:700;}}
    .nc button.segment {{padding:4px 11px; color:#{muted}; min-height:17px; border-radius:6px;}}
    .nc button.segment:hover {{color:#{ink};}}
    .nc button.segment.selected {{background:#{thumb};color:#{ink};box-shadow:0 1px 3px rgba(0,0,0,.14);}}
    .nc button.segment.boosted {{background:#ff963a;color:#2f1b00;}}
    .nc button.keys {{padding: 0;}}
    .nc button.dot {{min-width:12px;min-height:12px; padding:0; border-radius:50%;border:none; box-shadow:inset 0 0 0 1px rgba(0,0,0,.08);}}
    .nc button.dot:hover {{box-shadow: inset 0 0 0 3px rgba(0,0,0,.19);}}
    .nc button.red {{background:#ff6058;}} .nc button.yellow {{background:#ffbd44;}} .nc button.green {{background:#29c743;}}
    .nc separator {{min-height:1px; min-width:1px; background:#{edge};}}
    .nc scale {{padding:6px;}} .nc scale trough {{background:#{track}; border:none;min-height:5px;}}
    .nc scale highlight {{background:#2487f5;min-height:5px;}} .nc scale slider {{background:white;border:1px solid #ced5df;}}
    .nc .widget {{background:#{card};padding:12px 14px;border-radius:17px;border:1px solid #{edge};}}
    .nc .widget .number {{font-size:24px;}}
    .nc .widget button {{font-size:12px;padding:4px 8px;}}
    .nc .widget button.dot {{min-height:12px;min-width:12px;padding:0;}}
    .nc .widget .warning {{padding:4px 7px;font-size:12px;}}
    .nc .keyboard {{background:#1e2532; border-radius:10px; padding:6px;}}
    .nc .hex {{color:#{ink};background:#{track}; padding:4px; border-radius:6px; border:1px solid transparent;
               font: 13px monospace; min-height:18px;}}
    .nc .hex.invalid {{border-color:#f06054;}}
    .nc .hex:focus-within {{border-color:#{blue};}}
    .nc .graph {{padding:12px 14px;}}
    .nc dropdown popover label {{color: @theme_fg_color;}}
    """.encode()


def box(horizontal, spacing=8, style=''):
    b = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL if horizontal else Gtk.Orientation.VERTICAL, spacing=spacing)
    for key in style.split():
        b.add_css_class(key)
    return b


def row(spacing=8, style=''):
    return box(True, spacing, style)


def column(spacing=8, style=''):
    return box(False, spacing, style)


def place(parent, *children):
    for child in children:
        parent.append(child)
    return parent


def label(text='', style='', expand=False, wrap=False):
    l = Gtk.Label(label=text, xalign=0, hexpand=expand)
    if style:
        l.add_css_class(style)
    if wrap:
        l.set_wrap(True)
        l.set_max_width_chars(53)
    return l


def button(title, callback, style='', tip=None):
    b = Gtk.Button(focus_on_click=False)
    if isinstance(title, str):
        if title:
            b.set_label(title)
    else:
        b.set_child(title)
    for key in style.split():
        b.add_css_class(key)
    if 'dot' in style.split():
        b.set_valign(Gtk.Align.CENTER)
    b.connect('clicked', lambda *_: callback())
    if tip:
        b.set_tooltip_text(tip)
        b.update_property([Gtk.AccessibleProperty.LABEL],[tip])
    return b


def slider(low, high, value):
    widget = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, 1)
    widget.set_value(value)
    widget.set_hexpand(True)
    return widget


def handle(child):
    drag = Gtk.WindowHandle()
    drag.set_child(child)
    return drag


def image(name, size=16):
    i = Gtk.Image.new_from_icon_name(name)
    i.set_pixel_size(size)
    return i


def logo(size):
    path = Path(__file__).resolve().parents[1]/'packaging/nitrochill.svg'
    if hasattr(__loader__, 'archive'):
        loader=GdkPixbuf.PixbufLoader.new_with_type('svg')
        loader.set_size(size*2,size*2)
        loader.write(pkgutil.get_data(__name__,'nitrochill.svg'))
        loader.close()
        i=Gtk.Image.new_from_paintable(Gdk.Texture.new_for_pixbuf(loader.get_pixbuf()))
    elif path.is_file():
        i = Gtk.Image.new_from_file(str(path))
    else:
        i = image('nitrochill',size)
    i.set_pixel_size(size)
    return i


def select(buttons, value):
    for k,b in buttons.items():
        if k == value:
            b.add_css_class('selected')
        else:
            b.remove_css_class('selected')


def segments(labels, action, equal=False):
    group = row(2,'inset')
    group.set_homogeneous(equal)
    buttons = {}
    for k,name in labels:
        buttons[k] = button(name, lambda v=k: action(v), 'segment')
        group.append(buttons[k])
    return group,buttons


def paint_icon(_, cr, w, h, index):
    cr.scale(w / 24, h / 24)
    graphs.ink(cr,TINTS[index])
    for j,(x,y) in enumerate(((18,6),(18,18),(6,18),(6,6))):
        cr.arc(x,y,6,(j-1)*math.pi/2,j*math.pi/2)
    cr.fill()
    cr.set_source_rgb(1,1,1)
    cr.set_line_width(1.65)
    cr.set_line_cap(1)
    if index == 0:
        for i in (5,13):
            for j in (5,13):
                cr.rectangle(i,j,6,6)
        cr.fill()
    elif index == 1:
        cr.translate(12,12)
        for _ in range(4):
            cr.move_to(-1,-2)
            cr.curve_to(-6,-7,1,-10,4,-6)
            cr.line_to(1,-2)
            cr.fill()
            cr.rotate(math.pi/2)
        cr.arc(0,0,1.4,0,2*math.pi)
        cr.fill()
    elif index == 2:
        for i,l in enumerate((5,9,7,13)):
            cr.move_to(6+4*i,18)
            cr.rel_line_to(0,-l)
            cr.stroke()
    elif index == 3:
        cr.rectangle(4,6,16,12)
        cr.stroke()
        for i in range(4):
            for j in range(2):
                cr.rectangle(6.7+3*i,8.5+2.9*j,1.6,1.4)
        cr.rectangle(8,14.4,8,1.3)
        cr.fill()
    else:
        for j,x in enumerate((9,15,11)):
            y=6+6*j
            cr.move_to(5,y)
            cr.line_to(19,y)
            cr.stroke()
            cr.arc(x,y,2.5,0,2*math.pi)
            cr.fill()


def icon(index):
    area=Gtk.DrawingArea(content_width=21,content_height=21, valign=Gtk.Align.CENTER)
    area.set_draw_func(paint_icon,index)
    return area


def demo():
    return dict(cpu=74.3,cpu_load=59,gpu=72,gpu_load=97,igpu=64.1,igpu_load=18,
                cpu_rpm=5460,gpu_rpm=6080,mode='smart',remaining=0,requested='turbo',
                reason='NVIDIA load',gpu_state='active',lighting='',trip='',light_error='',
                curve_supported=True,smooth=True,version=chill.VERSION)


class Window:
    def __init__(self, app, preview=False, observe=False, widget=False):
        self.app, self.preview, self.observe = app,preview,observe
        try:
            prefs=json.loads(chill.read(PREFS))
            if not isinstance(prefs,dict):
                prefs={}
        except ValueError:
            prefs={}
        self.dark = prefs.get('dark') is True
        self.widget_first = prefs.get('widget') is True
        self.window_period = prefs.get('period',300)
        if self.window_period not in graphs.PERIODS:
            self.window_period=300
        self.provider=Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(),self.provider,800)
        self.win=Gtk.ApplicationWindow(application=app,title='NitroChill',decorated=False)
        self.win.set_default_size(736,516)
        self.win.add_css_class('nc')
        self.win.set_icon_name('nitrochill')
        self.win.connect('close-request',self.close)
        shell=row(0,'shell')
        shell.set_overflow(Gtk.Overflow.HIDDEN)
        self.win.set_child(shell)
        rail=column(6,'rail')
        rail.set_hexpand(False)
        rail.set_size_request(146,-1)
        shell.append(rail)
        dots=place(row(8,'railgroup'),button('',self.win.close,'dot red','Close'),
                   button('',self.win.minimize,'dot yellow','Minimize'),
                   button('',self.zoom,'dot green','Maximize or restore'))
        rail.append(handle(dots))
        brand=place(row(7,'railgroup'),logo(31),label('NitroChill','brand'))
        brand.set_margin_top(11)
        brand.set_margin_bottom(14)
        rail.append(handle(brand))
        self.nav={}
        for i,name in enumerate(PAGES):
            if i==4:
                filler = Gtk.WindowHandle(vexpand=True)
                rail.append(filler)
            inner=place(row(9),icon(i),label(name,'',True))
            self.nav[name]=button(inner,lambda n=name:self.page(n),'nav',name)
            rail.append(self.nav[name])
        model = 'AN515-45' if preview else chill.read(chill.DMI/'product_name').split(' ')[-1]
        meta=column(4,'railgroup')
        meta.set_margin_top(7)
        self.controller=label('','small')
        place(meta,label(model,'rpm'),self.controller)
        rail.append(meta)
        body=column(10,'body')
        body.set_hexpand(True)
        shell.append(body)
        self.heading=label('Overview','h1',True)
        self.badge=label('','online')
        mini=button(place(row(5),image('view-restore-symbolic',14),label('Widget')),
                    self.toggle_widget,'','Show or hide the mini widget')
        body.append(handle(place(row(12),self.heading,self.badge,mini)))
        self.warning=label('','warning',True,True)
        body.append(self.warning)
        scroll=Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,vexpand=True)
        self.stack=Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,
                             transition_duration=110, vhomogeneous=False, hhomogeneous=False)
        scroll.set_child(self.stack)
        self.scroll=scroll
        body.append(scroll)
        self.notice=label('','minor',True,True)
        self.notice.set_visible(False)
        self.notice_id=None
        body.append(self.notice)
        self.colors=chill.COLORS.copy()
        self.smooth=False
        self.local=chill.History()
        self.last_read=0
        self.data={}
        self.first_update=True
        self.mode_groups=[]
        self.settings_appearance=None
        self.known_light=None
        self.chart=graphs.Chart()
        self.chart.set_content_height(242)
        self.small_chart=graphs.Chart()
        self.small_chart.set_content_height(151)
        self.curve_plot=graphs.Chart(True)
        self.curve_plot.set_content_height(157)
        self.samples=graphs.simulated() if preview else []
        if self.samples:
            self.samples[-1].update(demo())
        for name,make in zip(PAGES,(self.overview,self.cooling,self.history,self.keyboard,self.settings)):
            self.stack.add_named(make(),name)
        self.widget=None
        self.widget_items={}
        self.page('Overview')
        self.theme(self.dark,False)
        self.update()
        if widget or (self.widget_first and not preview):
            self.open_widget()
        else:
            self.win.present()
        GLib.timeout_add_seconds(1,self.update)

    def zoom(self):
        if self.win.is_maximized():
            self.win.unmaximize()
        else:
            self.win.maximize()

    def close(self,*_):
        if self.widget:
            self.win.set_visible(False)
            return True
        self.app.quit()
        return False

    def page(self,name):
        self.heading.set_text(name)
        self.stack.set_visible_child_name(name)
        select(self.nav,name)
        self.scroll.get_vadjustment().set_value(0)
        self.notice.set_visible(False)

    def tell(self,message):
        self.notice.set_text(message)
        self.notice.set_visible(True)
        if self.notice_id:
            GLib.source_remove(self.notice_id)
        def hide():
            self.notice.set_visible(False)
            self.notice_id=None
            return False
        self.notice_id=GLib.timeout_add_seconds(5,hide)

    def save(self):
        if self.preview:
            return
        try:
            PREFS.parent.mkdir(parents=True,exist_ok=True)
            chill.atomic(PREFS,json.dumps(dict(dark=self.dark,widget=self.widget_first,period=self.window_period)))
        except OSError:
            self.tell('Could not save display preferences.')

    def theme(self,dark,save=True):
        self.dark=dark
        self.provider.load_from_data(css(DARK if dark else LIGHT))
        select(self.settings_appearance,dark)
        for chart in [self.chart,self.curve_plot,self.small_chart]:
            chart.dark=dark
            chart.queue_draw()
        if save:
            self.save()

    def mode_picker(self):
        group,buttons=segments([('smart','Smart Fan'),('auto','Acer Auto'),('turbo','Turbo · 5 min')],self.send,True)
        self.mode_groups.append(buttons)
        return group

    def overview(self):
        top=row(9)
        top.set_homogeneous(True)
        self.cards={}
        for i,(key,title) in enumerate(graphs.TEMPS):
            card=column(4,'panel tile')
            value=label('','number',True)
            load=label('','small')
            dot=Gtk.DrawingArea(content_width=9,content_height=9,valign=Gtk.Align.CENTER)
            load.set_tooltip_text(title+' utilization')
            dot.set_draw_func(self.dot,i)
            spark=Gtk.DrawingArea(content_width=47,content_height=25,valign=Gtk.Align.CENTER)
            spark.set_draw_func(self.spark,key,i)
            place(card,place(row(5),dot,label(title,'rpm',True),load),place(row(2),value,spark))
            self.cards[key]=value,load,spark
            top.append(card)
        self.requested=label('','blue',True)
        self.rpm=label('','rpm')
        self.overview_reason=label('','minor',True,True)
        cooling=place(column(8,'panel'),place(row(7),icon(1),self.requested,self.rpm),self.mode_picker())
        self.summary=label('','small',True)
        title=place(row(10),label('Temperatures','h2'),self.summary,
                    button('History  ›',lambda:self.page('History'),'quiet'))
        graph=place(column(4,'panel graph'),title,self.small_chart)
        return place(column(10),top,cooling,graph,self.overview_reason)

    def dot(self,_,cr,w,h,i):
        graphs.ink(cr,graphs.palette(self.dark)[i])
        cr.arc(w/2,h/2,4,0,math.pi*2)
        cr.fill()

    def spark(self,_,cr,w,h,key,i):
        values=[r.get(key) for r in self.samples[-36:]]
        if len(values)<2:
            return
        nums=[v for v in values if v is not None]
        if not nums:
            return
        floor=min(nums)-1
        span=max(5,max(nums)-floor+1)
        graphs.ink(cr,graphs.palette(self.dark)[i])
        cr.set_line_width(1.8)
        cr.set_line_join(1)
        gap=True
        for index,v in enumerate(values):
            if v is None:
                gap=True
                continue
            (cr.move_to if gap else cr.line_to)(1+(w-2)*index/(len(values)-1),h-2-(h-4)*(v-floor)/span)
            gap=False
        cr.stroke()

    def cooling(self):
        self.cool_status=label('','minor',True,True)
        self.cool_rpm=label('','rpm')
        head=place(row(),label('Fan control','h2',True),self.cool_rpm)
        modes=place(column(8,'panel'),head,self.mode_picker(),self.cool_status)
        self.curve_btn=button('Enable',self.toggle_curve)
        self.curve_tip=label('','minor',True,True)
        self.curve_panel=place(column(5,'panel graph'),
            place(row(),label('Smooth curve','h2',True),self.curve_btn),self.curve_plot,self.curve_tip)
        self.safety=label('Smart Fan goes straight to maximum on sustained 90% load, high temperatures or NVIDIA throttling.','minor',True,True)
        return place(column(10),modes,self.curve_panel,self.safety)

    def toggle_curve(self):
        self.send('curve off' if self.smooth else 'curve on')

    def history(self):
        metric,self.metrics=segments([(False,'Temperature'),(True,'Fan speed')],self.set_metric)
        select(self.metrics,False)
        period,self.periods=segments(zip(graphs.PERIODS,['1m','5m','15m','1h']),self.set_period)
        select(self.periods,self.window_period)
        self.chart.seconds=self.window_period
        self.stats=label('','minor',True)
        self.export=button('Export CSV…',self.export_csv)
        self.history_hint=label('Hover to inspect a sample. Orange marks NVIDIA thermal throttling.','minor',True,True)
        panel=place(column(11,'panel'),place(row(4),metric,Gtk.Box(hexpand=True),period),self.chart,
                    Gtk.Separator(),place(row(),self.stats,self.export))
        return place(column(11),panel,self.history_hint)

    def set_metric(self,rpm):
        self.chart.rpm=rpm
        select(self.metrics,rpm)
        self.graph_update()

    def set_period(self,seconds):
        self.window_period=seconds
        self.chart.seconds=seconds
        select(self.periods,seconds)
        self.graph_update()
        self.save()

    def graph_update(self):
        for chart in (self.chart,self.small_chart):
            chart.samples=self.samples
            chart.queue_draw()
        self.export.set_sensitive(bool(self.samples) and not self.preview)
        if not self.samples:
            self.summary.set_text('No data')
            self.stats.set_text('No history yet')
            return
        end=self.samples[-1]['timestamp']
        self.summary.set_text('Last '+graphs.duration(min(300,end-self.samples[0]['timestamp'])))
        shown=[r for r in self.samples if end-r['timestamp'] <= self.chart.seconds]
        metric=graphs.FANS if self.chart.rpm else graphs.TEMPS
        vals=[r[k] for r in shown for k,_ in metric if r.get(k) is not None]
        peak=(f'{max(vals):g}'+(' rpm' if self.chart.rpm else '°C')) if vals else '—'
        self.stats.set_text(f'{len(shown)} samples   ·   Peak {peak}')

    def export_csv(self):
        dialog=Gtk.FileDialog(title='Export sensor readings',initial_name='nitrochill.csv')
        data=self.samples.copy()
        def finish(source,result):
            try:
                target=source.save_finish(result)
                path=target.get_path()
                if not path:
                    self.tell('Choose a local folder.')
                    return
                with open(path,'w',encoding='utf-8',newline='') as f:
                    writer=csv.DictWriter(f,fieldnames=chill.HISTORY_KEYS,extrasaction='ignore')
                    writer.writeheader()
                    writer.writerows(data)
                self.tell('Saved all available samples.')
            except GLib.Error:
                pass
            except OSError as e:
                self.tell(str(e))
        dialog.save(self.win,None,finish)

    def keyboard(self):
        self.effect=Gtk.DropDown.new_from_strings(chill.EFFECTS)
        self.direction=Gtk.DropDown.new_from_strings(['Left','Right'])
        self.effect.set_tooltip_text('Lighting effect')
        self.direction.set_tooltip_text('Effect direction')
        third=place(row(),label('Effect','h2',True),self.effect,self.direction)
        keys=row(2,'keyboard')
        keys.set_homogeneous(True)
        codes=row(8)
        codes.set_homogeneous(True)
        self.zones=[]
        self.hexes=[]
        self.syncing=False
        for i in range(4):
            canvas=Gtk.DrawingArea(content_height=72,content_width=90)
            canvas.set_draw_func(self.draw_zone,i)
            zone=button(canvas,lambda n=i:self.pick(n),'keys',f'Choose zone {i+1} color')
            self.zones.append(zone)
            keys.append(zone)
            code=Gtk.Entry(max_length=7, width_chars=7, max_width_chars=7, xalign=0.5, hexpand=True)
            code.add_css_class('hex')
            code.set_tooltip_text(f'Zone {i+1} · six-digit hex color')
            code.connect('changed', self.edit_color, i)
            codes.append(code)
            self.hexes.append(code)
        self.info=label('','minor',True,True)
        self.bright=slider(0,100,85)
        self.speed=slider(1,9,4)
        self.percent=label('85%','rpm')
        self.rate=label('4','rpm')
        self.apply=button('Apply lighting',self.apply_rgb,'primary')
        self.uniform=button('Copy first color to all',self.copy_first,'quiet')
        self.effect.connect('notify::selected',self.refresh)
        self.bright.connect('value-changed',self.refresh)
        self.speed.connect('value-changed',self.refresh)
        self.refresh()
        for item in (self.percent,self.rate):
            item.set_width_chars(4)
        light=label('Brightness')
        speed=label('Speed')
        for title in (light,speed):
            title.set_width_chars(11)
        return place(column(11),place(column(12,'panel'),third,keys,codes,self.info),
            place(column(10,'panel'),place(row(),light,self.bright,self.percent),Gtk.Separator(),
                  place(row(),speed,self.speed,self.rate)),
            place(row(),self.uniform,Gtk.Box(hexpand=True),self.apply))

    def edit_color(self, entry, index):
        if self.syncing:
            return
        code=entry.get_text().removeprefix('#')
        if re.fullmatch(r'[0-9a-fA-F]{6}',code):
            self.colors[index]=code.upper()
            entry.remove_css_class('invalid')
            self.refresh(sync=False)
        else:
            entry.add_css_class('invalid')
        self.validate_colors()

    def validate_colors(self):
        invalid=any(e.get_visible() and e.has_css_class('invalid') for e in self.hexes)
        self.apply.set_sensitive(bool(self.data) and not self.observe and not invalid)
        self.apply.set_tooltip_text('Enter six hex digits per zone.' if invalid else 'Save lighting to this laptop')

    def refresh(self, source=None, *_, sync=True):
        mode = self.effect.get_selected()
        self.direction.set_sensitive(mode in (3, 4))
        self.speed.set_sensitive(mode != 0)
        self.rate.set_text(str(int(self.speed.get_value())) if mode else '—')
        self.syncing=True
        for i,entry in enumerate(self.hexes):
            entry.set_visible(mode == 0 or (i == 0 and mode not in (2,3)))
            if sync and source not in (self.speed,self.bright):
                entry.set_text('#'+self.colors[i])
                entry.remove_css_class('invalid')
        self.syncing=False
        self.validate_colors()
        self.uniform.set_visible(mode == 0)
        self.direction.set_visible(mode in (3,4))
        self.percent.set_text(f'{int(self.bright.get_value())}%')
        if mode == 0:
            self.info.set_text('Click a zone or enter its hex color. Zones run from left to right.')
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

    def copy_first(self):
        self.colors=[self.colors[0]]*4
        self.refresh()

    def settings(self):
        appearance,self.settings_appearance=segments([(False,'Light'),(True,'Dark')],self.theme)
        startup,self.startup=segments([(False,'Dashboard'),(True,'Widget')],self.change_start)
        select(self.startup,self.widget_first)
        self.backend=label('','rpm')
        self.graph_info=label('','minor',True,True)
        choices=place(column(12,'panel'),
                      place(row(),label('Appearance','',True),appearance),Gtk.Separator(),
                      place(row(),label('Open in','',True),startup))
        about=place(column(12,'panel'),
                    place(row(),label('Dashboard','',True),label('NitroChill  '+chill.VERSION,'rpm')),Gtk.Separator(),
                    place(row(),label('Cooling service','',True),self.backend),
                    self.graph_info)
        def website(path):
            Gtk.UriLauncher(uri='https://github.com/sachindots/NitroChill/'+path).launch(self.win,None,None)
        help_row=place(row(),button('User guide  ↗',lambda:website('blob/main/docs/GUIDE.md')),
                       button('Releases  ↗',lambda:website('releases')))
        return place(column(12),label('Display','h2'),choices,label('About this laptop','h2'),about,help_row)

    def change_start(self,widget):
        self.widget_first=widget
        select(self.startup,widget)
        self.save()

    def toggle_widget(self):
        if self.widget:
            self.widget.close()
        else:
            self.open_widget()

    def open_widget(self):
        self.widget=Gtk.ApplicationWindow(application=self.app,title='NitroChill Widget',
                                          decorated=False,resizable=False)
        self.widget.set_default_size(300,-1)
        self.widget.add_css_class('nc')
        self.widget.connect('close-request',self.widget_closed)
        shell=column(9,'widget')
        self.widget.set_child(shell)
        close=button('',self.widget.close,'dot red','Close widget')
        show=button(image('view-fullscreen-symbolic',14),self.win.present,'quiet','Open dashboard')
        self.widget_mode=label('','small')
        bar=place(row(7),close,logo(19),label('NitroChill','rpm',True),self.widget_mode,show)
        shell.append(handle(bar))
        cards=row(14)
        cards.set_homogeneous(True)
        for i,(key,caption) in enumerate(graphs.TEMPS[:2]):
            value=label('','number',True)
            rpm=label('','small')
            graph=Gtk.DrawingArea(content_width=50,content_height=24,valign=Gtk.Align.CENTER)
            graph.set_draw_func(self.spark,key,i)
            self.widget_items[key]=value,rpm,graph
            cards.append(place(column(1),place(row(4),label(caption,'small',True),rpm),place(row(5),value,graph)))
        self.widget_warning=label('','warning')
        self.quick=button('Turbo · 5 min',self.quick_toggle,'primary')
        self.widget_state=label('','minor',True)
        place(shell,cards,self.widget_warning,place(row(6),self.widget_state,self.quick))
        self.widget_refresh()
        self.widget.present()

    def widget_closed(self,*_):
        self.widget=None
        self.widget_items={}
        if not self.win.get_visible():
            self.app.quit()
        return False

    def quick_toggle(self):
        self.send(self.data.get('mode','smart') if self.data.get('remaining') else 'turbo')

    @staticmethod
    def temperature(s,key):
        if s.get(key) is not None:
            return f'{s[key]:.0f}°C'
        return 'Asleep' if key=='gpu' and s.get('gpu_state')=='asleep' else '—'

    def widget_refresh(self):
        if not self.widget:
            return
        s=self.data
        for key,(temp,rpm,graph) in self.widget_items.items():
            temp.set_text(self.temperature(s,key))
            n=s.get(key+'_rpm')
            rpm.set_text(f'{n:,} rpm' if n is not None else '—')
            graph.queue_draw()
        warning='Check fans · zero RPM' if s.get('trip') else (
                'GPU thermal throttling' if s.get('thermal_slowdown') else 'Check cooling' if s.get('warning') else '')
        self.widget_warning.set_text(warning)
        self.widget_warning.set_visible(bool(warning))
        remaining=s.get('remaining',0)
        self.quick.set_label(f'Cancel {remaining//60}:{remaining%60:02d}' if remaining else 'Turbo · 5 min')
        self.quick.set_sensitive(bool(s) and not self.observe and not s.get('trip'))
        self.widget_mode.set_text('Preview' if self.preview else 'Read only' if self.observe else self.mode_text())
        self.widget_state.set_text(self.output_text() if s else 'Service offline')

    def mode_text(self):
        if self.data.get('remaining'):
            return 'Timed Turbo'
        if not self.data:
            return 'Offline'
        return 'Smart Fan' if self.data.get('mode')=='smart' else 'Acer Auto'

    def output_text(self):
        mode=self.data.get('requested','auto')
        return 'Maximum' if mode=='turbo' else f'{mode}% target' if mode.isdigit() else 'Firmware control'

    def send(self, command):
        if self.observe:
            return
        if self.preview:
            self.tell('Preview only. No commands sent.')
            return
        try:
            chill.request(command)
            if command.startswith('rgb'):
                self.tell('Lighting saved.')
            elif command == 'curve on':
                self.tell('Smooth curve enabled for Smart Fan.')
            self.update()
        except (OSError,ValueError) as err:
            self.tell(f'Change failed. {err}')
            if self.widget:
                self.widget_warning.set_text('Change failed · check service')
                self.widget_warning.set_visible(True)

    def update(self):
        s=demo() if self.preview else chill.status()
        if not self.first_update and s==self.data and self.last_read==s.get("timestamp",0):
            return True
        self.first_update=False
        self.data=s.copy()
        if not s:
            self.last_read=0
            self.local=chill.History()
            self.samples=[]
        if not self.preview and s and s.get('timestamp')!=self.last_read:
            self.last_read=s['timestamp']
            records=chill.history() if s.get('version') else []
            if not records:
                self.local.add(s)
                records=[dict(zip(chill.HISTORY_KEYS,r)) for r in self.local.records]
            self.samples=records
        self.graph_update()
        self.widget_refresh()
        for key,(value,load,graph) in self.cards.items():
            value.set_text(self.temperature(s,key))
            pct=s.get(key+'_load')
            load.set_text(f'{pct}%' if pct is not None else '—')
            graph.queue_draw()
        self.badge.set_text('Preview' if self.preview else 'Offline' if not s else 'Read only' if self.observe else '●  Live')
        version=s.get('version','0.2.x') if s else 'Offline'
        self.controller.set_text('Service  '+version)
        self.backend.set_text(version)
        self.graph_info.set_text('Start the cooling service to see live readings.' if not s else
                                 'The service keeps up to an hour of history while running.' if s.get('version') else
                                 'History builds while the dashboard or widget is open. Upgrade when idle for background history and the optional fan curve.')
        self.nav['Keyboard'].set_visible(not s.get('native'))
        if s.get('native') and self.heading.get_text()=='Keyboard':
            self.page('Overview')
        self.curve_panel.set_visible(not s.get('native'))
        self.smooth=s.get('smooth',False)
        supports=s.get('curve_supported',False)
        self.curve_btn.set_sensitive(supports and not self.observe)
        self.curve_btn.set_label(('Disable' if self.smooth else 'Enable') if supports else 'Preview only')
        self.curve_tip.set_text('Experimental · Both fans follow the higher demand. Check actual RPM when enabling.' if supports else
                                'Preview only. Upgrade the driver when the laptop is idle to enable intermediate speeds.')
        self.validate_colors()
        warn=s.get('trip') or s.get('warning') or s.get('light_error','')
        if not s:
            warn='Cooling service offline. Run nitrochill check in a terminal.'
        self.warning.set_text(warn)
        self.warning.set_visible(bool(warn))
        remaining=s.get('remaining',0)
        for buttons in self.mode_groups:
            for btn in buttons.values():
                btn.set_sensitive(bool(s) and not self.observe)
            buttons['turbo'].set_sensitive(bool(s) and not self.observe and not s.get('trip'))
            buttons['turbo'].set_label(f'Turbo  {remaining//60}:{remaining%60:02d}' if remaining else 'Turbo · 5 min')
            select(buttons,'turbo' if remaining else s.get('mode'))
            if remaining:
                buttons['turbo'].add_css_class('boosted')
            else:
                buttons['turbo'].remove_css_class('boosted')
        if not s:
            self.requested.set_text('Unavailable')
            self.rpm.set_text('—')
            self.cool_rpm.set_text('—')
            self.cool_status.set_text('No current readings')
            self.overview_reason.set_text('')
            return True
        if self.known_light!=s['lighting']:
            self.known_light=s['lighting']
            if s['lighting']:
                fields=s['lighting'].split()
                self.colors=fields[5:]
                self.effect.set_selected(int(fields[1]))
                self.speed.set_value(int(fields[2]))
                self.bright.set_value(int(fields[3]))
                self.direction.set_selected(int(fields[4])-1)
                self.refresh()
        rpm=lambda k: '—' if s[k] is None else f'{s[k]:,}'
        for dest in [self.rpm,self.cool_rpm]:
            dest.set_text(f"CPU  {rpm('cpu_rpm')} rpm      GPU  {rpm('gpu_rpm')} rpm")
        self.requested.set_text(self.output_text())
        self.cool_status.set_text(self.output_text()+'  ·  '+s['reason'])
        self.overview_reason.set_text(self.mode_text()+'  ·  '+s['reason'] if not warn else '')
        self.overview_reason.set_visible(not warn)
        return True


def run(preview=False,observe=False,widget=False):
    isolated = preview or observe
    flags = Gio.ApplicationFlags.HANDLES_COMMAND_LINE
    if isolated:
        flags |= Gio.ApplicationFlags.NON_UNIQUE
    app=Gtk.Application(application_id='io.github.sachindots.NitroChill',flags=flags)
    Gtk.Window.set_default_icon_name('nitrochill')

    def launch(application,command):
        mini = '--widget' in command.get_arguments()
        if not hasattr(application,'window'):
            application.window=Window(application,preview,observe,mini)
        elif mini:
            if application.window.widget:
                application.window.widget.present()
            else:
                application.window.open_widget()
        else:
            application.window.win.present()
        return 0

    app.connect('command-line',launch)
    return app.run(['nitrochill','--widget'] if widget else ['nitrochill'])


if __name__=='__main__':
    sys.exit(run('--preview' in sys.argv,'--observe' in sys.argv,'--widget' in sys.argv))

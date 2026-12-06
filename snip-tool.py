#!/usr/bin/env python3
"""Simple snipping tool for Ubuntu Wayland (GNOME).
Select an area -> draw on it -> Copy (Ctrl+C) or Save (Ctrl+S).
"""
import io, math, os, subprocess, time
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GdkPixbuf, Gio, GLib
import cairo

SAVE_DIR = os.path.expanduser("~/Pictures/Screenshots")

COLOURS = [("red", "#ef4444"), ("orange", "#f97316"), ("yellow", "#facc15"),
           ("green", "#22c55e"), ("cyan", "#06b6d4"), ("blue", "#3b82f6"),
           ("purple", "#a855f7"), ("pink", "#ec4899"), ("black", "#111111"),
           ("white", "#ffffff")]
HL_COLOURS = [("yellow", "#facc15"), ("lime", "#a3e635"), ("green", "#4ade80"),
              ("cyan", "#22d3ee"), ("pink", "#f472b6"), ("orange", "#fb923c")]
SIZES = [("Thin", 2), ("Medium", 4), ("Thick", 8)]

CSS = """
.canvas-bg { background: #2b2b2f; }
.canvas { box-shadow: 0 4px 18px rgba(0,0,0,0.55); }
.statusbar { background: #232326; color: #b8b8c0; padding: 6px 12px; font-size: 90%; }
.swatch { min-width: 22px; min-height: 22px; padding: 0; margin: 0 3px;
          border-radius: 50%; background-image: none; border: 2px solid transparent; }
.swatch:checked { border-color: #ffffff; box-shadow: 0 0 0 1px #000000; }
""" + "\n".join(f"#sw-{n} {{ background-color: {c}; }}" for n, c in COLOURS) + "\n" + \
    "\n".join(f"#hl-{n} {{ background-color: {c}; }}" for n, c in HL_COLOURS)


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def capture_portal(interactive=False):
    """Ask the desktop portal for an interactive area screenshot. Returns file path or None."""
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    token = "snip%d" % os.getpid()
    sender = bus.get_unique_name()[1:].replace(".", "_")
    req_path = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"
    result = {}
    loop = GLib.MainLoop()

    def on_response(conn, s, p, i, sig, params):
        code, res = params.unpack()
        result["code"] = code
        result["uri"] = res.get("uri")
        loop.quit()

    sub = bus.signal_subscribe(
        "org.freedesktop.portal.Desktop", "org.freedesktop.portal.Request",
        "Response", req_path, None, Gio.DBusSignalFlags.NONE, on_response)
    opts = {"interactive": GLib.Variant("b", interactive),
            "handle_token": GLib.Variant("s", token)}
    bus.call_sync(
        "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
        "org.freedesktop.portal.Screenshot", "Screenshot",
        GLib.Variant("(sa{sv})", ("", opts)), None, Gio.DBusCallFlags.NONE, -1, None)
    loop.run()
    bus.signal_unsubscribe(sub)
    if result.get("code") != 0 or not result.get("uri"):
        return None
    return Gio.File.new_for_uri(result["uri"]).get_path()


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def stroke_hit(stroke, px, py):
    kind, rgb, width, data = stroke
    if kind == "hl":
        width = width * 5
    tol = 8 + width / 2
    if kind in ("pen", "hl"):
        if len(data) == 1:
            return math.hypot(px - data[0][0], py - data[0][1]) < tol
        return any(seg_dist(px, py, *data[i], *data[i + 1]) < tol for i in range(len(data) - 1))
    if kind == "arrow":
        return seg_dist(px, py, *data[0], *data[1]) < tol
    if kind == "box":
        (x0, y0), (x1, y1) = data
        edges = [(x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)]
        return any(seg_dist(px, py, *e) < tol for e in edges)
    if kind == "text":
        x, y, text, size = data
        cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1))
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(size)
        adv = cr.text_extents(text).x_advance
        return x - 4 <= px <= x + adv + 4 and y - 4 <= py <= y + size * 1.3 + 4
    return False


def _line(cr, pts, close=False, fill=False):
    cr.move_to(*pts[0])
    for p in pts[1:]:
        cr.line_to(*p)
    if close:
        cr.close_path()
    cr.fill() if fill else cr.stroke()


def icon_pen(cr):
    # pencil, tip pointing down-left
    cr.save()
    cr.translate(10, 10)
    cr.rotate(math.radians(135))
    cr.set_line_width(1.5)
    cr.rectangle(-8, -2.5, 11, 5)
    cr.stroke()
    _line(cr, [(-5, -2.5), (-5, 2.5)])
    _line(cr, [(3, -2.5), (8, 0), (3, 2.5)], close=True, fill=True)
    cr.restore()


def icon_hl(cr):
    # highlighter marker with a stripe underneath
    cr.save()
    cr.translate(10, 8)
    cr.rotate(math.radians(135))
    cr.set_line_width(1.5)
    cr.rectangle(-8, -3.5, 10, 7)
    cr.stroke()
    _line(cr, [(2, -3.5), (6, -2), (6, 2), (2, 3.5)], close=True, fill=True)
    cr.restore()
    cr.set_line_width(3)
    _line(cr, [(3, 18), (12, 18)])


def icon_arrow(cr):
    # bold arrow pointing up-right
    cr.save()
    cr.translate(10, 10)
    cr.rotate(math.radians(-45))
    cr.set_line_width(2.2)
    _line(cr, [(-7, 0), (2, 0)])
    _line(cr, [(8.5, 0), (2, -4.5), (2, 4.5)], close=True, fill=True)
    cr.restore()


def icon_box(cr):
    cr.set_line_width(1.8)
    cr.rectangle(3.5, 5.5, 13, 9)
    cr.stroke()


def icon_text(cr):
    cr.set_line_width(2.2)
    _line(cr, [(4, 5), (16, 5)])
    _line(cr, [(10, 5), (10, 16)])


def icon_erase(cr):
    # tilted eraser block (filled tip end) sitting on a line
    cr.save()
    cr.translate(10, 9)
    cr.rotate(math.radians(-35))
    cr.set_line_width(1.5)
    cr.rectangle(-8, -4, 16, 8)
    cr.stroke()
    cr.rectangle(-8, -4, 6, 8)
    cr.fill()
    cr.restore()
    cr.set_line_width(1.5)
    _line(cr, [(3, 18), (17, 18)])


TOOL_ICONS = {"pen": icon_pen, "hl": icon_hl, "arrow": icon_arrow, "box": icon_box,
              "text": icon_text, "erase": icon_erase}


def make_icon(btn, name):
    da = Gtk.DrawingArea()
    da.set_size_request(20, 20)

    def draw(w, cr):
        ctx = btn.get_style_context()
        Gdk.cairo_set_source_rgba(cr, ctx.get_color(btn.get_state_flags()))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        TOOL_ICONS[name](cr)

    da.connect("draw", draw)
    return da


class Snip(Gtk.Window):
    HINT = "Pen, Highlighter, Arrow, Box, Text or Eraser  •  Ctrl+C copy  •  Ctrl+S save  •  Ctrl+P print  •  Ctrl+Z undo  •  Esc close"

    def __init__(self, path):
        super().__init__(title="Snip")
        self.set_icon_name("edit-cut")
        self.img = cairo.ImageSurface.create_from_png(path)
        self.iw, self.ih = self.img.get_width(), self.img.get_height()
        self.strokes = []          # each: (kind, rgb, width, data)
        self.tool = "pen"
        self.editing_text = False
        self.colours = {"main": hex_rgb("#ef4444"), "hl": hex_rgb("#facc15")}
        self.colour = self.colours["main"]
        self.width = SIZES[1][1]
        self.drawing = False
        self.set_default_size(max(min(self.iw + 60, 1400), 1000), min(self.ih + 140, 900))

        prov = Gtk.CssProvider()
        prov.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        # header bar
        hb = Gtk.HeaderBar(show_close_button=True, title="Snip")
        self.set_titlebar(hb)

        copy_b = Gtk.Button(label="Copy")
        copy_b.get_style_context().add_class("suggested-action")
        copy_b.connect("clicked", self.copy)
        save_b = Gtk.Button(label="Save")
        save_b.connect("clicked", self.save)
        print_b = Gtk.Button.new_from_icon_name("document-print-symbolic", Gtk.IconSize.BUTTON)
        print_b.set_tooltip_text("Print or save as PDF (Ctrl+P)")
        print_b.connect("clicked", self.print_img)
        hb.pack_start(copy_b)
        hb.pack_start(save_b)
        hb.pack_start(print_b)

        undo_b = Gtk.Button.new_from_icon_name("edit-undo-symbolic", Gtk.IconSize.BUTTON)
        undo_b.set_tooltip_text("Undo (Ctrl+Z)")
        undo_b.connect("clicked", self.undo)
        clear_b = Gtk.Button.new_from_icon_name("user-trash-symbolic", Gtk.IconSize.BUTTON)
        clear_b.set_tooltip_text("Clear all drawing")
        clear_b.connect("clicked", self.clear)
        hb.pack_start(undo_b)
        hb.pack_start(clear_b)

        self.tool_btns = {}
        first_tool = [None]

        def tool_button(label, name):
            tb = Gtk.RadioButton.new_from_widget(first_tool[0])
            if first_tool[0] is None:
                first_tool[0] = tb
            tb.set_mode(False)
            tb.add(make_icon(tb, name))
            tb.set_tooltip_text(label)
            tb.connect("toggled", self.on_tool, name)
            self.tool_btns[name] = tb
            return tb

        def group(*widgets):
            g = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
            g.get_style_context().add_class("linked")
            for w in widgets:
                g.pack_start(w, False, False, 0)
            return g

        self.colour_btns = {}
        tools = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        # create Pen first so it is the default tool, then pack in display order
        pen_g = group(tool_button("Pen", "pen"),
                      self.colour_menu("main", COLOURS, "sw", 5))
        hl_g = group(tool_button("Highlighter", "hl"),
                     self.colour_menu("hl", HL_COLOURS, "hl", 3))
        other_g = group(tool_button("Arrow", "arrow"), tool_button("Box", "box"),
                        tool_button("Text", "text"), tool_button("Eraser", "erase"))
        for g in (hl_g, other_g, pen_g):
            tools.pack_start(g, False, False, 0)

        # pen size (right side, packed first so it sits furthest right)
        size_box = Gtk.ComboBoxText()
        for name, _ in SIZES:
            size_box.append_text(name)
        size_box.set_active(1)
        size_box.connect("changed", self.on_size)
        hb.pack_end(size_box)
        hb.pack_end(tools)

        # canvas
        self.area = Gtk.DrawingArea()
        self.area.get_style_context().add_class("canvas")
        self.area.set_size_request(self.iw, self.ih)
        self.area.set_halign(Gtk.Align.CENTER)
        self.area.set_valign(Gtk.Align.CENTER)
        self.area.set_margin_top(20)
        self.area.set_margin_bottom(20)
        self.area.set_margin_start(20)
        self.area.set_margin_end(20)
        self.area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                             Gdk.EventMask.BUTTON_RELEASE_MASK |
                             Gdk.EventMask.POINTER_MOTION_MASK)
        self.area.connect("draw", self.on_draw)
        self.area.connect("button-press-event", self.on_press)
        self.area.connect("motion-notify-event", self.on_motion)
        self.area.connect("button-release-event", self.on_release)

        sw = Gtk.ScrolledWindow()
        sw.get_style_context().add_class("canvas-bg")
        sw.add(self.area)
        sw.get_child().get_style_context().add_class("canvas-bg")  # viewport

        # status bar
        self.status = Gtk.Label(label=self.HINT, xalign=0)
        self.status.get_style_context().add_class("statusbar")

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.pack_start(sw, True, True, 0)
        box.pack_start(self.status, False, False, 0)
        self.add(box)

        self.connect("key-press-event", self.on_key)
        self.connect("destroy", Gtk.main_quit)

    # settings
    def colour_key(self):
        return "hl" if self.tool == "hl" else "main"

    def colour_menu(self, key, palette, prefix, cols):
        btn = Gtk.MenuButton()
        btn.set_tooltip_text("Highlighter colour" if key == "hl" else "Colour")
        icon = Gtk.DrawingArea()
        icon.set_size_request(16, 16)
        icon.connect("draw", self.on_colour_icon, key)
        btn.add(icon)
        pop = Gtk.Popover()
        grid = Gtk.Grid(column_spacing=6, row_spacing=6)
        for m in ("start", "end", "top", "bottom"):
            getattr(grid, "set_margin_" + m)(10)
        for n, (name, col) in enumerate(palette):
            b = Gtk.Button()
            b.set_name(f"{prefix}-{name}")
            b.get_style_context().add_class("swatch")
            b.set_tooltip_text(name.capitalize())
            b.connect("clicked", self.on_colour, key, col, pop)
            grid.attach(b, n % cols, n // cols, 1, 1)
        grid.show_all()
        pop.add(grid)
        btn.set_popover(pop)
        self.colour_btns[key] = icon
        return btn

    def on_colour(self, btn, key, col, pop):
        self.colours[key] = hex_rgb(col)
        self.colour_btns[key].queue_draw()
        pop.popdown()
        # picking a colour switches to the tool it belongs to
        if key == "hl":
            self.tool_btns["hl"].set_active(True)
        elif self.tool in ("hl", "erase"):
            self.tool_btns["pen"].set_active(True)
        self.colour = self.colours[self.colour_key()]

    def on_colour_icon(self, w, cr, key):
        cr.arc(8, 8, 7, 0, 6.2832)
        cr.set_source_rgb(*self.colours[key])
        cr.fill_preserve()
        cr.set_source_rgba(0.5, 0.5, 0.5, 0.9)
        cr.set_line_width(1)
        cr.stroke()

    def on_tool(self, btn, name):
        if btn.get_active():
            self.tool = name
            self.colour = self.colours[self.colour_key()]

    def on_size(self, combo):
        self.width = SIZES[combo.get_active()][1]

    def say(self, text):
        self.status.set_text(text)

    # drawing
    def paint(self, cr):
        cr.set_source_surface(self.img, 0, 0)
        cr.paint()
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        for kind, rgb, width, data in self.strokes:
            cr.set_source_rgb(*rgb)
            cr.set_line_width(width)
            if kind == "pen":
                if len(data) == 1:
                    cr.arc(data[0][0], data[0][1], width / 2, 0, 6.2832)
                    cr.fill()
                else:
                    cr.move_to(*data[0])
                    for p in data[1:]:
                        cr.line_to(*p)
                    cr.stroke()
            elif kind == "hl":
                cr.set_source_rgba(*rgb, 0.35)
                cr.set_line_width(width * 5)
                cr.set_line_cap(cairo.LINE_CAP_SQUARE)
                if len(data) == 1:
                    cr.arc(data[0][0], data[0][1], width * 2.5, 0, 6.2832)
                    cr.fill()
                else:
                    cr.move_to(*data[0])
                    for p in data[1:]:
                        cr.line_to(*p)
                    cr.stroke()
                cr.set_line_cap(cairo.LINE_CAP_ROUND)
            elif kind == "box":
                (x0, y0), (x1, y1) = data
                cr.rectangle(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))
                cr.stroke()
            elif kind == "arrow":
                (x0, y0), (x1, y1) = data
                length = math.hypot(x1 - x0, y1 - y0)
                if length < 2:
                    continue
                ang = math.atan2(y1 - y0, x1 - x0)
                head = 10 + width * 3
                # stop the line just short of the tip so it doesn't poke through the head
                bx = x1 - math.cos(ang) * head * 0.6
                by = y1 - math.sin(ang) * head * 0.6
                cr.move_to(x0, y0)
                cr.line_to(bx, by)
                cr.stroke()
                cr.move_to(x1, y1)
                cr.line_to(x1 - head * math.cos(ang - 0.45), y1 - head * math.sin(ang - 0.45))
                cr.line_to(x1 - head * math.cos(ang + 0.45), y1 - head * math.sin(ang + 0.45))
                cr.close_path()
                cr.fill()
            elif kind == "text":
                x, y, text, size = data
                cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
                cr.set_font_size(size)
                cr.move_to(x, y + size)
                cr.show_text(text)

    def on_draw(self, w, cr):
        self.paint(cr)

    def ask_text(self, x, y):
        pop = Gtk.Popover(relative_to=self.area)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        pop.set_pointing_to(rect)
        entry = Gtk.Entry(placeholder_text="Type text, press Enter")
        entry.set_width_chars(24)
        pop.add(entry)
        pop.get_child().set_margin_start(8)
        pop.get_child().set_margin_end(8)
        pop.get_child().set_margin_top(8)
        pop.get_child().set_margin_bottom(8)
        colour, size = self.colour, 12 + self.width * 3
        self.editing_text = True

        def done(*_):
            text = entry.get_text().strip()
            if text:
                self.strokes.append(("text", colour, self.width, (x, y, text, size)))
                self.area.queue_draw()
            pop.popdown()

        entry.connect("activate", done)
        pop.connect("closed", lambda *_: setattr(self, "editing_text", False))
        pop.show_all()
        pop.popup()
        entry.grab_focus()

    def on_press(self, w, e):
        if e.button != 1:
            return
        if self.tool == "text":
            self.ask_text(e.x, e.y)
            return
        if self.tool == "erase":
            self.drawing = True
            self.erase_at(e.x, e.y)
            return
        self.drawing = True
        if self.tool in ("pen", "hl"):
            data = [(e.x, e.y)]
        else:
            data = [(e.x, e.y), (e.x, e.y)]
        self.strokes.append((self.tool, self.colour, self.width, data))
        self.area.queue_draw()

    def erase_at(self, x, y):
        for i in range(len(self.strokes) - 1, -1, -1):
            if stroke_hit(self.strokes[i], x, y):
                self.strokes.pop(i)
                self.area.queue_draw()
                return

    def on_motion(self, w, e):
        if self.drawing and self.tool == "erase":
            self.erase_at(e.x, e.y)
        elif self.drawing:
            data = self.strokes[-1][3]
            if self.tool in ("pen", "hl"):
                data.append((e.x, e.y))
            else:
                data[1] = (e.x, e.y)
            self.area.queue_draw()

    def on_release(self, w, e):
        self.drawing = False

    def undo(self, *_):
        if self.strokes:
            self.strokes.pop()
            self.area.queue_draw()

    def clear(self, *_):
        self.strokes.clear()
        self.area.queue_draw()

    def on_key(self, w, e):
        if self.editing_text:
            return False
        ctrl = e.state & Gdk.ModifierType.CONTROL_MASK
        k = Gdk.keyval_name(e.keyval)
        if ctrl and k == "c":
            self.copy()
        elif ctrl and k == "s":
            self.save()
        elif ctrl and k == "p":
            self.print_img()
        elif ctrl and k == "z":
            self.undo()
        elif k == "Escape":
            self.destroy()

    # output
    def png_bytes(self):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.iw, self.ih)
        self.paint(cairo.Context(surf))
        buf = io.BytesIO()
        surf.write_to_png(buf)
        return buf.getvalue()

    def copy(self, *_):
        data = self.png_bytes()
        try:
            if os.environ.get("WAYLAND_DISPLAY"):
                cmd = ["wl-copy", "--type", "image/png"]
            else:
                cmd = ["xclip", "-selection", "clipboard", "-t", "image/png"]
            subprocess.run(cmd, input=data, check=True)
            self.say("Copied to clipboard")
        except Exception:
            loader = GdkPixbuf.PixbufLoader.new_with_type("png")
            loader.write(data)
            loader.close()
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_image(loader.get_pixbuf())
            self.say("Copied (keep this window open to paste)")

    def print_img(self, *_):
        op = Gtk.PrintOperation()
        op.set_n_pages(1)
        op.set_job_name("Snip")
        op.connect("draw_page", self.on_draw_page)
        res = op.run(Gtk.PrintOperationAction.PRINT_DIALOG, self)
        if res == Gtk.PrintOperationResult.ERROR:
            self.say("Print failed")
        elif res == Gtk.PrintOperationResult.APPLY:
            self.say("Sent to printer / saved as PDF")

    def on_draw_page(self, op, ctx, page_nr):
        cr = ctx.get_cairo_context()
        k = min(ctx.get_width() / self.iw, ctx.get_height() / self.ih)
        cr.scale(k, k)
        self.paint(cr)

    def save(self, *_):
        os.makedirs(SAVE_DIR, exist_ok=True)
        out = os.path.join(SAVE_DIR, time.strftime("snip-%Y%m%d-%H%M%S.png"))
        with open(out, "wb") as f:
            f.write(self.png_bytes())
        self.say("Saved to " + out)


def capture():
    """Wayland: GNOME's own area selector via the portal. X11 (e.g. Linux Mint): gnome-screenshot."""
    on_wayland = bool(os.environ.get("WAYLAND_DISPLAY")) or \
        os.environ.get("XDG_SESSION_TYPE") == "wayland"
    if not on_wayland:
        tmp = os.path.join(GLib.get_user_cache_dir(), "snip-capture.png")
        try:
            os.remove(tmp)
        except OSError:
            pass
        try:
            subprocess.run(["gnome-screenshot", "-a", "-f", tmp], check=True)
            return tmp if os.path.exists(tmp) else None
        except (FileNotFoundError, subprocess.CalledProcessError):
            pass  # fall back to the portal below
    return capture_portal(True)


def main():
    path = capture()
    if not path:
        return
    win = Snip(path)
    win.show_all()
    Gtk.main()
    try:
        os.remove(path)
    except OSError:
        pass


if __name__ == "__main__":
    main()

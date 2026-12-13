#!/usr/bin/python3
"""SubVeil Linux 版：看电影时挡住中文字幕的置顶遮挡条。

Wayland 不允许普通应用自己置顶和定位，所以这里固定走 XWayland，
并使用 override-redirect 窗口，让遮挡条能盖在全屏画面上。
"""
import ctypes
import json
import os
import sys

os.environ["GDK_BACKEND"] = "x11"

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
from gi.repository import Gdk, GdkX11, Gio, GLib, Gtk  # noqa: E402,F401

try:  # 托盘图标是可选的，需要 gir1.2-ayatanaappindicator3-0.1
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator
except (ValueError, ImportError):
    AppIndicator = None

APP_ID = "local.subveil"
CONFIG = os.path.join(GLib.get_user_config_dir(), "subveil", "config.json")
STYLES = [("black", "纯黑", 1.0), ("translucent", "半透明", 0.8)]
EDGE, MIN_W, MIN_H = 10, 80, 16
COMMANDS = ("toggle", "lock", "style", "reset", "quit")


class InputShape:
    """用 XShape 控制鼠标穿透（不依赖 python3-gi-cairo）。"""

    def __init__(self):
        x11 = ctypes.CDLL("libX11.so.6")
        self.x11, self.ext = x11, ctypes.CDLL("libXext.so.6")
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        i, p, ul = ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong
        self.ext.XShapeCombineRectangles.argtypes = [p, ul, i, i, i, p, i, i, i]
        self.ext.XShapeCombineMask.argtypes = [p, ul, i, i, i, ul, i]
        self.display = x11.XOpenDisplay(None)

    def set_click_through(self, xid, on):
        shape_input, shape_set = 2, 0
        if on:  # 空的输入区域：所有点击都落到下面的窗口
            self.ext.XShapeCombineRectangles(
                self.display, xid, shape_input, 0, 0, None, 0, shape_set, 0)
        else:  # None 掩码：恢复默认输入区域
            self.ext.XShapeCombineMask(
                self.display, xid, shape_input, 0, 0, 0, shape_set)
        self.x11.XSync(self.display, 0)


class Bar(Gtk.Window):
    """遮挡条：中间拖动，边缘缩放，右键菜单。"""

    def __init__(self, app):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.app = app
        self.drag = None
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.css = Gtk.CssProvider()
        self.get_style_context().add_provider(
            self.css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.hint = Gtk.Label(label="拖动移动 · 拖边缘缩放 · 右键菜单 · Ctrl+Alt+L 锁定")
        self.hint.set_ellipsize(3)  # Pango.EllipsizeMode.END
        self.hint.set_no_show_all(True)
        css = Gtk.CssProvider()
        css.load_from_data(b"label { color: rgba(255,255,255,0.6); font-size: 12px; }")
        self.hint.get_style_context().add_provider(
            css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.add(self.hint)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK
                        | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK)
        self.connect("button-press-event", self.on_press)
        self.connect("button-release-event", self.on_release)
        self.connect("motion-notify-event", self.on_motion)

    def refresh(self, style, locked):
        alpha = STYLES[style][2]
        # 未锁定时显示蓝框，锁定后只剩遮挡条本身
        border = "none" if locked else "2px solid #0a84ff"
        self.css.load_from_data(
            f"window {{ background-color: rgba(0,0,0,{alpha});"
            f" border: {border}; }}".encode())
        self.update_hint(locked)
        self.queue_draw()

    def update_hint(self, locked):
        _, _, w, h = self.app.geometry
        self.hint.set_visible(not locked and h >= 20 and w >= 320)

    def place(self):
        x, y, w, h = self.app.geometry
        self.move(x, y)
        self.resize(w, h)
        if self.get_window():
            self.get_window().move_resize(x, y, w, h)

    def edges(self, px, py):
        _, _, w, h = self.app.geometry
        v = min(EDGE, h // 4)  # 条很矮时缩小上下热区，保证中间仍能拖动
        ew = "w" if px < EDGE else "e" if px > w - EDGE else ""
        ns = "n" if py < v else "s" if py > h - v else ""
        return ns + ew

    def on_press(self, _, ev):
        if ev.button == 3:
            self.menu = self.app.build_menu()
            self.menu.popup_at_pointer(ev)
        elif ev.button == 1:
            self.drag = (self.edges(ev.x, ev.y), ev.x_root, ev.y_root,
                         tuple(self.app.geometry))
        return True

    def on_release(self, _, ev):
        if ev.button == 1 and self.drag:
            self.drag = None
            self.app.save()
        return True

    def on_motion(self, _, ev):
        if not self.drag:
            edge = self.edges(ev.x, ev.y)
            name = f"{edge}-resize" if edge else "move"
            self.get_window().set_cursor(
                Gdk.Cursor.new_from_name(self.get_display(), name))
            return True
        edge, sx, sy, (x, y, w, h) = self.drag
        dx, dy = int(ev.x_root - sx), int(ev.y_root - sy)
        if not edge:
            x, y = x + dx, y + dy
        if "e" in edge:
            w = max(MIN_W, w + dx)
        if "w" in edge:
            new_w = max(MIN_W, w - dx)
            x, w = x + w - new_w, new_w
        if "s" in edge:
            h = max(MIN_H, h + dy)
        if "n" in edge:
            new_h = max(MIN_H, h - dy)
            y, h = y + h - new_h, new_h
        self.app.geometry = [x, y, w, h]
        self.place()
        self.update_hint(False)
        return True


class SubVeil(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.bar = None
        self.indicator = None
        self.locked = False  # 每次启动都是解锁状态，避免点不到
        self.style = 0
        self.geometry = None

    # 再次运行 `subveil.py toggle` 等命令时，会经 D-Bus 转给已在运行的实例
    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        command = args[0] if args else None
        if command == "quit":
            self.quit()
        elif self.bar is None:
            self.start()
        elif command == "toggle":
            self.toggle_visible()
        elif command == "lock":
            self.toggle_lock()
        elif command == "style":
            self.set_style((self.style + 1) % len(STYLES))
        elif command == "reset":
            self.reset()
        else:
            self.show_bar()
        return 0

    def start(self):
        self.hold()
        self.load()
        self.shape = InputShape()
        self.bar = Bar(self)
        self.show_bar()
        if AppIndicator:
            self.indicator = AppIndicator.Indicator.new(
                APP_ID, "media-view-subtitles-symbolic",
                AppIndicator.IndicatorCategory.APPLICATION_STATUS)
            self.indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
            self.update_indicator()

    def default_geometry(self):
        display = Gdk.Display.get_default()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        m = monitor.get_geometry()
        w, h = int(m.width * 0.6), int(m.height * 0.08)
        return [m.x + (m.width - w) // 2, m.y + int(m.height * 0.84), w, h]

    def load(self):
        self.geometry = self.default_geometry()
        try:
            with open(CONFIG, encoding="utf-8") as f:
                data = json.load(f)
            x, y, w, h = (int(v) for v in data["geometry"])
            self.style = int(data["style"]) % len(STYLES)
        except (OSError, ValueError, KeyError, TypeError):
            return
        # 记住的位置若已不在任何屏幕上（比如拔掉了外接屏），用默认位置
        display = Gdk.Display.get_default()
        rects = [display.get_monitor(i).get_geometry()
                 for i in range(display.get_n_monitors())]
        if any(x < r.x + r.width and x + w > r.x and
               y < r.y + r.height and y + h > r.y for r in rects):
            self.geometry = [x, y, max(MIN_W, w), max(MIN_H, h)]

    def save(self):
        os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump({"geometry": self.geometry, "style": self.style}, f)

    def apply(self):
        self.bar.refresh(self.style, self.locked)
        if self.bar.get_window():
            self.shape.set_click_through(
                self.bar.get_window().get_xid(), self.locked)
        self.update_indicator()

    def show_bar(self):
        self.bar.place()
        self.bar.show()
        self.bar.get_window().raise_()
        self.apply()

    def toggle_visible(self):
        if self.bar.get_visible():
            self.bar.hide()
            self.update_indicator()
        else:
            self.show_bar()

    def toggle_lock(self):
        self.locked = not self.locked
        self.bar.drag = None
        self.apply()

    def set_style(self, style):
        self.style = style
        self.apply()
        self.save()

    def reset(self):
        self.geometry = self.default_geometry()
        self.locked = False
        self.show_bar()
        self.save()

    def build_menu(self):
        menu = Gtk.Menu()

        def add(label, callback):
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda _: callback())
            menu.append(item)

        add("隐藏遮挡条" if self.bar.get_visible() else "显示遮挡条", self.toggle_visible)
        add("解锁" if self.locked else "锁定（鼠标穿透）", self.toggle_lock)
        menu.append(Gtk.SeparatorMenuItem())
        for i, (_, title, _) in enumerate(STYLES):
            add(("● " if i == self.style else "○ ") + title,
                lambda i=i: self.set_style(i))
        menu.append(Gtk.SeparatorMenuItem())
        add("恢复默认位置", self.reset)
        add("退出", self.quit)
        menu.show_all()
        return menu

    def update_indicator(self):
        if self.indicator:
            self.indicator.set_menu(self.build_menu())


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] not in COMMANDS:
        sys.exit(f"用法: subveil.py [{'|'.join(COMMANDS)}]")
    sys.exit(SubVeil().run(sys.argv))

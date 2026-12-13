#!/usr/bin/python3
"""安装到当前用户（不需要 sudo）。`install.py --uninstall` 卸载。"""
import os
import shutil
import sys

from gi.repository import Gio, GLib

DATA = GLib.get_user_data_dir()
APP_DIR = os.path.join(DATA, "subveil")
SCRIPT = os.path.join(APP_DIR, "subveil.py")
DESKTOP = os.path.join(DATA, "applications", "local.subveil.desktop")

SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
BASE = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"
KEYS = [("toggle", "显示或隐藏遮挡条", "<Control><Alt>h"),
        ("lock", "锁定或解锁", "<Control><Alt>l"),
        ("style", "切换样式", "<Control><Alt>s")]


def keybindings(install):
    source = Gio.SettingsSchemaSource.get_default()
    if not source.lookup(SCHEMA, True):
        print("不是 GNOME 桌面，请在系统设置里手动绑定快捷键到：", SCRIPT)
        return
    media = Gio.Settings.new(SCHEMA)
    ours = [f"{BASE}subveil-{name}/" for name, _, _ in KEYS]
    # 只增删自己的条目，保留用户已有的自定义快捷键
    paths = [p for p in media.get_strv("custom-keybindings") if p not in ours]
    for path, (name, title, binding) in zip(ours, KEYS):
        item = Gio.Settings.new_with_path(SCHEMA + ".custom-keybinding", path)
        if install:
            item.set_string("name", "SubVeil " + title)
            item.set_string("command", f"/usr/bin/python3 {GLib.shell_quote(SCRIPT)} {name}")
            item.set_string("binding", binding)
        else:
            for key in ("name", "command", "binding"):
                item.reset(key)
    media.set_strv("custom-keybindings", paths + (ours if install else []))
    Gio.Settings.sync()


def install():
    os.makedirs(APP_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(DESKTOP), exist_ok=True)
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "subveil.py"), SCRIPT)
    with open(DESKTOP, "w", encoding="utf-8") as f:
        f.write("[Desktop Entry]\nType=Application\nName=SubVeil\n"
                "Comment=看电影时挡住中文字幕\n"
                f'Exec=/usr/bin/python3 "{SCRIPT}"\n'
                "Icon=media-view-subtitles-symbolic\nCategories=AudioVideo;\n"
                "Actions=quit;\n\n[Desktop Action quit]\nName=退出\n"
                f'Exec=/usr/bin/python3 "{SCRIPT}" quit\n')
    keybindings(True)
    print("已安装。在应用列表里搜索 SubVeil 启动。")


def uninstall():
    keybindings(False)
    shutil.rmtree(APP_DIR, ignore_errors=True)
    if os.path.exists(DESKTOP):
        os.remove(DESKTOP)
    print("已卸载。")


uninstall() if "--uninstall" in sys.argv else install()

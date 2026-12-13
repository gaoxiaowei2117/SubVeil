# SubVeil

看电影时挡住中文字幕的 macOS 菜单栏小工具：一个始终置顶的遮挡条，全屏播放时也能盖在画面上。

## 功能

- 拖动移动，拖边缘缩放，自动记住位置和样式
- 三种样式：纯黑、毛玻璃、半透明
- 锁定后鼠标穿透，不影响操作播放器
- 全局快捷键，不需要辅助功能权限

| 快捷键 | 作用 |
|---|---|
| `⌃⌥H` | 显示或隐藏遮挡条 |
| `⌃⌥L` | 锁定或解锁 |
| `⌃⌥S` | 切换样式 |

## 下载安装

1. 到 [Releases](https://github.com/gaoxiaowei2117/SubVeil/releases/latest) 下载 `SubVeil.zip` 并解压
2. 把 `SubVeil.app` 拖进“应用程序”文件夹，双击打开
3. 应用没有经过苹果公证，第一次打开会被系统拦下。到“系统设置 → 隐私与安全性”，在页面下方点“仍要打开”

需要 macOS 12 或更高版本，支持 Apple 芯片和 Intel。

## 编译

需要 macOS 和 Xcode 命令行工具（`xcode-select --install`）。

```bash
./build.sh
open SubVeil.app
```

目前只在 macOS 26（Apple 芯片）上实际测试过。

## Linux 版

在 Ubuntu 26.04（GNOME Wayland）上开发，代码在 `linux/`，使用系统自带的 Python 和 GTK 3。

```bash
linux/subveil.py          # 直接运行
linux/install.py          # 安装到当前用户，并绑定全局快捷键
linux/install.py --uninstall
```

和 macOS 版的区别：

- 快捷键是 `Ctrl+Alt+H / L / S`，由 `install.py` 写入 GNOME 自定义快捷键
- 只有纯黑和半透明两种样式，GNOME 不支持应用做毛玻璃
- 右键遮挡条打开菜单；锁定后用快捷键解锁
- 托盘图标是可选的：`sudo apt install gir1.2-ayatanaappindicator3-0.1`

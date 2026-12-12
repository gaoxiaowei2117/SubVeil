import AppKit
import Carbon.HIToolbox

// MARK: - 样式

enum BarStyle: Int, CaseIterable {
    case black, blur, translucent
    var title: String {
        switch self {
        case .black: return "纯黑"
        case .blur: return "毛玻璃"
        case .translucent: return "半透明"
        }
    }
}

// MARK: - 遮挡条视图：中间拖动，边缘缩放

final class BarView: NSView {
    private let effect = NSVisualEffectView()
    private let tint = NSView()
    private let hint = NSTextField(labelWithString: "拖动移动 · 拖边缘缩放 · ⌃⌥L 锁定")
    private let edge: CGFloat = 10
    private let minSize = NSSize(width: 80, height: 16)

    private struct Edges: OptionSet {
        let rawValue: Int
        static let left = Edges(rawValue: 1), right = Edges(rawValue: 2)
        static let top = Edges(rawValue: 4), bottom = Edges(rawValue: 8)
    }
    private var dragEdges: Edges = []
    private var startMouse = NSPoint.zero
    private var startFrame = NSRect.zero

    var onFrameChanged: (() -> Void)?
    var style: BarStyle = .black { didSet { refresh() } }
    var locked = false { didSet { refresh() } }

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        layer?.cornerRadius = 6
        layer?.masksToBounds = true
        effect.material = .hudWindow
        effect.blendingMode = .behindWindow
        effect.state = .active
        effect.appearance = NSAppearance(named: .darkAqua)
        tint.wantsLayer = true
        for v in [effect, tint] {
            v.frame = bounds
            v.autoresizingMask = [.width, .height]
            addSubview(v)
        }
        hint.font = .systemFont(ofSize: 12)
        hint.textColor = NSColor.white.withAlphaComponent(0.6)
        addSubview(hint)
        refresh()
    }
    required init?(coder: NSCoder) { fatalError() }

    private func refresh() {
        effect.isHidden = style != .blur
        let alpha: CGFloat
        switch style {
        case .black: alpha = 1
        case .blur: alpha = 0.25
        case .translucent: alpha = 0.8
        }
        tint.layer?.backgroundColor = NSColor.black.withAlphaComponent(alpha).cgColor
        // 未锁定时显示蓝框，锁定后只剩遮挡条本身
        layer?.borderWidth = locked ? 0 : 1.5
        layer?.borderColor = NSColor.systemBlue.cgColor
        needsLayout = true
    }

    override func layout() {
        super.layout()
        hint.sizeToFit()
        hint.setFrameOrigin(NSPoint(x: (bounds.width - hint.frame.width) / 2,
                                    y: (bounds.height - hint.frame.height) / 2))
        hint.isHidden = locked || bounds.height < 20 || bounds.width < hint.frame.width + 20
    }

    // 所有点击都由本视图处理；第一次点击即可拖动，不抢播放器焦点
    override func hitTest(_ point: NSPoint) -> NSView? { frame.contains(point) ? self : nil }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    private func edges(at p: NSPoint) -> Edges {
        // 条很矮时缩小上下热区，保证中间仍能拖动
        let v = min(edge, bounds.height / 4)
        var e: Edges = []
        if p.x < edge { e.insert(.left) } else if p.x > bounds.width - edge { e.insert(.right) }
        if p.y < v { e.insert(.bottom) } else if p.y > bounds.height - v { e.insert(.top) }
        return e
    }

    override func updateTrackingAreas() {
        super.updateTrackingAreas()
        trackingAreas.forEach(removeTrackingArea)
        addTrackingArea(NSTrackingArea(rect: bounds, options: [.mouseMoved, .mouseEnteredAndExited, .activeAlways],
                                       owner: self))
    }
    override func mouseMoved(with event: NSEvent) {
        let e = edges(at: convert(event.locationInWindow, from: nil))
        if e.contains(.left) || e.contains(.right) { NSCursor.resizeLeftRight.set() }
        else if !e.isEmpty { NSCursor.resizeUpDown.set() }
        else { NSCursor.openHand.set() }
    }
    override func mouseExited(with event: NSEvent) { NSCursor.arrow.set() }

    override func mouseDown(with event: NSEvent) {
        guard let window else { return }
        dragEdges = edges(at: convert(event.locationInWindow, from: nil))
        startMouse = NSEvent.mouseLocation
        startFrame = window.frame
    }

    override func mouseDragged(with event: NSEvent) {
        guard let window else { return }
        let now = NSEvent.mouseLocation
        let dx = now.x - startMouse.x, dy = now.y - startMouse.y
        var f = startFrame
        if dragEdges.isEmpty {
            f.origin.x += dx
            f.origin.y += dy
        } else {
            if dragEdges.contains(.right) { f.size.width = max(minSize.width, f.width + dx) }
            if dragEdges.contains(.left) {
                f.size.width = max(minSize.width, startFrame.width - dx)
                f.origin.x = startFrame.maxX - f.width
            }
            if dragEdges.contains(.top) { f.size.height = max(minSize.height, f.height + dy) }
            if dragEdges.contains(.bottom) {
                f.size.height = max(minSize.height, startFrame.height - dy)
                f.origin.y = startFrame.maxY - f.height
            }
        }
        window.setFrame(f, display: true)
    }
    override func mouseUp(with event: NSEvent) { onFrameChanged?() }
}

// MARK: - 应用

final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private let defaults = UserDefaults.standard
    private var panel: NSPanel!
    private var bar: BarView!
    private var statusItem: NSStatusItem!
    private var hotKeys: [EventHotKeyRef?] = []
    private var failedKeys: [String] = []

    func applicationDidFinishLaunching(_ note: Notification) {
        let frame = savedFrame() ?? defaultFrame()
        panel = NSPanel(contentRect: frame, styleMask: [.borderless, .nonactivatingPanel],
                        backing: .buffered, defer: false)
        panel.level = .screenSaver
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = false
        panel.hidesOnDeactivate = false
        panel.isReleasedWhenClosed = false

        bar = BarView(frame: NSRect(origin: .zero, size: frame.size))
        bar.style = BarStyle(rawValue: defaults.integer(forKey: "style")) ?? .black
        bar.onFrameChanged = { [weak self] in self?.saveFrame() }
        panel.contentView = bar
        panel.orderFrontRegardless()

        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        let menu = NSMenu()
        menu.delegate = self
        statusItem.menu = menu
        updateIcon()
        registerHotKeys()

        NotificationCenter.default.addObserver(
            self, selector: #selector(screensChanged),
            name: NSApplication.didChangeScreenParametersNotification, object: nil)
    }

    // MARK: 位置

    private func defaultFrame() -> NSRect {
        let s = (NSScreen.main ?? NSScreen.screens[0]).frame
        let w = s.width * 0.6
        return NSRect(x: s.midX - w / 2, y: s.minY + s.height * 0.08, width: w, height: 56)
    }
    private func isReachable(_ f: NSRect) -> Bool {
        NSScreen.screens.contains {
            let i = $0.frame.intersection(f)
            return i.width >= 40 && i.height >= 10
        }
    }
    private func savedFrame() -> NSRect? {
        guard let s = defaults.string(forKey: "frame") else { return nil }
        let f = NSRectFromString(s)
        return f.width > 0 && f.height > 0 && isReachable(f) ? f : nil
    }
    private func saveFrame() { defaults.set(NSStringFromRect(panel.frame), forKey: "frame") }

    @objc private func screensChanged() {
        // 拔掉外接屏等情况下，别让遮挡条留在看不见的地方
        if !isReachable(panel.frame) { panel.setFrame(defaultFrame(), display: true) }
    }

    // MARK: 操作

    @objc private func toggleVisible() {
        if panel.isVisible { panel.orderOut(nil) } else { panel.orderFrontRegardless() }
        updateIcon()
    }
    @objc private func toggleLock() {
        bar.locked.toggle()
        panel.ignoresMouseEvents = bar.locked
    }
    private func setStyle(_ s: BarStyle) {
        bar.style = s
        defaults.set(s.rawValue, forKey: "style")
    }
    @objc private func nextStyle() {
        setStyle(BarStyle(rawValue: (bar.style.rawValue + 1) % BarStyle.allCases.count)!)
    }
    @objc private func pickStyle(_ item: NSMenuItem) { setStyle(BarStyle(rawValue: item.tag)!) }
    @objc private func resetPosition() {
        panel.setFrame(defaultFrame(), display: true)
        saveFrame()
        if bar.locked { toggleLock() }
        if !panel.isVisible { toggleVisible() }
    }

    private func updateIcon() {
        let name = panel.isVisible ? "captions.bubble.fill" : "captions.bubble"
        statusItem.button?.image = NSImage(systemSymbolName: name, accessibilityDescription: "SubVeil")
    }

    // MARK: 菜单

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        func add(_ title: String, _ action: Selector, _ key: String = "") -> NSMenuItem {
            let i = NSMenuItem(title: title, action: action, keyEquivalent: key)
            i.keyEquivalentModifierMask = [.control, .option]
            i.target = self
            menu.addItem(i)
            return i
        }
        _ = add(panel.isVisible ? "隐藏遮挡条" : "显示遮挡条", #selector(toggleVisible), "h")
        add("锁定（鼠标穿透）", #selector(toggleLock), "l").state = bar.locked ? .on : .off
        menu.addItem(.separator())
        _ = add("切换样式", #selector(nextStyle), "s")
        for s in BarStyle.allCases {
            let i = add(s.title, #selector(pickStyle(_:)))
            i.tag = s.rawValue
            i.indentationLevel = 1
            i.state = s == bar.style ? .on : .off
        }
        menu.addItem(.separator())
        _ = add("恢复默认位置", #selector(resetPosition))
        if !failedKeys.isEmpty {
            let i = NSMenuItem(title: "快捷键被占用：" + failedKeys.joined(separator: " "), action: nil, keyEquivalent: "")
            menu.addItem(i)
        }
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: "退出", action: #selector(NSApplication.terminate(_:)), keyEquivalent: ""))
    }

    // MARK: 全局快捷键（Carbon 接口，不需要辅助功能权限）

    private func registerHotKeys() {
        var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        InstallEventHandler(GetApplicationEventTarget(), { _, event, ctx in
            var id = EventHotKeyID()
            GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID),
                              nil, MemoryLayout<EventHotKeyID>.size, nil, &id)
            let app = Unmanaged<AppDelegate>.fromOpaque(ctx!).takeUnretainedValue()
            switch id.id {
            case 1: app.toggleVisible()
            case 2: app.toggleLock()
            default: app.nextStyle()
            }
            return noErr
        }, 1, &spec, Unmanaged.passUnretained(self).toOpaque(), nil)

        let keys = [(kVK_ANSI_H, "⌃⌥H"), (kVK_ANSI_L, "⌃⌥L"), (kVK_ANSI_S, "⌃⌥S")]
        for (n, key) in keys.enumerated() {
            var ref: EventHotKeyRef?
            let id = EventHotKeyID(signature: OSType(0x53424152), id: UInt32(n + 1))
            let err = RegisterEventHotKey(UInt32(key.0), UInt32(controlKey | optionKey), id,
                                          GetApplicationEventTarget(), 0, &ref)
            if err != noErr { failedKeys.append(key.1) }
            hotKeys.append(ref)
        }
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.run()

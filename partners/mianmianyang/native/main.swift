import AppKit
import WebKit
import CoreImage
import Darwin

let kBundleID = "com.hackathon.mianmian"
let kBaseWidth: CGFloat = 260
let kBaseHeight: CGFloat = 300

func logLine(_ text: String) {
    let stamp = ISO8601DateFormatter().string(from: Date())
    let line = "[\(stamp)] \(text)\n"
    if let data = line.data(using: .utf8) {
        FileHandle.standardError.write(data)
        if let path = ProcessInfo.processInfo.environment["MIANMIAN_LOG"], !path.isEmpty {
            let url = URL(fileURLWithPath: path)
            if let handle = try? FileHandle(forWritingTo: url) {
                handle.seekToEndOfFile()
                handle.write(data)
                try? handle.close()
            } else {
                try? data.write(to: url)
            }
        }
    }
}

final class PetPanel: NSPanel {
    // 不抢键盘焦点：点到小羊时，当前正在打字的 App 保持焦点
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

final class AppDelegate: NSObject, NSApplicationDelegate, WKScriptMessageHandler, WKNavigationDelegate, NSMenuDelegate {

    var window: PetPanel!
    var webView: WKWebView!
    var statusItem: NSStatusItem!
    var menu: NSMenu!
    var activityToken: NSObjectProtocol?

    let defaults = UserDefaults.standard

    var muted = false
    var pinned = true
    var scale: CGFloat = 1.0

    var dragStartMouse: NSPoint?
    var dragStartOrigin: NSPoint?
    var didDrag = false
    var eventMonitor: Any?
    var itemRects: [CGRect] = []
    var interactiveDrag = false
    var syncServer: SyncHTTPServer?
    var visitManager: VisitManager?
    var visitPanel: VisitPanel?
    var hostVisitCode: String?

    struct WalkSegment {
        let start: TimeInterval
        let duration: TimeInterval
        let fromX: CGFloat
        let toX: CGFloat
        let faceRight: Bool
    }
    var walkActive = false
    var walkTimer: Timer?
    var walkScheduler: Timer?
    var walkSegments: [WalkSegment] = []
    var walkStartedAt: TimeInterval = 0
    var walkStartX: CGFloat = 0
    var walkStartY: CGFloat = 0
    var walkSegmentIndex = -1
    var selftestItemClicked = false

    // MARK: - Lifecycle

    func applicationDidFinishLaunching(_ notification: Notification) {
        let bundleID = Bundle.main.bundleIdentifier ?? kBundleID
        for other in NSRunningApplication.runningApplications(withBundleIdentifier: bundleID) where other.processIdentifier != getpid() {
            logLine("发现已有一只绵绵在跑 (pid \(other.processIdentifier))，把舞台交给它")
            other.activate(options: [])
            NSApp.terminate(nil)
            return
        }

        loadSettings()
        logLine("启动 绵绵羊 v1.0 scale=\(scale) pinned=\(pinned) muted=\(muted) bundle=\(bundleID)")

        activityToken = ProcessInfo.processInfo.beginActivity(
            options: [.userInitiatedAllowingIdleSystemSleep, .latencyCritical],
            reason: "绵绵羊桌宠动画与 8 秒咩咩节奏"
        )

        buildWindow()
        buildStatusItem()
        buildMainMenu()
        installEventMonitor()
        loadPetPage()
        startSyncServer()
        scheduleWalk(after: 150)
    }

    func applicationWillTerminate(_ notification: Notification) {
        walkTimer?.invalidate()
        walkScheduler?.invalidate()
        visitManager?.stop(reason: "绵绵退出了")
        visitManager = nil
        saveFrame()
        syncServer?.stop()
        if let activityToken {
            ProcessInfo.processInfo.endActivity(activityToken)
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        false
    }

    // MARK: - Settings

    func loadSettings() {
        if defaults.object(forKey: "pinned") != nil { pinned = defaults.bool(forKey: "pinned") }
        if defaults.object(forKey: "muted") != nil { muted = defaults.bool(forKey: "muted") }
        if defaults.object(forKey: "scale") != nil {
            scale = CGFloat(defaults.double(forKey: "scale"))
        }
        scale = min(2.0, max(0.6, scale))
    }

    func savedOrigin() -> NSPoint? {
        guard let x = defaults.object(forKey: "originX") as? Double,
              let y = defaults.object(forKey: "originY") as? Double else { return nil }
        return NSPoint(x: x, y: y)
    }

    func saveFrame() {
        guard let window else { return }
        defaults.set(Double(window.frame.origin.x), forKey: "originX")
        defaults.set(Double(window.frame.origin.y), forKey: "originY")
        defaults.set(Double(scale), forKey: "scale")
        defaults.set(pinned, forKey: "pinned")
        defaults.set(muted, forKey: "muted")
    }

    func clampedOrigin(_ wanted: NSPoint) -> NSPoint {
        let size = NSSize(width: kBaseWidth * scale, height: kBaseHeight * scale)
        let screen = NSScreen.screens.first { $0.frame.contains(wanted) } ?? NSScreen.main
        guard let visible = screen?.visibleFrame else { return wanted }
        let margin: CGFloat = 4
        var x = wanted.x
        var y = wanted.y
        x = min(max(x, visible.minX + margin), visible.maxX - size.width - margin)
        y = min(max(y, visible.minY + margin), visible.maxY - size.height - margin)
        return NSPoint(x: x, y: y)
    }

    func defaultOrigin() -> NSPoint {
        guard let visible = (NSScreen.main ?? NSScreen.screens.first)?.visibleFrame else {
            return NSPoint(x: 80, y: 80)
        }
        return NSPoint(
            x: visible.maxX - kBaseWidth * scale - 36,
            y: visible.minY + 70
        )
    }

    // MARK: - Window

    func buildWindow() {
        let size = NSSize(width: kBaseWidth * scale, height: kBaseHeight * scale)
        let origin = clampedOrigin(savedOrigin() ?? defaultOrigin())

        window = PetPanel(
            contentRect: NSRect(origin: origin, size: size),
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        window.title = "绵绵"
        window.isFloatingPanel = true
        window.becomesKeyOnlyIfNeeded = true
        window.hidesOnDeactivate = false
        window.isOpaque = false
        window.backgroundColor = .clear
        window.hasShadow = false
        window.level = pinned ? .floating : .normal
        window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        window.isMovableByWindowBackground = false
        window.isReleasedWhenClosed = false
        window.acceptsMouseMovedEvents = true
        window.animationBehavior = .none

        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.mediaTypesRequiringUserActionForPlayback = []
        let controller = WKUserContentController()
        controller.add(self, name: "sheep")
        config.userContentController = controller

        webView = WKWebView(frame: NSRect(origin: .zero, size: size), configuration: config)
        webView.autoresizingMask = [.width, .height]
        webView.navigationDelegate = self
        webView.setValue(false, forKey: "drawsBackground")
        if #available(macOS 12.0, *) {
            webView.underPageBackgroundColor = .clear
        }
        webView.wantsLayer = true
        webView.layer?.backgroundColor = NSColor.clear.cgColor

        window.contentView = webView
        window.orderFrontRegardless()
    }

    func webDirectory() -> URL? {
        if let dir = ProcessInfo.processInfo.environment["SHEEP_WEB_DIR"], !dir.isEmpty {
            return URL(fileURLWithPath: dir)
        }
        if let resources = Bundle.main.resourceURL {
            return resources.appendingPathComponent("web")
        }
        return URL(fileURLWithPath: FileManager.default.currentDirectoryPath).appendingPathComponent("web")
    }

    func loadPetPage() {
        guard let dir = webDirectory() else { return }
        let page = dir.appendingPathComponent("index.html")
        guard FileManager.default.fileExists(atPath: page.path) else {
            logLine("找不到网页资源：\(page.path)")
            return
        }
        var pageURL = page
        if ProcessInfo.processInfo.environment["MIANMIAN_TEST"] == "1",
           var components = URLComponents(url: page, resolvingAgainstBaseURL: false) {
            components.queryItems = [URLQueryItem(name: "sleep", value: "0")]
            if let url = components.url { pageURL = url }
        }
        logLine("加载页面 \(pageURL.absoluteString)")
        webView.loadFileURL(pageURL, allowingReadAccessTo: dir)
    }

    func startSyncServer() {
        guard let dir = webDirectory() else { return }
        do {
            let server = try SyncHTTPServer(port: 8765, webRoot: dir) { [weak self] action in
                DispatchQueue.main.async { self?.handlePhoneAction(action) }
            }
            server.onGuest = { [weak self] data, name in
                DispatchQueue.main.async { self?.handleGuestVisit(data, name) }
            }
            server.start()
            syncServer = server
            let ip = localIPv4Address() ?? "127.0.0.1"
            logLine("手机同步 http://\(ip):8765/")
            if ProcessInfo.processInfo.environment["MIANMIAN_VISIT"] == "1" {
                if let testCode = server.startVisitSession() {
                    hostVisitCode = testCode
                    logLine("visit test code=\(testCode)")
                }
            }
            if let joinCode = ProcessInfo.processInfo.environment["MIANMIAN_VISIT_JOIN"], !joinCode.isEmpty {
                DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
                    self?.joinVisit(joinCode)
                }
            }
            if ProcessInfo.processInfo.environment["MIANMIAN_VISIT_PANEL"] == "1" {
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
                    self?.openVisitPanel()
                }
            }
            if let snapPath = ProcessInfo.processInfo.environment["MIANMIAN_VISIT_PANEL_SNAPSHOT"], !snapPath.isEmpty {
                DispatchQueue.main.asyncAfter(deadline: .now() + 2.2) { [weak self] in
                    self?.generateVisitCode()
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { self?.snapshotVisitPanel(to: snapPath) }
                }
            }
        } catch {
            logLine("同步服务启动失败：\(error.localizedDescription)")
        }
    }

    func handlePhoneAction(_ action: String) {
        logLine("phone action=\(action)")
        switch action {
        case "feed": sendJS("phoneFeed")
        case "clean": sendJS("phoneClean")
        case "play": sendJS("phonePlay")
        case "walk": tryStartWalk(manual: true)
        default: sendJS("pat")
        }
    }

    func buildMainMenu() {
        let mainMenu = NSMenu()
        let appMenuItem = NSMenuItem()
        mainMenu.addItem(appMenuItem)
        let appMenu = NSMenu()
        let quit = NSMenuItem(title: "退出绵绵", action: #selector(quitApp), keyEquivalent: "q")
        quit.target = self
        appMenu.addItem(quit)
        appMenuItem.submenu = appMenu
        NSApp.mainMenu = mainMenu
    }

    // MARK: - Status menu

    func buildStatusItem() {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItem.button?.title = "🐑"
        statusItem.button?.toolTip = "绵绵 · 小绵羊桌宠"

        menu = NSMenu()
        menu.delegate = self
        menu.autoenablesItems = false

        let header = NSMenuItem(title: "绵绵 · 会把背上的芒果分你一个", action: nil, keyEquivalent: "")
        header.isEnabled = false
        menu.addItem(header)
        menu.addItem(NSMenuItem.separator())

        let pat = NSMenuItem(title: "摸摸头", action: #selector(patAction), keyEquivalent: "")
        pat.target = self
        menu.addItem(pat)

        let bleat = NSMenuItem(title: "咩一下 · 伸个懒腰", action: #selector(stretchAction), keyEquivalent: "")
        bleat.target = self
        menu.addItem(bleat)

        let walk = NSMenuItem(title: "走两步（演示）", action: #selector(walkNowAction), keyEquivalent: "")
        walk.target = self
        menu.addItem(walk)

        let sleepDemo = NSMenuItem(title: "😴 睡觉（演示 10 秒）", action: #selector(sleepDemoAction), keyEquivalent: "")
        sleepDemo.target = self
        menu.addItem(sleepDemo)

        let talent = NSMenuItem(title: "🎭 才艺表演（12 秒）", action: #selector(talentAction), keyEquivalent: "")
        talent.target = self
        menu.addItem(talent)

        let disco = NSMenuItem(title: "😎 迪斯科（10 秒）", action: #selector(discoAction), keyEquivalent: "")
        disco.target = self
        menu.addItem(disco)

        let mango = NSMenuItem(title: "🥭 给我一个芒果", action: #selector(giveMangoAction), keyEquivalent: "")
        mango.target = self
        menu.addItem(mango)

        let visit = NSMenuItem(title: "🚪 串门…", action: #selector(openVisitPanel), keyEquivalent: "")
        visit.target = self
        menu.addItem(visit)
        menu.addItem(NSMenuItem.separator())

        let mute = NSMenuItem(title: "静音", action: #selector(toggleMute), keyEquivalent: "m")
        mute.target = self
        menu.addItem(mute)

        let pin = NSMenuItem(title: "始终置顶", action: #selector(togglePin), keyEquivalent: "")
        pin.target = self
        menu.addItem(pin)

        let sizeMenu = NSMenu()
        for value in [80, 100, 125] {
            let item = NSMenuItem(title: "\(value)%", action: #selector(scaleAction(_:)), keyEquivalent: "")
            item.tag = value
            item.target = self
            sizeMenu.addItem(item)
        }
        let sizeItem = NSMenuItem(title: "大小", action: nil, keyEquivalent: "")
        sizeItem.submenu = sizeMenu
        menu.addItem(sizeItem)
        menu.addItem(NSMenuItem.separator())

        let demoMenu = NSMenu()
        for (title, event) in [
            ("让她饿", "makeHungry"),
            ("让她变脏", "makeDirty"),
            ("想陪你玩", "playRequest"),
            ("恢复精神", "resetNeeds")
        ] {
            let item = NSMenuItem(title: title, action: #selector(demoAction(_:)), keyEquivalent: "")
            item.target = self
            item.representedObject = event
            demoMenu.addItem(item)
        }
        let demoItem = NSMenuItem(title: "演示（不用等）", action: nil, keyEquivalent: "")
        demoItem.submenu = demoMenu
        menu.addItem(demoItem)

        let sync = NSMenuItem(title: "📱 手机同步…", action: #selector(showSyncInfo), keyEquivalent: "")
        sync.target = self
        menu.addItem(sync)

        let web = NSMenuItem(title: "在浏览器中打开网页版", action: #selector(openWebVersion), keyEquivalent: "")
        web.target = self
        menu.addItem(web)

        let quit = NSMenuItem(title: "退出绵绵", action: #selector(quitApp), keyEquivalent: "q")
        quit.target = self
        menu.addItem(quit)

        statusItem.menu = menu
        updateMenuStates()
    }

    func updateMenuStates() {
        guard let menu else { return }
        for item in menu.items {
            if item.action == #selector(toggleMute) {
                item.state = muted ? .on : .off
                item.title = muted ? "取消静音" : "静音"
            }
            if item.action == #selector(togglePin) {
                item.state = pinned ? .on : .off
            }
            if let submenu = item.submenu {
                for sub in submenu.items {
                    sub.state = Int((scale * 100).rounded()) == sub.tag ? .on : .off
                }
            }
        }
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        updateMenuStates()
    }

    @objc func patAction() {
        sendJS("pat")
    }

    @objc func stretchAction() {
        sendJS("stretchNow")
    }

    @objc func walkNowAction() {
        tryStartWalk(manual: true)
    }

    @objc func sleepDemoAction() {
        logLine("sleep demo from menu")
        sendJS("sleepDemo")
    }

    @objc func talentAction() {
        logLine("talent from menu")
        sendJS("talentShow")
    }

    @objc func discoAction() {
        if walkActive { cancelWalk() }
        logLine("disco from menu")
        sendJS("disco")
    }

    @objc func giveMangoAction() {
        logLine("mango from menu")
        sendJS("giveMango")
    }

    // MARK: - 串门

    @objc func openVisitPanel() {
        if visitPanel == nil {
            let panel = VisitPanel()
            panel.onGenerate = { [weak self] in self?.generateVisitCode() }
            panel.onJoin = { [weak self] code in self?.joinVisit(code) }
            panel.onEnd = { [weak self] in self?.endVisit() }
            visitPanel = panel
        }
        NSApp.activate(ignoringOtherApps: true)
        visitPanel?.center()
        visitPanel?.makeKeyAndOrderFront(nil)
        if hostVisitCode == nil {
            visitPanel?.setStatus("点「生成邀请码」，把邀请码发给好朋友。")
        }
    }

    func snapshotVisitPanel(to path: String) {
        guard let view = visitPanel?.contentView,
              let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return }
        view.cacheDisplay(in: view.bounds, to: rep)
        guard let data = rep.representation(using: .png, properties: [:]) else { return }
        do {
            try data.write(to: URL(fileURLWithPath: path))
            logLine("visit panel snapshot \(path)")
        } catch {
            logLine("visit panel snapshot failed \(error.localizedDescription)")
        }
    }

    func visitBaseURL() -> String {
        if let tunnel = tunnelSyncURL() { return tunnel }
        let ip = localIPv4Address() ?? "127.0.0.1"
        return "http://\(ip):8765"
    }

    func encodeVisitCode(base: String, code: String) -> String? {
        let payload: [String: Any] = ["v": 1, "u": base, "c": code, "n": "绵绵"]
        guard let data = try? JSONSerialization.data(withJSONObject: payload) else { return nil }
        let b64 = data.base64EncodedString()
            .replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
        return "MM1-" + b64
    }

    func decodeVisitCode(_ raw: String) -> (host: String, code: String)? {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard trimmed.hasPrefix("MM1-") else { return nil }
        var b64 = String(trimmed.dropFirst(4))
            .replacingOccurrences(of: "-", with: "+")
            .replacingOccurrences(of: "_", with: "/")
        let pad = (4 - b64.count % 4) % 4
        if pad > 0 { b64 += String(repeating: "=", count: pad) }
        guard let data = Data(base64Encoded: b64),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let host = obj["u"] as? String,
              let code = obj["c"] as? String,
              host.hasPrefix("http"),
              !code.isEmpty else { return nil }
        return (host, code)
    }

    func generateVisitCode() {
        guard let server = syncServer else {
            visitPanel?.setStatus("同步服务没启动，重启绵绵后再试。")
            return
        }
        guard let code = server.startVisitSession(),
              let encoded = encodeVisitCode(base: visitBaseURL(), code: code) else {
            visitPanel?.setStatus("生成邀请码失败。")
            return
        }
        hostVisitCode = code
        visitPanel?.setCode(encoded)
        visitPanel?.setStatus("邀请码已生成。发给好朋友，等朋友输入后两边会一起串门。")
    }

    func joinVisit(_ raw: String) {
        guard let parsed = decodeVisitCode(raw) else {
            visitPanel?.setStatus("邀请码格式不对，请让朋友重新复制一次。")
            return
        }
        visitManager?.stop(reason: "切换到新的串门")
        visitManager = VisitManager(
            host: parsed.host,
            code: parsed.code,
            stateProvider: { [weak self] in self?.syncServer?.currentStateData() },
            onSnapshot: { [weak self] data in self?.sendVisitSnapshot(data, event: "visitHost", name: "绵绵") },
            onStatus: { [weak self] text in self?.visitPanel?.setStatus(text) },
            onEnd: { [weak self] reason in
                self?.sendJS("visitEnd")
                self?.visitPanel?.setStatus(reason)
                self?.visitManager = nil
            }
        )
        visitManager?.start()
        visitPanel?.setStatus("正在连接朋友家…")
    }

    func endVisit() {
        visitManager?.stop(reason: "已结束串门")
        visitManager = nil
        syncServer?.stopVisitSession()
        hostVisitCode = nil
        sendJS("visitEnd")
        visitPanel?.setStatus("已结束串门。")
    }

    func handleGuestVisit(_ data: Data, _ name: String) {
        sendVisitSnapshot(data, event: "visitGuest", name: name)
        visitPanel?.setStatus("朋友来串门啦！")
    }

    func sendVisitSnapshot(_ data: Data, event: String, name: String) {
        guard let webView,
              let stateObject = try? JSONSerialization.jsonObject(with: data) else { return }
        let payload: [String: Any] = ["name": name, "state": stateObject]
        guard let payloadData = try? JSONSerialization.data(withJSONObject: payload),
              let json = String(data: payloadData, encoding: .utf8) else { return }
        webView.evaluateJavaScript("window.sheepHost && window.sheepHost.event('\(event)', \(json))")
    }

    func nextWalkDelay() -> TimeInterval {
        Double.random(in: 280...320)
    }

    func scheduleWalk(after seconds: TimeInterval) {
        walkScheduler?.invalidate()
        let timer = Timer(timeInterval: max(1, seconds), repeats: false) { [weak self] _ in
            guard let self else { return }
            self.walkScheduler = nil
            self.tryStartWalk(manual: false)
        }
        walkScheduler = timer
        RunLoop.main.add(timer, forMode: .common)
        logLine("walk scheduled in \(Int(seconds))s")
    }

    func tryStartWalk(manual: Bool) {
        guard !walkActive, let webView else { return }
        webView.evaluateJavaScript("window.__sheep && window.__sheep.canWalk ? window.__sheep.canWalk() : false") { [weak self] result, _ in
            DispatchQueue.main.async {
                guard let self else { return }
                if (result as? Bool) == true {
                    self.startWalk(manual: manual)
                } else {
                    logLine("walk skipped manual=\(manual)")
                    if manual { self.sendJS("walkDenied") }
                    self.scheduleWalk(after: self.nextWalkDelay())
                }
            }
        }
    }

    func startWalk(manual: Bool) {
        guard !walkActive, let window else { return }
        let frame = window.frame
        let center = NSPoint(x: frame.midX, y: frame.midY)
        let screen = NSScreen.screens.first { $0.frame.contains(center) } ?? NSScreen.main
        guard let visible = screen?.visibleFrame else {
            scheduleWalk(after: nextWalkDelay())
            return
        }

        let startX = frame.origin.x
        let leftSpace = startX - visible.minX
        let rightSpace = visible.maxX - frame.maxX
        let preferred: CGFloat = 200
        var positions: [CGFloat] = []
        if leftSpace >= 130 && rightSpace >= 130 {
            let d = min(preferred, leftSpace, rightSpace)
            positions = [0, -d, 0, d, 0]
        } else if max(leftSpace, rightSpace) >= 70 {
            let d = min(preferred, max(leftSpace, rightSpace))
            let sign: CGFloat = leftSpace >= rightSpace ? -1 : 1
            positions = [0, sign * d, 0, sign * d, 0]
        } else {
            logLine("walk skipped: not enough horizontal space")
            scheduleWalk(after: nextWalkDelay())
            return
        }

        let d = abs(positions[1])
        let legDuration = max(1.8, Double(d) / 62.0)
        let pause = 0.28
        var segments: [WalkSegment] = []
        var cursor: TimeInterval = 0
        for i in 0..<4 {
            let from = positions[i]
            let to = positions[i + 1]
            if i > 0 { cursor += pause }
            segments.append(WalkSegment(
                start: cursor,
                duration: legDuration,
                fromX: startX + from,
                toX: startX + to,
                faceRight: to > from
            ))
            cursor += legDuration
        }

        walkScheduler?.invalidate()
        walkScheduler = nil
        walkSegments = segments
        walkStartX = startX
        walkStartY = frame.origin.y
        walkStartedAt = ProcessInfo.processInfo.systemUptime
        walkSegmentIndex = -1
        walkActive = true
        logLine("walkStart x=\(Int(startX)) d=\(Int(d)) y=\(Int(frame.origin.y)) manual=\(manual) legs=\(segments.count)")
        sendJS("walkStart")
        let timer = Timer(timeInterval: 1.0 / 60.0, repeats: true) { [weak self] _ in
            self?.walkTick()
        }
        walkTimer = timer
        RunLoop.main.add(timer, forMode: .common)
        walkTick()
    }

    func walkTick() {
        guard walkActive, let window, !walkSegments.isEmpty else { return }
        let elapsed = ProcessInfo.processInfo.systemUptime - walkStartedAt
        let last = walkSegments[walkSegments.count - 1]
        if elapsed >= last.start + last.duration + 0.15 {
            finishWalk(canceled: false)
            return
        }
        var index = 0
        for (i, seg) in walkSegments.enumerated() {
            if elapsed >= seg.start { index = i } else { break }
        }
        if index != walkSegmentIndex {
            walkSegmentIndex = index
            let seg = walkSegments[index]
            sendJS(seg.faceRight ? "walkFaceRight" : "walkFaceLeft")
            logLine("walkLeg \(index) face=\(seg.faceRight ? "right" : "left") x=\(Int(seg.fromX))→\(Int(seg.toX))")
        }
        let seg = walkSegments[index]
        let u = min(1, max(0, (elapsed - seg.start) / seg.duration))
        let eased = u * u * (3 - 2 * u)
        var origin = window.frame.origin
        origin.x = seg.fromX + (seg.toX - seg.fromX) * CGFloat(eased)
        origin.y = walkStartY
        window.setFrameOrigin(origin)
    }

    func finishWalk(canceled: Bool) {
        guard walkActive else { return }
        walkActive = false
        walkTimer?.invalidate()
        walkTimer = nil
        if !canceled, let window {
            var frame = window.frame
            frame.origin.x = walkStartX
            frame.origin.y = walkStartY
            window.setFrame(frame, display: true, animate: false)
        }
        sendJS("walkEnd")
        logLine("walkEnd canceled=\(canceled) x=\(Int(window?.frame.origin.x ?? 0))")
        saveFrame()
        scheduleWalk(after: nextWalkDelay())
    }

    func cancelWalk() {
        guard walkActive else { return }
        finishWalk(canceled: true)
    }

    @objc func toggleMute() {
        muted.toggle()
        defaults.set(muted, forKey: "muted")
        applyMute()
        updateMenuStates()
    }

    @objc func togglePin() {
        pinned.toggle()
        window.level = pinned ? .floating : .normal
        if pinned { window.orderFrontRegardless() }
        defaults.set(pinned, forKey: "pinned")
        updateMenuStates()
    }

    @objc func scaleAction(_ sender: NSMenuItem) {
        let next = min(2.0, max(0.6, CGFloat(sender.tag) / 100.0))
        applyScale(next)
    }

    @objc func demoAction(_ sender: NSMenuItem) {
        guard let event = sender.representedObject as? String else { return }
        logLine("demo \(event)")
        sendJS(event)
    }

    func tunnelSyncURL() -> String? {
        let path = "/tmp/mianmian-tunnel-url"
        guard let raw = try? String(contentsOfFile: path, encoding: .utf8) else { return nil }
        let url = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard url.hasPrefix("https://"), url.contains("serveousercontent.com") else { return nil }
        return url
    }

    @objc func showSyncInfo() {
        let ip = localIPv4Address() ?? "127.0.0.1"
        let localURL = "http://\(ip):8765/"
        let tunnel = tunnelSyncURL()
        let showURL = tunnel ?? localURL
        let alert = NSAlert()
        alert.messageText = syncServer == nil ? "手机同步未启动" : "手机同步"
        if syncServer == nil {
            alert.informativeText = "端口 8765 可能被占用。重启绵绵后再试。"
        } else if let tunnel {
            alert.informativeText = """
            公网地址（手机任意网络）：
            \(tunnel)

            同一 Wi-Fi 也可用：
            \(localURL)

            手机打开地址后即可看到同一只小羊，并喂食/洗澡/陪玩。
            公网隧道是临时公开链接，演示结束在运行隧道脚本的终端按 Ctrl+C 关闭。
            """
        } else {
            alert.informativeText = """
            同一 Wi-Fi：手机浏览器打开
            \(localURL)

            不在同一 Wi-Fi：在项目目录运行
            bash tools/tunnel.sh
            等终端出现 https 地址后，再打开本菜单即可扫码。

            公网隧道是临时公开链接，演示结束按 Ctrl+C 关闭。
            """
        }
        alert.addButton(withTitle: "复制链接")
        alert.addButton(withTitle: "好")
        if let qr = qrImage(for: showURL) {
            let imageView = NSImageView(image: qr)
            imageView.frame = NSRect(x: 0, y: 0, width: 168, height: 168)
            imageView.imageScaling = .scaleProportionallyUpOrDown
            alert.accessoryView = imageView
        }
        if alert.runModal() == .alertFirstButtonReturn {
            NSPasteboard.general.clearContents()
            NSPasteboard.general.setString(showURL, forType: .string)
        }
    }

    @objc func openWebVersion() {
        guard let resources = Bundle.main.resourceURL else { return }
        let page = resources.appendingPathComponent("web/index.html")
        NSWorkspace.shared.open(page)
    }

    @objc func quitApp() {
        saveFrame()
        NSApp.terminate(nil)
    }

    func applyScale(_ next: CGFloat) {
        guard next != scale else { return }
        if walkActive { cancelWalk() }
        let oldFrame = window.frame
        let topLeft = NSPoint(x: oldFrame.minX, y: oldFrame.maxY)
        scale = next
        let size = NSSize(width: kBaseWidth * scale, height: kBaseHeight * scale)
        var frame = NSRect(x: topLeft.x, y: topLeft.y - size.height, width: size.width, height: size.height)
        frame.origin = clampedOrigin(frame.origin)
        window.setFrame(frame, display: true, animate: false)
        defaults.set(Double(scale), forKey: "scale")
        updateMenuStates()
    }

    // MARK: - JS bridge

    func sendJS(_ event: String, arg: String = "") {
        let payload = arg.isEmpty ? "" : ", \(arg)"
        let js = "if (window.sheepHost) { window.sheepHost.event('\(event)'\(payload)); }"
        webView?.evaluateJavaScript(js) { _, error in
            if let error { logLine("JS 调用失败 \(event): \(error.localizedDescription)") }
        }
    }

    func applyMute() {
        sendJS("mute", arg: muted ? "true" : "false")
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.name == "sheep",
              let body = message.body as? [String: Any],
              let type = body["type"] as? String else { return }

        switch type {
        case "ready":
            let w = body["w"] ?? "?"
            let h = body["h"] ?? "?"
            let drawsBg = webView.value(forKey: "drawsBackground") ?? "?"
            logLine("ready web=\(w)x\(h) window=\(window.frame) visible=\(window.isVisible) drawsBackground=\(drawsBg) windowOpaque=\(window.isOpaque)")
            applyMute()
            if ProcessInfo.processInfo.environment["MIANMIAN_SELFTEST"] == "click" {
                webView.evaluateJavaScript("window.__logPointers = true", completionHandler: nil)
                DispatchQueue.main.asyncAfter(deadline: .now() + 2.0) { [weak self] in
                    guard let self, let window = self.window else { return }
                    let p = NSPoint(x: window.frame.width / 2, y: window.frame.height / 2)
                    let t = ProcessInfo.processInfo.systemUptime
                    let down = NSEvent.mouseEvent(with: .leftMouseDown, location: p, modifierFlags: [], timestamp: t, windowNumber: window.windowNumber, context: nil, eventNumber: 1, clickCount: 1, pressure: 1)
                    let up = NSEvent.mouseEvent(with: .leftMouseUp, location: p, modifierFlags: [], timestamp: t + 0.05, windowNumber: window.windowNumber, context: nil, eventNumber: 2, clickCount: 1, pressure: 0)
                    if let down { NSApp.postEvent(down, atStart: false) }
                    if let up { NSApp.postEvent(up, atStart: false) }
                    logLine("selftest click posted")
                }
            }
            if let demo = ProcessInfo.processInfo.environment["MIANMIAN_DEMO"], !demo.isEmpty {
                DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) { [weak self] in
                    logLine("demo env \(demo)")
                    self?.sendJS(demo)
                }
            }
        case "stretch":
            logLine("stretch at=\(body["at"] ?? "?") manual=\(body["manual"] ?? false)")
        case "pat":
            let action = body["action"] ?? "pat"
            let clicks = body["clicks"] ?? 0
            logLine("pat action=\(action) clicks=\(clicks)")
        case "needs":
            logLine("needs event=\(body["event"] ?? "?") t=\(body["t"] ?? "?") clicks=\(body["clicks"] ?? 0)")
        case "sleep":
            if let active = body["active"] as? Bool {
                if active, walkActive { cancelWalk() }
                logLine("sleep active=\(active)")
            }
        case "sync":
            if let state = body["state"], JSONSerialization.isValidJSONObject(state),
               let data = try? JSONSerialization.data(withJSONObject: state) {
                syncServer?.updateState(data)
            }
        case "items":
            let raw = body["rects"] as? [[String: Any]] ?? []
            itemRects = raw.compactMap { dict in
                guard let x = (dict["x"] as? NSNumber)?.doubleValue,
                      let y = (dict["y"] as? NSNumber)?.doubleValue,
                      let w = (dict["w"] as? NSNumber)?.doubleValue,
                      let h = (dict["h"] as? NSNumber)?.doubleValue else { return nil }
                return CGRect(x: x, y: y, width: w, height: h)
            }
            logLine("items count=\(itemRects.count)")
            if ProcessInfo.processInfo.environment["MIANMIAN_SELFTEST"] == "item",
               !selftestItemClicked,
               let first = itemRects.first {
                selftestItemClicked = true
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { [weak self] in
                    guard let self, let window = self.window else { return }
                    let p = NSPoint(x: first.midX, y: self.webView.bounds.height - first.midY)
                    let t = ProcessInfo.processInfo.systemUptime
                    let down = NSEvent.mouseEvent(with: .leftMouseDown, location: p, modifierFlags: [], timestamp: t, windowNumber: window.windowNumber, context: nil, eventNumber: 3, clickCount: 1, pressure: 1)
                    let up = NSEvent.mouseEvent(with: .leftMouseUp, location: p, modifierFlags: [], timestamp: t + 0.05, windowNumber: window.windowNumber, context: nil, eventNumber: 4, clickCount: 1, pressure: 0)
                    if let down { NSApp.postEvent(down, atStart: false) }
                    if let up { NSApp.postEvent(up, atStart: false) }
                    logLine("selftest item click at=\(p.x),\(p.y)")
                }
            }
        case "itemDrag":
            interactiveDrag = (body["active"] as? Bool) ?? false
            logLine("itemDrag active=\(interactiveDrag)")
        case "audio":
            logLine("audio state=\(body["state"] ?? "?")")
        case "pointerdown":
            logLine("pointerdown x=\(body["x"] ?? "?") y=\(body["y"] ?? "?") tag=\(body["tag"] ?? "?")")
        case "muted":
            if let value = body["muted"] as? Bool, value != muted {
                muted = value
                defaults.set(muted, forKey: "muted")
                updateMenuStates()
            }
        case "error":
            logLine("js-error \(body["message"] ?? "?")")
        default:
            logLine("js \(type)")
        }
    }

    // MARK: - Drag / click

    func isInsideItem(_ event: NSEvent) -> Bool {
        guard !itemRects.isEmpty else { return false }
        let p = event.locationInWindow
        let point = NSPoint(x: p.x, y: webView.bounds.height - p.y)
        return itemRects.contains { $0.insetBy(dx: -4, dy: -4).contains(point) }
    }

    func installEventMonitor() {
        eventMonitor = NSEvent.addLocalMonitorForEvents(matching: [.leftMouseDown, .leftMouseDragged, .leftMouseUp, .rightMouseDown]) { [weak self] event in
            guard let self, let window = self.window, event.window === window else { return event }

            switch event.type {
            case .leftMouseDown:
                let insideItem = self.isInsideItem(event)
                self.interactiveDrag = insideItem
                self.didDrag = insideItem
                if insideItem {
                    self.dragStartMouse = nil
                    self.dragStartOrigin = nil
                } else {
                    self.dragStartMouse = NSEvent.mouseLocation
                    self.dragStartOrigin = window.frame.origin
                }
                window.orderFrontRegardless()
            case .leftMouseDragged:
                if self.interactiveDrag { return event }
                guard let start = self.dragStartMouse, self.dragStartOrigin != nil else { return event }
                let point = NSEvent.mouseLocation
                let dx = point.x - start.x
                let dy = point.y - start.y
                if !self.didDrag && (abs(dx) + abs(dy)) > 3 {
                    self.didDrag = true
                    if self.walkActive {
                        self.cancelWalk()
                        self.dragStartOrigin = window.frame.origin
                        self.dragStartMouse = point
                    }
                }
                if self.didDrag, let dragStart = self.dragStartMouse, let dragOrigin = self.dragStartOrigin {
                    window.setFrameOrigin(NSPoint(
                        x: dragOrigin.x + (point.x - dragStart.x),
                        y: dragOrigin.y + (point.y - dragStart.y)
                    ))
                }
            case .leftMouseUp:
                if self.interactiveDrag {
                    self.interactiveDrag = false
                    self.dragStartMouse = nil
                    self.dragStartOrigin = nil
                    self.didDrag = false
                    return event
                }
                if self.didDrag {
                    var frame = window.frame
                    frame.origin = self.clampedOrigin(frame.origin)
                    window.setFrame(frame, display: true, animate: false)
                    self.saveFrame()
                } else {
                    self.sendJS("pat")
                }
                self.dragStartMouse = nil
                self.dragStartOrigin = nil
                self.didDrag = false
            case .rightMouseDown:
                if self.walkActive { self.cancelWalk() }
                self.menu.popUp(positioning: nil, at: NSEvent.mouseLocation, in: nil)
                return nil
            default:
                break
            }
            return event
        }
    }

    // MARK: - WebKit navigation

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        logLine("webview didFinish")
        maybeSnapshot()
    }

    func maybeSnapshot() {
        guard let path = ProcessInfo.processInfo.environment["MIANMIAN_SNAPSHOT"], !path.isEmpty else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.4) { [weak self] in
            guard let self, let webView = self.webView else { return }
            let config = WKSnapshotConfiguration()
            config.rect = webView.bounds
            webView.takeSnapshot(with: config) { image, error in
                if let image,
                   let tiff = image.tiffRepresentation,
                   let rep = NSBitmapImageRep(data: tiff),
                   let png = rep.representation(using: .png, properties: [:]) {
                    try? png.write(to: URL(fileURLWithPath: path))
                    logLine("snapshot saved \(path) size=\(Int(image.size.width))x\(Int(image.size.height))")
                } else {
                    logLine("snapshot failed \(error?.localizedDescription ?? "unknown")")
                }
                if ProcessInfo.processInfo.environment["MIANMIAN_SNAPSHOT_EXIT"] == "1" {
                    NSApp.terminate(nil)
                }
            }
        }
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        logLine("webview fail \(error.localizedDescription)")
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        logLine("webview provisional fail \(error.localizedDescription)")
    }
}

func localIPv4Address() -> String? {
    var addressPointer: UnsafeMutablePointer<ifaddrs>?
    guard getifaddrs(&addressPointer) == 0, let first = addressPointer else { return nil }
    defer { freeifaddrs(addressPointer) }

    var en0: String?
    var fallback: String?
    var pointer = first
    while true {
        let flags = Int32(pointer.pointee.ifa_flags)
        if (flags & IFF_UP) != 0, (flags & IFF_LOOPBACK) == 0,
           let address = pointer.pointee.ifa_addr,
           address.pointee.sa_family == sa_family_t(AF_INET) {
            var host = [CChar](repeating: 0, count: Int(NI_MAXHOST))
            if getnameinfo(address, socklen_t(address.pointee.sa_len), &host, socklen_t(host.count), nil, 0, NI_NUMERICHOST) == 0 {
                let ip = String(cString: host)
                if !ip.hasPrefix("169.254.") {
                    let name = String(cString: pointer.pointee.ifa_name)
                    if name == "en0" { en0 = ip }
                    if fallback == nil { fallback = ip }
                }
            }
        }
        guard let next = pointer.pointee.ifa_next else { break }
        pointer = next
    }
    return en0 ?? fallback
}

func qrImage(for string: String) -> NSImage? {
    guard let filter = CIFilter(name: "CIQRCodeGenerator") else { return nil }
    filter.setValue(Data(string.utf8), forKey: "inputMessage")
    filter.setValue("M", forKey: "inputCorrectionLevel")
    guard let output = filter.outputImage else { return nil }
    let scaled = output.transformed(by: CGAffineTransform(scaleX: 8, y: 8))
    let rep = NSCIImageRep(ciImage: scaled)
    let image = NSImage(size: rep.size)
    image.addRepresentation(rep)
    return image
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let delegate = AppDelegate()
app.delegate = delegate
app.run()

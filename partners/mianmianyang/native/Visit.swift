import Foundation
import AppKit

/// 客人端：轮询朋友家的状态，同时把自己的状态推过去。
final class VisitManager {
    private let host: String
    private let code: String
    private let stateProvider: () -> Data?
    private let onSnapshot: (Data) -> Void
    private let onStatus: (String) -> Void
    private let onEnd: (String) -> Void

    private var timer: Timer?
    private var failures = 0
    private var active = false
    private var ended = false

    init(host: String,
         code: String,
         stateProvider: @escaping () -> Data?,
         onSnapshot: @escaping (Data) -> Void,
         onStatus: @escaping (String) -> Void,
         onEnd: @escaping (String) -> Void) {
        self.host = host.hasSuffix("/") ? String(host.dropLast()) : host
        self.code = code
        self.stateProvider = stateProvider
        self.onSnapshot = onSnapshot
        self.onStatus = onStatus
        self.onEnd = onEnd
    }

    var isActive: Bool { active }

    func start() {
        guard !active else { return }
        active = true
        ended = false
        failures = 0
        onStatus("正在连接朋友家…")
        tick()
        let t = Timer(timeInterval: 1.0, repeats: true) { [weak self] _ in
            self?.tick()
        }
        timer = t
        RunLoop.main.add(t, forMode: .common)
    }

    func stop(reason: String = "串门结束") {
        guard active || !ended else { return }
        active = false
        ended = true
        timer?.invalidate()
        timer = nil
        onEnd(reason)
    }

    private func tick() {
        guard active else { return }
        guard let state = stateProvider() else { return }
        let escaped = code.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? code
        guard let hostURL = URL(string: "\(host)/api/visit/host?code=\(escaped)"),
              let guestURL = URL(string: "\(host)/api/visit/guest?code=\(escaped)") else {
            fail("邀请码里的地址无效")
            return
        }

        var getRequest = URLRequest(url: hostURL)
        getRequest.timeoutInterval = 6
        URLSession.shared.dataTask(with: getRequest) { [weak self] data, response, error in
            guard let self, self.active else { return }
            if let error {
                self.fail("连不上朋友家：\(error.localizedDescription)")
                return
            }
            guard let http = response as? HTTPURLResponse, http.statusCode == 200, let data else {
                self.fail("邀请码失效或朋友已关闭串门")
                return
            }
            DispatchQueue.main.async {
                guard self.active else { return }
                self.failures = 0
                self.onSnapshot(data)
                self.onStatus("正在朋友家串门…")
            }
        }.resume()

        var pushRequest = URLRequest(url: guestURL)
        pushRequest.httpMethod = "POST"
        pushRequest.timeoutInterval = 6
        pushRequest.setValue("application/json", forHTTPHeaderField: "Content-Type")
        var body = Data("{\"name\":\"绵绵\",\"state\":".utf8)
        body.append(state)
        body.append(Data("}".utf8))
        pushRequest.httpBody = body
        URLSession.shared.dataTask(with: pushRequest) { [weak self] _, response, error in
            guard let self, self.active else { return }
            if error != nil {
                self.fail("把自己的状态送到朋友家失败")
                return
            }
            if let http = response as? HTTPURLResponse, http.statusCode != 200 {
                self.fail("朋友家的串门码已失效")
            }
        }.resume()
    }

    private func fail(_ message: String) {
        DispatchQueue.main.async {
            guard self.active else { return }
            self.failures += 1
            if self.failures >= 3 {
                self.stop(reason: message)
            } else {
                self.onStatus(message)
            }
        }
    }
}

/// 右键“串门…”打开的小面板：生成邀请码 / 输入邀请码。
final class VisitPanel: NSPanel {
    var onGenerate: (() -> Void)?
    var onJoin: ((String) -> Void)?
    var onEnd: (() -> Void)?
    var onClose: (() -> Void)?

    private let codeField = NSTextField(string: "")
    private let guestField = NSTextField(string: "")
    private let statusLabel = NSTextField(wrappingLabelWithString: "点「生成邀请码」，把邀请码发给好朋友。")
    private let hintLabel = NSTextField(wrappingLabelWithString: "同一 Wi-Fi 直接生成即可；不在同一网络，先在终端运行 bash tools/tunnel.sh，等公网地址出现后再生成邀请码。")

    init() {
        super.init(contentRect: NSRect(x: 0, y: 0, width: 500, height: 410),
                   styleMask: [.titled, .closable, .utilityWindow],
                   backing: .buffered,
                   defer: false)
        title = "串门"
        isFloatingPanel = true
        level = .floating
        isReleasedWhenClosed = false
        hidesOnDeactivate = false
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]

        let content = NSView()
        content.translatesAutoresizingMaskIntoConstraints = false
        contentView = content

        let titleLabel = NSTextField(labelWithString: "串门 · 和好朋友的绵绵见面")
        titleLabel.font = NSFont.systemFont(ofSize: 20, weight: .bold)
        titleLabel.textColor = NSColor(calibratedRed: 0.42, green: 0.24, blue: 0.36, alpha: 1)

        let hostTitle = NSTextField(labelWithString: "① 让朋友来我家")
        hostTitle.font = NSFont.systemFont(ofSize: 13, weight: .semibold)
        let guestTitle = NSTextField(labelWithString: "② 去朋友家串门")
        guestTitle.font = NSFont.systemFont(ofSize: 13, weight: .semibold)

        codeField.isEditable = false
        codeField.isSelectable = true
        codeField.font = NSFont.monospacedSystemFont(ofSize: 10.5, weight: .regular)
        codeField.placeholderString = "点「生成邀请码」"
        codeField.lineBreakMode = .byTruncatingMiddle
        codeField.setContentHuggingPriority(.defaultLow, for: .horizontal)
        codeField.widthAnchor.constraint(greaterThanOrEqualToConstant: 300).isActive = true

        guestField.placeholderString = "粘贴朋友的邀请码，例如 MM1-…"
        guestField.font = NSFont.monospacedSystemFont(ofSize: 10.5, weight: .regular)
        guestField.lineBreakMode = .byTruncatingMiddle
        guestField.setContentHuggingPriority(.defaultLow, for: .horizontal)

        let generateButton = NSButton(title: "生成邀请码", target: self, action: #selector(generateClicked))
        let copyButton = NSButton(title: "复制", target: self, action: #selector(copyClicked))
        let joinButton = NSButton(title: "去串门", target: self, action: #selector(joinClicked))
        let endButton = NSButton(title: "结束串门", target: self, action: #selector(endClicked))
        generateButton.bezelStyle = .rounded
        copyButton.bezelStyle = .rounded
        joinButton.bezelStyle = .rounded
        endButton.bezelStyle = .rounded
        joinButton.keyEquivalent = "\r"

        statusLabel.font = NSFont.systemFont(ofSize: 12)
        statusLabel.textColor = NSColor(calibratedRed: 0.48, green: 0.34, blue: 0.43, alpha: 1)
        statusLabel.preferredMaxLayoutWidth = 460
        hintLabel.font = NSFont.systemFont(ofSize: 11)
        hintLabel.textColor = .secondaryLabelColor
        hintLabel.preferredMaxLayoutWidth = 460

        let hostRow = NSStackView(views: [codeField, generateButton, copyButton])
        hostRow.orientation = .horizontal
        hostRow.spacing = 8
        hostRow.alignment = .centerY

        let guestRow = NSStackView(views: [guestField, joinButton])
        guestRow.orientation = .horizontal
        guestRow.spacing = 8
        guestRow.alignment = .centerY

        let stack = NSStackView(views: [
            titleLabel, hostTitle, hostRow, hintLabel, guestTitle, guestRow, endButton, statusLabel
        ])
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 10
        stack.edgeInsets = NSEdgeInsets(top: 16, left: 18, bottom: 16, right: 18)
        stack.translatesAutoresizingMaskIntoConstraints = false
        content.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: content.leadingAnchor),
            stack.trailingAnchor.constraint(equalTo: content.trailingAnchor),
            stack.topAnchor.constraint(equalTo: content.topAnchor),
            stack.bottomAnchor.constraint(lessThanOrEqualTo: content.bottomAnchor),
            hostRow.widthAnchor.constraint(equalTo: stack.widthAnchor, constant: -36),
            guestRow.widthAnchor.constraint(equalTo: stack.widthAnchor, constant: -36)
        ])
    }

    func setCode(_ code: String) {
        codeField.stringValue = code
    }

    func setGuestText(_ text: String) {
        guestField.stringValue = text
    }

    func setStatus(_ text: String) {
        statusLabel.stringValue = text
    }

    @objc private func generateClicked() { onGenerate?() }
    @objc private func joinClicked() { onJoin?(guestField.stringValue) }
    @objc private func endClicked() { onEnd?() }
    @objc private func copyClicked() {
        guard !codeField.stringValue.isEmpty else { return }
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(codeField.stringValue, forType: .string)
        setStatus("邀请码已复制，发给好朋友吧。")
    }

    override func close() {
        super.close()
        onClose?()
    }
}

import Foundation
import Network

/// 一个只服务手机同步页的小型 HTTP 服务：
/// - GET /            手机同步页
/// - GET /phone       同上
/// - GET /api/state   桌面端最新状态（由 sync.js 推送）
/// - POST /api/action {"action":"feed|clean|pat|play"}
/// - GET /web/*       宠物页面与资源
/// - GET /health
final class SyncHTTPServer {

    let port: UInt16
    private let webRoot: URL
    private let listener: NWListener
    private let queue = DispatchQueue(label: "com.hackathon.mianmian.sync")
    private let onAction: (String) -> Void

    private var stateData: Data
    var onGuest: ((Data, String) -> Void)?
    private var visitCode: String?
    private var guestState: Data?
    private var guestName = ""
    private var guestAt: Date?

    init(port: UInt16, webRoot: URL, onAction: @escaping (String) -> Void) throws {
        self.port = port
        self.webRoot = webRoot.standardizedFileURL
        self.onAction = onAction
        self.stateData = Data("""
        {"v":1,"hunger":1,"clean":1,"hungry":false,"dirty":false,"cleanClicks":0,"playRemaining":0,"message":null,"danceRemaining":0,"danceSeq":0,"gifts":0,"toys":0}
        """.utf8)

        let params = NWParameters.tcp
        params.allowLocalEndpointReuse = true
        guard let nwPort = NWEndpoint.Port(rawValue: port) else {
            throw NSError(domain: "MianmianSync", code: 1, userInfo: [NSLocalizedDescriptionKey: "bad port"])
        }
        self.listener = try NWListener(using: params, on: nwPort)
    }

    func start() {
        listener.stateUpdateHandler = { state in
            switch state {
            case .ready:
                logLine("同步服务已启动 0.0.0.0:\(self.port)")
            case .failed(let error):
                logLine("同步服务失败: \(error.localizedDescription)")
            default:
                break
            }
        }
        listener.newConnectionHandler = { [weak self] connection in
            self?.handle(connection)
        }
        listener.start(queue: queue)
    }

    func stop() {
        listener.cancel()
    }

    func updateState(_ data: Data) {
        queue.async { self.stateData = data }
    }

    func currentStateData() -> Data {
        queue.sync { stateData }
    }

    func startVisitSession() -> String? {
        var generated = ""
        queue.sync {
            let chars = Array("ABCDEFGHJKLMNPQRSTUVWXYZ23456789")
            generated = String((0..<6).map { _ in chars[Int.random(in: 0..<chars.count)] })
            visitCode = generated
            guestState = nil
            guestName = ""
            guestAt = nil
        }
        return generated.isEmpty ? nil : generated
    }

    func stopVisitSession() {
        queue.sync {
            visitCode = nil
            guestState = nil
            guestName = ""
            guestAt = nil
        }
    }

    func activeVisitCode() -> String? {
        queue.sync { visitCode }
    }

    // MARK: - Connection

    private func handle(_ connection: NWConnection) {
        connection.start(queue: queue)
        receive(connection, buffer: Data())
    }

    private func receive(_ connection: NWConnection, buffer: Data) {
        connection.receive(minimumIncompleteLength: 1, maximumLength: 65536) { [weak self] data, _, isComplete, error in
            guard let self else { connection.cancel(); return }
            var next = buffer
            if let data, !data.isEmpty { next.append(data) }
            if let error {
                logLine("同步连接错误: \(error.localizedDescription)")
                connection.cancel()
                return
            }
            if self.consume(connection, buffer: next) { return }
            if isComplete {
                connection.cancel()
                return
            }
            self.receive(connection, buffer: next)
        }
    }

    private func consume(_ connection: NWConnection, buffer: Data) -> Bool {
        let marker = Data("\r\n\r\n".utf8)
        guard let headerRange = buffer.range(of: marker) else { return false }
        let headerData = buffer.subdata(in: 0..<headerRange.lowerBound)
        guard let headerText = String(data: headerData, encoding: .utf8) else {
            respond(connection, status: 400, type: "text/plain", body: Data("bad request".utf8))
            return true
        }

        let lines = headerText.components(separatedBy: "\r\n")
        guard let requestLine = lines.first else {
            respond(connection, status: 400, type: "text/plain", body: Data("bad request".utf8))
            return true
        }
        let parts = requestLine.split(separator: " ")
        guard parts.count >= 2 else {
            respond(connection, status: 400, type: "text/plain", body: Data("bad request".utf8))
            return true
        }
        let method = String(parts[0]).uppercased()
        let rawTarget = String(parts[1])
        let splitTarget = rawTarget.split(separator: "?", maxSplits: 1, omittingEmptySubsequences: false)
        var target = String(splitTarget[0])
        target = target.removingPercentEncoding ?? target
        var query: [String: String] = [:]
        if splitTarget.count > 1 {
            for pair in splitTarget[1].split(separator: "&") {
                let kv = pair.split(separator: "=", maxSplits: 1, omittingEmptySubsequences: false)
                guard let first = kv.first else { continue }
                let key = String(first).removingPercentEncoding ?? String(first)
                let value = kv.count > 1 ? (String(kv[1]).removingPercentEncoding ?? String(kv[1])) : ""
                query[key] = value
            }
        }

        var headers: [String: String] = [:]
        for line in lines.dropFirst() {
            guard let colon = line.firstIndex(of: ":") else { continue }
            let key = String(line[..<colon]).trimmingCharacters(in: .whitespaces).lowercased()
            let value = String(line[line.index(after: colon)...]).trimmingCharacters(in: .whitespaces)
            headers[key] = value
        }
        let length = Int(headers["content-length"] ?? "0") ?? 0
        let bodyStart = headerRange.upperBound
        guard buffer.distance(from: bodyStart, to: buffer.endIndex) >= length else { return false }
        let body: Data
        if length > 0, let bodyEnd = buffer.index(bodyStart, offsetBy: length, limitedBy: buffer.endIndex) {
            body = buffer.subdata(in: bodyStart..<bodyEnd)
        } else {
            body = Data()
        }

        route(connection, method: method, path: target, query: query, body: body)
        return true
    }

    // MARK: - Routes

    private func route(_ connection: NWConnection, method: String, path: String, query: [String: String], body: Data) {
        switch (method, path) {
        case ("GET", "/api/state"):
            respond(connection, status: 200, type: "application/json", body: stateData, extraHeaders: "Access-Control-Allow-Origin: *\r\n")

        case ("GET", "/api/visit/host"):
            let code = query["code"] ?? ""
            if !code.isEmpty, visitCode == code {
                respond(connection, status: 200, type: "application/json", body: stateData, extraHeaders: "Access-Control-Allow-Origin: *\r\n")
            } else {
                respond(connection, status: 403, type: "application/json", body: Data("{\"ok\":false,\"error\":\"bad code\"}".utf8))
            }

        case ("POST", "/api/visit/guest"):
            let code = query["code"] ?? ""
            guard !code.isEmpty, visitCode == code else {
                respond(connection, status: 403, type: "application/json", body: Data("{\"ok\":false,\"error\":\"bad code\"}".utf8))
                return
            }
            guard let object = try? JSONSerialization.jsonObject(with: body) as? [String: Any],
                  let stateObject = object["state"],
                  JSONSerialization.isValidJSONObject(stateObject),
                  let stateData = try? JSONSerialization.data(withJSONObject: stateObject) else {
                respond(connection, status: 400, type: "application/json", body: Data("{\"ok\":false}".utf8))
                return
            }
            let name = (object["name"] as? String) ?? "绵绵"
            queue.async {
                self.guestState = stateData
                self.guestName = name
                self.guestAt = Date()
                self.onGuest?(stateData, name)
            }
            respond(connection, status: 200, type: "application/json", body: Data("{\"ok\":true}".utf8), extraHeaders: "Access-Control-Allow-Origin: *\r\n")

        case ("GET", "/api/info"):
            let info = "{\"name\":\"绵绵\",\"port\":\(port)}"
            respond(connection, status: 200, type: "application/json", body: Data(info.utf8), extraHeaders: "Access-Control-Allow-Origin: *\r\n")

        case ("GET", "/health"):
            respond(connection, status: 200, type: "application/json", body: Data("{\"ok\":true}".utf8))

        case ("POST", "/api/action"):
            guard let object = try? JSONSerialization.jsonObject(with: body) as? [String: Any],
                  let action = object["action"] as? String else {
                respond(connection, status: 400, type: "application/json", body: Data("{\"ok\":false}".utf8))
                return
            }
            onAction(action)
            respond(connection, status: 200, type: "application/json", body: Data("{\"ok\":true}".utf8), extraHeaders: "Access-Control-Allow-Origin: *\r\n")

        case ("GET", "/"):
            serveFile(connection, relativePath: "phone.html", fallbackType: "text/html")

        case ("GET", "/phone"):
            serveFile(connection, relativePath: "phone.html", fallbackType: "text/html")

        case ("GET", let p) where p.hasPrefix("/web/"):
            let relative = String(p.dropFirst("/web/".count))
            serveFile(connection, relativePath: relative, fallbackType: "application/octet-stream")

        case ("OPTIONS", _):
            respond(connection, status: 204, type: "text/plain", body: Data(), extraHeaders: "Access-Control-Allow-Origin: *\r\nAccess-Control-Allow-Headers: Content-Type\r\nAccess-Control-Allow-Methods: GET, POST, OPTIONS\r\n")

        default:
            respond(connection, status: 404, type: "text/plain", body: Data("not found".utf8))
        }
    }

    private func serveFile(_ connection: NWConnection, relativePath: String, fallbackType: String) {
        let candidate = webRoot.appendingPathComponent(relativePath).standardizedFileURL
        let rootPath = webRoot.path.hasSuffix("/") ? webRoot.path : webRoot.path + "/"
        guard candidate.path.hasPrefix(rootPath),
              FileManager.default.fileExists(atPath: candidate.path),
              let data = try? Data(contentsOf: candidate) else {
            respond(connection, status: 404, type: "text/plain", body: Data("not found".utf8))
            return
        }
        respond(connection, status: 200, type: mimeType(for: candidate.path, fallback: fallbackType), body: data)
    }

    private func mimeType(for path: String, fallback: String) -> String {
        switch (path as NSString).pathExtension.lowercased() {
        case "html", "htm": return "text/html; charset=utf-8"
        case "css": return "text/css; charset=utf-8"
        case "js": return "text/javascript; charset=utf-8"
        case "json": return "application/json; charset=utf-8"
        case "svg": return "image/svg+xml"
        case "png": return "image/png"
        case "ico": return "image/x-icon"
        default: return fallback
        }
    }

    private func respond(_ connection: NWConnection, status: Int, type: String, body: Data, extraHeaders: String = "") {
        let reason: String
        switch status {
        case 200: reason = "OK"
        case 204: reason = "No Content"
        case 400: reason = "Bad Request"
        case 404: reason = "Not Found"
        default: reason = "OK"
        }
        let head = "HTTP/1.1 \(status) \(reason)\r\nContent-Type: \(type)\r\nContent-Length: \(body.count)\r\nCache-Control: no-store\r\nConnection: close\r\n\(extraHeaders)\r\n"
        var data = Data(head.utf8)
        data.append(body)
        connection.send(content: data, completion: .contentProcessed { _ in
            connection.cancel()
        })
    }
}

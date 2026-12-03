import Foundation

/// What the app window may show, and how addresses are read. Only Foundation, so
/// `ios/tests/run.sh` checks it with `swiftc` alone; android/…/ShellRules.java is the same rule
/// set for Android, with the same test cases.
enum ShellRules {
    static let defaultServer = "https://manjaro-server.tailcccf0b.ts.net"

    /// The longest shared text passed on to the chat (the rest is cut).
    static let shareLimit = 8000

    enum Nav: Equatable {
        /// Load it in the app window.
        case stay
        /// Hand it to the system: browser, mail, phone.
        case browser
        /// Drop it (file:, javascript:, data:, unknown schemes).
        case block
    }

    enum DeepLink: Equatable {
        case open
        case setup
        case share(title: String?, text: String?)
    }

    struct AddressError: Error, Equatable {
        let message: String
    }

    /// The server address the owner typed, as an origin (`https://host[:port]`). No scheme means
    /// https; path, query and user info are dropped. Errors are for the owner (Russian).
    static func normalizeServer(_ input: String?) throws -> String {
        var value = (input ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if value.isEmpty {
            throw AddressError(message: "Введите адрес сервера")
        }
        if value.rangeOfCharacter(from: .whitespacesAndNewlines) != nil {
            throw AddressError(message: "Это не похоже на адрес")
        }
        if !value.contains("://") {
            value = "https://" + value
        }
        guard let parts = URLComponents(string: value) else {
            throw AddressError(message: "Это не похоже на адрес")
        }
        let scheme = parts.scheme?.lowercased()
        guard scheme == "https" || scheme == "http" else {
            throw AddressError(message: "Адрес должен начинаться с https:// или http://")
        }
        guard let origin = origin(of: parts) else {
            throw AddressError(message: "Это не похоже на адрес")
        }
        return origin
    }

    /// `scheme://host[:port]` with the default port left out, or nil without a host.
    static func origin(of url: String?) -> String? {
        guard let url = url, let parts = URLComponents(string: url) else { return nil }
        return origin(of: parts)
    }

    private static func origin(of parts: URLComponents) -> String? {
        guard let scheme = parts.scheme?.lowercased(),
              let host = parts.host?.lowercased(), !host.isEmpty else { return nil }
        let port = parts.port
        let isDefault = port == nil || (scheme == "https" && port == 443) || (scheme == "http" && port == 80)
        let shownHost = host.contains(":") && !host.hasPrefix("[") ? "[\(host)]" : host
        return "\(scheme)://\(shownHost)" + (isDefault ? "" : ":\(port!)")
    }

    /// Where a main-frame navigation goes. `server` is nil before the first run finished;
    /// `localOrigin` is the origin of the app's bundled pages (`capacitor://localhost`).
    static func decide(_ url: String?, server: String?, localOrigin: String) -> Nav {
        guard let url = url, let parts = URLComponents(string: url),
              let scheme = parts.scheme?.lowercased() else { return .block }
        let origin = origin(of: parts)
        if let origin = origin, origin == localOrigin {
            return .stay
        }
        switch scheme {
        case "http", "https":
            return server != nil && origin == server ? .stay : .browser
        case "mailto", "tel", "sms":
            return .browser
        default:
            return .block
        }
    }

    /// The new-chat page with shared text in the composer: `/chat/new?title=…&text=…`.
    static func shareURL(server: String, title: String?, text: String?) -> String {
        var query: [String] = []
        if let title = title?.trimmingCharacters(in: .whitespacesAndNewlines), !title.isEmpty {
            query.append("title=" + encode(cut(title)))
        }
        if let text = text?.trimmingCharacters(in: .whitespacesAndNewlines), !text.isEmpty {
            query.append("text=" + encode(cut(text)))
        }
        return server + "/chat/new" + (query.isEmpty ? "" : "?" + query.joined(separator: "&"))
    }

    /// Reads `moloko://share?text=…&title=…`, `moloko://setup`; any other `moloko://` = open.
    static func deepLink(_ url: String?) -> DeepLink? {
        guard let url = url, let parts = URLComponents(string: url),
              parts.scheme?.lowercased() == "moloko" else { return nil }
        switch parts.host?.lowercased() {
        case "setup":
            return .setup
        case "share":
            let items = parts.queryItems ?? []
            let value = { (name: String) in items.first(where: { $0.name == name }).map { $0.value ?? "" } }
            return .share(title: value("title"), text: value("text"))
        default:
            return .open
        }
    }

    private static func cut(_ value: String) -> String {
        value.count <= shareLimit ? value : String(value.prefix(shareLimit))
    }

    /// Percent-encodes everything but RFC 3986 unreserved characters (as Java's side does).
    private static func encode(_ value: String) -> String {
        var allowed = CharacterSet(charactersIn: "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
        allowed.insert(charactersIn: "-._~")
        return value.addingPercentEncoding(withAllowedCharacters: allowed) ?? ""
    }
}

import Capacitor
import UIKit
import WebKit

extension Notification.Name {
    /// A `moloko://` link opened while the app runs (posted by SceneDelegate).
    static let molokoOpenURL = Notification.Name("molokoOpenURL")
}

/// A link the app was launched with, kept until the plugin loads.
enum ShellLaunch {
    static var pendingURL: URL?
}

/// Capacitor's view controller plus the app's one local plugin.
class MolokoViewController: CAPBridgeViewController {
    override func capacitorDidLoad() {
        bridge?.registerPluginInstance(MolokoShellPlugin())
    }
}

/// The app's only native part: the saved server address, which pages stay in the window
/// (`ShellRules`), `moloko://` links, and the one message channel `molokoShell` the server's page
/// may use (theme, open the address screen).
@objc(MolokoShellPlugin)
public class MolokoShellPlugin: CAPPlugin, CAPBridgedPlugin, WKScriptMessageHandler {
    public let identifier = "MolokoShellPlugin"
    public let jsName = "MolokoShell"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "getServer", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "saveServer", returnType: CAPPluginReturnPromise)
    ]

    private static let serverKey = "moloko.server"
    private static let channel = "molokoShell"
    private static let lightBackground = UIColor(red: 0xfa / 255, green: 0xf9 / 255, blue: 0xf7 / 255, alpha: 1)
    private static let darkBackground = UIColor(red: 0x14 / 255, green: 0x14 / 255, blue: 0x14 / 255, alpha: 1)

    /// A share or link that came with the launch; the first page goes there instead of home.
    private var pendingStart: String?

    private var server: String? {
        UserDefaults.standard.string(forKey: Self.serverKey)
    }

    private var localOrigin: String {
        ShellRules.origin(of: bridge?.config.localURL.absoluteString) ?? "capacitor://localhost"
    }

    override public func load() {
        webView?.configuration.userContentController.add(WeakMessageHandler(self), name: Self.channel)
        NotificationCenter.default.addObserver(self, selector: #selector(openLink(_:)), name: .molokoOpenURL, object: nil)
        if let url = ShellLaunch.pendingURL {
            ShellLaunch.pendingURL = nil
            pendingStart = start(for: url)
        }
    }

    @objc func getServer(_ call: CAPPluginCall) {
        var result: [String: Any] = ["suggested": ShellRules.defaultServer]
        if let server = server {
            result["server"] = server
        }
        if let start = pendingStart ?? server {
            result["start"] = start
        }
        pendingStart = nil
        call.resolve(result)
    }

    @objc func saveServer(_ call: CAPPluginCall) {
        do {
            let origin = try ShellRules.normalizeServer(call.getString("url"))
            UserDefaults.standard.set(origin, forKey: Self.serverKey)
            call.resolve(["server": origin, "start": origin])
        } catch let error as ShellRules.AddressError {
            call.reject(error.message)
        } catch {
            call.reject("Это не похоже на адрес")
        }
    }

    /// true = cancel, false = allow, nil = Capacitor decides (frames inside the page).
    override public func shouldOverrideLoad(_ navigationAction: WKNavigationAction) -> NSNumber? {
        if let frame = navigationAction.targetFrame, !frame.isMainFrame {
            return nil
        }
        let url = navigationAction.request.url
        switch ShellRules.decide(url?.absoluteString, server: server, localOrigin: localOrigin) {
        case .stay:
            if navigationAction.targetFrame == nil {
                // target=_blank / window.open on a moloko page: same window, not Safari.
                webView?.load(navigationAction.request)
                return true
            }
            return false
        case .browser:
            if let url = url {
                DispatchQueue.main.async { UIApplication.shared.open(url) }
            }
            return true
        case .block:
            return true
        }
    }

    public func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        let source = message.frameInfo.securityOrigin
        let origin = ShellRules.origin(of: "\(source.protocol)://\(source.host)" + (source.port > 0 ? ":\(source.port)" : ""))
        guard message.frameInfo.isMainFrame, let server = server, origin == server,
              let body = message.body as? String, let data = body.data(using: .utf8),
              let json = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return }
        switch json["type"] as? String {
        case "theme":
            applyTheme(dark: json["dark"] as? Bool ?? false)
        case "setup":
            load(setupURL)
        default:
            break
        }
    }

    @objc private func openLink(_ notification: Notification) {
        guard let url = notification.object as? URL, let start = start(for: url) else { return }
        DispatchQueue.main.async { self.load(start) }
    }

    /// Where a `moloko://` link should open, or nil to stay where the app is.
    private func start(for url: URL) -> String? {
        guard let link = ShellRules.deepLink(url.absoluteString) else { return nil }
        guard let server = server else { return setupURL }
        switch link {
        case .setup:
            return setupURL
        case .share(let title, let text):
            return ShellRules.shareURL(server: server, title: title, text: text)
        case .open:
            return nil
        }
    }

    private var setupURL: String {
        localOrigin + "/index.html?setup=1"
    }

    private func load(_ address: String) {
        guard let url = URL(string: address) else { return }
        webView?.load(URLRequest(url: url))
    }

    private func applyTheme(dark: Bool) {
        DispatchQueue.main.async {
            (self.bridge?.viewController as? CAPBridgeViewController)?.setStatusBarStyle(dark ? .lightContent : .darkContent)
            let background = dark ? Self.darkBackground : Self.lightBackground
            self.webView?.backgroundColor = background
            self.webView?.scrollView.backgroundColor = background
        }
    }
}

/// WKUserContentController keeps its handlers strongly; this breaks the cycle with the plugin.
private final class WeakMessageHandler: NSObject, WKScriptMessageHandler {
    weak var target: WKScriptMessageHandler?

    init(_ target: WKScriptMessageHandler) {
        self.target = target
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        target?.userContentController(userContentController, didReceive: message)
    }
}

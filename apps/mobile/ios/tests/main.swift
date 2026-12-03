// Unit tests for App/App/ShellRules.swift without Xcode or XCTest: `tests/run.sh` compiles the two
// files with swiftc and runs them (CI: macOS; locally: any Swift toolchain). Same cases as
// android/app/src/test/java/kz/moloko/app/ShellRulesTest.java.
import Foundation

var failures = 0
var checks = 0

func expect<T: Equatable>(_ actual: T, _ expected: T, _ what: String, line: Int = #line) {
    checks += 1
    if actual != expected {
        failures += 1
        print("FAIL line \(line): \(what): got \(actual), want \(expected)")
    }
}

func normalized(_ input: String?) -> String {
    (try? ShellRules.normalizeServer(input)) ?? "<error>"
}

let server = "https://moloko.ts.net"
let local = "capacitor://localhost"
func at(_ url: String?) -> ShellRules.Nav { ShellRules.decide(url, server: server, localOrigin: local) }

// normalizes the server address
expect(normalized("  moloko.ts.net "), "https://moloko.ts.net", "bare host")
expect(normalized("HTTPS://Moloko.TS.net/chat?x=1#y"), "https://moloko.ts.net", "case, path, query")
expect(normalized("https://moloko.ts.net:443/"), "https://moloko.ts.net", "default port")
expect(normalized("http://192.168.1.5:3000/login"), "http://192.168.1.5:3000", "http with port")
expect(normalized("https://me:secret@moloko.ts.net"), "https://moloko.ts.net", "user info dropped")
expect(normalized(ShellRules.defaultServer), ShellRules.defaultServer, "default server")

// rejects what is not a server
for bad in ["", "   ", "ftp://moloko.ts.net", "javascript://x", "https://", "moloko ts net"] {
    expect(normalized(bad), "<error>", "rejects \(bad)")
}
expect(normalized(nil), "<error>", "rejects nil")

// pages of the server and the app stay
expect(at("https://moloko.ts.net/"), .stay, "server root")
expect(at("https://moloko.ts.net/chat/42?x=1#end"), .stay, "server page")
expect(at("https://MOLOKO.ts.net:443/login"), .stay, "server, other case and default port")
expect(at("capacitor://localhost/index.html?setup=1"), .stay, "setup page")
expect(at("capacitor://localhost/offline.html"), .stay, "offline page")

// other sites go to the system
expect(at("http://moloko.ts.net/"), .browser, "other scheme = other origin")
expect(at("https://moloko.ts.net:8443/"), .browser, "other port = other origin")
expect(at("https://moloko.ts.net.evil.example/"), .browser, "look-alike host")
expect(at("https://github.com/mmeirbek/moloko"), .browser, "other site")
expect(at("http://localhost/"), .browser, "localhost over http")
expect(at("mailto:me@example.com"), .browser, "mail")
expect(at("tel:+77010000000"), .browser, "phone")

// other schemes are dropped
for url in ["file:///etc/passwd", "javascript:alert(1)", "data:text/html,hi", "intent://scan#Intent;end", "about:blank", "not a url", "capacitor://evil/index.html"] {
    expect(at(url), .block, url)
}
expect(at(nil), .block, "nil")

// without a server only the app pages stay
expect(ShellRules.decide("https://moloko.ts.net/", server: nil, localOrigin: local), .browser, "no server yet")
expect(ShellRules.decide("capacitor://localhost/", server: nil, localOrigin: local), .stay, "setup without server")

// shared text opens a new chat
expect(ShellRules.shareURL(server: server, title: " Hi there ", text: "a & b=я"),
       "https://moloko.ts.net/chat/new?title=Hi%20there&text=a%20%26%20b%3D%D1%8F", "title and text")
expect(ShellRules.shareURL(server: server, title: "", text: "https://x.org/?q=1"),
       "https://moloko.ts.net/chat/new?text=https%3A%2F%2Fx.org%2F%3Fq%3D1", "a link")
expect(ShellRules.shareURL(server: server, title: nil, text: "  "), "https://moloko.ts.net/chat/new", "nothing to share")
let long = ShellRules.shareURL(server: server, title: nil, text: String(repeating: "a", count: ShellRules.shareLimit + 50))
expect(long.count, "https://moloko.ts.net/chat/new?text=".count + ShellRules.shareLimit, "long text is cut")

// reads moloko links
expect(ShellRules.deepLink("moloko://share?title=T&text=a%20b%26c+d"), .share(title: "T", text: "a b&c+d"), "share")
expect(ShellRules.deepLink("moloko://setup"), .setup, "setup")
expect(ShellRules.deepLink("moloko://open"), .open, "open")
expect(ShellRules.deepLink("MOLOKO://chat"), .open, "other moloko link")
expect(ShellRules.deepLink("moloko://share"), .share(title: nil, text: nil), "share without text")
expect(ShellRules.deepLink("https://moloko.ts.net/"), nil, "not a moloko link")
expect(ShellRules.deepLink(nil), nil, "nil link")

print("\(checks - failures)/\(checks) checks passed")
exit(failures == 0 ? 0 : 1)

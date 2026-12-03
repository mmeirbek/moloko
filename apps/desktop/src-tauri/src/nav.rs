//! What the window may show. Only the compact pages of the configured server stay inside; the
//! rest of moloko and every other site open in the system browser.

use url::Url;

#[derive(Debug, PartialEq, Eq)]
pub enum Nav {
    /// Load it in the window.
    Stay,
    /// Open it in the system browser instead.
    Browser,
    /// Drop it (unknown schemes: `file:`, `javascript:`, `data:` …).
    Block,
}

/// Paths of the server that belong in the small window (prefix match on whole segments).
const WINDOW_PATHS: &[&str] = &["/quick", "/login"];

/// The first-run page bundled with the app (`tauri://localhost` on Linux/macOS,
/// `http://tauri.localhost` on Windows).
pub fn is_bundled_page(url: &Url) -> bool {
    match url.scheme() {
        "tauri" => url.host_str() == Some("localhost"),
        "http" | "https" => url.host_str() == Some("tauri.localhost"),
        _ => false,
    }
}

pub fn decide(url: &Url, server: Option<&str>) -> Nav {
    if is_bundled_page(url) {
        return Nav::Stay;
    }
    match url.scheme() {
        "http" | "https" => {}
        "mailto" => return Nav::Browser,
        _ => return Nav::Block,
    }
    let same_origin = server.is_some_and(|s| url.origin().ascii_serialization() == s);
    if same_origin && in_window(url.path()) {
        Nav::Stay
    } else {
        Nav::Browser
    }
}

fn in_window(path: &str) -> bool {
    WINDOW_PATHS.iter().any(|p| {
        path == *p
            || path
                .strip_prefix(p)
                .is_some_and(|rest| rest.starts_with('/'))
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    const SERVER: &str = "https://moloko.ts.net";

    fn at(url: &str) -> Nav {
        decide(&Url::parse(url).unwrap(), Some(SERVER))
    }

    #[test]
    fn compact_pages_of_the_server_stay() {
        assert_eq!(at("https://moloko.ts.net/quick"), Nav::Stay);
        assert_eq!(at("https://moloko.ts.net/quick?chat=1"), Nav::Stay);
        assert_eq!(at("https://moloko.ts.net/login?next=/quick"), Nav::Stay);
        assert_eq!(at("tauri://localhost/index.html"), Nav::Stay);
        assert_eq!(at("http://tauri.localhost/"), Nav::Stay);
    }

    #[test]
    fn the_rest_of_moloko_and_other_sites_go_to_the_browser() {
        assert_eq!(at("https://moloko.ts.net/chat/42"), Nav::Browser);
        assert_eq!(at("https://moloko.ts.net/"), Nav::Browser);
        assert_eq!(at("https://moloko.ts.net/quickly"), Nav::Browser);
        assert_eq!(
            at("http://moloko.ts.net/quick"),
            Nav::Browser,
            "other scheme = other origin"
        );
        assert_eq!(
            at("https://moloko.ts.net:8443/quick"),
            Nav::Browser,
            "other port = other origin"
        );
        assert_eq!(at("https://evil.example/quick"), Nav::Browser);
        assert_eq!(at("https://moloko.ts.net.evil.example/quick"), Nav::Browser);
        assert_eq!(at("mailto:me@example.com"), Nav::Browser);
    }

    #[test]
    fn other_schemes_are_dropped() {
        assert_eq!(at("file:///etc/passwd"), Nav::Block);
        assert_eq!(at("javascript:alert(1)"), Nav::Block);
        assert_eq!(at("data:text/html,hi"), Nav::Block);
        assert_eq!(at("tauri://evil/index.html"), Nav::Block);
    }

    #[test]
    fn without_a_server_only_the_bundled_page_stays() {
        let quick = Url::parse("https://moloko.ts.net/quick").unwrap();
        assert_eq!(decide(&quick, None), Nav::Browser);
        let setup = Url::parse("tauri://localhost/").unwrap();
        assert_eq!(decide(&setup, None), Nav::Stay);
    }
}

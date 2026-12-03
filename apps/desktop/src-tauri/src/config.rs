//! The window's settings: the moloko server, the hotkey, always-on-top. Stored as JSON in the
//! app's config dir (`~/.config/kz.moloko.desktop/config.json` on Linux).

use std::path::Path;

use serde::{Deserialize, Serialize};
use url::Url;

pub const DEFAULT_SERVER: &str = "https://manjaro-server.tailcccf0b.ts.net";

#[cfg(target_os = "macos")]
pub const DEFAULT_HOTKEY: &str = "Cmd+Shift+Space";
#[cfg(not(target_os = "macos"))]
pub const DEFAULT_HOTKEY: &str = "Ctrl+Alt+Space";

/// Hotkeys offered in the tray menu (any other one can be written into config.json).
#[cfg(target_os = "macos")]
pub const HOTKEY_PRESETS: &[&str] = &["Cmd+Shift+Space", "Ctrl+Alt+Space", "Ctrl+Shift+Space"];
#[cfg(not(target_os = "macos"))]
pub const HOTKEY_PRESETS: &[&str] = &["Ctrl+Alt+Space", "Ctrl+Shift+Space", "Super+Shift+Space"];

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Config {
    /// The server's origin (`https://host[:port]`); `None` until the first-run page saved one.
    pub server: Option<String>,
    /// The global hotkey; `None` = off.
    pub hotkey: Option<String>,
    pub always_on_top: bool,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            server: None,
            hotkey: Some(DEFAULT_HOTKEY.to_string()),
            always_on_top: false,
        }
    }
}

impl Config {
    /// Reads the file; a missing or broken file gives the defaults (and an invalid server is dropped,
    /// so the first-run page asks again instead of loading something unexpected).
    pub fn load(path: &Path) -> Self {
        let mut config: Config = std::fs::read_to_string(path)
            .ok()
            .and_then(|text| serde_json::from_str(&text).ok())
            .unwrap_or_default();
        config.server = config.server.and_then(|s| normalize_server(&s).ok());
        config
    }

    pub fn save(&self, path: &Path) -> std::io::Result<()> {
        if let Some(dir) = path.parent() {
            std::fs::create_dir_all(dir)?;
        }
        let text = serde_json::to_string_pretty(self).map_err(std::io::Error::other)?;
        std::fs::write(path, text)
    }
}

/// What the owner typed → the server's origin: http/https only, with a host, without path, query,
/// credentials or a trailing slash. A bare host gets `https://`.
pub fn normalize_server(input: &str) -> Result<String, String> {
    let input = input.trim();
    if input.is_empty() {
        return Err("Введите адрес moloko".into());
    }
    let with_scheme = if input.contains("://") {
        input.to_string()
    } else {
        format!("https://{input}")
    };
    let url = Url::parse(&with_scheme).map_err(|_| "Это не похоже на адрес".to_string())?;
    if url.scheme() != "http" && url.scheme() != "https" {
        return Err("Нужен адрес http:// или https://".into());
    }
    if url.host_str().is_none_or(str::is_empty) {
        return Err("В адресе нет имени сервера".into());
    }
    if !url.username().is_empty() || url.password().is_some() {
        return Err("Адрес не должен содержать логин или пароль".into());
    }
    Ok(url.origin().ascii_serialization())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn normalizes_to_origin() {
        assert_eq!(
            normalize_server("https://moloko.ts.net/chat/1?x=2#y").unwrap(),
            "https://moloko.ts.net"
        );
        assert_eq!(
            normalize_server("  moloko.ts.net/ ").unwrap(),
            "https://moloko.ts.net"
        );
        assert_eq!(
            normalize_server("http://127.0.0.1:3000/").unwrap(),
            "http://127.0.0.1:3000"
        );
        assert_eq!(
            normalize_server("HTTPS://Moloko.TS.net:443").unwrap(),
            "https://moloko.ts.net"
        );
    }

    #[test]
    fn rejects_other_schemes_and_junk() {
        for bad in [
            "",
            "   ",
            "file:///etc/passwd",
            "javascript:alert(1)",
            "ftp://x.y",
            "https://",
            "https://u:p@x.y",
        ] {
            assert!(normalize_server(bad).is_err(), "{bad:?} should be rejected");
        }
    }

    #[test]
    fn load_falls_back_to_defaults_and_drops_bad_server() {
        let dir = std::env::temp_dir().join(format!("moloko-desktop-test-{}", std::process::id()));
        let path = dir.join("config.json");

        assert_eq!(Config::load(&path), Config::default());

        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(&path, r#"{"server":"file:///etc","always_on_top":true}"#).unwrap();
        let loaded = Config::load(&path);
        assert_eq!(loaded.server, None);
        assert!(loaded.always_on_top);
        assert_eq!(loaded.hotkey.as_deref(), Some(DEFAULT_HOTKEY));

        std::fs::write(&path, "not json").unwrap();
        assert_eq!(Config::load(&path), Config::default());

        let config = Config {
            server: Some("https://moloko.ts.net".into()),
            hotkey: None,
            always_on_top: true,
        };
        config.save(&path).unwrap();
        assert_eq!(Config::load(&path), config);
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn default_hotkey_and_presets_parse() {
        use std::str::FromStr;
        use tauri_plugin_global_shortcut::Shortcut;
        for key in HOTKEY_PRESETS.iter().chain([&DEFAULT_HOTKEY]) {
            assert!(Shortcut::from_str(key).is_ok(), "{key} should parse");
        }
    }
}

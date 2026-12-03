//! The one window: the server's /quick page (or the bundled first-run page), with links that leave
//! it handed to the system browser.

use tauri::{AppHandle, Manager, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder};
use tauri_plugin_opener::OpenerExt;

use crate::nav::{self, Nav};
use crate::AppState;

pub const LABEL: &str = "main";

/// The server's page shown in the window.
pub fn quick_url(server: &str) -> Url {
    Url::parse(&format!("{server}/quick")).expect("a normalized origin plus a path is a URL")
}

/// The bundled first-run page.
pub fn setup_url() -> Url {
    #[cfg(windows)]
    let url = "http://tauri.localhost/index.html";
    #[cfg(not(windows))]
    let url = "tauri://localhost/index.html";
    Url::parse(url).expect("static URL")
}

fn current_server(app: &AppHandle) -> Option<String> {
    app.state::<AppState>()
        .config
        .lock()
        .unwrap()
        .server
        .clone()
}

/// Applies the navigation rule (src/nav.rs): stay, open in the browser, or drop.
fn allow(app: &AppHandle, url: &Url) -> bool {
    match nav::decide(url, current_server(app).as_deref()) {
        Nav::Stay => true,
        Nav::Browser => {
            if let Err(error) = app.opener().open_url(url.as_str(), None::<&str>) {
                eprintln!("moloko: could not open the browser: {error}");
            }
            false
        }
        Nav::Block => false,
    }
}

pub fn create(app: &AppHandle, visible: bool) -> tauri::Result<WebviewWindow> {
    let (server, on_top) = {
        let state = app.state::<AppState>();
        let config = state.config.lock().unwrap();
        (config.server.clone(), config.always_on_top)
    };
    let start = match server {
        Some(server) => WebviewUrl::External(quick_url(&server)),
        None => WebviewUrl::App("index.html".into()),
    };
    let nav_app = app.clone();
    let popup_app = app.clone();
    WebviewWindowBuilder::new(app, LABEL, start)
        .title("moloko")
        .inner_size(420.0, 640.0)
        .min_inner_size(340.0, 420.0)
        .always_on_top(on_top)
        .visible(visible)
        .on_navigation(move |url| allow(&nav_app, url))
        // Links with target=_blank and window.open never make a second window: browser or nothing.
        .on_new_window(move |url, _features| {
            allow(&popup_app, &url);
            tauri::webview::NewWindowResponse::Deny
        })
        .build()
}

pub fn show(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(LABEL) {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}

/// The hotkey and `--toggle`: hide when it is in front, otherwise bring it to front.
pub fn toggle(app: &AppHandle) {
    let Some(window) = app.get_webview_window(LABEL) else {
        return;
    };
    let in_front = window.is_visible().unwrap_or(false) && window.is_focused().unwrap_or(false);
    if in_front {
        let _ = window.hide();
    } else {
        show(app);
    }
}

pub fn open_setup(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(LABEL) {
        let _ = window.navigate(setup_url());
        show(app);
    }
}

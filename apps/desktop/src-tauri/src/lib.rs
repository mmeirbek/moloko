//! moloko desktop: a small window with the server's /quick page, a global hotkey, a tray icon and
//! desktop notifications. The UI is the web app; this crate only hosts it (docs: apps/desktop/README.md).

mod config;
mod hotkey;
mod nav;
mod notify;
mod tray;
mod window;

use std::path::PathBuf;
use std::sync::Mutex;

use serde::Serialize;
use tauri::ipc::CapabilityBuilder;
use tauri::{AppHandle, Manager, State};

use config::Config;

pub struct AppState {
    pub config: Mutex<Config>,
    pub config_path: PathBuf,
}

impl AppState {
    pub fn save(&self) {
        let config = self.config.lock().unwrap().clone();
        if let Err(error) = config.save(&self.config_path) {
            eprintln!(
                "moloko: could not save {}: {error}",
                self.config_path.display()
            );
        }
    }
}

/// What the command line asks of the window (first launch or a second launch passed on to us).
#[derive(Debug, PartialEq)]
enum Launch {
    Normal,
    Hidden,
    Toggle,
}

fn launch_of(args: &[String]) -> Launch {
    if args.iter().any(|a| a == "--toggle") {
        Launch::Toggle
    } else if args.iter().any(|a| a == "--hidden") {
        Launch::Hidden
    } else {
        Launch::Normal
    }
}

/// Lets the server's pages call `notify` — and only that. Granted per origin, at runtime, because
/// the origin is the owner's choice.
fn grant_server(app: &AppHandle, server: &str) {
    let capability = CapabilityBuilder::new(format!("server-{server}"))
        .remote(format!("{server}/*"))
        .window(window::LABEL)
        .permission("allow-notify");
    if let Err(error) = app.add_capability(capability) {
        eprintln!("moloko: could not grant notifications to {server}: {error}");
    }
}

#[tauri::command]
fn notify(app: AppHandle, title: String, body: String) {
    notify::show(&app, &title, &body);
}

#[derive(Serialize)]
struct SetupInfo {
    server: String,
}

#[tauri::command]
fn setup_info(state: State<'_, AppState>) -> SetupInfo {
    let server = state.config.lock().unwrap().server.clone();
    SetupInfo {
        server: server.unwrap_or_else(|| config::DEFAULT_SERVER.to_string()),
    }
}

#[tauri::command]
fn save_server(app: AppHandle, state: State<'_, AppState>, url: String) -> Result<(), String> {
    let server = config::normalize_server(&url)?;
    state.config.lock().unwrap().server = Some(server.clone());
    state.save();
    grant_server(&app, &server);
    let window = app.get_webview_window(window::LABEL).ok_or("no window")?;
    window
        .navigate(window::quick_url(&server))
        .map_err(|e| e.to_string())
}

pub fn run() {
    #[cfg(target_os = "linux")]
    if std::env::var_os("WEBKIT_DISABLE_DMABUF_RENDERER").is_none() {
        // WebKitGTK's DMA-BUF renderer shows a blank window on some GPUs (NVIDIA, Wayland).
        std::env::set_var("WEBKIT_DISABLE_DMABUF_RENDERER", "1");
    }

    tauri::Builder::default()
        // First: a second launch (`moloko-desktop --toggle` from a KDE shortcut) reaches this one.
        .plugin(tauri_plugin_single_instance::init(
            |app, args, _cwd| match launch_of(&args) {
                Launch::Toggle => window::toggle(app),
                Launch::Hidden => {}
                Launch::Normal => window::show(app),
            },
        ))
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_autostart::init(
            tauri_plugin_autostart::MacosLauncher::LaunchAgent,
            Some(vec!["--hidden"]),
        ))
        .plugin(hotkey::plugin())
        .invoke_handler(tauri::generate_handler![notify, setup_info, save_server])
        .setup(|app| {
            let config_path = app.path().app_config_dir()?.join("config.json");
            let config = Config::load(&config_path);
            let server = config.server.clone();
            app.manage(AppState {
                config: Mutex::new(config),
                config_path,
            });

            let handle = app.handle();
            if let Some(server) = &server {
                grant_server(handle, server);
            }
            let args: Vec<String> = std::env::args().collect();
            let visible = server.is_none() || launch_of(&args) != Launch::Hidden;
            window::create(handle, visible)?;
            hotkey::apply_saved(handle);
            tray::create(handle)?;
            Ok(())
        })
        .on_window_event(|window, event| {
            // Closing the window hides it; Quit in the tray ends the app.
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = window.hide();
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running moloko desktop");
}

#[cfg(test)]
mod tests {
    use super::*;

    fn args(list: &[&str]) -> Vec<String> {
        list.iter().map(|s| s.to_string()).collect()
    }

    #[test]
    fn command_line() {
        assert_eq!(launch_of(&args(&["moloko-desktop"])), Launch::Normal);
        assert_eq!(
            launch_of(&args(&["moloko-desktop", "--hidden"])),
            Launch::Hidden
        );
        assert_eq!(
            launch_of(&args(&["moloko-desktop", "--toggle"])),
            Launch::Toggle
        );
    }
}

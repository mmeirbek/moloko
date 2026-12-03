//! The global hotkey that toggles the window. Works where the OS lets an app grab keys (X11,
//! macOS, Windows); on Wayland, bind `moloko-desktop --toggle` in the desktop's own shortcut
//! settings instead (apps/desktop/README.md).

use std::str::FromStr;

use tauri::plugin::TauriPlugin;
use tauri::{AppHandle, Manager, Runtime, Wry};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, Shortcut, ShortcutState};

use crate::AppState;

pub fn plugin() -> TauriPlugin<Wry> {
    tauri_plugin_global_shortcut::Builder::new()
        .with_handler(|app, _shortcut, event| {
            if event.state() == ShortcutState::Pressed {
                crate::window::toggle(app);
            }
        })
        .build()
}

fn register<R: Runtime>(app: &AppHandle<R>, key: &str) -> Result<(), String> {
    let shortcut = Shortcut::from_str(key).map_err(|e| format!("«{key}»: {e}"))?;
    app.global_shortcut()
        .register(shortcut)
        .map_err(|e| format!("«{key}» занята или недоступна: {e}"))
}

/// Registers the hotkey from the config at start; a failure is reported, not fatal.
pub fn apply_saved(app: &AppHandle) {
    let key = app
        .state::<AppState>()
        .config
        .lock()
        .unwrap()
        .hotkey
        .clone();
    if let Some(key) = key {
        if let Err(error) = register(app, &key) {
            eprintln!("moloko: hotkey: {error}");
            crate::notify::show(app, "moloko: горячая клавиша не работает", &error);
        }
    }
}

/// Switches to `key` (`None` = off). On failure the previous hotkey stays and the error is returned.
pub fn change(app: &AppHandle, key: Option<&str>) -> Result<(), String> {
    let state = app.state::<AppState>();
    let previous = state.config.lock().unwrap().hotkey.clone();
    let _ = app.global_shortcut().unregister_all();
    if let Some(key) = key {
        if let Err(error) = register(app, key) {
            if let Some(previous) = &previous {
                let _ = register(app, previous);
            }
            return Err(error);
        }
    }
    state.config.lock().unwrap().hotkey = key.map(str::to_string);
    state.save();
    Ok(())
}

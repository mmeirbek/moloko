//! The tray icon and its menu. The menu is rebuilt after every change, so its checks always match
//! the saved settings.

use tauri::menu::{CheckMenuItemBuilder, Menu, MenuBuilder, MenuItemBuilder, SubmenuBuilder};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, Manager};
use tauri_plugin_autostart::ManagerExt;

use crate::config::HOTKEY_PRESETS;
use crate::{hotkey, window, AppState};

const TRAY_ID: &str = "moloko";
const HOTKEY_PREFIX: &str = "hotkey:";
const HOTKEY_OFF: &str = "hotkey-off";

fn menu(app: &AppHandle) -> tauri::Result<Menu<tauri::Wry>> {
    let (on_top, hotkey) = {
        let state = app.state::<AppState>();
        let config = state.config.lock().unwrap();
        (config.always_on_top, config.hotkey.clone())
    };
    let at_login = app.autolaunch().is_enabled().unwrap_or(false);

    let mut keys = SubmenuBuilder::new(app, "Горячая клавиша");
    for preset in HOTKEY_PRESETS {
        keys = keys.item(
            &CheckMenuItemBuilder::with_id(format!("{HOTKEY_PREFIX}{preset}"), *preset)
                .checked(hotkey.as_deref() == Some(*preset))
                .build(app)?,
        );
    }
    if let Some(custom) = hotkey.as_deref().filter(|k| !HOTKEY_PRESETS.contains(k)) {
        keys = keys.item(
            &CheckMenuItemBuilder::with_id(format!("{HOTKEY_PREFIX}{custom}"), custom)
                .checked(true)
                .build(app)?,
        );
    }
    keys = keys.separator().item(
        &CheckMenuItemBuilder::with_id(HOTKEY_OFF, "Выключить")
            .checked(hotkey.is_none())
            .build(app)?,
    );

    MenuBuilder::new(app)
        .item(&MenuItemBuilder::with_id("toggle", "Показать / скрыть").build(app)?)
        .separator()
        .item(
            &CheckMenuItemBuilder::with_id("on-top", "Поверх всех окон")
                .checked(on_top)
                .build(app)?,
        )
        .item(
            &CheckMenuItemBuilder::with_id("at-login", "Запускать при входе")
                .checked(at_login)
                .build(app)?,
        )
        .item(&keys.build()?)
        .item(&MenuItemBuilder::with_id("server", "Сменить адрес moloko…").build(app)?)
        .separator()
        .item(&MenuItemBuilder::with_id("quit", "Выйти").build(app)?)
        .build()
}

fn refresh(app: &AppHandle) {
    if let (Some(tray), Ok(menu)) = (app.tray_by_id(TRAY_ID), menu(app)) {
        let _ = tray.set_menu(Some(menu));
    }
}

fn on_menu(app: &AppHandle, id: &str) {
    match id {
        "toggle" => window::toggle(app),
        "on-top" => {
            let state = app.state::<AppState>();
            let on_top = {
                let mut config = state.config.lock().unwrap();
                config.always_on_top = !config.always_on_top;
                config.always_on_top
            };
            state.save();
            if let Some(w) = app.get_webview_window(window::LABEL) {
                let _ = w.set_always_on_top(on_top);
            }
        }
        "at-login" => {
            let launcher = app.autolaunch();
            let result = if launcher.is_enabled().unwrap_or(false) {
                launcher.disable()
            } else {
                launcher.enable()
            };
            if let Err(error) = result {
                crate::notify::show(app, "moloko: автозапуск не изменился", &error.to_string());
            }
        }
        "server" => window::open_setup(app),
        "quit" => app.exit(0),
        HOTKEY_OFF => {
            let _ = hotkey::change(app, None);
        }
        other => {
            if let Some(key) = other.strip_prefix(HOTKEY_PREFIX) {
                if let Err(error) = hotkey::change(app, Some(key)) {
                    crate::notify::show(app, "moloko: горячая клавиша не изменилась", &error);
                }
            }
        }
    }
    refresh(app);
}

pub fn create(app: &AppHandle) -> tauri::Result<()> {
    let mut builder = TrayIconBuilder::with_id(TRAY_ID)
        .tooltip("moloko")
        .menu(&menu(app)?)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, event| on_menu(app, event.id().as_ref()))
        .on_tray_icon_event(|tray, event| {
            // Left click toggles where the platform reports it (Windows, macOS, some Linux trays).
            if let tauri::tray::TrayIconEvent::Click {
                button: tauri::tray::MouseButton::Left,
                button_state: tauri::tray::MouseButtonState::Up,
                ..
            } = event
            {
                window::toggle(tray.app_handle());
            }
        });
    if let Some(icon) = app.default_window_icon() {
        builder = builder.icon(icon.clone());
    }
    builder.build(app)?;
    Ok(())
}

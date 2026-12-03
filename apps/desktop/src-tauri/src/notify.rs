//! Desktop notifications asked for by the server's /quick page ("moloko wrote", "needs approval").

use tauri::AppHandle;

const TITLE_MAX: usize = 120;
const BODY_MAX: usize = 400;

/// Cuts `text` to `max` characters (not bytes), with an ellipsis when cut.
pub fn clip(text: &str, max: usize) -> String {
    let text = text.trim();
    if text.chars().count() <= max {
        return text.to_string();
    }
    let mut out: String = text.chars().take(max.saturating_sub(1)).collect();
    out.push('…');
    out
}

pub fn show(app: &AppHandle, title: &str, body: &str) {
    let mut notification = notify_rust::Notification::new();
    notification
        .appname("moloko")
        .summary(&clip(title, TITLE_MAX))
        .body(&clip(body, BODY_MAX));
    #[cfg(all(unix, not(target_os = "macos")))]
    notification
        .icon("moloko-desktop")
        .action("default", "Открыть");

    let app = app.clone();
    // Showing (and on Linux, waiting for the click) blocks: keep it off the main thread.
    std::thread::spawn(move || match notification.show() {
        #[cfg(all(unix, not(target_os = "macos")))]
        Ok(handle) => handle.wait_for_action(|action| {
            if action == "default" {
                crate::window::show(&app);
            }
        }),
        #[cfg(not(all(unix, not(target_os = "macos"))))]
        Ok(_) => drop(app),
        Err(error) => eprintln!("moloko: notification failed: {error}"),
    });
}

#[cfg(test)]
mod tests {
    use super::clip;

    #[test]
    fn clips_by_characters() {
        assert_eq!(clip("  привет  ", 10), "привет");
        assert_eq!(clip("привет мир", 7), "привет…");
        assert_eq!(clip("abc", 3), "abc");
    }
}

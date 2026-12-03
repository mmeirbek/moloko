fn main() {
    // App commands are listed so that each one needs an explicit grant: the bundled first-run page
    // (capabilities/setup.json) and the server's /quick page (granted at runtime, src/lib.rs).
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(
        tauri_build::AppManifest::new().commands(&["notify", "setup_info", "save_server"]),
    ))
    .expect("failed to run tauri-build");
}

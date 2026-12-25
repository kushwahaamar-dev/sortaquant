fn main() {
    // On the macOS used here the linker writes a string table that is not 8-byte aligned into the library, and
    // Python then refuses to load it ("mis-aligned LINKEDIT string pool"). Binding at load time lays the file out
    // differently and it loads. The cause was not traced further; `uv run pytest` fails at import if it comes back.
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("macos") {
        println!("cargo:rustc-link-arg-cdylib=-Wl,-bind_at_load");
    }
}

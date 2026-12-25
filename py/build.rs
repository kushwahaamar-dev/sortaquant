fn main() {
    // On the macOS used here the linker (ld-prime) writes a string table that is not 8-byte aligned into the
    // library whenever the number of indirect symbols is odd, and Python then refuses to load it
    // ("mis-aligned LINKEDIT string pool"). A deployment target of 13 makes it use chained fixups, which have
    // no indirect symbol table. `uv run pytest` fails at import if the problem comes back.
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("macos") {
        println!("cargo:rustc-link-arg-cdylib=-Wl,-platform_version,macos,13.0.0,13.0.0");
    }
}

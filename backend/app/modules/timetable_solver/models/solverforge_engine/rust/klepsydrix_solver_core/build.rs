//! Version des règles du moteur (`RULES_VERSION`, voir `lib.rs`), calculée à la compilation.
//!
//! Le serveur (PyO3) et le navigateur (WASM) compilent ce même cœur ; un onglet resté ouvert sur un
//! ancien moteur WASM ne doit pas enregistrer un résultat calculé avec d'anciennes règles (audit
//! d'architecture, SEP-1 point 2). La version est une empreinte de ce qui décide des règles : les
//! sources de ce crate, le fork local de `solverforge-solver` (`vendor/`) et le `Cargo.lock` du
//! workspace (versions exactes de `solverforge`). Calculée plutôt que tenue à la main : on ne peut
//! pas oublier de la monter. Les fins de ligne sont normalisées (`\r` retirés) : un dépôt extrait
//! sous Windows (`core.autocrlf`) donne la même version que sous Linux.
//!
//! Aucune dépendance (FNV-1a 64 bits écrit ici) : ce script tourne avant toute compilation.

use std::fs;
use std::path::{Path, PathBuf};

const FNV_OFFSET: u64 = 0xcbf2_9ce4_8422_2325;
const FNV_PRIME: u64 = 0x0000_0100_0000_01b3;

fn fnv(hash: &mut u64, bytes: &[u8]) {
    for byte in bytes {
        *hash ^= u64::from(*byte);
        *hash = hash.wrapping_mul(FNV_PRIME);
    }
}

/// Fichiers d'un dossier, récursivement, dans un ordre stable.
fn files_under(dir: &Path, out: &mut Vec<PathBuf>) {
    let Ok(entries) = fs::read_dir(dir) else { return };
    let mut paths: Vec<PathBuf> = entries.filter_map(|entry| entry.ok().map(|e| e.path())).collect();
    paths.sort();
    for path in paths {
        if path.is_dir() {
            files_under(&path, out);
        } else {
            out.push(path);
        }
    }
}

fn main() {
    let crate_dir = PathBuf::from(std::env::var("CARGO_MANIFEST_DIR").expect("CARGO_MANIFEST_DIR"));
    let workspace = crate_dir.parent().expect("workspace").to_path_buf();
    let vendor = workspace.join("vendor").join("solverforge-solver-0.32.0-wasm-time-patch");

    let mut inputs: Vec<PathBuf> = Vec::new();
    files_under(&crate_dir.join("src"), &mut inputs);
    inputs.push(crate_dir.join("Cargo.toml"));
    files_under(&vendor.join("src"), &mut inputs);
    inputs.push(vendor.join("Cargo.toml"));
    inputs.push(workspace.join("Cargo.lock"));

    let mut hash = FNV_OFFSET;
    for path in &inputs {
        let Ok(content) = fs::read(path) else { continue };
        let relative = path.strip_prefix(&workspace).unwrap_or(path).to_string_lossy().replace('\\', "/");
        fnv(&mut hash, relative.as_bytes());
        fnv(&mut hash, &[0]);
        let normalized: Vec<u8> = content.into_iter().filter(|byte| *byte != b'\r').collect();
        fnv(&mut hash, &normalized);
        fnv(&mut hash, &[0]);
    }

    let version = std::env::var("CARGO_PKG_VERSION").unwrap_or_default();
    println!("cargo:rustc-env=KLEPSYDRIX_RULES_VERSION={version}+{hash:016x}");
    println!("cargo:rerun-if-changed=src");
    println!("cargo:rerun-if-changed=Cargo.toml");
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-changed={}", vendor.join("src").display());
    println!("cargo:rerun-if-changed={}", vendor.join("Cargo.toml").display());
    println!("cargo:rerun-if-changed={}", workspace.join("Cargo.lock").display());
}

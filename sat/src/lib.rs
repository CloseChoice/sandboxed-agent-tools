//! SAT: native host for archive-registered WebAssembly components.

pub mod access;
pub mod browser;

pub mod cli;

pub mod config;
pub mod dashboard;
pub mod history;

mod files;

mod grants;
mod package_fs;

mod http;

pub mod metadata;
mod extension_scope;
pub mod python_venv;

pub mod registry;

pub mod runtime;

use anyhow::Result;
use clap::Parser;
// todo: this is not safe agent tools ->
use sandboxed_agent_tools::{
    cli::{self, Action, Cli, DashboardAction, PythonVenvAction},
    config::{self, Configuration},
    dashboard, history, python_venv, registry,
};

#[tokio::main]
async fn main() -> std::process::ExitCode {
    match run().await {
        Ok(()) => std::process::ExitCode::SUCCESS,
        Err(error) => {
            if let Some(status) = error.downcast_ref::<sandboxed_agent_tools::runtime::ToolExit>() {
                return std::process::ExitCode::from(status.0 as u8);
            }
            if let Some(message) =
                error.downcast_ref::<sandboxed_agent_tools::runtime::ToolMessage>()
            {
                eprintln!("{message}");
            } else {
                eprintln!("Error: {error:#}");
            }
            std::process::ExitCode::FAILURE
        }
    }
}

async fn run() -> Result<()> {
    let cli = Cli::parse();
    let home = config::home()?;
    let cwd = std::env::current_dir()?;
    match cli.command {
        Action::ChromeSession {
            chrome,
            headed,
            duration,
        } => {
            sandboxed_agent_tools::browser::serve(chrome, headed, duration).await?;
        }
        Action::Init { force } => {
            let path = config::initialize_project(&home, &cwd, force)?;
            println!("Created {}", path.display());
        }
        Action::Register {
            source,
            force,
            sha256,
        } => {
            registry::register_checked(
                &source,
                force,
                sha256.as_deref(),
                &home,
                &cwd,
                &mut std::io::stdin().lock(),
                &mut std::io::stdout().lock(),
            )
            .await?
        }
        Action::List => {
            for name in registry::registered_tool_names(&home)? {
                println!("{name}");
            }
        }
        Action::Unregister { tool } => {
            let config = Configuration::effective(&home, &cwd)?;
            registry::unregister(&config.resolve(&tool), &home, &cwd)?;
            println!("Unregistered {tool}");
        }
        Action::Config { tool } => {
            let config = Configuration::effective(&home, &cwd)?;
            if let Some(tool) = tool {
                let name = config.resolve(&tool);
                println!(
                    "{}",
                    toml::to_string_pretty(&config.tools.get(&name).cloned().unwrap_or_default())?
                );
            } else {
                println!("{}", toml::to_string_pretty(&config)?);
            }
        }
        Action::PythonVenv {
            command:
                PythonVenvAction::Install {
                    requirements,
                    defer_import,
                    name,
                    registry,
                    packages_dir,
                    wheels_dir,
                    replace,
                },
        } => {
            registry::check_environment_install(&home, &cwd, &name, replace)?;
            let started = std::time::Instant::now();
            let (bytes, metadata) = python_venv::build(
                &requirements,
                &name,
                registry.as_deref(),
                packages_dir.as_deref(),
                wheels_dir.as_deref(),
                &defer_import,
            )?;
            eprintln!("Registering {}...", metadata.name);
            registry::register_generated(&bytes, &metadata, replace, &home, &cwd)?;
            eprintln!(
                "Installation completed in {:.1}s",
                started.elapsed().as_secs_f64()
            );
            println!("Installed {} {}", metadata.name, metadata.version);
            python_venv::warn_deferred_imports(&bytes);
        }
        Action::PythonVenv {
            command: PythonVenvAction::List,
        } => {
            for name in registry::python_venv_names(&home)? {
                println!("{name}");
            }
        }
        Action::PythonVenv {
            command: PythonVenvAction::Freeze { name },
        } => {
            for pin in python_venv::freeze(&home, &name)? {
                println!("{pin}");
            }
        }
        Action::PythonVenv {
            command: PythonVenvAction::Remove { name },
        } => {
            registry::unregister_python_venv(&name, &home, &cwd)?;
            println!("Removed Python environment {name}");
        }
        Action::Dashboard {
            command,
            port,
            no_open,
        } => match command {
            Some(DashboardAction::Enable) => history::set_enabled(&home, true)?,
            Some(DashboardAction::Disable) => history::set_enabled(&home, false)?,
            Some(DashboardAction::Reset) => history::reset(&home)?,
            None => dashboard::serve(&home, port, !no_open)?,
        },
        Action::Run(args) => {
            let config = Configuration::effective(&home, &cwd)?;
            let name = config.resolve(&args[0]);
            let saved = config.tools.get(&name).cloned().unwrap_or_default();
            let mut settings = saved.clone();
            let tool_args = cli::apply_permission_overrides(&args[1..], &mut settings)?;
            let start = std::time::Instant::now();
            let invocation = match history::Invocation::begin(&home, &name, &args[1..]) {
                Ok(invocation) => invocation,
                Err(error) => {
                    eprintln!("Could not record execution history: {error:#}");
                    None
                }
            };
            let result = async {
                registry::load_for_run(&home, &name, &saved)?
                    .run(&tool_args, &settings, &home, &cwd)
                    .await
            }
            .await;
            if let Some(record) = invocation {
                let code = result.as_ref().err().map_or(0, |error| {
                    error
                        .downcast_ref::<sandboxed_agent_tools::runtime::ToolExit>()
                        .map_or(1, |status| status.0 as u8)
                });
                let message = result.as_ref().err().map(|error| format!("{error:#}"));
                if let Err(error) = record.finish(start.elapsed(), code, message.as_deref()) {
                    eprintln!("Could not finish execution history: {error:#}");
                }
            }
            result?;
        }
    }
    Ok(())
}

//! Terminal editing only. The running Python component supplies all introspection.
use anyhow::{Result, ensure};
use rustyline::{
    ColorMode, CompletionType, Config, Context, Editor, Helper,
    completion::Completer,
    error::ReadlineError,
    highlight::{CmdKind, Highlighter},
    hint::{Hint, Hinter},
    history::DefaultHistory,
    validate::Validator,
};
use serde_json::Value;
use std::{borrow::Cow, cell::RefCell, path::Path};

type Request<'a> = dyn FnMut(&str, &str) -> Result<Value> + 'a;

struct Python<'a> {
    request: RefCell<&'a mut Request<'a>>,
    signature: RefCell<(String, String)>,
}

impl Helper for Python<'_> {}
impl Validator for Python<'_> {}

fn word(prefix: &str) -> &str {
    prefix
        .rsplit(|c: char| !c.is_alphanumeric() && !matches!(c, '_' | '.' | '%'))
        .next()
        .unwrap_or("")
}

impl Completer for Python<'_> {
    type Candidate = String;

    fn complete(
        &self,
        line: &str,
        pos: usize,
        _: &Context<'_>,
    ) -> rustyline::Result<(usize, Vec<String>)> {
        let prefix = word(&line[..pos]);
        if prefix.is_empty() {
            return Ok((pos, vec![]));
        }
        let mut choices = Vec::new();
        if let Ok(Value::Array(values)) = (self.request.borrow_mut())("complete", prefix) {
            for value in values.into_iter().take(512) {
                if let Value::String(s) = value
                    && s.starts_with(prefix)
                    && s.len() <= 1024
                    && word(&s) == s
                {
                    choices.push(s);
                }
            }
        }
        Ok((pos - prefix.len(), choices))
    }
}

struct Signature(String);
impl Hint for Signature {
    fn display(&self) -> &str {
        &self.0
    }
    fn completion(&self) -> Option<&str> {
        None
    }
}

impl Hinter for Python<'_> {
    type Hint = Signature;

    fn hint(&self, line: &str, pos: usize, _: &Context<'_>) -> Option<Signature> {
        let (before, after) = line[..pos].rsplit_once('(')?;
        let name = word(before.trim_end());
        if name.is_empty() || after.contains(')') {
            return None;
        }
        let mut cache = self.signature.borrow_mut();
        if cache.0 != name {
            let value = (self.request.borrow_mut())("signature", name).ok()?;
            let text = value
                .as_str()?
                .chars()
                .filter(|c| !c.is_control())
                .take(100)
                .collect();
            *cache = (name.into(), text);
        }
        (!cache.1.is_empty()).then(|| Signature(format!("  {}", cache.1)))
    }
}

impl Highlighter for Python<'_> {
    fn highlight_prompt<'b, 's: 'b, 'p: 'b>(
        &'s self,
        prompt: &'p str,
        default: bool,
    ) -> Cow<'b, str> {
        if default {
            format!("\x1b[1;32m{prompt}\x1b[0m").into()
        } else {
            prompt.into()
        }
    }

    fn highlight_hint<'h>(&self, hint: &'h str) -> Cow<'h, str> {
        format!("\x1b[2m{hint}\x1b[0m").into()
    }

    fn highlight_char(&self, _: &str, _: usize, _: CmdKind) -> bool {
        true
    }

    fn highlight<'l>(&self, line: &'l str, _: usize) -> Cow<'l, str> {
        highlight(line).into()
    }
}

// This lexer only colors the edited line. CPython decides what is valid.
fn highlight(mut line: &str) -> String {
    let mut result = String::new();
    while let Some(first) = line.chars().next() {
        let mut end = first.len_utf8();
        let style = match first {
            '#' => {
                end = line.len();
                "2"
            }
            '"' | '\'' => {
                let mut escaped = false;
                for ch in line[end..].chars() {
                    end += ch.len_utf8();
                    if !escaped && ch == first {
                        break;
                    }
                    escaped = !escaped && ch == '\\';
                }
                "33"
            }
            ch if ch.is_alphanumeric() || ch == '_' => {
                end = line
                    .find(|c: char| !c.is_alphanumeric() && c != '_')
                    .unwrap_or(line.len());
                match &line[..end] {
                    "False" | "None" | "True" | "and" | "as" | "assert" | "async" | "await"
                    | "break" | "class" | "continue" | "def" | "del" | "elif" | "else"
                    | "except" | "finally" | "for" | "from" | "global" | "if" | "import" | "in"
                    | "is" | "lambda" | "nonlocal" | "not" | "or" | "pass" | "raise" | "return"
                    | "try" | "while" | "with" | "yield" => "1;32",
                    _ if ch.is_ascii_digit() => "35",
                    _ if line[end..].starts_with('(') => "36",
                    _ => "",
                }
            }
            _ => "",
        };
        if !style.is_empty() {
            result.push_str("\x1b[");
            result.push_str(style);
            result.push('m');
        }
        result.push_str(&line[..end]);
        if !style.is_empty() {
            result.push_str("\x1b[0m");
        }
        line = &line[end..];
    }
    result
}

fn indentation(line: &str) -> usize {
    let last = line.lines().last().unwrap_or_default();
    let spaces = last.bytes().take_while(|c| *c == b' ').count();
    let code = last.split('#').next().unwrap_or_default().trim_end();
    (spaces
        + if code.ends_with([':', '(', '[', '{']) {
            4
        } else {
            0
        })
    .min(256)
}

pub(crate) fn edit<'a>(home: &Path, name: &str, request: &'a mut Request<'a>) -> Result<()> {
    let config = Config::builder()
        .completion_type(CompletionType::List)
        .max_history_size(1000)?
        .history_ignore_space(true)
        .color_mode(if std::env::var_os("NO_COLOR").is_some() {
            ColorMode::Disabled
        } else {
            ColorMode::Enabled
        })
        .build();
    let mut editor = Editor::<Python, DefaultHistory>::with_config(config)?;
    editor.set_helper(Some(Python {
        request: RefCell::new(request),
        signature: RefCell::default(),
    }));
    let history = home.join("python-history").join(format!("{name}.txt"));
    let persist = std::env::var("SAT_PYTHON_HISTORY").as_deref() == Ok("1");
    if persist && history.exists() {
        editor.load_history(&history)?;
    }

    let mut number = 1;
    let mut indent = None;
    let mut cell = String::new();
    loop {
        let label = format!("In [{number}]: ");
        let prompt = if indent.is_some() {
            format!("{:>width$}", "...: ", width = label.len())
        } else {
            println!();
            label
        };
        let initial = " ".repeat(indent.unwrap_or_default());
        let line = match editor.readline_with_initial(&prompt, (&initial, "")) {
            Ok(line) if line.trim().is_empty() && indent.is_none() => continue,
            Ok(line) => line,
            Err(ReadlineError::Interrupted) => {
                (editor.helper().unwrap().request.borrow_mut())("cancel", "")?;
                indent = None;
                cell.clear();
                continue;
            }
            Err(ReadlineError::Eof) => break,
            Err(error) => return Err(error.into()),
        };
        if !cell.is_empty() {
            cell.push('\n');
        }
        if !line.trim().is_empty() {
            cell.push_str(&line);
        }
        let helper = editor.helper().unwrap();
        helper.signature.borrow_mut().0.clear();
        let reply = (helper.request.borrow_mut())("line", &line)?;
        if reply == "exit" {
            break;
        }
        ensure!(reply == "more" || reply == "next", "invalid console reply");
        if reply == "more" {
            indent = Some(indentation(&line));
        } else {
            editor.add_history_entry(cell.as_str())?;
            cell.clear();
            number += 1;
            indent = None;
        }
    }
    if persist {
        std::fs::create_dir_all(home.join("python-history"))?;
        editor.append_history(&history)?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn editor_completes_only_the_token_before_the_cursor() {
        let mut query = |action: &str, text: &str| {
            assert_eq!((action, text), ("complete", "np.arr"));
            Ok(json!([
                "np.array",
                "np.arr\u{1b}[2J",
                "wrong",
                "np.arr;bad"
            ]))
        };
        let helper = Python {
            request: RefCell::new(&mut query),
            signature: RefCell::default(),
        };
        let history = DefaultHistory::new();
        let line = "α = np.arr + 1";
        let result = helper
            .complete(line, "α = np.arr".len(), &Context::new(&history))
            .unwrap();
        assert_eq!(result, ("α = ".len(), vec!["np.array".into()]));
    }

    #[test]
    fn signature_hint_is_display_only_and_cached() {
        let mut calls = 0;
        let mut query = |_: &str, _: &str| {
            calls += 1;
            Ok(json!("add(a, b)"))
        };
        let helper = Python {
            request: RefCell::new(&mut query),
            signature: RefCell::default(),
        };
        let history = DefaultHistory::new();
        let context = Context::new(&history);
        for prefix in ["add(", "add(1, "] {
            let hint = helper.hint(prefix, prefix.len(), &context).unwrap();
            assert!(hint.display().contains("add(a, b)"));
            assert!(hint.completion().is_none());
        }
        assert!(helper.hint("add(1, 2)", 9, &context).is_none());
        assert_eq!(calls, 1);
    }

    #[test]
    fn highlight_and_indent() {
        assert_eq!(indentation("    if ready:  # block"), 8);
        assert_eq!(indentation("    return 2"), 4);
        assert_eq!(indentation("items = ["), 4);
        let text = highlight("if π: print('α#β') # comment");
        assert!(text.contains("\x1b[1;32mif\x1b[0m"));
        assert!(text.contains("\x1b[33m'α#β'\x1b[0m"));
        assert!(text.contains("\x1b[2m# comment\x1b[0m"));
    }
}

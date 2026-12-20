//! The game's levels: maps/levels.txt, a line a level, `map tune NAME`, in the order the game
//! plays them. tools/tables.py reads it (`read_levels`, then each map's `level_problem`);
//! the rules and messages here are the same (`complete-fps-editor --levels FILE` prints the
//! verdict, and tools/editor_check.py compares it with tables.py's).

use std::path::Path;

use crate::rules::{self, Rules};


/// The characters a level's name may use: art/font.txt's, and the space.
pub const NAME_CHARS: &str = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 :";

#[derive(Clone, Debug, PartialEq)]
pub struct Level {
    pub map: String,
    pub tune: String,
    pub name: String,
}

/// The file: its comment lines (kept as they are, above the levels), then the levels.
#[derive(Clone, Debug, PartialEq)]
pub struct Levels {
    pub head: Vec<String>,
    pub list: Vec<Level>,
}

/// A name as the file keeps it: runs of spaces one, none at the ends.
pub fn tidy(name: &str) -> String {
    name.split_whitespace().collect::<Vec<_>>().join(" ")
}

/// A line's level (after its comment is cut off), or None when it has fewer than three words.
fn line_level(body: &str) -> Option<Level> {
    let mut words = body.split_whitespace();
    let (map, tune) = (words.next()?, words.next()?);
    let name = words.collect::<Vec<_>>().join(" ");
    (!name.is_empty()).then(|| Level { map: map.into(), tune: tune.into(), name })
}

/// A line's text before its comment, trimmed.
fn body(line: &str) -> &str {
    line.split(';').next().unwrap_or("").trim()
}

impl Levels {
    /// The file's levels (a line with fewer than three words is an error, as in tables.py).
    pub fn parse(text: &str) -> Result<Levels, String> {
        let (mut head, mut list) = (vec![], vec![]);
        for (n, line) in text.lines().enumerate() {
            if body(line).is_empty() {
                if line.trim_start().starts_with(';') && list.is_empty() {
                    head.push(line.to_string());
                }
                continue;
            }
            match line_level(body(line)) {
                Some(l) => list.push(l),
                None => return Err(format!("levels.txt line {}: wants a map, a tune and a name", n + 1)),
            }
        }
        Ok(Levels { head, list })
    }

    pub fn load(root: &Path) -> Result<Levels, String> {
        let path = root.join("maps").join("levels.txt");
        let text = std::fs::read_to_string(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        Levels::parse(&text)
    }

    pub fn text(&self) -> String {
        let mut out = String::new();
        for line in &self.head {
            out.push_str(line);
            out.push('\n');
        }
        for l in &self.list {
            out.push_str(&format!("{} {} {}\n", l.map, l.tune, tidy(&l.name)));
        }
        out
    }
}

/// What's wrong with a level's tune and name, as tables.py says it for line `line`.
pub fn line_problem(l: &Level, line: usize, root: &Path, r: &Rules) -> Option<String> {
    if !root.join("music").join(format!("{}.txt", l.tune)).is_file() {
        return Some(format!("levels.txt line {line}: no music/{}.txt", l.tune));
    }
    let name = tidy(&l.name);
    if name.is_empty() {
        return Some(format!("levels.txt line {line}: wants a map, a tune and a name"));
    }
    if name.chars().count() > r.name_max || name.chars().any(|c| !NAME_CHARS.contains(c)) {
        return Some(format!("levels.txt line {line}: a name is at most {} of A-Z, 0-9, ':' and spaces", r.name_max));
    }
    None
}

/// What's wrong with a level's map: none, or it isn't a level (no start or exit), or it breaks
/// the cart's rules.
pub fn map_problem(map: &str, root: &Path, r: &Rules) -> Option<String> {
    let path = root.join("maps").join(format!("{map}.txt"));
    if map == "levels" || !path.is_file() {
        return Some(format!("levels.txt: no maps/{map}.txt"));
    }
    let text = std::fs::read_to_string(&path).unwrap_or_default();
    let v = rules::verdict(&format!("{map}.txt"), &text, r);
    (v != "ok").then_some(v)
}

/// The first problem tables.py would stop at, or "ok": each line's tune and name in turn,
/// then the count, then each level's map.
pub fn verdict(text: &str, root: &Path, r: &Rules) -> String {
    let mut list = vec![];
    for (n, line) in text.lines().enumerate() {
        if body(line).is_empty() {
            continue;
        }
        let Some(l) = line_level(body(line)) else {
            return format!("levels.txt line {}: wants a map, a tune and a name", n + 1);
        };
        if let Some(p) = line_problem(&l, n + 1, root, r) {
            return p;
        }
        list.push(l);
    }
    if list.is_empty() || list.len() > r.max_levels {
        return format!("levels.txt: 1 to {} levels", r.max_levels);
    }
    for l in &list {
        if let Some(p) = map_problem(&l.map, root, r) {
            return p;
        }
    }
    "ok".into()
}

/// The maps a level could be (maps/*.txt but the level list), by name.
pub fn maps(root: &Path) -> Vec<String> {
    let mut out: Vec<String> = std::fs::read_dir(root.join("maps"))
        .map(|d| {
            d.flatten()
                .map(|e| e.path())
                .filter(|p| p.extension().is_some_and(|e| e == "txt"))
                .filter_map(|p| p.file_stem().map(|s| s.to_string_lossy().into_owned()))
                .filter(|s| s != "levels")
                .collect()
        })
        .unwrap_or_default();
    out.sort();
    out
}

/// The tunes there are (music/*.txt), by name.
pub fn tunes(root: &Path) -> Vec<String> {
    let mut out: Vec<String> = std::fs::read_dir(root.join("music"))
        .map(|d| {
            d.flatten()
                .map(|e| e.path())
                .filter(|p| p.extension().is_some_and(|e| e == "txt"))
                .filter_map(|p| p.file_stem().map(|s| s.to_string_lossy().into_owned()))
                .collect()
        })
        .unwrap_or_default();
    out.sort();
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn root() -> &'static Path {
        Path::new(env!("CARGO_MANIFEST_DIR")).parent().unwrap()
    }

    #[test]
    fn the_games_list_reads_back_as_it_was() {
        let text = std::fs::read_to_string(root().join("maps/levels.txt")).unwrap();
        let levels = Levels::parse(&text).unwrap();
        assert_eq!(levels.text(), text);
        let r = Rules::load(root()).unwrap();
        assert_eq!(verdict(&text, root(), &r), "ok");
        let got: Vec<_> = levels.list.iter().map(|l| (l.map.clone(), l.tune.clone(), l.name.clone())).collect();
        assert_eq!(got, r.levels);
    }

    #[test]
    fn what_the_cart_wont_take() {
        let r = Rules::load(root()).unwrap();
        let v = |t: &str| verdict(t, root(), &r);
        assert_eq!(v("start theme\n"), "levels.txt line 1: wants a map, a tune and a name");
        assert_eq!(v("; a note\nstart nothing THE GATE\n"), "levels.txt line 2: no music/nothing.txt");
        assert_eq!(v("start theme the gate\n"), "levels.txt line 1: a name is at most 11 of A-Z, 0-9, ':' and spaces");
        assert_eq!(v("start theme A VERY LONG NAME\n"), "levels.txt line 1: a name is at most 11 of A-Z, 0-9, ':' and spaces");
        assert_eq!(v(""), "levels.txt: 1 to 5 levels");
        assert_eq!(v(&"start theme A\n".repeat(6)), "levels.txt: 1 to 5 levels");
        assert_eq!(v("nowhere theme A\n"), "levels.txt: no maps/nowhere.txt");
        assert_eq!(v("box theme A\n"), "box.txt: a level needs a start (^ > v <) and an exit (X)");
        assert_eq!(v("start theme  THE   GATE  ; first\nhalls halls B\n"), "ok");
    }
}

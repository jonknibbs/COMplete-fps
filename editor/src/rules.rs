//! The cart's map rules: the same as `parse_map` in tools/tables.py, with the same messages
//! (`complete-fps-editor --check` prints them, and tools/editor_check.py compares them with
//! tables.py's on every map and on broken ones). Then, beyond the cart's rules, whether a
//! level can be finished.

use std::collections::HashSet;
use std::path::Path;

pub const SIZE: usize = 16;
const DOOR_CELL: u32 = 0x80;
pub const STARTS: [(char, u8); 4] = [('^', 0xC0), ('>', 0x00), ('v', 0x40), ('<', 0x80)];

/// editor/rules.txt (made by tools/tables.py): the letters and limits.
#[derive(Clone, Debug)]
pub struct Rules {
    /// Wall files, art/wall1.txt .. (the map's '#' and 1-9): textures or shades.
    pub walls: u32,
    /// By wall file: its wall type, the map cell's value (textures 1 .., shades after the exit).
    pub wall_types: Vec<u32>,
    exit: u32,
    pub sprites: String,
    pub monsters: String,
    pub pickups: String,
    /// The art for each monster and pickup letter, in that order (art/<name>.txt).
    pub art: Vec<String>,
    pub max_monsters: usize,
    /// Things: sprites (scenery) and pickups.
    pub max_things: usize,
    pub max_doors: usize,
    /// The game's levels at most, and a level's name's characters at most.
    pub max_levels: usize,
    pub name_max: usize,
    /// (map, tune, name on the title), as maps/levels.txt was when tables.py last ran
    pub levels: Vec<(String, String, String)>,
    pub tunes: Vec<String>,
}

impl Rules {
    pub fn load(root: &Path) -> Result<Rules, String> {
        let path = root.join("editor").join("rules.txt");
        let text = std::fs::read_to_string(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        let mut r = Rules {
            walls: 0,
            wall_types: vec![],
            exit: 0,
            sprites: String::new(),
            monsters: String::new(),
            pickups: String::new(),
            art: vec![],
            max_monsters: 0,
            max_things: 0,
            max_doors: 0,
            max_levels: 0,
            name_max: 0,
            levels: vec![],
            tunes: vec![],
        };
        for line in text.lines().filter(|l| !l.starts_with(';') && !l.trim().is_empty()) {
            let (key, rest) = line.split_once(' ').unwrap_or((line, ""));
            let num = || rest.trim().parse().map_err(|_| format!("rules.txt: bad {key}"));
            match key {
                "walls" => r.walls = num()? as u32,
                "wall_types" => {
                    r.wall_types = rest.split_whitespace().map(|t| t.parse().map_err(|_| "rules.txt: bad wall_types".to_string())).collect::<Result<_, _>>()?
                }
                "exit_type" => r.exit = num()? as u32,
                "sprites" => r.sprites = rest.to_string(),
                "monsters" => r.monsters = rest.to_string(),
                "pickups" => r.pickups = rest.to_string(),
                "art" => r.art = rest.split_whitespace().map(String::from).collect(),
                "max_monsters" => r.max_monsters = num()?,
                "max_things" => r.max_things = num()?,
                "max_doors" => r.max_doors = num()?,
                "max_levels" => r.max_levels = num()?,
                "name_max" => r.name_max = num()?,
                "level" => {
                    let mut p = rest.splitn(3, ' ');
                    let (m, t, n) = (p.next(), p.next(), p.next());
                    match (m, t, n) {
                        (Some(m), Some(t), Some(n)) => r.levels.push((m.into(), t.into(), n.into())),
                        _ => return Err("rules.txt: bad level".into()),
                    }
                }
                "tunes" => r.tunes = rest.split_whitespace().map(String::from).collect(),
                _ => {}
            }
        }
        Ok(r)
    }

    pub fn exit_type(&self) -> u32 {
        self.exit
    }
}

/// A map that keeps the rules: the rays' cells, and what the editor shows of it.
#[derive(Debug)]
pub struct Map {
    pub cells: Vec<u32>,
    pub monsters: usize,
    /// Sprites (scenery) and pickups.
    pub things: usize,
    pub doors: usize,
    pub start: Option<(usize, usize, u8)>,
}

/// The rows of a map's text: lines neither blank nor comments (';').
pub fn map_rows(text: &str) -> Vec<&str> {
    text.lines().filter(|l| !l.trim().is_empty() && !l.starts_with(';')).collect()
}

/// A cell letter as Python's repr quotes it.
fn py_repr(ch: char) -> String {
    match ch {
        '\'' => "\"'\"".into(),
        '\\' => "'\\\\'".into(),
        _ => format!("'{ch}'"),
    }
}

pub fn parse_map(name: &str, text: &str, r: &Rules) -> Result<Map, String> {
    let rows: Vec<Vec<char>> = map_rows(text).iter().map(|l| l.chars().collect()).collect();
    if rows.len() != SIZE || rows.iter().any(|l| l.len() != SIZE) {
        return Err(format!("{name}: want 16 rows of 16 cells"));
    }
    let sprite_types = r.sprites.chars().count() as u32;
    let (mut cells, mut doors, mut start) = (vec![], vec![], None);
    let (mut monsters, mut things) = (0, 0);
    for (y, row) in rows.iter().enumerate() {
        for (x, &ch) in row.iter().enumerate() {
            let at = format!("{name}:{}", y + 1);
            let border = x == 0 || x == 15 || y == 0 || y == 15;
            let v: u32 = if ('a'..='i').contains(&ch) {
                let t = ch as u32 - 'a' as u32 + 1;
                if t > sprite_types {
                    return Err(format!("{at}: sprite type {t} has no art/sprite{t}.txt"));
                }
                things += 1;
                0
            } else if r.monsters.contains(ch) {
                monsters += 1;
                0
            } else if r.pickups.contains(ch) {
                things += 1;
                0
            } else if ch == 'D' || ch == 'L' {
                if border {
                    return Err(format!("{at}: no doors in the border"));
                }
                doors.push(y * 16 + x);
                DOOR_CELL + doors.len() as u32 - 1
            } else if ch == '.' {
                0
            } else if let Some(&(_, a)) = STARTS.iter().find(|s| s.0 == ch) {
                if start.is_some() {
                    return Err(format!("{at}: a second start"));
                }
                start = Some((x, y, a));
                0
            } else if ch == 'X' {
                r.exit_type()
            } else if ch == '#' || ('1'..='9').contains(&ch) {
                let n = if ch == '#' { 1 } else { ch as usize - '0' as usize };
                match r.wall_types.get(n - 1) {
                    Some(&t) => t,
                    None => return Err(format!("{at}: wall type {n} has no art/wall{n}.txt")),
                }
            } else {
                return Err(format!("{at}: bad cell {}", py_repr(ch)));
            };
            if v == 0 && border {
                return Err(format!("{at}: the border must be wall (the rays stop there)"));
            }
            cells.push(v);
        }
    }
    if monsters > r.max_monsters {
        return Err(format!("{name}: {monsters} monsters, at most {}", r.max_monsters));
    }
    if things > r.max_things {
        return Err(format!("{name}: {things} things (sprites and pickups), at most {}", r.max_things));
    }
    if doors.len() > r.max_doors {
        return Err(format!("{name}: {} doors, at most {}", doors.len(), r.max_doors));
    }
    let wall = |i: usize| cells[i] > 0 && cells[i] < DOOR_CELL;
    for &i in &doors {
        if !(wall(i - 16) && wall(i + 16) || wall(i - 1) && wall(i + 1)) {
            return Err(format!("{name}:{}: a door needs walls on two opposite sides", i / 16 + 1));
        }
    }
    Ok(Map { cells, monsters, things, doors: doors.len(), start })
}

/// The first rule a map breaks, or that it can't be a level, or "ok" (what tools/tables.py's
/// parse_map and level_problem say).
pub fn verdict(name: &str, text: &str, r: &Rules) -> String {
    match parse_map(name, text, r) {
        Err(e) => e,
        Ok(m) if m.start.is_none() || !m.cells.contains(&r.exit_type()) => {
            let base = name.rsplit_once(".").map_or(name, |(b, _)| b);
            format!("{base}.txt: a level needs a start (^ > v <) and an exit (X)")
        }
        Ok(_) => "ok".into(),
    }
}

/// For a level: can the player get from the start to the key (when a door is locked) and
/// then to the exit? Walking through floor, pickups, monsters and doors, and locked doors once
/// a key is in reach. Warnings, in words.
pub fn reach(grid: &[char], r: &Rules) -> Vec<String> {
    let mut out = vec![];
    let Some(start) = grid.iter().position(|c| STARTS.iter().any(|s| s.0 == *c)) else {
        return out;
    };
    let open = |c: char, keyed: bool| {
        c == '.' || c == 'D' || (c == 'L' && keyed) || r.monsters.contains(c) || r.pickups.contains(c)
            || STARTS.iter().any(|s| s.0 == c)
    };
    let walk = |keyed: bool| {
        let mut seen = HashSet::from([start]);
        let mut todo = vec![start];
        while let Some(i) = todo.pop() {
            let (x, y) = (i % 16, i / 16);
            let next = [(x + 1 < 16).then(|| i + 1), (x > 0).then(|| i - 1),
                        (y + 1 < 16).then(|| i + 16), (y > 0).then(|| i - 16)];
            for j in next.into_iter().flatten() {
                if !seen.contains(&j) && open(grid[j], keyed) {
                    seen.insert(j);
                    todo.push(j);
                }
            }
        }
        seen
    };
    let beside = |seen: &HashSet<usize>, i: usize| {
        [i + 1, i.wrapping_sub(1), i + 16, i.wrapping_sub(16)].iter().any(|j| seen.contains(j))
    };
    let first = walk(false);
    let locked = grid.contains(&'L');
    let key_reached = first.iter().any(|&i| grid[i] == 'K');
    if locked && !grid.contains(&'K') {
        out.push("A door is locked, and there is no key (K) to open it.".into());
    } else if locked && !key_reached {
        out.push("The key can't be reached without going through a locked door.".into());
    }
    let all = if key_reached { walk(true) } else { first };
    let exits: Vec<usize> = (0..grid.len()).filter(|&i| grid[i] == 'X').collect();
    if !exits.is_empty() && !exits.iter().any(|&i| beside(&all, i)) {
        out.push("The exit can't be reached from the start.".into());
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rules() -> Rules {
        Rules::load(Path::new(env!("CARGO_MANIFEST_DIR")).parent().unwrap()).unwrap()
    }

    /// A map from rows, '#' border added round 14 x 14 inside rows.
    fn grid(inside: &[&str]) -> Vec<char> {
        let mut g = vec!['#'; SIZE * SIZE];
        for (y, row) in inside.iter().enumerate() {
            for (x, ch) in row.chars().enumerate() {
                g[(y + 1) * SIZE + x + 1] = ch;
            }
        }
        g
    }

    fn level(rows: &[&str]) -> Vec<String> {
        reach(&grid(rows), &rules())
    }

    #[test]
    fn the_games_levels_can_be_finished() {
        let r = rules();
        let root = Path::new(env!("CARGO_MANIFEST_DIR")).parent().unwrap();
        for (name, _, _) in &r.levels {
            let text = std::fs::read_to_string(root.join(format!("maps/{name}.txt"))).unwrap();
            assert_eq!(verdict(&format!("{name}.txt"), &text, &r), "ok");
            let g: Vec<char> = map_rows(&text).iter().flat_map(|l| l.chars()).collect();
            assert_eq!(reach(&g, &r), Vec::<String>::new(), "{name}");
        }
    }

    #[test]
    fn a_walled_off_exit() {
        assert_eq!(level(&["^.#X"]), vec!["The exit can't be reached from the start."]);
        assert!(level(&["^..X"]).is_empty());
        // the exit is a wall: reached from beside it, not by walking into it
        assert!(level(&["^.D.X"]).is_empty());
    }

    #[test]
    fn a_locked_door_and_its_key() {
        assert!(level(&["^K.L.X"]).is_empty());
        assert_eq!(level(&["^..L.X"]), vec!["A door is locked, and there is no key (K) to open it.",
                                            "The exit can't be reached from the start."]);
        assert_eq!(level(&["^..L.KX"]), vec!["The key can't be reached without going through a locked door.",
                                             "The exit can't be reached from the start."]);
        assert_eq!(level(&["^X.L.K"]), vec!["The key can't be reached without going through a locked door."]);
        // things in the way: a solid sprite blocks, a monster and pickups don't
        assert_eq!(level(&["^a.X"]), vec!["The exit can't be reached from the start."]);
        assert!(level(&["^M+*X"]).is_empty());
    }
}

//! COMplete FPS's level creator: paint a 16x16 map with the game's art, see at once whether the
//! cart would take it (the same rules and messages as tools/tables.py) and whether a level
//! can be finished, walk round it in the game's view, and save it to maps/.
//!
//! Its Art side draws the game's art (art/*.txt): the walls, which can be shades (a pen each
//! side, no cart space), the door, the sprites, monsters and pickups. Saving one runs
//! tools/tables.py, so the cart's next build has it. Its Levels side chooses the game's
//! levels, their order, names and tunes (maps/levels.txt). Build runs tools/build.py; "Build
//! and play" tools/run.py, which opens the cart in the emulator's window; "Play this map"
//! plays the map being edited at once, from its start.
//!
//! The window is laid out as GC COMplete Studio's editor is, from the same design system
//! (`theme.rs`): menus and the main actions along the top, lists on the left, what is chosen
//! in the middle, an inspector on the right, and a status bar.
//!
//! `complete-fps-editor` opens the window; `complete-fps-editor --check FILE...` prints each map's
//! verdict, a line each, and `--levels FILE` a level list's (tools/editor_check.py compares
//! them with tables.py's).

mod art;
mod artedit;
mod levels;
mod levelsedit;
mod rules;
#[cfg(test)]
mod shots;
mod theme;
mod view;

use std::path::{Path, PathBuf};
use std::sync::mpsc::Receiver;

use eframe::egui::{
    self, Color32, ColorImage, FontId, Key, KeyboardShortcut, Modifiers, Pos2, Rect, RichText, Sense, Stroke, StrokeKind, TextureHandle, TextureOptions, Vec2,
};

use art::{Art, PENS};
use rules::{Rules, SIZE};
use theme::{icons, palette, size, space, Tone};
use view::{Arts, Walker};

const APP: &str = "COMplete FPS level creator";

/// The repo: the first folder up from here, or from the program, with art/, maps/ and
/// editor/rules.txt.
fn find_root() -> Option<PathBuf> {
    let here = std::env::current_dir().ok();
    let exe = std::env::current_exe().ok();
    for start in [here, exe].into_iter().flatten() {
        let mut dir = Some(start.as_path());
        while let Some(d) = dir {
            if d.join("art").is_dir() && d.join("maps").is_dir() && d.join("editor/rules.txt").is_file() {
                return Some(d.to_path_buf());
            }
            dir = d.parent();
        }
    }
    None
}

/// The window's icon: the cart's own menu icon (art/icon.txt), in the LCD's pens.
fn window_icon(root: &Path) -> Option<egui::IconData> {
    let a = Art::load(&root.join("art/icon.txt")).ok()?;
    let rgba = a.rows.iter().flatten().flat_map(|&p| {
        let [r, g, b] = PENS[p as usize];
        [r, g, b, 255]
    });
    Some(egui::IconData { rgba: rgba.collect(), width: a.w() as u32, height: a.h() as u32 })
}

fn main() {
    let Some(root) = find_root() else {
        eprintln!("complete-fps-editor: run it in the COMplete FPS repo (no art/, maps/ and editor/rules.txt above here)");
        std::process::exit(2);
    };
    let rules = Rules::load(&root).unwrap_or_else(|e| {
        eprintln!("{e}");
        std::process::exit(2)
    });
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.first().map(String::as_str) == Some("--levels") {
        for file in &args[1..] {
            match std::fs::read_to_string(file) {
                Ok(text) => println!("{}", levels::verdict(&text, &root, &rules)),
                Err(e) => println!("{file}: {e}"),
            }
        }
        return;
    }
    if args.first().map(String::as_str) == Some("--check") {
        for file in &args[1..] {
            let path = Path::new(file);
            let name = path.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
            match std::fs::read_to_string(path) {
                Ok(text) => println!("{}", rules::verdict(&name, &text, &rules)),
                Err(e) => println!("{file}: {e}"),
            }
        }
        return;
    }
    let arts = Arts::load(&root, &rules).unwrap_or_else(|e| {
        eprintln!("{e}");
        std::process::exit(2)
    });
    let mut viewport = egui::ViewportBuilder::default().with_inner_size([1280.0, 800.0]).with_min_inner_size([960.0, 600.0]).with_title(APP);
    if let Some(icon) = window_icon(&root) {
        viewport = viewport.with_icon(icon);
    }
    let options = eframe::NativeOptions { viewport, ..Default::default() };
    let start = args.first().map(PathBuf::from);
    let result = eframe::run_native(APP, options, Box::new(move |cc| Ok(Box::new(Editor::new(cc, root, rules, arts, start)))));
    if let Err(e) = result {
        eprintln!("complete-fps-editor: {e}");
        std::process::exit(1);
    }
}

/// A tool in the paint list: the letter it paints, what it is, and the group it is listed in.
struct Tool {
    ch: char,
    what: String,
    group: &'static str,
}

/// What the window shows: the map, the art, or the game's levels.
#[derive(PartialEq, Eq, Clone, Copy, Debug)]
enum Mode {
    Map,
    Art,
    Levels,
}

/// What the menus, the toolbars and the keys ask for, done after the frame is drawn. One that
/// would lose unsaved work asks first (`Editor::unsaved_for`).
#[derive(Clone, PartialEq, Debug)]
enum Action {
    NewMap,
    OpenMap,
    OpenPath(PathBuf),
    Save,
    SaveAs,
    Revert,
    Undo,
    Redo,
    Build,
    BuildPlay,
    PlayMap,
    Side(Mode),
    OpenArt(String),
    NewWall,
    Quit,
}

/// The keys. Ctrl is Cmd on a Mac.
const fn keys(k: Key) -> KeyboardShortcut {
    KeyboardShortcut::new(Modifiers::COMMAND, k)
}
const NEW: KeyboardShortcut = keys(Key::N);
const OPEN: KeyboardShortcut = keys(Key::O);
const SAVE: KeyboardShortcut = keys(Key::S);
const SAVE_AS: KeyboardShortcut = KeyboardShortcut::new(Modifiers::COMMAND.plus(Modifiers::SHIFT), Key::S);
const UNDO: KeyboardShortcut = keys(Key::Z);
const REDO: KeyboardShortcut = keys(Key::Y);
const BUILD: KeyboardShortcut = keys(Key::B);
const PLAY: KeyboardShortcut = KeyboardShortcut::new(Modifiers::NONE, Key::F5);
const SIDES: [(Mode, KeyboardShortcut); 3] = [(Mode::Map, keys(Key::Num1)), (Mode::Art, keys(Key::Num2)), (Mode::Levels, keys(Key::Num3))];

/// A tool script running (tools/tables.py, tools/build.py): what it is, and its end: whether
/// it worked and what it printed.
struct Job {
    what: String,
    done: Receiver<(bool, String)>,
}

/// Run `python tools/<script> <args>` in the repo, away from the window.
fn run_tool(root: &Path, script: &str, args: &[String]) -> Receiver<(bool, String)> {
    let (tx, rx) = std::sync::mpsc::channel();
    let (root, script, args) = (root.to_path_buf(), format!("tools/{script}"), args.to_vec());
    std::thread::spawn(move || {
        let mut result = (false, "no python: install Python 3, or put python on PATH".to_string());
        for python in ["python", "py", "python3"] {
            let mut cmd = std::process::Command::new(python);
            cmd.arg(&script).args(&args).current_dir(&root);
            #[cfg(windows)]
            {
                use std::os::windows::process::CommandExt;
                cmd.creation_flags(0x0800_0000); // no console window
            }
            match cmd.output() {
                Ok(out) => {
                    let text = String::from_utf8_lossy(&out.stdout).into_owned() + &String::from_utf8_lossy(&out.stderr);
                    result = (out.status.success(), text.trim().to_string());
                    break;
                }
                Err(e) if e.kind() == std::io::ErrorKind::NotFound => continue,
                Err(e) => {
                    result = (false, format!("{python}: {e}"));
                    break;
                }
            }
        }
        let _ = tx.send(result);
    });
    rx
}

/// The paint list's tools: floor, the walls (by file), the doors, the exit, the starts, things.
fn make_tools(root: &Path, rules: &Rules, arts: &Arts) -> Vec<Tool> {
    const WALLS: &str = "Floor and walls";
    let mut tools = vec![Tool { ch: '.', what: "floor".into(), group: WALLS }];
    for n in 1..=rules.walls {
        let ch = if n == 1 { '#' } else { char::from_digit(n, 10).unwrap() };
        let mut what = Art::describe(&root.join(format!("art/wall{n}.txt")));
        if arts.walls.get(n as usize - 1).is_some_and(|a| a.shade.is_some()) {
            what += " (a shade)";
        }
        tools.push(Tool { ch, what, group: WALLS });
    }
    for (ch, what) in [('D', "door"), ('L', "locked door (needs a key)"), ('X', "the exit (a wall: A ends the level)")] {
        tools.push(Tool { ch, what: what.into(), group: "Doors and exit" });
    }
    for (ch, w) in [('^', "start, facing north"), ('>', "start, facing east"), ('v', "start, facing south"), ('<', "start, facing west")] {
        tools.push(Tool { ch, what: w.into(), group: "The start" });
    }
    for (i, ch) in rules.sprites.chars().enumerate() {
        tools.push(Tool { ch, what: Art::describe(&root.join(format!("art/sprite{}.txt", i + 1))) + " (solid)", group: "Sprites" });
    }
    for (ch, name) in rules.monsters.chars().chain(rules.pickups.chars()).zip(&rules.art) {
        let what = match name.as_str() {
            "monster1" => "monster".to_string(),
            "brute1" => "brute (a tougher monster)".to_string(),
            "health" => "health pack".to_string(),
            "ammo" => "box of rounds".to_string(),
            "key" => "key (opens the locked doors)".to_string(),
            _ => name.trim_end_matches('1').to_string(),
        };
        let group = if rules.monsters.contains(ch) { "Monsters" } else { "Pickups" };
        tools.push(Tool { ch, what, group });
    }
    tools
}

struct Editor {
    root: PathBuf,
    rules: Rules,
    arts: Arts,
    /// 256 cell letters, row by row.
    grid: Vec<char>,
    /// The map's comment lines (';'), kept above its rows.
    notes: String,
    path: Option<PathBuf>,
    /// The text as last opened or saved, to tell when there are changes.
    saved: String,
    tool: char,
    tools: Vec<Tool>,
    undo: Vec<Vec<char>>,
    redo: Vec<Vec<char>>,
    textures: Vec<(char, TextureHandle)>,
    walker: Walker,
    walking: bool,
    view: Option<TextureHandle>,
    /// The status bar's message and how it reads.
    message: String,
    tone: Tone,
    /// The last tool script's name and what it printed, for Details.
    output: Option<(String, String)>,
    show_output: bool,
    show_keys: bool,
    show_about: bool,
    /// What the pointer is on in the canvas, for the status bar.
    cursor: String,
    hover: Option<usize>,
    mode: Mode,
    art: artedit::ArtEdit,
    levels: levelsedit::LevelsEdit,
    job: Option<Job>,
    /// The palette's pictures are out of date: the art changed.
    stale: bool,
    /// An action asked for while drawing, done at the end of the frame.
    pending: Option<Action>,
    /// An action held until unsaved changes are saved or dropped.
    ask: Option<Action>,
    /// The window may close: the unsaved changes were dropped.
    quitting: bool,
    theme: theme::Choice,
    /// The window's title as last set.
    title: String,
}

fn image(art: &Art, clear: bool) -> ColorImage {
    let mut rgba = vec![];
    for row in &art.rows {
        for &p in row {
            let [r, g, b] = PENS[p as usize];
            rgba.extend_from_slice(&[r, g, b, if clear && p == 0 { 0 } else { 255 }]);
        }
    }
    ColorImage::from_rgba_unmultiplied([art.w(), art.h()], &rgba)
}

fn blank() -> Vec<char> {
    let mut g = vec!['.'; SIZE * SIZE];
    for i in 0..SIZE {
        for j in [i, i * SIZE, (SIZE - 1) * SIZE + i, i * SIZE + SIZE - 1] {
            g[j] = '#';
        }
    }
    g[13 * SIZE + 2] = '^';
    g[2 * SIZE + 15] = 'X';
    g
}

/// A menu item: its text, its key on the right, greyed when not `enabled`. Closes the menu.
fn item(ui: &mut egui::Ui, text: &str, key: Option<&KeyboardShortcut>, enabled: bool) -> bool {
    let mut b = egui::Button::new(text);
    if let Some(k) = key {
        b = b.shortcut_text(RichText::new(ui.ctx().format_shortcut(k)).color(palette(ui).weak));
    }
    let clicked = ui.add_enabled(enabled, b).clicked();
    if clicked {
        ui.close_menu();
    }
    clicked
}

impl Editor {
    fn new(cc: &eframe::CreationContext, root: PathBuf, rules: Rules, arts: Arts, start: Option<PathBuf>) -> Editor {
        theme::install(&cc.egui_ctx);
        let choice = cc.storage.and_then(|s| s.get_string("theme")).map(|s| theme::Choice::parse(&s)).unwrap_or_default();
        cc.egui_ctx.set_theme(choice.preference());
        let tools = make_tools(&root, &rules, &arts);
        let grid = blank();
        let mut ed = Editor {
            art: artedit::ArtEdit::new(&root),
            levels: levelsedit::LevelsEdit::new(&root),
            mode: Mode::Map,
            job: None,
            stale: true,
            walker: Walker::start(&grid),
            root,
            rules,
            arts,
            grid,
            notes: "; A new map.".into(),
            path: None,
            saved: String::new(),
            tool: '#',
            tools,
            undo: vec![],
            redo: vec![],
            textures: vec![],
            walking: false,
            view: None,
            message: "Ready".into(),
            tone: Tone::Done,
            output: None,
            show_output: false,
            show_keys: false,
            show_about: false,
            cursor: String::new(),
            hover: None,
            pending: None,
            ask: None,
            quitting: false,
            theme: choice,
            title: String::new(),
        };
        ed.saved = ed.text();
        ed.refresh(&cc.egui_ctx);
        if let Some(p) = start {
            ed.open(&p);
        }
        ed
    }

    /// Put `text` in the status bar.
    fn say(&mut self, tone: Tone, text: impl Into<String>) {
        self.tone = tone;
        self.message = text.into();
    }

    /// `p` as the repo's own path (maps/start.txt), or as it is when outside it.
    fn rel(&self, p: &Path) -> String {
        p.strip_prefix(&self.root).map(|r| r.to_string_lossy().replace('\\', "/")).unwrap_or_else(|_| p.display().to_string())
    }

    /// The palette's pictures again, from the art as it is now.
    fn refresh(&mut self, ctx: &egui::Context) {
        self.textures.clear();
        for t in &self.tools {
            if let Some((art, clear)) = self.arts.of(t.ch) {
                let tex = ctx.load_texture(format!("cell {}", t.ch), image(art, clear), TextureOptions::NEAREST);
                self.textures.push((t.ch, tex));
            }
        }
        self.stale = false;
    }

    /// Start a tool script, unless one is running.
    fn start_job(&mut self, what: &str, script: &str, args: &[&str]) {
        if self.job.is_some() {
            self.say(Tone::Warning, "Wait: a tool is still running.");
            return;
        }
        self.say(Tone::Info, format!("{what}…"));
        let args: Vec<String> = args.iter().map(|a| a.to_string()).collect();
        self.job = Some(Job { what: what.into(), done: run_tool(&self.root, script, &args) });
    }

    /// Play the map being edited in the emulator at once, from its start (tools/run.py
    /// --map): saved first, as the cart is made from maps/.
    fn play_map(&mut self) {
        let maps = self.root.join("maps");
        let in_maps = |p: &Path| p.parent().and_then(|d| d.canonicalize().ok()) == maps.canonicalize().ok();
        let Some(path) = self.path.clone().filter(|p| in_maps(p)) else {
            self.say(Tone::Warning, "Save the map in maps/ first: the cart is made from the maps there.");
            return;
        };
        let name = self.name();
        match rules::parse_map(&name, &self.text(), &self.rules) {
            Err(e) => {
                self.say(Tone::Error, format!("Can't play it: {e}"));
                return;
            }
            Ok(m) if m.start.is_none() => {
                self.say(Tone::Error, "Can't play it: it has no start (^ > v <).");
                return;
            }
            Ok(_) => {}
        }
        if self.map_dirty() {
            self.save(path);
        }
        let stem = name.trim_end_matches(".txt").to_string();
        self.start_job(&format!("Building a cart for maps/{name} and playing it"), "run.py", &["--map", &stem]);
    }

    /// A finished tool script: say how it went, and read the rules and the art again (they
    /// may have changed: a new wall, say), keeping any art being drawn.
    fn job_done(&mut self, what: String, ok: bool, text: String) {
        let last = text.lines().last().unwrap_or("").trim().to_string();
        self.output = Some((what.clone(), if text.is_empty() { "(no output)".into() } else { text.clone() }));
        if !ok {
            let first = text.lines().find(|l| !l.trim().is_empty()).unwrap_or("no output").trim();
            self.say(Tone::Error, format!("{what} failed: {first}"));
            return;
        }
        self.say(Tone::Done, if last.is_empty() { format!("{what}: done.") } else { format!("{what}: done. {last}") });
        match Rules::load(&self.root).and_then(|r| Arts::load(&self.root, &r).map(|a| (r, a))) {
            Ok((rules, arts)) => {
                self.rules = rules;
                self.arts = arts;
                self.art.show_in(&mut self.arts);
                self.tools = make_tools(&self.root, &self.rules, &self.arts);
                self.stale = true;
            }
            Err(e) => self.say(Tone::Error, e),
        }
    }

    fn name(&self) -> String {
        self.path.as_ref().and_then(|p| p.file_name()).map(|n| n.to_string_lossy().into_owned()).unwrap_or("new.txt".into())
    }

    /// The map's name as the title bar and the dialogs show it.
    fn map_title(&self) -> String {
        match &self.path {
            Some(p) => self.rel(p),
            None => "Untitled map".into(),
        }
    }

    fn map_dirty(&self) -> bool {
        self.text() != self.saved
    }

    /// The map file: its notes, then its rows.
    fn text(&self) -> String {
        let mut out = String::new();
        for line in self.notes.lines() {
            let line = line.trim_end();
            if line.is_empty() {
                continue;
            }
            if !line.starts_with(';') {
                out.push_str("; ");
            }
            out.push_str(line);
            out.push('\n');
        }
        for row in self.grid.chunks(SIZE) {
            out.extend(row.iter());
            out.push('\n');
        }
        out
    }

    fn open(&mut self, path: &Path) {
        let text = match std::fs::read_to_string(path) {
            Ok(t) => t,
            Err(e) => {
                self.say(Tone::Error, format!("{}: {e}", self.rel(path)));
                return;
            }
        };
        let rows = rules::map_rows(&text);
        if rows.len() != SIZE || rows.iter().any(|r| r.chars().count() != SIZE) {
            self.say(Tone::Error, format!("{}: not 16 rows of 16 cells", self.rel(path)));
            return;
        }
        self.grid = rows.iter().flat_map(|r| r.chars()).collect();
        self.notes = text.lines().filter(|l| l.starts_with(';')).collect::<Vec<_>>().join("\n");
        self.path = Some(path.to_path_buf());
        self.saved = self.text();
        self.undo.clear();
        self.redo.clear();
        self.walker = Walker::start(&self.grid);
        self.say(Tone::Info, format!("Opened {}", self.rel(path)));
    }

    fn save(&mut self, path: PathBuf) {
        let text = self.text();
        match std::fs::write(&path, &text) {
            Ok(()) => {
                self.say(Tone::Done, format!("Saved {}", self.rel(&path)));
                self.path = Some(path);
                self.saved = text;
            }
            Err(e) => self.say(Tone::Error, format!("{}: {e}", self.rel(&path))),
        }
    }

    fn save_as(&mut self) {
        let dialog = rfd::FileDialog::new().set_directory(self.root.join("maps")).set_file_name(self.name()).add_filter("map", &["txt"]);
        if let Some(p) = dialog.save_file() {
            self.save(p);
        }
    }

    fn save_map(&mut self) {
        match self.path.clone() {
            Some(p) => self.save(p),
            None => self.save_as(),
        }
    }

    fn new_map(&mut self) {
        self.undo.clear();
        self.redo.clear();
        self.grid = blank();
        self.notes = "; A new map.".into();
        self.path = None;
        self.saved = self.text();
        self.walker = Walker::start(&self.grid);
        self.say(Tone::Info, "A new map: walls round the edge, a start and an exit.");
    }

    fn map_undo(&mut self) {
        if let Some(g) = self.undo.pop() {
            self.redo.push(std::mem::replace(&mut self.grid, g));
        }
    }

    fn map_redo(&mut self) {
        if let Some(g) = self.redo.pop() {
            self.undo.push(std::mem::replace(&mut self.grid, g));
        }
    }

    fn edit(&mut self, i: usize, ch: char) {
        if self.grid[i] == ch {
            return;
        }
        // only one start: painting one moves it
        if rules::STARTS.iter().any(|s| s.0 == ch) {
            for c in self.grid.iter_mut().filter(|c| rules::STARTS.iter().any(|s| s.0 == **c)) {
                *c = '.';
            }
        }
        self.grid[i] = ch;
    }

    fn texture(&self, ch: char) -> Option<&TextureHandle> {
        self.textures.iter().find(|t| t.0 == ch).map(|t| &t.1)
    }

    /// One cell's picture in `rect`: its art, or floor with its mark.
    fn paint_cell(&self, painter: &egui::Painter, rect: Rect, ch: char) {
        let floor = Color32::from_rgb(PENS[1][0], PENS[1][1], PENS[1][2]);
        let uv = Rect::from_min_max(Pos2::ZERO, Pos2::new(1.0, 1.0));
        match self.arts.of(ch) {
            Some((_, clear)) => {
                if let Some(t) = self.texture(ch) {
                    // a wall's art fills its cell; a thing (8 x 16) stands on the floor
                    let r = if clear {
                        painter.rect_filled(rect, 0.0, floor);
                        Rect::from_center_size(rect.center(), Vec2::new(rect.height() / 2.0, rect.height()))
                    } else {
                        rect
                    };
                    painter.image(t.id(), r, uv, Color32::WHITE);
                }
                if ch == 'L' {
                    // the locked door: a padlock on a dark disc
                    painter.circle_filled(rect.center(), rect.height() * 0.3, Color32::from_black_alpha(170));
                    let font = FontId::new(rect.height() * 0.42, egui::FontFamily::Name(theme::ICONS.into()));
                    painter.text(rect.center(), egui::Align2::CENTER_CENTER, icons::LOCK_SIMPLE, font, Color32::from_rgb(255, 210, 80));
                }
            }
            None => {
                painter.rect_filled(rect, 0.0, floor);
                if let Some(&(_, a)) = rules::STARTS.iter().find(|st| st.0 == ch) {
                    // the start: an arrow the way it faces
                    let t = a as f32 / 256.0 * std::f32::consts::TAU;
                    let (c, r) = (rect.center(), rect.height() * 0.38);
                    let at = |da: f32, k: f32| c + Vec2::new((t + da).cos(), (t + da).sin()) * r * k;
                    painter.add(egui::Shape::convex_polygon(vec![at(0.0, 1.0), at(2.4, 0.9), at(-2.4, 0.9)], Color32::WHITE, Stroke::new(1.0_f32, Color32::from_black_alpha(120))));
                } else if ch != '.' {
                    painter.text(rect.center(), egui::Align2::CENTER_CENTER, ch.to_string(), FontId::proportional(rect.height() * 0.6), Color32::from_rgb(0xb4, 0x23, 0x18));
                }
            }
        }
    }

    // -----------------------------------------------------------------------------------------
    // Actions.

    /// The file whose unsaved changes `a` would lose, if any.
    fn unsaved_for(&self, a: &Action) -> Option<String> {
        match a {
            Action::NewMap | Action::OpenMap | Action::OpenPath(_) if self.map_dirty() => Some(self.map_title()),
            Action::OpenArt(n) if *n != self.art.name && self.art.dirty() => Some(format!("art/{}.txt", self.art.name)),
            Action::NewWall if self.art.dirty() => Some(format!("art/{}.txt", self.art.name)),
            Action::Quit => {
                let mut files = vec![];
                if self.map_dirty() {
                    files.push(self.map_title());
                }
                if self.art.dirty() {
                    files.push(format!("art/{}.txt", self.art.name));
                }
                if self.levels.dirty() {
                    files.push("maps/levels.txt".into());
                }
                (!files.is_empty()).then(|| files.join(", "))
            }
            _ => None,
        }
    }

    /// Do `a`, unless it would lose unsaved changes: then ask first.
    fn run(&mut self, a: Action, ctx: &egui::Context) {
        if self.unsaved_for(&a).is_some() {
            self.ask = Some(a);
            return;
        }
        self.force(a, ctx);
    }

    /// Do `a`.
    fn force(&mut self, a: Action, ctx: &egui::Context) {
        match a {
            Action::NewMap => {
                self.new_map();
                self.mode = Mode::Map;
            }
            Action::OpenMap => {
                let dialog = rfd::FileDialog::new().set_directory(self.root.join("maps")).add_filter("map", &["txt"]);
                if let Some(p) = dialog.pick_file() {
                    self.open(&p);
                    self.mode = Mode::Map;
                }
            }
            Action::OpenPath(p) => {
                self.open(&p);
                self.mode = Mode::Map;
            }
            Action::Save => match self.mode {
                Mode::Map => self.save_map(),
                Mode::Art => self.save_art(),
                Mode::Levels => self.try_save_levels(),
            },
            Action::SaveAs => self.save_as(),
            Action::Revert => match self.mode {
                Mode::Map => {
                    if let Some(p) = self.path.clone() {
                        self.open(&p);
                    }
                }
                Mode::Art => self.art.revert(),
                Mode::Levels => self.levels.levels = self.levels.saved.clone(),
            },
            Action::Undo => match self.mode {
                Mode::Map => self.map_undo(),
                Mode::Art => self.art.undo(),
                Mode::Levels => {}
            },
            Action::Redo => match self.mode {
                Mode::Map => self.map_redo(),
                Mode::Art => self.art.redo(),
                Mode::Levels => {}
            },
            Action::Build => self.start_job("Building the cart", "build.py", &[]),
            Action::BuildPlay => self.start_job("Building the cart and playing it", "run.py", &[]),
            Action::PlayMap => self.play_map(),
            Action::Side(m) => self.mode = m,
            Action::OpenArt(name) => self.open_art(&name),
            Action::NewWall => self.new_wall(),
            Action::Quit => {
                self.quitting = true;
                ctx.send_viewport_cmd(egui::ViewportCommand::Close);
            }
        }
    }

    fn can_undo(&self) -> bool {
        match self.mode {
            Mode::Map => !self.undo.is_empty(),
            Mode::Art => self.art.can_undo(),
            Mode::Levels => false,
        }
    }

    fn can_redo(&self) -> bool {
        match self.mode {
            Mode::Map => !self.redo.is_empty(),
            Mode::Art => self.art.can_redo(),
            Mode::Levels => false,
        }
    }

    /// The open document's name and whether it has unsaved changes.
    fn document(&self) -> (String, bool) {
        match self.mode {
            Mode::Map => (self.map_title(), self.map_dirty()),
            Mode::Art => (format!("art/{}.txt", self.art.name), self.art.dirty()),
            Mode::Levels => ("maps/levels.txt".into(), self.levels.dirty()),
        }
    }

    /// The keys, read before anything is drawn (a text field keeps Undo and Redo for itself).
    fn keys(&mut self, ctx: &egui::Context) {
        let typing = ctx.wants_keyboard_input();
        let press = |k: &KeyboardShortcut| ctx.input_mut(|i| i.consume_shortcut(k));
        // the longer ones first: Ctrl+S also matches Ctrl+Shift+S
        let mut act = None;
        if press(&SAVE_AS) {
            act = Some(if self.mode == Mode::Map { Action::SaveAs } else { Action::Save });
        } else if press(&SAVE) {
            act = Some(Action::Save);
        } else if press(&NEW) {
            act = Some(Action::NewMap);
        } else if press(&OPEN) {
            act = Some(Action::OpenMap);
        } else if press(&BUILD) {
            act = Some(Action::Build);
        } else if press(&PLAY) {
            act = Some(if self.mode == Mode::Map { Action::PlayMap } else { Action::BuildPlay });
        } else if !typing && press(&UNDO) {
            act = Some(Action::Undo);
        } else if !typing && press(&REDO) {
            act = Some(Action::Redo);
        }
        for (m, k) in SIDES {
            if press(&k) {
                act = Some(Action::Side(m));
            }
        }
        if let Some(a) = act {
            self.pending = Some(a);
        }
        if typing || self.walking {
            return;
        }
        // a tool's letter picks it; a pen's number picks it
        let typed: Vec<char> = ctx.input(|i| {
            i.events
                .iter()
                .filter_map(|e| match e {
                    egui::Event::Text(t) => Some(t.chars().collect::<Vec<_>>()),
                    _ => None,
                })
                .flatten()
                .collect()
        });
        for c in typed {
            match self.mode {
                Mode::Map if self.tools.iter().any(|t| t.ch == c) => self.tool = c,
                Mode::Art => self.art.pick_pen(c),
                _ => {}
            }
        }
    }

    // -----------------------------------------------------------------------------------------
    // The top bar, the status bar and the windows.

    fn top_bar(&mut self, ctx: &egui::Context) {
        let p = theme::palette_of(ctx);
        let frame = egui::Frame::new().fill(p.panel).inner_margin(egui::Margin::symmetric(8, 5)).stroke(Stroke::new(1.0_f32, p.border));
        egui::TopBottomPanel::top("bar").frame(frame).show(ctx, |ui| {
            // the menus' bar takes the row; the rest goes in it, with buttons framed again
            egui::menu::bar(ui, |ui| {
                self.menus(ui);
                *ui.style_mut() = (*ui.ctx().style()).clone();
                ui.separator();
                let sides = [
                    (Mode::Map, icons::MAP_TRIFOLD, "Map", "Paint a map (Ctrl+1)"),
                    (Mode::Art, icons::PAINT_BRUSH, "Art", "Draw the game's art (Ctrl+2)"),
                    (Mode::Levels, icons::LIST_NUMBERS, "Levels", "Choose the game's levels (Ctrl+3)"),
                ];
                if let Some(m) = theme::segmented(ui, self.mode, &sides) {
                    self.pending = Some(Action::Side(m));
                }
                ui.separator();
                let (doc, dirty) = self.document();
                ui.label(RichText::new(doc).family(theme::semibold()));
                if dirty {
                    ui.label(RichText::new("(unsaved)").color(p.weak));
                }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    let busy = self.job.is_some();
                    let (label, tip, act) = if self.mode == Mode::Map {
                        ("Play this map", "Save the map, build a cart that starts on it, and play it in the emulator (F5)", Action::PlayMap)
                    } else {
                        ("Build and play", "Build the cart, then play the game from its title in the emulator (F5)", Action::BuildPlay)
                    };
                    let r = ui.add_enabled_ui(!busy, |ui| theme::primary_icon(ui, icons::PLAY, label)).inner;
                    if theme::hint(r, tip).on_hover_text(tip).clicked() {
                        self.pending = Some(act);
                    }
                    let tip = "Build out/complete-fps.tgc from the art and maps as saved (Ctrl+B)";
                    let r = ui.add_enabled_ui(!busy, |ui| theme::icon_text(ui, icons::HAMMER, "Build")).inner;
                    if theme::hint(r, tip).on_hover_text(tip).clicked() {
                        self.pending = Some(Action::Build);
                    }
                    ui.separator();
                    let (undo, redo) = (self.can_undo(), self.can_redo());
                    if ui.add_enabled_ui(redo, |ui| theme::icon_button(ui, icons::ARROW_CLOCKWISE, "Redo (Ctrl+Y)")).inner.clicked() {
                        self.pending = Some(Action::Redo);
                    }
                    if ui.add_enabled_ui(undo, |ui| theme::icon_button(ui, icons::ARROW_COUNTER_CLOCKWISE, "Undo (Ctrl+Z)")).inner.clicked() {
                        self.pending = Some(Action::Undo);
                    }
                    if theme::icon_button(ui, icons::FLOPPY_DISK, "Save (Ctrl+S)").clicked() {
                        self.pending = Some(Action::Save);
                    }
                });
            });
        });
    }

    fn menus(&mut self, ui: &mut egui::Ui) {
        let mut act = None;
        let map = self.mode == Mode::Map;
        ui.menu_button("File", |ui| {
            ui.set_min_width(220.0);
            if item(ui, "New map", Some(&NEW), true) {
                act = Some(Action::NewMap);
            }
            if item(ui, "Open map…", Some(&OPEN), true) {
                act = Some(Action::OpenMap);
            }
            ui.menu_button("Open from maps/", |ui| {
                for p in levels::maps(&self.root) {
                    let path = self.root.join("maps").join(format!("{p}.txt"));
                    if item(ui, &format!("{p}.txt"), None, true) {
                        act = Some(Action::OpenPath(path));
                    }
                }
            });
            ui.separator();
            let (doc, dirty) = self.document();
            if item(ui, &format!("Save {doc}"), Some(&SAVE), map || dirty) {
                act = Some(Action::Save);
            }
            if item(ui, "Save map as…", Some(&SAVE_AS), map) {
                act = Some(Action::SaveAs);
            }
            if item(ui, "Revert to saved", None, dirty && (!map || self.path.is_some())) {
                act = Some(Action::Revert);
            }
            ui.separator();
            if item(ui, "Quit", None, true) {
                act = Some(Action::Quit);
            }
        });
        ui.menu_button("Edit", |ui| {
            ui.set_min_width(180.0);
            if item(ui, "Undo", Some(&UNDO), self.can_undo()) {
                act = Some(Action::Undo);
            }
            if item(ui, "Redo", Some(&REDO), self.can_redo()) {
                act = Some(Action::Redo);
            }
        });
        ui.menu_button("View", |ui| {
            ui.set_min_width(180.0);
            for (m, k) in SIDES {
                let b = egui::Button::new(format!("{m:?}"))
                    .selected(self.mode == m)
                    .shortcut_text(RichText::new(ui.ctx().format_shortcut(&k)).color(palette(ui).weak));
                if ui.add(b).clicked() {
                    act = Some(Action::Side(m));
                    ui.close_menu();
                }
            }
            ui.separator();
            ui.menu_button("Theme", |ui| {
                for (c, label) in theme::Choice::ALL {
                    if ui.radio(self.theme == c, label).clicked() {
                        self.theme = c;
                        ui.ctx().set_theme(c.preference());
                        ui.close_menu();
                    }
                }
            });
        });
        ui.menu_button("Build", |ui| {
            ui.set_min_width(200.0);
            let free = self.job.is_none();
            if item(ui, "Build the cart", Some(&BUILD), free) {
                act = Some(Action::Build);
            }
            if item(ui, "Build and play", if map { None } else { Some(&PLAY) }, free) {
                act = Some(Action::BuildPlay);
            }
            if item(ui, "Play this map", if map { Some(&PLAY) } else { None }, free && map) {
                act = Some(Action::PlayMap);
            }
            ui.separator();
            if item(ui, "Last tool's output…", None, self.output.is_some()) {
                self.show_output = true;
            }
        });
        ui.menu_button("Help", |ui| {
            ui.set_min_width(180.0);
            if item(ui, "Keyboard shortcuts", None, true) {
                self.show_keys = true;
            }
            if item(ui, "About", None, true) {
                self.show_about = true;
            }
        });
        if act.is_some() {
            self.pending = act;
        }
    }

    fn status_bar(&mut self, ctx: &egui::Context, hint: Option<String>) {
        let p = theme::palette_of(ctx);
        let frame = egui::Frame::new().fill(p.panel).inner_margin(egui::Margin::symmetric(10, 4)).stroke(Stroke::new(1.0_f32, p.border));
        egui::TopBottomPanel::bottom("status").frame(frame).show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = 6.0;
                let room = (ui.available_width() - 360.0).max(100.0);
                ui.allocate_ui_with_layout(Vec2::new(room, 18.0), egui::Layout::left_to_right(egui::Align::Center), |ui| {
                    if let Some(job) = &self.job {
                        ui.spinner();
                        ui.add(egui::Label::new(format!("{}…", job.what)).truncate());
                    } else if let Some(h) = hint {
                        ui.label(theme::icon(icons::INFO).color(p.weak));
                        ui.add(egui::Label::new(RichText::new(h).color(p.weak)).truncate());
                    } else {
                        let (glyph, color) = theme::tone(ui, self.tone);
                        ui.label(theme::icon(glyph).color(color));
                        let c = if self.tone == Tone::Info { p.text } else { color };
                        if self.output.is_some() && self.tone == Tone::Error && ui.link("Details").clicked() {
                            self.show_output = true;
                        }
                        ui.add(egui::Label::new(RichText::new(&self.message).color(c)).truncate());
                    }
                });
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.label(RichText::new(&self.cursor).color(p.weak));
                });
            });
        });
    }

    fn windows(&mut self, ctx: &egui::Context) {
        if let Some((what, text)) = &self.output {
            egui::Window::new("Tool output").open(&mut self.show_output).default_size([640.0, 360.0]).collapsible(false).show(ctx, |ui| {
                ui.label(RichText::new(what).family(theme::semibold()));
                ui.add_space(space::XS);
                egui::Frame::new().fill(palette(ui).field).corner_radius(theme::RADIUS).inner_margin(space::S).show(ui, |ui| {
                    egui::ScrollArea::both().auto_shrink(false).show(ui, |ui| {
                        ui.label(RichText::new(text).monospace());
                    });
                });
            });
        }
        egui::Window::new("Keyboard shortcuts").open(&mut self.show_keys).collapsible(false).resizable(false).show(ctx, |ui| {
            let k = |s: &KeyboardShortcut| ctx.format_shortcut(s);
            let rows = [
                (k(&NEW), "New map"),
                (k(&OPEN), "Open a map"),
                (k(&SAVE), "Save what is open"),
                (k(&SAVE_AS), "Save the map as"),
                (k(&UNDO), "Undo"),
                (k(&REDO), "Redo"),
                (k(&BUILD), "Build the cart"),
                (k(&PLAY), "Play this map, or build and play"),
                ("Ctrl+1, 2, 3".into(), "The Map, Art and Levels sides"),
                ("A cell's letter".into(), "Pick that tool (Map)"),
                ("0, 1, 2, 3".into(), "Pick that pen (Art)"),
                ("Arrows or WASD".into(), "Walk and turn (walk-through)"),
                ("Space".into(), "Open a door (walk-through)"),
                ("Esc".into(), "Stop walking"),
            ];
            egui::Grid::new("keys").num_columns(2).spacing([24.0, 6.0]).striped(true).show(ui, |ui| {
                for (key, what) in rows {
                    ui.label(RichText::new(key).monospace());
                    ui.label(what);
                    ui.end_row();
                }
            });
        });
        let root = self.root.display().to_string();
        egui::Window::new("About").open(&mut self.show_about).collapsible(false).resizable(false).show(ctx, |ui| {
            ui.label(RichText::new(APP).size(size::HEADING).family(theme::semibold()));
            ui.label(RichText::new(format!("Version {}", env!("CARGO_PKG_VERSION"))).color(palette(ui).weak));
            ui.add_space(space::S);
            ui.label("Paints the maps and draws the art of COMplete FPS, a ray caster for the Tiger Game.com.");
            ui.label(RichText::new(format!("The repo: {root}")).color(palette(ui).weak));
        });
    }

    /// The dialog for an action that would lose unsaved changes.
    fn ask_ui(&mut self, ctx: &egui::Context) {
        let Some(a) = self.ask.clone() else { return };
        let what = self.unsaved_for(&a).unwrap_or_default();
        let quit = a == Action::Quit;
        let mut choice = None;
        let modal = egui::Modal::new(egui::Id::new("unsaved")).show(ctx, |ui| {
            ui.set_width(400.0);
            ui.horizontal(|ui| {
                ui.label(theme::icon(icons::WARNING).size(22.0).color(palette(ui).warning));
                ui.label(RichText::new(if quit { "Quit without saving?" } else { "Save your changes first?" }).size(size::HEADING).family(theme::semibold()));
            });
            ui.add_space(space::S);
            ui.label(format!("{what} has unsaved changes. They are lost if you don't save them."));
            ui.add_space(space::L);
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                let size = Vec2::new(72.0, 26.0);
                if ui.add(egui::Button::new("Cancel").min_size(size)).clicked() {
                    choice = Some(0);
                }
                if quit {
                    let p = palette(ui);
                    let b = egui::Button::new(RichText::new("Quit without saving").color(p.on_accent)).fill(p.danger).stroke(Stroke::NONE).min_size(size);
                    if ui.add(b).clicked() {
                        choice = Some(2);
                    }
                } else {
                    if ui.add(egui::Button::new("Don't save").min_size(size)).clicked() {
                        choice = Some(2);
                    }
                    if theme::primary_icon(ui, icons::FLOPPY_DISK, "Save").clicked() {
                        choice = Some(1);
                    }
                }
            });
        });
        if modal.should_close() && choice.is_none() {
            choice = Some(0);
        }
        let art = matches!(a, Action::OpenArt(_) | Action::NewWall);
        match choice {
            Some(0) => self.ask = None,
            Some(1) => {
                self.ask = None;
                if art {
                    self.save_art();
                } else {
                    self.save_map();
                }
                // still unsaved: the save was refused or cancelled
                if self.unsaved_for(&a).is_none() {
                    self.force(a, ctx);
                }
            }
            Some(_) => {
                self.ask = None;
                if art {
                    self.art.revert();
                }
                self.force(a, ctx);
            }
            None => {}
        }
    }

    // -----------------------------------------------------------------------------------------
    // The Map side.

    fn map_ui(&mut self, ctx: &egui::Context) {
        egui::SidePanel::left("palette").resizable(true).default_width(250.0).width_range(210.0..=380.0).show(ctx, |ui| self.palette(ui));
        egui::SidePanel::right("inspector").resizable(true).default_width(440.0).width_range(300.0..=620.0).show(ctx, |ui| {
            egui::ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
                ui.add_space(space::XS);
                theme::section(ui, "Walk-through", |ui| self.walk_ui(ui, ctx));
                theme::section(ui, "Checks", |ui| self.checks(ui));
                theme::section(ui, "In the game", |ui| self.in_game(ui));
                theme::section(ui, "Notes", |ui| {
                    ui.label(RichText::new("The map file's comment lines.").color(palette(ui).weak).size(size::SMALL + 1.0));
                    ui.add(egui::TextEdit::multiline(&mut self.notes).id(egui::Id::new(NOTES)).font(egui::TextStyle::Monospace).desired_rows(6).desired_width(f32::INFINITY));
                });
            });
        });
        let p = theme::palette_of(ctx);
        egui::CentralPanel::default().frame(theme::well(p)).show(ctx, |ui| self.grid_ui(ui));
    }

    fn palette(&mut self, ui: &mut egui::Ui) {
        let p = palette(ui);
        theme::panel_title(ui, "Paint", |_| {});
        ui.label(RichText::new("Left button paints, right button clears to floor. Type a tool's letter to pick it.").color(p.weak).size(size::SMALL + 1.0));
        ui.add_space(space::XS);
        egui::ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
            let mut pick = None;
            let mut group = "";
            for t in &self.tools {
                if t.group != group {
                    group = t.group;
                    theme::group_label(ui, group);
                }
                let r = theme::list_row(ui, self.tool == t.ch, 30.0, |ui, rect, color| {
                    let sw = Rect::from_min_size(rect.min + Vec2::new(6.0, 4.0), Vec2::splat(22.0));
                    self.paint_cell(ui.painter(), sw, t.ch);
                    ui.painter().rect_stroke(sw, 1.0, Stroke::new(1.0_f32, p.border), StrokeKind::Outside);
                    let key = rect.right_center() - Vec2::new(10.0, 0.0);
                    ui.painter().text(key, egui::Align2::RIGHT_CENTER, t.ch, FontId::monospace(size::MONO), p.weak);
                    let g = theme::one_line(ui, &t.what, FontId::proportional(size::BODY), color, rect.width() - 36.0 - 28.0);
                    let at = Pos2::new(rect.left() + 36.0, rect.center().y - g.size().y / 2.0);
                    ui.painter().galley(at, g, color);
                });
                let r = theme::hint(r, &format!("{} (type {} to pick it)", t.what, t.ch));
                if r.clicked() {
                    pick = Some(t.ch);
                }
            }
            if let Some(ch) = pick {
                self.tool = ch;
            }
        });
    }

    fn grid_ui(&mut self, ui: &mut egui::Ui) {
        let p = palette(ui);
        let avail = ui.available_rect_before_wrap();
        let side = (avail.width().min(avail.height()) - 8.0).clamp(256.0, 800.0);
        let side = (side / SIZE as f32).floor() * SIZE as f32;
        let rect = Rect::from_center_size(avail.center(), Vec2::splat(side));
        let resp = ui.allocate_rect(rect, Sense::click_and_drag());
        let painter = ui.painter_at(rect.expand(24.0));
        painter.add(egui::Shadow { offset: [0, 4], blur: 18, spread: 0, color: Color32::from_black_alpha(90) }.as_shape(rect, 2));
        let cell = side / SIZE as f32;
        let origin = rect.min;
        let at = |p: Pos2| {
            let (x, y) = (((p.x - origin.x) / cell).floor() as i32, ((p.y - origin.y) / cell).floor() as i32);
            ((0..SIZE as i32).contains(&x) && (0..SIZE as i32).contains(&y)).then(|| y as usize * SIZE + x as usize)
        };
        self.hover = resp.hover_pos().and_then(at);
        let (primary, secondary) = ui.input(|i| (i.pointer.primary_down(), i.pointer.secondary_down()));
        let pressed = ui.input(|i| i.pointer.any_pressed());
        if let Some(i) = resp.interact_pointer_pos().or(resp.hover_pos()).and_then(at) {
            if (resp.is_pointer_button_down_on() || resp.clicked() || resp.secondary_clicked()) && (primary || secondary || resp.clicked() || resp.secondary_clicked()) {
                if pressed || resp.drag_started() || resp.clicked() || resp.secondary_clicked() {
                    self.undo.push(self.grid.clone());
                    self.redo.clear();
                }
                let ch = if secondary || resp.secondary_clicked() { '.' } else { self.tool };
                self.edit(i, ch);
            }
        }
        if self.undo.len() > 200 {
            self.undo.remove(0);
        }
        for (i, &ch) in self.grid.iter().enumerate() {
            let min = origin + Vec2::new((i % SIZE) as f32 * cell, (i / SIZE) as f32 * cell);
            self.paint_cell(&painter, Rect::from_min_size(min, Vec2::splat(cell)), ch);
        }
        let line = Stroke::new(1.0_f32, Color32::from_black_alpha(60));
        for k in 1..SIZE {
            let o = k as f32 * cell;
            painter.line_segment([origin + Vec2::new(o, 0.0), origin + Vec2::new(o, side)], line);
            painter.line_segment([origin + Vec2::new(0.0, o), origin + Vec2::new(side, o)], line);
        }
        painter.rect_stroke(rect, 0.0, Stroke::new(1.0_f32, p.border), StrokeKind::Outside);
        self.cursor.clear();
        if let Some(i) = self.hover {
            let min = origin + Vec2::new((i % SIZE) as f32 * cell, (i / SIZE) as f32 * cell);
            let r = Rect::from_min_size(min, Vec2::splat(cell));
            painter.rect_stroke(r, 2.0, Stroke::new(2.0_f32, p.accent), StrokeKind::Outside);
            painter.rect_stroke(r, 2.0, Stroke::new(1.0_f32, Color32::from_black_alpha(160)), StrokeKind::Inside);
            let ch = self.grid[i];
            let what = self.tools.iter().find(|t| t.ch == ch).map(|t| t.what.clone()).unwrap_or(format!("'{ch}'"));
            self.cursor = format!("x {}, y {}  ·  row {} of the file  ·  {what}", i % SIZE, i / SIZE, i / SIZE + 1);
            ui.ctx().set_cursor_icon(egui::CursorIcon::Crosshair);
        }
        if self.walking {
            // the walker, a dot with a line the way it faces
            let c = theme::DARK.danger;
            let pt = origin + Vec2::new(self.walker.x, self.walker.y) * cell;
            let d = Vec2::new(self.walker.a.cos(), self.walker.a.sin()) * cell * 0.8;
            painter.line_segment([pt, pt + d], Stroke::new(3.0_f32, Color32::from_black_alpha(140)));
            painter.line_segment([pt, pt + d], Stroke::new(2.0_f32, c));
            painter.circle(pt, cell * 0.2, c, Stroke::new(1.5_f32, Color32::BLACK));
        }
    }

    fn checks(&self, ui: &mut egui::Ui) {
        let text = self.text();
        let name = self.name();
        match &rules::parse_map(&name, &text, &self.rules) {
            Err(e) => {
                theme::message(ui, Tone::Error, format!("The cart won't take it: {e}"));
            }
            Ok(m) => {
                theme::message(ui, Tone::Done, "The cart takes it.");
                ui.add_space(space::XS);
                theme::meter(ui, "Monsters", m.monsters, self.rules.max_monsters);
                theme::meter(ui, "Things", m.things, self.rules.max_things);
                theme::meter(ui, "Doors", m.doors, self.rules.max_doors);
                ui.add_space(space::XS);
                let verdict = rules::verdict(&name, &text, &self.rules);
                if verdict != "ok" {
                    theme::message(ui, Tone::Warning, format!("Not a level yet: {verdict}"));
                } else {
                    let warnings = rules::reach(&self.grid, &self.rules);
                    if warnings.is_empty() {
                        theme::message(ui, Tone::Done, "A level: the exit can be reached from the start.");
                    }
                    for w in warnings {
                        theme::message(ui, Tone::Warning, w);
                    }
                }
            }
        }
    }

    fn in_game(&mut self, ui: &mut egui::Ui) {
        let name = self.name();
        let stem = name.trim_end_matches(".txt");
        if let Some((n, (_, tune, title))) = self.rules.levels.iter().enumerate().find(|l| l.1 .0 == stem) {
            theme::message(ui, Tone::Info, format!("Level {} of the game, \u{201c}{title}\u{201d}, to the tune \u{201c}{tune}\u{201d}.", n + 1));
        } else {
            theme::message(ui, Tone::Info, "Not one of the game's levels: add it on the Levels side to put it in the game.");
        }
        if theme::icon_text(ui, icons::LIST_NUMBERS, "Open the Levels side").clicked() {
            self.pending = Some(Action::Side(Mode::Levels));
        }
    }

    fn walk_ui(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        let p = palette(ui);
        // Walking takes the keys unless the notes are being typed in. A focused button would
        // otherwise take them (egui moves focus with the arrows and clicks it with Space), and
        // clicking "Walk" focuses it.
        let typing = ctx.memory(|m| m.focused() == Some(egui::Id::new(NOTES)));
        if self.walking && !typing {
            ctx.memory_mut(|m| {
                if let Some(id) = m.focused() {
                    m.surrender_focus(id);
                }
            });
        }
        ui.horizontal(|ui| {
            if theme::toggle(ui, self.walking, icons::PERSON_SIMPLE_WALK, "Walk", "Walk round the map in the game's view: arrows or WASD, Space opens a door, Esc stops").clicked() {
                self.walking = !self.walking;
                if self.walking {
                    self.walker = Walker::start(&self.grid);
                }
            }
            if theme::toggle(ui, false, icons::ARROW_U_UP_LEFT, "Back to the start", "Put the walker back on the start").clicked() {
                self.walker = Walker::start(&self.grid);
            }
        });
        if self.walking && !typing && ctx.input(|i| i.key_pressed(egui::Key::Escape)) {
            self.walking = false;
        }
        if self.walking && !typing {
            let dt = ctx.input(|i| i.stable_dt).min(0.1);
            let key = |k: &[egui::Key]| ctx.input(|i| k.iter().any(|&k| i.key_down(k)));
            use egui::Key::*;
            if key(&[ArrowLeft, A]) {
                self.walker.a -= view::TURN * dt;
            }
            if key(&[ArrowRight, D]) {
                self.walker.a += view::TURN * dt;
            }
            let mut d = 0.0;
            if key(&[ArrowUp, W]) {
                d += view::WALK * dt;
            }
            if key(&[ArrowDown, S]) {
                d -= view::WALK * dt;
            }
            if d != 0.0 {
                self.walker.walk(&self.grid, &self.rules, d);
            }
            if ctx.input(|i| i.key_pressed(Space)) {
                self.walker.use_door(&self.grid);
            }
            ctx.request_repaint();
        }
        let px = self.walker.draw(&self.grid, &self.arts);
        let img = ColorImage::from_rgba_unmultiplied([view::W, view::H], &px);
        match &mut self.view {
            Some(t) => t.set(img, TextureOptions::NEAREST),
            None => self.view = Some(ctx.load_texture("view", img, TextureOptions::NEAREST)),
        }
        let t = self.view.as_ref().unwrap();
        let scale = (ui.available_width() / view::W as f32).floor().clamp(1.0, 3.0);
        let size = Vec2::new(view::W as f32, view::H as f32) * scale;
        let r = ui.add(egui::Image::new((t.id(), size)).sense(egui::Sense::click()));
        if r.clicked() {
            if !self.walking {
                self.walker = Walker::start(&self.grid);
            }
            self.walking = true;
            // take the keys from the notes too
            ctx.memory_mut(|m| m.surrender_focus(egui::Id::new(NOTES)));
        }
        if self.walking {
            ui.painter().rect_stroke(r.rect, 0.0, Stroke::new(2.0_f32, p.accent), StrokeKind::Outside);
        } else {
            ui.painter().rect_stroke(r.rect, 0.0, Stroke::new(1.0_f32, p.border), StrokeKind::Outside);
            // a pill at the bottom: what a click does
            let mut job = egui::text::LayoutJob::default();
            let fmt = |family| egui::TextFormat { font_id: FontId::new(size::BODY, family), color: Color32::WHITE, valign: egui::Align::Center, ..Default::default() };
            job.append(icons::PERSON_SIMPLE_WALK, 0.0, fmt(egui::FontFamily::Name(theme::ICONS.into())));
            job.append("Click to walk", 6.0, fmt(egui::FontFamily::Proportional));
            let g = ui.fonts(|f| f.layout_job(job));
            let pill = Rect::from_center_size(Pos2::new(r.rect.center().x, r.rect.bottom() - 22.0), g.size() + Vec2::new(22.0, 10.0));
            let alpha = if r.hovered() { 220 } else { 150 };
            ui.painter().rect_filled(pill, 13.0, Color32::from_black_alpha(alpha));
            ui.painter().galley(pill.center() - g.size() / 2.0, g, Color32::WHITE);
            if r.hovered() {
                ctx.set_cursor_icon(egui::CursorIcon::PointingHand);
            }
        }
        ui.label(RichText::new("Arrows or WASD walk and turn, Space opens a door, Esc stops. A preview, not the cart.").color(p.weak).size(size::SMALL + 1.0));
    }
}

/// The notes box's id: walking leaves the keys to it while it is typed in.
const NOTES: &str = "notes";

impl eframe::App for Editor {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        if let Some(job) = &self.job {
            match job.done.try_recv() {
                Ok((ok, text)) => {
                    let what = self.job.take().unwrap().what;
                    self.job_done(what, ok, text);
                }
                Err(std::sync::mpsc::TryRecvError::Disconnected) => {
                    self.job = None;
                    self.say(Tone::Error, "The tool stopped without a word.");
                }
                Err(_) => ctx.request_repaint_after(std::time::Duration::from_millis(100)),
            }
        }
        if self.stale {
            self.refresh(ctx);
        }
        if ctx.input(|i| i.viewport().close_requested()) && !self.quitting && self.unsaved_for(&Action::Quit).is_some() {
            ctx.send_viewport_cmd(egui::ViewportCommand::CancelClose);
            self.ask = Some(Action::Quit);
        }
        let hint = theme::take_hint(ctx);
        if self.ask.is_none() {
            self.keys(ctx);
        }
        let (doc, dirty) = self.document();
        let title = format!("{doc}{} - {APP}", if dirty { " *" } else { "" });
        if title != self.title {
            ctx.send_viewport_cmd(egui::ViewportCommand::Title(title.clone()));
            self.title = title;
        }

        self.top_bar(ctx);
        self.status_bar(ctx, hint);
        match self.mode {
            Mode::Map => self.map_ui(ctx),
            Mode::Art => self.art_ui(ctx),
            Mode::Levels => self.levels_ui(ctx),
        }
        self.windows(ctx);
        self.ask_ui(ctx);
        if let Some(a) = self.pending.take() {
            self.run(a, ctx);
        }
    }

    fn save(&mut self, storage: &mut dyn eframe::Storage) {
        storage.set_string("theme", self.theme.as_str().into());
    }
}

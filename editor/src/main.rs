//! Dark Keep's level creator: paint a 16x16 map with the game's art, see at once whether the
//! cart would take it (the same rules and messages as tools/tables.py) and whether a level
//! can be finished, walk round it in the game's view, and save it to maps/.
//!
//! Its Art side draws the game's art (art/*.txt): the walls, which can be shades (a pen each
//! side, no cart space), the door, the sprites, monsters and pickups. Saving one runs
//! tools/tables.py, so the cart's next build has it; "Build the cart" runs tools/build.py.
//!
//! `darkkeep-editor` opens the window; `darkkeep-editor --check FILE...` prints each map's
//! verdict, a line each (tools/editor_check.py compares them with tables.py's).

mod art;
mod artedit;
mod rules;
mod view;

use std::path::{Path, PathBuf};
use std::sync::mpsc::Receiver;

use eframe::egui::{self, Color32, ColorImage, Pos2, Rect, Sense, TextureHandle, TextureOptions, Vec2};

use art::{Art, PENS};
use rules::{Rules, SIZE};
use view::{Arts, Walker};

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

fn main() {
    let Some(root) = find_root() else {
        eprintln!("darkkeep-editor: run it in the raycaster's repo (no art/, maps/ and editor/rules.txt above here)");
        std::process::exit(2);
    };
    let rules = Rules::load(&root).unwrap_or_else(|e| {
        eprintln!("{e}");
        std::process::exit(2)
    });
    let args: Vec<String> = std::env::args().skip(1).collect();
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
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default().with_inner_size([1240.0, 760.0]).with_title("Dark Keep level creator"),
        ..Default::default()
    };
    let start = args.first().map(PathBuf::from);
    let result = eframe::run_native(
        "Dark Keep level creator",
        options,
        Box::new(move |cc| Ok(Box::new(Editor::new(cc, root, rules, arts, start)))),
    );
    if let Err(e) = result {
        eprintln!("darkkeep-editor: {e}");
        std::process::exit(1);
    }
}

/// A tool in the palette: the letter it paints and what it is.
struct Tool {
    ch: char,
    what: String,
}

/// What the window shows: the map, or the art.
#[derive(PartialEq, Clone, Copy)]
enum Mode {
    Map,
    Art,
}

/// A tool script running (tools/tables.py, tools/build.py): what it is, and its end: whether
/// it worked and what it printed.
struct Job {
    what: String,
    done: Receiver<(bool, String)>,
}

/// Run `python tools/<script>` in the repo, away from the window.
fn run_tool(root: &Path, script: &str) -> Receiver<(bool, String)> {
    let (tx, rx) = std::sync::mpsc::channel();
    let (root, script) = (root.to_path_buf(), format!("tools/{script}"));
    std::thread::spawn(move || {
        let mut result = (false, "no python: install Python 3, or put python on PATH".to_string());
        for python in ["python", "py", "python3"] {
            let mut cmd = std::process::Command::new(python);
            cmd.arg(&script).current_dir(&root);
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

/// The palette's tools: floor, the walls (by file), the door, the exit, the starts, things.
fn make_tools(root: &Path, rules: &Rules, arts: &Arts) -> Vec<Tool> {
    let mut tools = vec![Tool { ch: '.', what: "floor".into() }];
    for n in 1..=rules.walls {
        let ch = if n == 1 { '#' } else { char::from_digit(n, 10).unwrap() };
        let mut what = Art::describe(&root.join(format!("art/wall{n}.txt")));
        if arts.walls.get(n as usize - 1).is_some_and(|a| a.shade.is_some()) {
            what += " (a shade)";
        }
        tools.push(Tool { ch, what });
    }
    tools.push(Tool { ch: 'D', what: "door".into() });
    tools.push(Tool { ch: 'L', what: "locked door (needs a key)".into() });
    tools.push(Tool { ch: 'X', what: "the exit (a wall: A ends the level)".into() });
    for (ch, w) in [('^', "start, facing north"), ('>', "start, facing east"), ('v', "start, facing south"), ('<', "start, facing west")] {
        tools.push(Tool { ch, what: w.into() });
    }
    for (i, ch) in rules.sprites.chars().enumerate() {
        tools.push(Tool { ch, what: Art::describe(&root.join(format!("art/sprite{}.txt", i + 1))) + " (solid)" });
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
        tools.push(Tool { ch, what });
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
    message: String,
    hover: Option<usize>,
    mode: Mode,
    art: artedit::ArtEdit,
    job: Option<Job>,
    /// The palette's pictures are out of date: the art changed.
    stale: bool,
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

impl Editor {
    fn new(cc: &eframe::CreationContext, root: PathBuf, rules: Rules, arts: Arts, start: Option<PathBuf>) -> Editor {
        let tools = make_tools(&root, &rules, &arts);
        let grid = blank();
        let mut ed = Editor {
            art: artedit::ArtEdit::new(&root),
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
            message: String::new(),
            hover: None,
        };
        ed.saved = ed.text();
        ed.refresh(&cc.egui_ctx);
        if let Some(p) = start {
            ed.open(&p);
        }
        ed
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
    fn start_job(&mut self, what: &str, script: &str) {
        if self.job.is_some() {
            self.message = "Wait: a tool is still running.".into();
            return;
        }
        self.message = format!("{what}...");
        self.job = Some(Job { what: what.into(), done: run_tool(&self.root, script) });
    }

    /// A finished tool script: say how it went, and read the rules and the art again (they
    /// may have changed: a new wall, say), keeping any art being drawn.
    fn job_done(&mut self, what: String, ok: bool, text: String) {
        let last = text.lines().last().unwrap_or("").to_string();
        self.message = if ok {
            format!("{what}: done. {last}")
        } else {
            format!("{what} failed: {}", if text.is_empty() { "no output".into() } else { text.replace('\n', " | ") })
        };
        if !ok {
            return;
        }
        match Rules::load(&self.root).and_then(|r| Arts::load(&self.root, &r).map(|a| (r, a))) {
            Ok((rules, arts)) => {
                self.rules = rules;
                self.arts = arts;
                self.art.show_in(&mut self.arts);
                self.tools = make_tools(&self.root, &self.rules, &self.arts);
                self.stale = true;
            }
            Err(e) => self.message = e,
        }
    }

    fn name(&self) -> String {
        self.path.as_ref().and_then(|p| p.file_name()).map(|n| n.to_string_lossy().into_owned()).unwrap_or("new.txt".into())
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
                self.message = format!("{}: {e}", path.display());
                return;
            }
        };
        let rows = rules::map_rows(&text);
        if rows.len() != SIZE || rows.iter().any(|r| r.chars().count() != SIZE) {
            self.message = format!("{}: not 16 rows of 16 cells", path.display());
            return;
        }
        self.grid = rows.iter().flat_map(|r| r.chars()).collect();
        self.notes = text.lines().filter(|l| l.starts_with(';')).collect::<Vec<_>>().join("\n");
        self.path = Some(path.to_path_buf());
        self.saved = self.text();
        self.undo.clear();
        self.redo.clear();
        self.walker = Walker::start(&self.grid);
        self.message = format!("Opened {}", path.display());
    }

    fn save(&mut self, path: PathBuf) {
        let text = self.text();
        match std::fs::write(&path, &text) {
            Ok(()) => {
                self.message = format!("Saved {}", path.display());
                self.path = Some(path);
                self.saved = text;
            }
            Err(e) => self.message = format!("{}: {e}", path.display()),
        }
    }

    fn save_as(&mut self) {
        let dialog = rfd::FileDialog::new()
            .set_directory(self.root.join("maps"))
            .set_file_name(self.name())
            .add_filter("map", &["txt"]);
        if let Some(p) = dialog.save_file() {
            self.save(p);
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

    /// One cell's picture in `rect`: its art, or floor with its letter.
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
                    painter.text(rect.center(), egui::Align2::CENTER_CENTER, "L", egui::FontId::monospace(rect.height() * 0.6), Color32::from_rgb(255, 210, 0));
                }
            }
            None => {
                painter.rect_filled(rect, 0.0, floor);
                if let Some(&(_, a)) = rules::STARTS.iter().find(|st| st.0 == ch) {
                    // the start: an arrow the way it faces
                    let t = a as f32 / 256.0 * std::f32::consts::TAU;
                    let (c, r) = (rect.center(), rect.height() * 0.38);
                    let at = |da: f32, k: f32| c + Vec2::new((t + da).cos(), (t + da).sin()) * r * k;
                    painter.add(egui::Shape::convex_polygon(vec![at(0.0, 1.0), at(2.4, 0.9), at(-2.4, 0.9)], Color32::WHITE, egui::Stroke::NONE));
                } else if ch != '.' {
                    painter.text(rect.center(), egui::Align2::CENTER_CENTER, ch.to_string(), egui::FontId::proportional(rect.height() * 0.6), Color32::RED);
                }
            }
        }
    }

    fn palette(&mut self, ui: &mut egui::Ui) {
        ui.heading("Paint");
        ui.label("Left button paints, right button clears to floor.");
        egui::ScrollArea::vertical().show(ui, |ui| {
            let mut pick = None;
            for t in &self.tools {
                ui.horizontal(|ui| {
                    let (rect, resp) = ui.allocate_exact_size(Vec2::splat(24.0), Sense::click());
                    self.paint_cell(ui.painter(), rect, t.ch);
                    if self.tool == t.ch {
                        ui.painter().rect_stroke(rect.expand(1.0), 0.0, egui::Stroke::new(2.0_f32, Color32::YELLOW), egui::StrokeKind::Outside);
                    }
                    let label = ui.selectable_label(self.tool == t.ch, format!("{}  {}", t.ch, t.what));
                    if resp.clicked() || label.clicked() {
                        pick = Some(t.ch);
                    }
                });
            }
            if let Some(ch) = pick {
                self.tool = ch;
            }
        });
    }

    fn grid_ui(&mut self, ui: &mut egui::Ui) {
        let side = (ui.available_height() - 8.0).min(ui.available_width() - 8.0).clamp(256.0, 560.0);
        let (resp, painter) = ui.allocate_painter(Vec2::splat(side), Sense::click_and_drag());
        let cell = side / SIZE as f32;
        let origin = resp.rect.min;
        let at = |p: Pos2| {
            let (x, y) = (((p.x - origin.x) / cell) as i32, ((p.y - origin.y) / cell) as i32);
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
        let line = egui::Stroke::new(1.0_f32, Color32::from_black_alpha(90));
        for k in 0..=SIZE {
            let o = k as f32 * cell;
            painter.line_segment([origin + Vec2::new(o, 0.0), origin + Vec2::new(o, side)], line);
            painter.line_segment([origin + Vec2::new(0.0, o), origin + Vec2::new(side, o)], line);
        }
        if let Some(i) = self.hover {
            let min = origin + Vec2::new((i % SIZE) as f32 * cell, (i / SIZE) as f32 * cell);
            painter.rect_stroke(Rect::from_min_size(min, Vec2::splat(cell)), 0.0, egui::Stroke::new(2.0_f32, Color32::YELLOW), egui::StrokeKind::Inside);
        }
        if self.walking {
            // the walker, a dot with a line the way it faces
            let p = origin + Vec2::new(self.walker.x, self.walker.y) * cell;
            let d = Vec2::new(self.walker.a.cos(), self.walker.a.sin()) * cell * 0.8;
            painter.line_segment([p, p + d], egui::Stroke::new(2.0_f32, Color32::RED));
            painter.circle_filled(p, cell * 0.2, Color32::RED);
        }
    }

    fn checks(&self, ui: &mut egui::Ui) {
        let text = self.text();
        let name = self.name();
        let parsed = rules::parse_map(&name, &text, &self.rules);
        let good = Color32::from_rgb(90, 170, 90);
        match &parsed {
            Err(e) => {
                ui.colored_label(Color32::from_rgb(230, 80, 60), format!("The cart won't take it: {e}"));
            }
            Ok(m) => {
                ui.colored_label(good, "The cart takes it.");
                ui.label(format!("Monsters: {} of {}.  Things: {} of {}.  Doors: {} of {}.", m.monsters, self.rules.max_monsters, m.things, self.rules.max_things, m.doors, self.rules.max_doors));
                let verdict = rules::verdict(&name, &text, &self.rules);
                if verdict != "ok" {
                    ui.colored_label(Color32::from_rgb(220, 170, 40), format!("Not a level yet: {verdict}"));
                } else {
                    let warnings = rules::reach(&self.grid, &self.rules);
                    if warnings.is_empty() {
                        ui.colored_label(good, "A level: the exit can be reached from the start.");
                    }
                    for w in warnings {
                        ui.colored_label(Color32::from_rgb(220, 170, 40), w);
                    }
                }
            }
        }
        let stem = name.trim_end_matches(".txt");
        if let Some((_, tune, title)) = self.rules.levels.iter().find(|l| l.0 == stem) {
            ui.label(format!("In the game as \"{title}\", to the tune \"{tune}\"."));
        } else {
            ui.label("Not one of the game's levels: add it to LEVELS in tools/tables.py to play it.");
        }
    }

    fn walk_ui(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        // Walking takes the keys unless the notes are being typed in. A focused button would
        // otherwise take them (egui moves focus with the arrows and clicks it with Space), and
        // clicking "Walk round it" focuses it.
        let typing = ctx.memory(|m| m.focused() == Some(egui::Id::new(NOTES)));
        if self.walking && !typing {
            ctx.memory_mut(|m| {
                if let Some(id) = m.focused() {
                    m.surrender_focus(id);
                }
            });
        }
        ui.horizontal(|ui| {
            if ui.selectable_label(self.walking, "Walk round it").clicked() {
                self.walking = !self.walking;
                if self.walking {
                    self.walker = Walker::start(&self.grid);
                }
            }
            if ui.button("Back to the start").clicked() {
                self.walker = Walker::start(&self.grid);
            }
        });
        ui.label("Click the view to walk: arrows or WASD walk and turn, Space opens a door, Esc stops. (A preview, not the cart.)");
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
        let scale = ((ui.available_width() / view::W as f32).floor()).clamp(1.0, 2.0);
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
            ui.painter().rect_stroke(r.rect, 0.0, egui::Stroke::new(2.0_f32, Color32::RED), egui::StrokeKind::Outside);
        } else if r.hovered() {
            ctx.set_cursor_icon(egui::CursorIcon::PointingHand);
        }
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
                    self.message = "The tool stopped without a word.".into();
                }
                Err(_) => ctx.request_repaint_after(std::time::Duration::from_millis(100)),
            }
        }
        if self.stale {
            self.refresh(ctx);
        }
        egui::TopBottomPanel::top("mode").show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui.selectable_value(&mut self.mode, Mode::Map, "Map");
                ui.selectable_value(&mut self.mode, Mode::Art, "Art");
                ui.separator();
                let busy = self.job.is_some();
                if ui
                    .add_enabled(!busy, egui::Button::new("Build the cart"))
                    .on_hover_text("tools/build.py: the tables, the strips and out/raycaster.tgc, from the art and maps as saved")
                    .clicked()
                {
                    self.start_job("Building the cart", "build.py");
                }
                if busy {
                    ui.spinner();
                }
            });
        });
        if self.mode == Mode::Art {
            self.art_ui(ctx);
            return;
        }
        let ctrl = |k| ctx.input_mut(|i| i.consume_key(egui::Modifiers::COMMAND, k));
        if ctrl(egui::Key::Z) {
            if let Some(g) = self.undo.pop() {
                self.redo.push(std::mem::replace(&mut self.grid, g));
            }
        }
        if ctrl(egui::Key::Y) {
            if let Some(g) = self.redo.pop() {
                self.undo.push(std::mem::replace(&mut self.grid, g));
            }
        }
        if ctrl(egui::Key::S) {
            match self.path.clone() {
                Some(p) => self.save(p),
                None => self.save_as(),
            }
        }
        let changed = self.text() != self.saved;
        let title = format!("{}{} - Dark Keep level creator", self.name(), if changed { " *" } else { "" });
        ctx.send_viewport_cmd(egui::ViewportCommand::Title(title));

        egui::TopBottomPanel::top("files").show(ctx, |ui| {
            ui.horizontal(|ui| {
                if ui.button("New").clicked() {
                    self.undo.push(self.grid.clone());
                    self.grid = blank();
                    self.notes = "; A new map.".into();
                    self.path = None;
                    self.walker = Walker::start(&self.grid);
                    self.message = "A new map: walls round the edge, a start and an exit.".into();
                }
                if ui.button("Open...").clicked() {
                    let dialog = rfd::FileDialog::new().set_directory(self.root.join("maps")).add_filter("map", &["txt"]);
                    if let Some(p) = dialog.pick_file() {
                        self.open(&p);
                    }
                }
                let mut maps: Vec<PathBuf> = std::fs::read_dir(self.root.join("maps"))
                    .map(|d| d.flatten().map(|e| e.path()).filter(|p| p.extension().is_some_and(|e| e == "txt")).collect())
                    .unwrap_or_default();
                maps.sort();
                egui::ComboBox::from_id_salt("maps").selected_text("maps/").show_ui(ui, |ui| {
                    for p in maps {
                        let n = p.file_name().unwrap().to_string_lossy().into_owned();
                        if ui.selectable_label(false, n).clicked() {
                            self.open(&p);
                        }
                    }
                });
                if ui.button("Save").clicked() {
                    match self.path.clone() {
                        Some(p) => self.save(p),
                        None => self.save_as(),
                    }
                }
                if ui.button("Save as...").clicked() {
                    self.save_as();
                }
                ui.separator();
                if ui.add_enabled(!self.undo.is_empty(), egui::Button::new("Undo")).clicked() {
                    let g = self.undo.pop().unwrap();
                    self.redo.push(std::mem::replace(&mut self.grid, g));
                }
                if ui.add_enabled(!self.redo.is_empty(), egui::Button::new("Redo")).clicked() {
                    let g = self.redo.pop().unwrap();
                    self.undo.push(std::mem::replace(&mut self.grid, g));
                }
                ui.separator();
                ui.label(&self.message);
            });
        });
        egui::SidePanel::left("palette").default_width(250.0).show(ctx, |ui| self.palette(ui));
        egui::SidePanel::right("walk").default_width(420.0).show(ctx, |ui| {
            self.walk_ui(ui, ctx);
            ui.separator();
            self.checks(ui);
            ui.separator();
            ui.label("Notes (the map file's comment lines):");
            ui.add(egui::TextEdit::multiline(&mut self.notes).id(egui::Id::new(NOTES)).desired_rows(5).desired_width(f32::INFINITY));
        });
        egui::CentralPanel::default().show(ctx, |ui| {
            self.grid_ui(ui);
            let hover = self.hover.map(|i| {
                let ch = self.grid[i];
                let what = self.tools.iter().find(|t| t.ch == ch).map(|t| t.what.clone()).unwrap_or(format!("'{ch}'"));
                format!("x {}, y {} (row {} of the file): {what}", i % SIZE, i / SIZE, i / SIZE + 1)
            });
            ui.label(hover.unwrap_or_default());
        });
    }
}

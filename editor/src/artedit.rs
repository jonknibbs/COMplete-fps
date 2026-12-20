//! The Art side: draw the game's art (art/*.txt, but the font) a texel at a time, see it as
//! the view shows it (a wall's light and dark sides, a sprite over the ceiling and floor), and
//! save it. Saving runs tools/tables.py, which remakes the strips, the tables and
//! editor/rules.txt from it, so the cart's next build has it. A wall (but wall1, the title's
//! brick) can be a shade instead: a pen on each side, with no strips of its own.
//!
//! What is drawn shows at once in the map and the walk-through, saved or not.

use std::path::Path;

use eframe::egui::{self, Color32, Pos2, Rect, Sense, Vec2};

use crate::art::{Art, CHARS, PENS, TEX_H, TEX_W};
use crate::view::Arts;
use crate::Editor;

/// The art being drawn: which file, as drawn and as saved, the pen, and its undo.
pub struct ArtEdit {
    /// art/*.txt but the font, by name (the file's stem): walls first, then the door's, the
    /// things'.
    pub list: Vec<String>,
    pub name: String,
    pub art: Art,
    saved: Art,
    pen: u8,
    undo: Vec<Art>,
    redo: Vec<Art>,
    /// A wall's picture while it is a shade, to go back to.
    picture: Option<Vec<Vec<u8>>>,
    notes: String,
    /// The button is down and this stroke has its undo step.
    stroke: bool,
}

/// Where art `name` comes in the list.
fn order(name: &str) -> (u8, u32, String) {
    let num = |p: &str| name.strip_prefix(p).and_then(|n| n.parse().ok());
    let (group, n) = match name {
        _ if num("wall").is_some() => (0, num("wall").unwrap()),
        "door" => (1, 0),
        "frame" => (1, 1),
        "exit" => (1, 2),
        _ if name.starts_with("sprite") => (2, 0),
        _ if name.starts_with("monster") => (3, 0),
        _ if name.starts_with("brute") => (4, 0),
        "health" | "ammo" | "key" => (5, 0),
        _ if name.starts_with("gun") => (7, 0),
        "icon" => (8, 0),
        _ => (6, 0),
    };
    (group, n, name.to_string())
}

/// A wall's or door's texture: the cart darkens it through a pen map that keeps pen 0, so it
/// has none.
pub fn no_pen_0(name: &str) -> bool {
    name.starts_with("wall") || matches!(name, "door" | "frame" | "exit")
}

/// A wall that can be a shade: wall2 to wall9 (wall1 is the title's brick).
pub fn can_shade(name: &str) -> bool {
    name.strip_prefix("wall").and_then(|n| n.parse::<u32>().ok()).is_some_and(|n| n >= 2)
}

/// The walls' files: how many (wall1.txt .. up to the first missing).
fn wall_count(list: &[String]) -> u32 {
    (1..=9).take_while(|n| list.iter().any(|a| *a == format!("wall{n}"))).count() as u32
}

fn list(root: &Path) -> Vec<String> {
    let mut out: Vec<String> = std::fs::read_dir(root.join("art"))
        .map(|d| {
            d.flatten()
                .map(|e| e.path())
                .filter(|p| p.extension().is_some_and(|e| e == "txt"))
                .filter_map(|p| p.file_stem().map(|s| s.to_string_lossy().into_owned()))
                .filter(|n| n != "font")
                .collect()
        })
        .unwrap_or_default();
    out.sort_by_key(|n| order(n));
    out
}

fn color(p: u8) -> Color32 {
    let [r, g, b] = PENS[p as usize];
    Color32::from_rgb(r, g, b)
}

/// Draw `art` texel by texel from `min`, `cell` pixels a texel, each pen through `map`
/// (None: left out, see-through).
fn paint(painter: &egui::Painter, min: Pos2, cell: Vec2, art: &Art, map: impl Fn(u8) -> Option<u8>) {
    for (y, row) in art.rows.iter().enumerate() {
        for (x, &p) in row.iter().enumerate() {
            if let Some(q) = map(p) {
                let r = Rect::from_min_size(min + Vec2::new(x as f32 * cell.x, y as f32 * cell.y), cell);
                painter.rect_filled(r, 0.0, color(q));
            }
        }
    }
}

impl ArtEdit {
    pub fn new(root: &Path) -> ArtEdit {
        let list = list(root);
        let art = Art::load(&root.join("art/wall1.txt")).unwrap_or(Art { rows: vec![vec![1; TEX_W]; TEX_H], shade: None, notes: vec![] });
        let notes = art.notes.join("\n");
        ArtEdit { list, name: "wall1".into(), saved: art.clone(), art, pen: 2, undo: vec![], redo: vec![], picture: None, notes, stroke: false }
    }

    pub fn dirty(&self) -> bool {
        self.art != self.saved
    }

    fn path(&self, root: &Path) -> std::path::PathBuf {
        root.join("art").join(format!("{}.txt", self.name))
    }

    /// Open art/<name>.txt to draw.
    fn open(&mut self, root: &Path, name: &str) -> Result<(), String> {
        let art = Art::load(&root.join("art").join(format!("{name}.txt")))?;
        self.name = name.into();
        self.notes = art.notes.join("\n");
        self.saved = art.clone();
        self.art = art;
        self.undo.clear();
        self.redo.clear();
        self.picture = None;
        if no_pen_0(name) && self.pen == 0 {
            self.pen = 1;
        }
        Ok(())
    }

    /// Put the art as drawn into the map's and the walk-through's, when they show it.
    pub fn show_in(&self, arts: &mut Arts) {
        if let Some(a) = arts.named(&self.name) {
            *a = self.art.clone();
        }
    }

    fn keep(&mut self) {
        self.undo.push(self.art.clone());
        self.redo.clear();
        if self.undo.len() > 200 {
            self.undo.remove(0);
        }
    }

    fn undo(&mut self) {
        if let Some(a) = self.undo.pop() {
            self.redo.push(std::mem::replace(&mut self.art, a));
        }
    }

    fn redo(&mut self) {
        if let Some(a) = self.redo.pop() {
            self.undo.push(std::mem::replace(&mut self.art, a));
        }
    }

    /// Make the wall a shade (light, dark), or a picture again (None).
    fn set_shade(&mut self, shade: Option<(u8, u8)>, brick: &Art) {
        if shade == self.art.shade {
            return;
        }
        self.keep();
        match shade {
            Some((l, _)) => {
                if self.art.shade.is_none() {
                    self.picture = Some(self.art.rows.clone());
                }
                self.art.rows = vec![vec![l; TEX_W]; TEX_H];
            }
            None => {
                let saved = (self.saved.shade.is_none()).then(|| self.saved.rows.clone());
                self.art.rows = self.picture.take().or(saved).unwrap_or_else(|| brick.rows.clone());
            }
        }
        self.art.shade = shade;
    }
}

impl Editor {
    pub(crate) fn art_ui(&mut self, ctx: &egui::Context) {
        let before = self.art.art.clone();
        let title = format!("art/{}.txt{} - Dark Keep level creator", self.art.name, if self.art.dirty() { " *" } else { "" });
        ctx.send_viewport_cmd(egui::ViewportCommand::Title(title));
        let typing = ctx.memory(|m| m.focused() == Some(egui::Id::new("art notes")));
        let ctrl = |k| ctx.input_mut(|i| i.consume_key(egui::Modifiers::COMMAND, k));
        if !typing && ctrl(egui::Key::Z) {
            self.art.undo();
        }
        if !typing && ctrl(egui::Key::Y) {
            self.art.redo();
        }
        if ctrl(egui::Key::S) {
            self.save_art();
        }
        egui::TopBottomPanel::top("art files").show(ctx, |ui| {
            ui.horizontal(|ui| {
                let busy = self.job.is_some();
                if ui.add_enabled(!busy, egui::Button::new("Save")).on_hover_text("Save the art, then remake the cart's tables and strips from it (tools/tables.py)").clicked() {
                    self.save_art();
                }
                if ui.add_enabled(self.art.dirty(), egui::Button::new("Revert")).clicked() {
                    self.art.keep();
                    self.art.art = self.art.saved.clone();
                    self.art.picture = None;
                    self.art.notes = self.art.art.notes.join("\n");
                }
                ui.separator();
                if ui.add_enabled(!self.art.undo.is_empty(), egui::Button::new("Undo")).clicked() {
                    self.art.undo();
                }
                if ui.add_enabled(!self.art.redo.is_empty(), egui::Button::new("Redo")).clicked() {
                    self.art.redo();
                }
                ui.separator();
                ui.label(&self.message);
            });
        });
        egui::SidePanel::left("art list").default_width(200.0).show(ctx, |ui| self.art_list(ui));
        egui::SidePanel::right("art preview").default_width(330.0).show(ctx, |ui| self.art_preview(ui));
        egui::CentralPanel::default().show(ctx, |ui| self.art_canvas(ui));
        if self.art.art != before {
            self.art.show_in(&mut self.arts);
            self.stale = true;
        }
    }

    fn save_art(&mut self) {
        let a = &self.art.art;
        if no_pen_0(&self.art.name) && a.shade.is_none() && a.rows.iter().flatten().any(|&p| p == 0) {
            self.message = "Not saved: a wall's or door's texture can't use pen 0 ('.'): the dark side can't darken it.".into();
            return;
        }
        let path = self.art.path(&self.root);
        if let Err(e) = std::fs::write(&path, a.text()) {
            self.message = format!("{}: {e}", path.display());
            return;
        }
        self.art.saved = self.art.art.clone();
        self.start_job(&format!("Saved art/{}.txt; remaking the cart's tables and strips", self.art.name), "tables.py");
    }

    fn art_list(&mut self, ui: &mut egui::Ui) {
        ui.heading("Art");
        let walls = wall_count(&self.art.list);
        let can_add = walls < 9 && self.job.is_none();
        if ui
            .add_enabled(can_add, egui::Button::new("New wall"))
            .on_hover_text("Add art/wall<n>.txt, a shade to start with: it costs the cart nothing. Then paint it into maps as its digit.")
            .clicked()
        {
            self.new_wall(walls + 1);
        }
        ui.separator();
        let mut pick = None;
        egui::ScrollArea::vertical().show(ui, |ui| {
            for name in &self.art.list {
                ui.horizontal(|ui| {
                    let (rect, resp) = ui.allocate_exact_size(Vec2::new(16.0, 24.0), Sense::click());
                    // the thumbnail: the art as drawn, if it is this one
                    let art = if *name == self.art.name { Some(self.art.art.clone()) } else { self.arts.named(name).map(|a| a.clone()) };
                    if let Some(a) = art {
                        let cell = Vec2::new(rect.width() / a.w() as f32, rect.height() / a.h() as f32);
                        ui.painter().rect_filled(rect, 0.0, color(0));
                        paint(ui.painter(), rect.min, cell, &a, Some);
                    }
                    let mut label = name.clone();
                    if *name == self.art.name && self.art.dirty() {
                        label += " *";
                    }
                    if resp.clicked() || ui.selectable_label(*name == self.art.name, label).clicked() {
                        pick = Some(name.clone());
                    }
                });
            }
        });
        if let Some(name) = pick.filter(|n| *n != self.art.name) {
            if self.art.dirty() {
                self.message = format!("art/{}.txt has changes: save or revert them first.", self.art.name);
            } else if let Err(e) = self.art.open(&self.root, &name) {
                self.message = e;
            }
        }
    }

    /// Add art/wall<n>.txt, a shade, and remake the rules so maps can use it.
    fn new_wall(&mut self, n: u32) {
        if self.art.dirty() {
            self.message = format!("art/{}.txt has changes: save or revert them first.", self.art.name);
            return;
        }
        let path = self.root.join(format!("art/wall{n}.txt"));
        let text = format!("; Wall type {n}: a new wall, a shade (no strips of its own: one pen on each side).\nshade + #\n");
        if let Err(e) = std::fs::write(&path, text) {
            self.message = format!("{}: {e}", path.display());
            return;
        }
        self.art.list = list(&self.root);
        if let Err(e) = self.art.open(&self.root, &format!("wall{n}")) {
            self.message = e;
            return;
        }
        self.start_job(&format!("Added art/wall{n}.txt ('{n}' in maps); remaking the cart's rules"), "tables.py");
    }

    /// The pen swatches: a row of 0-3, `allowed` ones clickable. Returns the one clicked.
    fn swatches(ui: &mut egui::Ui, now: u8, allowed: impl Fn(u8) -> bool) -> Option<u8> {
        let mut out = None;
        ui.horizontal(|ui| {
            for p in 0..4u8 {
                let ok = allowed(p);
                let (rect, resp) = ui.allocate_exact_size(Vec2::splat(28.0), if ok { Sense::click() } else { Sense::hover() });
                ui.painter().rect_filled(rect, 2.0, color(p));
                let stroke = if p == now { egui::Stroke::new(3.0_f32, Color32::YELLOW) } else { egui::Stroke::new(1.0_f32, Color32::GRAY) };
                ui.painter().rect_stroke(rect, 2.0, stroke, egui::StrokeKind::Inside);
                let label = format!("{}", CHARS[p as usize]);
                let ink = if p >= 2 { Color32::WHITE } else { Color32::BLACK };
                ui.painter().text(rect.center(), egui::Align2::CENTER_CENTER, label, egui::FontId::monospace(14.0), ink);
                if !ok {
                    ui.painter().line_segment([rect.left_bottom(), rect.right_top()], egui::Stroke::new(2.0_f32, Color32::RED));
                }
                let resp = resp.on_hover_text(match (p, ok) {
                    (_, false) => "Not in a wall's or door's texture: the dark side keeps pen 0 as it is".to_string(),
                    (0, _) => "pen 0 '.': the lightest (the ceiling's; see-through in a sprite)".to_string(),
                    (1, _) => "pen 1 '-' (the floor's)".to_string(),
                    (2, _) => "pen 2 '+'".to_string(),
                    _ => "pen 3 '#': the darkest".to_string(),
                });
                if resp.clicked() {
                    out = Some(p);
                }
            }
        });
        out
    }

    fn art_canvas(&mut self, ui: &mut egui::Ui) {
        let name = self.art.name.clone();
        let (w, h) = (self.art.art.w(), self.art.art.h());
        ui.horizontal(|ui| {
            ui.heading(format!("art/{name}.txt"));
            ui.label(format!("{w} x {h}"));
        });
        if can_shade(&name) {
            ui.horizontal(|ui| {
                let shade = self.art.art.shade;
                if ui.selectable_label(shade.is_none(), "Texture").on_hover_text("A picture: 4 image banks (64 KiB) of strips in the cart").clicked() {
                    let brick = self.arts.walls[0].clone();
                    self.art.set_shade(None, &brick);
                }
                if ui.selectable_label(shade.is_some(), "Shade").on_hover_text("One pen on each side: no strips, 4 bytes of the cart").clicked() && shade.is_none() {
                    let brick = self.arts.walls[0].clone();
                    self.art.set_shade(Some((2, 3)), &brick);
                }
            });
        }
        if let Some((l, d)) = self.art.art.shade {
            ui.label("A shade: a plain wall, one pen on its light side (east and west faces), one on its dark side (north and south). It has no strips of its own, so it takes no space in the cart.");
            ui.label("Light side:");
            let brick = self.arts.walls[0].clone();
            if let Some(p) = Self::swatches(ui, l, |_| true) {
                self.art.set_shade(Some((p, d)), &brick);
            }
            ui.label("Dark side:");
            if let Some(p) = Self::swatches(ui, d, |_| true) {
                self.art.set_shade(Some((l, p)), &brick);
            }
            let (l, d) = self.art.art.shade.unwrap();
            if l <= 1 || d <= 1 {
                ui.colored_label(Color32::from_rgb(220, 170, 40), "Pen 0 is the ceiling's and pen 1 the floor's: a side of either loses its edge against them.");
            }
            return;
        }
        let no0 = no_pen_0(&name);
        ui.horizontal(|ui| {
            ui.label("Pen:");
            if let Some(p) = Self::swatches(ui, self.art.pen, |p| !(no0 && p == 0)) {
                self.art.pen = p;
            }
        });
        ui.label(if no0 {
            "Left button draws, right button picks up a pen. Drawn as its light side; the dark side is each pen one darker."
        } else {
            "Left button draws, right button picks up a pen. Pen 0 ('.') is see-through."
        });
        let room = ui.available_size() - Vec2::splat(8.0);
        let cell = (room.x / w as f32).min(room.y / h as f32).clamp(3.0, 36.0);
        let (resp, painter) = ui.allocate_painter(Vec2::new(cell * w as f32, cell * h as f32), Sense::click_and_drag());
        let origin = resp.rect.min;
        let at = |p: Pos2| {
            let (x, y) = (((p.x - origin.x) / cell).floor() as i32, ((p.y - origin.y) / cell).floor() as i32);
            ((0..w as i32).contains(&x) && (0..h as i32).contains(&y)).then_some((x as usize, y as usize))
        };
        let (primary, secondary) = ui.input(|i| (i.pointer.primary_down(), i.pointer.secondary_down()));
        if !primary {
            self.art.stroke = false;
        }
        if let Some((x, y)) = resp.interact_pointer_pos().and_then(at) {
            if secondary || resp.secondary_clicked() {
                let p = self.art.art.rows[y][x];
                if !(no0 && p == 0) {
                    self.art.pen = p;
                }
            } else if (primary || resp.clicked()) && self.art.art.rows[y][x] != self.art.pen {
                if !self.art.stroke {
                    self.art.keep(); // a stroke, one undo step
                    self.art.stroke = primary;
                }
                self.art.art.rows[y][x] = self.art.pen;
            }
        }
        paint(&painter, origin, Vec2::splat(cell), &self.art.art, Some);
        if !no0 {
            // see-through: a dot in each pen 0 texel
            for (y, row) in self.art.art.rows.iter().enumerate() {
                for (x, &p) in row.iter().enumerate() {
                    if p == 0 {
                        let c = origin + Vec2::new((x as f32 + 0.5) * cell, (y as f32 + 0.5) * cell);
                        painter.circle_filled(c, (cell * 0.08).max(1.0), Color32::from_gray(170));
                    }
                }
            }
        }
        if cell >= 6.0 {
            let line = egui::Stroke::new(1.0_f32, Color32::from_black_alpha(40));
            for x in 0..=w {
                let o = origin.x + x as f32 * cell;
                painter.line_segment([Pos2::new(o, origin.y), Pos2::new(o, origin.y + h as f32 * cell)], line);
            }
            for y in 0..=h {
                let o = origin.y + y as f32 * cell;
                painter.line_segment([Pos2::new(origin.x, o), Pos2::new(origin.x + w as f32 * cell, o)], line);
            }
        }
        if let Some((x, y)) = resp.hover_pos().and_then(at) {
            let r = Rect::from_min_size(origin + Vec2::new(x as f32 * cell, y as f32 * cell), Vec2::splat(cell));
            painter.rect_stroke(r, 0.0, egui::Stroke::new(2.0_f32, Color32::YELLOW), egui::StrokeKind::Inside);
        }
    }

    fn art_preview(&mut self, ui: &mut egui::Ui) {
        let name = self.art.name.clone();
        let a = self.art.art.clone();
        ui.heading("As the game shows it");
        let wall = no_pen_0(&name);
        if wall {
            // two faces side by side, each two texels wide, three tiles across
            for (dark, what) in [(false, "Light side: east and west faces"), (true, "Dark side: north and south faces")] {
                ui.label(what);
                let cell = Vec2::new(4.0, 4.0);
                let size = Vec2::new(a.w() as f32 * cell.x * 3.0, a.h() as f32 * cell.y);
                let (rect, _) = ui.allocate_exact_size(size, Sense::hover());
                for k in 0..3 {
                    let min = rect.min + Vec2::new(k as f32 * a.w() as f32 * cell.x, 0.0);
                    paint(ui.painter(), min, cell, &a, |p| Some(if dark { a.dark(p) } else { p }));
                }
            }
            if a.shade.is_none() && a.rows.iter().flatten().any(|&p| p == 0) {
                ui.colored_label(Color32::from_rgb(230, 80, 60), "Pen 0 ('.') can't be in a wall's or door's texture.");
            }
        } else {
            let gun = name.starts_with("gun");
            ui.label(if gun { "Over the view, through the gun's pens: '-' shows white." } else { "Over the ceiling and floor: pen 0 see-through." });
            let scale = (300.0 / a.w().max(a.h()) as f32).floor().clamp(1.0, 6.0);
            let cell = Vec2::splat(scale);
            let size = Vec2::new(a.w() as f32 * scale + 16.0, a.h() as f32 * scale + 16.0);
            let (rect, _) = ui.allocate_exact_size(size, Sense::hover());
            let mid = rect.center().y;
            ui.painter().rect_filled(Rect::from_min_max(rect.min, Pos2::new(rect.max.x, mid)), 0.0, color(0));
            ui.painter().rect_filled(Rect::from_min_max(Pos2::new(rect.min.x, mid), rect.max), 0.0, color(1));
            // the gun through PEN_GUN: pen 1 white (pen 0), pen 0 see-through
            paint(ui.painter(), rect.min + Vec2::splat(8.0), cell, &a, |p| match (p, gun) {
                (0, _) => None,
                (1, true) => Some(0),
                _ => Some(p),
            });
        }
        ui.separator();
        ui.label("Notes (the file's comment lines; the first says what it is):");
        let resp = ui.add(egui::TextEdit::multiline(&mut self.art.notes).id(egui::Id::new("art notes")).desired_rows(4).desired_width(f32::INFINITY));
        if resp.changed() {
            self.art.art.notes = self
                .art
                .notes
                .lines()
                .map(str::trim_end)
                .filter(|l| !l.is_empty())
                .map(|l| if l.starts_with(';') { l.to_string() } else { format!("; {l}") })
                .collect();
        }
        ui.separator();
        ui.label("Saving remakes the cart's tables and strips (tools/tables.py). Build the cart (at the top) to play it: out/raycaster.tgc.");
        if wall {
            ui.label("Each textured wall takes 64 KiB of the cart; a shade takes 4 bytes.");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn root() -> &'static Path {
        Path::new(env!("CARGO_MANIFEST_DIR")).parent().unwrap()
    }

    #[test]
    fn the_list_puts_walls_first_and_leaves_out_the_font() {
        let l = list(root());
        assert_eq!(&l[..2], ["wall1", "wall2"]);
        assert!(!l.iter().any(|n| n == "font"));
        let door = l.iter().position(|n| n == "door").unwrap();
        assert!(l.iter().position(|n| n == "sprite1").unwrap() > door);
        assert_eq!(wall_count(&l) as usize, (1..=9).take_while(|n| root().join(format!("art/wall{n}.txt")).exists()).count());
    }

    #[test]
    fn which_art_takes_pen_0_and_which_walls_can_be_shades() {
        assert!(no_pen_0("wall3") && no_pen_0("door") && no_pen_0("exit") && !no_pen_0("sprite1") && !no_pen_0("gun1"));
        assert!(can_shade("wall2") && can_shade("wall9") && !can_shade("wall1") && !can_shade("door"));
    }

    #[test]
    fn a_wall_made_a_shade_and_back_keeps_its_picture() {
        let mut e = ArtEdit::new(root());
        e.open(root(), "wall2").unwrap();
        let brick = Art::load(&root().join("art/wall1.txt")).unwrap();
        let picture = e.art.rows.clone();
        e.keep(); // as the canvas does before a stroke
        e.art.rows[0][0] = 3;
        let drawn = e.art.rows.clone();
        e.set_shade(Some((2, 3)), &brick);
        assert_eq!(e.art.shade, Some((2, 3)));
        assert!(e.art.rows.iter().flatten().all(|&p| p == 2));
        assert!(e.art.text().ends_with("shade + #\n"));
        e.set_shade(Some((1, 3)), &brick);
        assert!(e.art.rows.iter().flatten().all(|&p| p == 1), "its light pen fills it");
        e.set_shade(None, &brick);
        assert_eq!(e.art.rows, drawn, "back to the picture as drawn");
        e.undo();
        e.undo();
        e.undo();
        assert_eq!(e.art.rows[0][0], 3);
        e.undo();
        assert_eq!(e.art.rows, picture, "nothing to undo past opening it");
        // a wall saved as a shade, made a texture: the brick to start from
        e.open(root(), "wall6").unwrap();
        assert!(e.art.shade.is_some());
        e.set_shade(None, &brick);
        assert_eq!(e.art.rows, brick.rows);
    }
}

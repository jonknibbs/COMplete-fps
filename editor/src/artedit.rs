//! The Art side: draw the game's art (art/*.txt, but the font) a texel at a time, see it as
//! the view shows it (a wall's light and dark sides, a sprite over the ceiling and floor), and
//! save it. Saving runs tools/tables.py, which remakes the strips, the tables and
//! editor/rules.txt from it, so the cart's next build has it. A wall (but wall1, the title's
//! brick) can be a shade instead: a pen on each side, with no strips of its own.
//!
//! What is drawn shows at once in the map and the walk-through, saved or not.

use std::path::Path;

use eframe::egui::{self, Color32, FontId, Pos2, Rect, RichText, Sense, Stroke, StrokeKind, Vec2};

use crate::art::{Art, CHARS, PENS, TEX_H, TEX_W};
use crate::view::Arts;
use crate::theme::{self, icons, palette, size, space, Tone};
use crate::{Action, Editor};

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
    /// The list's pictures of the art the map's view doesn't hold (a monster's other frames,
    /// the other player, the gun ...), read from its file as saved.
    thumbs: std::collections::HashMap<String, Option<Art>>,
    /// What each file says it is (its first comment line), for the list.
    descs: std::collections::HashMap<String, String>,
}

/// The heading art `name` is listed under.
fn group(name: &str) -> &'static str {
    match order(name).0 {
        0 => "Walls",
        1 => "Door and exit",
        2 => "Sprites",
        3 => "Monsters",
        4 => "Brutes",
        5 => "Pickups",
        7 => "The gun",
        8 => "The menu icon",
        _ => "Others",
    }
}

fn descs(root: &Path, list: &[String]) -> std::collections::HashMap<String, String> {
    list.iter().map(|n| (n.clone(), Art::describe(&root.join(format!("art/{n}.txt"))))).collect()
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

fn color_of(p: u8) -> Color32 {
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
                painter.rect_filled(r, 0.0, color_of(q));
            }
        }
    }
}

impl ArtEdit {
    pub fn new(root: &Path) -> ArtEdit {
        let list = list(root);
        let art = Art::load(&root.join("art/wall1.txt")).unwrap_or(Art { rows: vec![vec![1; TEX_W]; TEX_H], shade: None, notes: vec![] });
        let notes = art.notes.join("\n");
        let descs = descs(root, &list);
        ArtEdit { list, name: "wall1".into(), saved: art.clone(), art, pen: 2, undo: vec![], redo: vec![], picture: None, notes, stroke: false, thumbs: Default::default(), descs }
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

    pub(crate) fn can_undo(&self) -> bool {
        !self.undo.is_empty()
    }

    pub(crate) fn can_redo(&self) -> bool {
        !self.redo.is_empty()
    }

    /// Back to the art as saved (an undo step).
    pub(crate) fn revert(&mut self) {
        if !self.dirty() {
            return;
        }
        self.keep();
        self.art = self.saved.clone();
        self.picture = None;
        self.notes = self.art.notes.join("\n");
    }

    /// A pen picked by its number or its letter (0-3, or . - + #), if this art may use it.
    pub(crate) fn pick_pen(&mut self, c: char) {
        let p = c.to_digit(10).filter(|&d| d < 4).map(|d| d as u8).or_else(|| CHARS.iter().position(|&k| k == c).map(|i| i as u8));
        if let Some(p) = p {
            if !(no_pen_0(&self.name) && p == 0) && self.art.shade.is_none() {
                self.pen = p;
            }
        }
    }

    pub(crate) fn undo(&mut self) {
        if let Some(a) = self.undo.pop() {
            self.redo.push(std::mem::replace(&mut self.art, a));
        }
    }

    pub(crate) fn redo(&mut self) {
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
        egui::SidePanel::left("art list").resizable(true).default_width(250.0).width_range(210.0..=380.0).show(ctx, |ui| self.art_list(ui));
        egui::SidePanel::right("art inspector").resizable(true).default_width(360.0).width_range(280.0..=560.0).show(ctx, |ui| {
            egui::ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
                ui.add_space(space::XS);
                self.art_preview(ui);
            });
        });
        let p = theme::palette_of(ctx);
        egui::CentralPanel::default().frame(theme::well(p)).show(ctx, |ui| self.art_canvas(ui));
        if self.art.art != before {
            self.art.show_in(&mut self.arts);
            self.stale = true;
        }
    }

    pub(crate) fn save_art(&mut self) {
        let a = &self.art.art;
        if no_pen_0(&self.art.name) && a.shade.is_none() && a.rows.iter().flatten().any(|&p| p == 0) {
            self.say(Tone::Error, "Not saved: a wall's or door's texture can't use pen 0 ('.'): the dark side can't darken it.");
            return;
        }
        let path = self.art.path(&self.root);
        if let Err(e) = std::fs::write(&path, a.text()) {
            self.say(Tone::Error, format!("{}: {e}", self.rel(&path)));
            return;
        }
        self.art.saved = self.art.art.clone();
        self.art.thumbs.insert(self.art.name.clone(), Some(self.art.art.clone()));
        let name = self.art.name.clone();
        self.art.descs.insert(name.clone(), Art::describe(&path));
        self.start_job(&format!("Saved art/{name}.txt; remaking the cart's tables and strips"), "tables.py", &[]);
    }

    /// Open art/<name>.txt to draw (its changes already saved or dropped).
    pub(crate) fn open_art(&mut self, name: &str) {
        if name == self.art.name {
            return;
        }
        if let Err(e) = self.art.open(&self.root, name) {
            self.say(Tone::Error, e);
        }
    }

    fn art_list(&mut self, ui: &mut egui::Ui) {
        let p = palette(ui);
        let walls = wall_count(&self.art.list);
        let can_add = walls < 9 && self.job.is_none();
        let mut act = None;
        theme::panel_title(ui, "Art", |_| {});
        ui.label(RichText::new("The game's pictures, as art/*.txt. What you draw shows at once in the map and the walk-through.").color(p.weak).size(size::SMALL + 1.0));
        ui.add_space(space::XS);
        egui::ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
            let mut heading = "";
            for name in &self.art.list.clone() {
                let g = group(name);
                if g != heading {
                    heading = g;
                    if g == "Walls" {
                        ui.horizontal(|ui| {
                            theme::group_label(ui, g);
                            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                                let tip = "New wall: add art/wall<n>.txt, a shade to start with (it costs the cart nothing); paint it into maps as its digit";
                                if ui.add_enabled_ui(can_add, |ui| theme::icon_button(ui, icons::PLUS, tip)).inner.clicked() {
                                    act = Some(Action::NewWall);
                                }
                            });
                        });
                    } else {
                        theme::group_label(ui, g);
                    }
                }
                // the thumbnail: the art as drawn, if it is this one
                let art = if *name == self.art.name {
                    Some(self.art.art.clone())
                } else if let Some(a) = self.arts.named(name) {
                    Some(a.clone())
                } else {
                    let path = self.root.join(format!("art/{name}.txt"));
                    self.art.thumbs.entry(name.clone()).or_insert_with(|| Art::load(&path).ok()).clone()
                };
                let on = *name == self.art.name;
                let dirty = on && self.art.dirty();
                let desc = self.art.descs.get(name).cloned().unwrap_or_default();
                let r = theme::list_row(ui, on, 34.0, |ui, rect, color| {
                    let bx = Rect::from_min_size(rect.min + Vec2::new(6.0, 3.0), Vec2::new(28.0, 28.0));
                    if let Some(a) = &art {
                        let k = (bx.width() / a.w() as f32).min(bx.height() / a.h() as f32);
                        let size = Vec2::new(a.w() as f32 * k, a.h() as f32 * k);
                        let at = Rect::from_center_size(bx.center(), size);
                        ui.painter().rect_filled(at, 0.0, color_of(0));
                        paint(ui.painter(), at.min, Vec2::splat(k), a, Some);
                        ui.painter().rect_stroke(at, 0.0, Stroke::new(1.0_f32, p.border), StrokeKind::Outside);
                    }
                    let x = rect.left() + 42.0;
                    let width = rect.right() - x - 22.0;
                    let n = theme::one_line(ui, name, FontId::proportional(size::BODY), color, width);
                    let nw = n.size().x;
                    ui.painter().galley(Pos2::new(x, rect.center().y - n.size().y / 2.0), n, color);
                    let d = theme::one_line(ui, &desc, FontId::proportional(size::SMALL + 1.0), p.weak, width - nw - 8.0);
                    ui.painter().galley(Pos2::new(x + nw + 8.0, rect.center().y - d.size().y / 2.0 + 1.0), d, p.weak);
                    if dirty {
                        ui.painter().circle_filled(Pos2::new(rect.right() - 12.0, rect.center().y), 3.5, p.warning);
                    }
                });
                let r = theme::hint(r, &format!("art/{name}.txt: {desc}"));
                if r.clicked() && !on {
                    act = Some(Action::OpenArt(name.clone()));
                }
            }
        });
        if act.is_some() {
            self.pending = act;
        }
    }

    /// Add art/wall<n>.txt, a shade, and remake the rules so maps can use it.
    pub(crate) fn new_wall(&mut self) {
        let n = wall_count(&self.art.list) + 1;
        if n > 9 {
            self.say(Tone::Warning, "There are 9 walls already: the most the maps' digits can name.");
            return;
        }
        let path = self.root.join(format!("art/wall{n}.txt"));
        let text = format!("; Wall type {n}: a new wall, a shade (no strips of its own: one pen on each side).\nshade + #\n");
        if let Err(e) = std::fs::write(&path, text) {
            self.say(Tone::Error, format!("{}: {e}", self.rel(&path)));
            return;
        }
        self.art.list = list(&self.root);
        self.art.descs = descs(&self.root, &self.art.list);
        if let Err(e) = self.art.open(&self.root, &format!("wall{n}")) {
            self.say(Tone::Error, e);
            return;
        }
        self.start_job(&format!("Added art/wall{n}.txt ('{n}' in maps); remaking the cart's rules"), "tables.py", &[]);
    }

    /// The pen swatches: 0-3 in a row, `allowed` ones clickable. Returns the one clicked.
    fn swatches(ui: &mut egui::Ui, now: u8, allowed: impl Fn(u8) -> bool) -> Option<u8> {
        let p = palette(ui);
        let mut out = None;
        ui.horizontal(|ui| {
            ui.spacing_mut().item_spacing.x = 8.0;
            for pen in 0..4u8 {
                let ok = allowed(pen);
                let (rect, resp) = ui.allocate_exact_size(Vec2::splat(30.0), if ok { Sense::click() } else { Sense::hover() });
                let painter = ui.painter();
                if pen == now {
                    painter.rect_stroke(rect.expand(1.0), 7.0, Stroke::new(2.0_f32, p.accent), StrokeKind::Outside);
                }
                painter.rect_filled(rect.shrink(1.0), 4.0, color_of(pen));
                painter.rect_stroke(rect.shrink(1.0), 4.0, Stroke::new(1.0_f32, p.border), StrokeKind::Outside);
                let ink = if pen >= 2 { Color32::WHITE } else { Color32::BLACK };
                painter.text(rect.center(), egui::Align2::CENTER_CENTER, CHARS[pen as usize], FontId::monospace(13.0), ink.gamma_multiply(if ok { 1.0 } else { 0.4 }));
                if !ok {
                    painter.line_segment([rect.left_bottom() + Vec2::new(4.0, -4.0), rect.right_top() + Vec2::new(-4.0, 4.0)], Stroke::new(2.0_f32, p.danger));
                }
                let tip = match (pen, ok) {
                    (_, false) => "Not in a wall's or door's texture: the dark side keeps pen 0 as it is".to_string(),
                    (0, _) => "Pen 0 '.': the lightest (the ceiling's; see-through in a sprite). Type 0".to_string(),
                    (1, _) => "Pen 1 '-' (the floor's). Type 1".to_string(),
                    (2, _) => "Pen 2 '+'. Type 2".to_string(),
                    _ => "Pen 3 '#': the darkest. Type 3".to_string(),
                };
                let resp = theme::hint(resp, &tip).on_hover_text(&tip);
                if ok && resp.hovered() {
                    ui.ctx().set_cursor_icon(egui::CursorIcon::PointingHand);
                }
                if resp.clicked() {
                    out = Some(pen);
                }
            }
        });
        out
    }

    fn art_canvas(&mut self, ui: &mut egui::Ui) {
        let p = palette(ui);
        let name = self.art.name.clone();
        let (w, h) = (self.art.art.w(), self.art.art.h());
        // the toolbar: the file, Texture or Shade, the pens
        ui.horizontal(|ui| {
            ui.label(RichText::new(&name).size(size::HEADING).family(theme::semibold()));
            ui.label(RichText::new(format!("{w} × {h}")).color(p.weak));
            if can_shade(&name) {
                ui.add_space(space::M);
                let kind = self.art.art.shade.is_some();
                let options = [
                    (false, icons::IMAGE_SQUARE, "Texture", "A picture: 8 KiB of strips in the cart for each column no other wall has"),
                    (true, icons::SQUARE_HALF, "Shade", "One pen on each side: no strips, 4 bytes of the cart"),
                ];
                if let Some(shade) = theme::segmented(ui, kind, &options) {
                    let brick = self.arts.walls[0].clone();
                    self.art.set_shade(if shade { Some((2, 3)) } else { None }, &brick);
                }
            }
            if self.art.art.shade.is_none() {
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    let no0 = no_pen_0(&name);
                    // the swatches read left to right, as a row of their own
                    ui.with_layout(egui::Layout::left_to_right(egui::Align::Center), |ui| {
                        ui.label(RichText::new("Pen").color(p.weak));
                        if let Some(pen) = Self::swatches(ui, self.art.pen, |q| !(no0 && q == 0)) {
                            self.art.pen = pen;
                        }
                    });
                });
            }
        });
        ui.add_space(space::S);
        if let Some((l, d)) = self.art.art.shade {
            theme::card(p).show(ui, |ui| {
                ui.set_max_width(520.0);
                theme::message(ui, Tone::Info, "A shade: a plain wall, one pen on its light side (east and west faces) and one on its dark side (north and south). It has no strips of its own, so it takes no space in the cart.");
                ui.add_space(space::M);
                let brick = self.arts.walls[0].clone();
                egui::Grid::new("shade").num_columns(2).spacing([space::L, space::M]).show(ui, |ui| {
                    ui.label(RichText::new("Light side").color(p.weak));
                    if let Some(q) = Self::swatches(ui, l, |_| true) {
                        self.art.set_shade(Some((q, d)), &brick);
                    }
                    ui.end_row();
                    ui.label(RichText::new("Dark side").color(p.weak));
                    if let Some(q) = Self::swatches(ui, d, |_| true) {
                        self.art.set_shade(Some((l, q)), &brick);
                    }
                    ui.end_row();
                });
                let (l, d) = self.art.art.shade.unwrap();
                if l <= 1 || d <= 1 {
                    ui.add_space(space::S);
                    theme::message(ui, Tone::Warning, "Pen 0 is the ceiling's and pen 1 the floor's: a side of either loses its edge against them.");
                }
            });
            return;
        }
        let no0 = no_pen_0(&name);
        let avail = ui.available_rect_before_wrap();
        let room = avail.size() - Vec2::splat(16.0);
        let cell = (room.x / w as f32).min(room.y / h as f32).clamp(3.0, 40.0).floor();
        let size = Vec2::new(cell * w as f32, cell * h as f32);
        let rect = Rect::from_center_size(avail.center(), size);
        let resp = ui.allocate_rect(rect, Sense::click_and_drag());
        let painter = ui.painter_at(rect.expand(24.0));
        painter.add(egui::Shadow { offset: [0, 4], blur: 18, spread: 0, color: Color32::from_black_alpha(90) }.as_shape(rect, 0));
        let origin = rect.min;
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
                let q = self.art.art.rows[y][x];
                if !(no0 && q == 0) {
                    self.art.pen = q;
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
            // see-through: pen 0 as a checkerboard
            let k = (cell / 2.0).max(1.5);
            let dim = color_of(0).gamma_multiply(0.86);
            for (y, row) in self.art.art.rows.iter().enumerate() {
                for (x, &q) in row.iter().enumerate() {
                    if q == 0 {
                        let min = origin + Vec2::new(x as f32 * cell, y as f32 * cell);
                        for (dx, dy) in [(0.0, 0.0), (k, k)] {
                            painter.rect_filled(Rect::from_min_size(min + Vec2::new(dx, dy), Vec2::splat(k)), 0.0, dim);
                        }
                    }
                }
            }
        }
        if cell >= 6.0 {
            let line = Stroke::new(1.0_f32, Color32::from_black_alpha(40));
            for x in 1..w {
                let o = origin.x + x as f32 * cell;
                painter.line_segment([Pos2::new(o, origin.y), Pos2::new(o, origin.y + h as f32 * cell)], line);
            }
            for y in 1..h {
                let o = origin.y + y as f32 * cell;
                painter.line_segment([Pos2::new(origin.x, o), Pos2::new(origin.x + w as f32 * cell, o)], line);
            }
        }
        painter.rect_stroke(rect, 0.0, Stroke::new(1.0_f32, p.border), StrokeKind::Outside);
        self.cursor.clear();
        if let Some((x, y)) = resp.hover_pos().and_then(at) {
            let r = Rect::from_min_size(origin + Vec2::new(x as f32 * cell, y as f32 * cell), Vec2::splat(cell));
            painter.rect_stroke(r, 1.0, Stroke::new(2.0_f32, p.accent), StrokeKind::Outside);
            let q = self.art.art.rows[y][x];
            self.cursor = format!("x {x}, y {y}  ·  pen {q} '{}'", CHARS[q as usize]);
            ui.ctx().set_cursor_icon(egui::CursorIcon::Crosshair);
        }
    }

    fn art_preview(&mut self, ui: &mut egui::Ui) {
        let p = palette(ui);
        let name = self.art.name.clone();
        let a = self.art.art.clone();
        let wall = no_pen_0(&name);
        theme::section(ui, "As the game shows it", |ui| {
            if wall {
                // two faces side by side, three tiles across
                let cell = ((ui.available_width() - 4.0) / (a.w() as f32 * 3.0)).floor().clamp(2.0, 6.0);
                for (dark, what) in [(false, "Light side: east and west faces"), (true, "Dark side: north and south faces")] {
                    ui.label(RichText::new(what).color(p.weak).size(size::SMALL + 1.0));
                    let size = Vec2::new(a.w() as f32 * cell * 3.0, a.h() as f32 * cell);
                    let (rect, _) = ui.allocate_exact_size(size, Sense::hover());
                    for k in 0..3 {
                        let min = rect.min + Vec2::new(k as f32 * a.w() as f32 * cell, 0.0);
                        paint(ui.painter(), min, Vec2::splat(cell), &a, |q| Some(if dark { a.dark(q) } else { q }));
                    }
                    ui.painter().rect_stroke(rect, 0.0, Stroke::new(1.0_f32, p.border), StrokeKind::Outside);
                    ui.add_space(space::XS);
                }
                if a.shade.is_none() && a.rows.iter().flatten().any(|&q| q == 0) {
                    theme::message(ui, Tone::Error, "Pen 0 ('.') can't be in a wall's or door's texture.");
                }
            } else {
                let gun = name.starts_with("gun");
                ui.label(RichText::new(if gun { "Over the view, through the gun's pens: '-' shows white." } else { "Over the ceiling and floor: pen 0 see-through." }).color(p.weak).size(size::SMALL + 1.0));
                let room = (ui.available_width() - 24.0).min(320.0);
                let scale = (room / a.w().max(a.h()) as f32).floor().clamp(1.0, 8.0);
                let size = Vec2::new(a.w() as f32 * scale + 24.0, a.h() as f32 * scale + 24.0);
                let (rect, _) = ui.allocate_exact_size(size, Sense::hover());
                let mid = rect.center().y;
                ui.painter().rect_filled(Rect::from_min_max(rect.min, Pos2::new(rect.max.x, mid)), 0.0, color_of(0));
                ui.painter().rect_filled(Rect::from_min_max(Pos2::new(rect.min.x, mid), rect.max), 0.0, color_of(1));
                // the gun through PEN_GUN: pen 1 white (pen 0), pen 0 see-through
                paint(ui.painter(), rect.min + Vec2::splat(12.0), Vec2::splat(scale), &a, |q| match (q, gun) {
                    (0, _) => None,
                    (1, true) => Some(0),
                    _ => Some(q),
                });
                ui.painter().rect_stroke(rect, 0.0, Stroke::new(1.0_f32, p.border), StrokeKind::Outside);
            }
        });
        theme::section(ui, "Notes", |ui| {
            ui.label(RichText::new("The file's comment lines; the first says what it is.").color(p.weak).size(size::SMALL + 1.0));
            let resp = ui.add(egui::TextEdit::multiline(&mut self.art.notes).id(egui::Id::new("art notes")).font(egui::TextStyle::Monospace).desired_rows(5).desired_width(f32::INFINITY));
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
        });
        theme::section(ui, "In the cart", |ui| {
            theme::message(ui, Tone::Info, "Saving remakes the cart's tables and strips (tools/tables.py). Build the cart to play it.");
            if wall {
                let shade = a.shade.is_some();
                theme::message(ui, Tone::Info, if shade { "A shade takes 4 bytes of the cart." } else { "A textured wall takes 8 KiB of the cart for each of its columns that no other wall has (in the same colours): at most 64 KiB. A shade takes 4 bytes." });
            }
        });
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
        // a wall saved as a shade, made a texture: the brick to start from (the game's walls
        // are all textures, so a shade of its own in a folder of its own)
        let dir = std::env::temp_dir().join(format!("complete-fps-shade-{}", std::process::id()));
        std::fs::create_dir_all(dir.join("art")).unwrap();
        std::fs::write(dir.join("art/wall6.txt"), "; a shade\nshade + #\n").unwrap();
        let opened = e.open(&dir, "wall6");
        std::fs::remove_dir_all(&dir).unwrap();
        opened.unwrap();
        assert!(e.art.shade.is_some());
        e.set_shade(None, &brick);
        assert_eq!(e.art.rows, brick.rows);
    }
}

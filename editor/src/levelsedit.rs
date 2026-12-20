//! The Levels side: which maps are the game's levels, in what order, each one's tune and its
//! name (the title screen lists it; its card and intermission show it). It edits
//! maps/levels.txt; saving runs tools/tables.py, which remakes the title, the cards' names and
//! the cart's level table from it.

use std::path::Path;

use eframe::egui::{self, FontId, RichText, Vec2};

use crate::levels::{self, Level, Levels, NAME_CHARS};
use crate::rules::{self, SIZE};
use crate::theme::{self, icons, palette, size, space, Tone};
use crate::{Action, Editor};

pub struct LevelsEdit {
    pub levels: Levels,
    /// As last read or saved, to tell when there are changes.
    pub saved: Levels,
    /// What the file couldn't be read as, if anything (then the list starts empty).
    pub error: Option<String>,
}

impl LevelsEdit {
    pub fn new(root: &Path) -> LevelsEdit {
        let (levels, error) = match Levels::load(root) {
            Ok(l) => (l, None),
            Err(e) => (Levels { head: vec![], list: vec![] }, Some(e)),
        };
        LevelsEdit { saved: levels.clone(), levels, error }
    }

    pub fn dirty(&self) -> bool {
        self.levels != self.saved
    }
}

/// A name as typed made one the cart can show: capitals, and only the font's characters.
fn fit(name: &str, max: usize) -> String {
    name.to_uppercase().chars().filter(|c| NAME_CHARS.contains(*c)).take(max).collect()
}

/// The widest the list is drawn, however wide the window.
const WIDTH: f32 = 900.0;

impl Editor {
    pub(crate) fn levels_ui(&mut self, ctx: &egui::Context) {
        let dirty = self.levels.dirty();
        let verdict = levels::verdict(&self.levels.levels.text(), &self.root, &self.rules);
        let p = theme::palette_of(ctx);
        let frame = egui::Frame::central_panel(&ctx.style()).fill(p.field).inner_margin(egui::Margin::same(space::XL as i8));
        egui::CentralPanel::default().frame(frame).show(ctx, |ui| {
            egui::ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
                ui.vertical_centered(|ui| {
                    ui.set_max_width(WIDTH);
                    ui.with_layout(egui::Layout::top_down(egui::Align::Min), |ui| {
                        let count = self.levels.levels.list.len();
                        ui.horizontal(|ui| {
                            ui.label(RichText::new("The game's levels").size(size::HEADING + 3.0).family(theme::semibold()));
                            ui.label(RichText::new(format!("{count} of {}", self.rules.max_levels)).color(p.weak));
                        });
                        ui.label(
                            RichText::new(format!(
                                "The maps the game plays, in order. The title screen lists them, and each starts with a card of its number and name. \
                                 A level needs a start and an exit; a name is at most {} capitals, digits, spaces or ':'.",
                                self.rules.name_max
                            ))
                            .color(p.weak),
                        );
                        ui.add_space(space::L);
                        if let Some(e) = &self.levels.error {
                            theme::message(ui, Tone::Error, format!("Couldn't read the list: {e}"));
                            ui.add_space(space::S);
                        }
                        self.levels_list(ui);
                        ui.add_space(space::S);
                        let full = count >= self.rules.max_levels;
                        let tip = if full { "The cart takes at most this many levels" } else { "Add a level: the first map not yet in the list that can be one" };
                        let r = ui.add_enabled_ui(!full, |ui| theme::icon_text(ui, icons::PLUS, "Add a level")).inner;
                        if theme::hint(r, tip).on_hover_text(tip).clicked() {
                            let taken: Vec<&str> = self.levels.levels.list.iter().map(|l| l.map.as_str()).collect();
                            let map = levels::maps(&self.root)
                                .into_iter()
                                .find(|m| !taken.contains(&m.as_str()) && levels::map_problem(m, &self.root, &self.rules).is_none())
                                .unwrap_or_else(|| "start".into());
                            let n = self.levels.levels.list.len() + 1;
                            self.levels.levels.list.push(Level { map, tune: "theme".into(), name: format!("LEVEL {n}") });
                        }
                        ui.add_space(space::L);
                        ui.separator();
                        ui.add_space(space::S);
                        if verdict == "ok" {
                            theme::message(ui, Tone::Done, if dirty { "The cart takes this list: save it (Ctrl+S) to play it." } else { "The cart takes this list." });
                        } else {
                            theme::message(ui, Tone::Error, format!("The cart won't take it: {verdict}"));
                        }
                    });
                });
            });
        });
    }

    fn levels_list(&mut self, ui: &mut egui::Ui) {
        let p = palette(ui);
        let maps = levels::maps(&self.root);
        let tunes = levels::tunes(&self.root);
        let head = self.levels.levels.head.len();
        let count = self.levels.levels.list.len();
        let (mut swap, mut remove, mut edit) = (None, None, None);
        for i in 0..count {
            let l = &mut self.levels.levels.list[i];
            theme::card(p).show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    // the level's number, on an accent disc
                    let (rect, _) = ui.allocate_exact_size(Vec2::splat(30.0), egui::Sense::hover());
                    ui.painter().circle_filled(rect.center(), 15.0, p.accent);
                    ui.painter().text(rect.center(), egui::Align2::CENTER_CENTER, (i + 1).to_string(), FontId::new(size::BODY + 2.0, theme::semibold()), p.on_accent);
                    ui.add_space(space::XS);
                    let field = |ui: &mut egui::Ui, label: &str, add: &mut dyn FnMut(&mut egui::Ui)| {
                        ui.vertical(|ui| {
                            ui.spacing_mut().item_spacing.y = 2.0;
                            ui.label(RichText::new(label.to_uppercase()).size(size::SMALL).color(p.weak).family(theme::semibold()));
                            add(ui);
                        });
                    };
                    field(ui, "Map", &mut |ui| {
                        egui::ComboBox::from_id_salt(("map", i)).width(170.0).selected_text(format!("maps/{}.txt", l.map)).show_ui(ui, |ui| {
                            for m in &maps {
                                ui.selectable_value(&mut l.map, m.clone(), format!("maps/{m}.txt"));
                            }
                        });
                    });
                    field(ui, "Tune", &mut |ui| {
                        egui::ComboBox::from_id_salt(("tune", i)).width(110.0).selected_text(&l.tune).show_ui(ui, |ui| {
                            for t in &tunes {
                                ui.selectable_value(&mut l.tune, t.clone(), t);
                            }
                        });
                    });
                    field(ui, "Name", &mut |ui| {
                        let mut name = l.name.clone();
                        // wide enough for the longest name the cart takes, in a fixed-width font
                        // as the game's is
                        ui.add_sized([150.0, 22.0], egui::TextEdit::singleline(&mut name).font(egui::TextStyle::Monospace).char_limit(self.rules.name_max));
                        l.name = fit(&name, self.rules.name_max);
                    });
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui.add_enabled_ui(count > 1, |ui| theme::danger_icon(ui, icons::TRASH, "Remove the level (its map stays in maps/)")).inner.clicked() {
                            remove = Some(i);
                        }
                        if ui.add_enabled_ui(i + 1 < count, |ui| theme::icon_button(ui, icons::ARROW_DOWN, "Move down")).inner.clicked() {
                            swap = Some(i);
                        }
                        if ui.add_enabled_ui(i > 0, |ui| theme::icon_button(ui, icons::ARROW_UP, "Move up")).inner.clicked() {
                            swap = Some(i - 1);
                        }
                        let tip = "Open the level's map on the Map side";
                        if theme::hint(theme::toggle(ui, false, icons::PENCIL_SIMPLE, "Edit the map", tip), tip).clicked() {
                            edit = Some(l.map.clone());
                        }
                    });
                });
                ui.add_space(space::XS);
                let problem = levels::map_problem(&l.map, &self.root, &self.rules).or_else(|| levels::line_problem(l, head + i + 1, &self.root, &self.rules));
                ui.horizontal(|ui| {
                    ui.add_space(30.0 + space::XS + space::S);
                    ui.vertical(|ui| match problem {
                        Some(e) => {
                            theme::message(ui, Tone::Error, e);
                        }
                        None => {
                            // beyond the cart's rules: can it be finished?
                            let text = std::fs::read_to_string(self.root.join("maps").join(format!("{}.txt", l.map))).unwrap_or_default();
                            let grid: Vec<char> = rules::map_rows(&text).iter().flat_map(|r| r.chars()).collect();
                            let warnings = if grid.len() == SIZE * SIZE { rules::reach(&grid, &self.rules) } else { vec![] };
                            if warnings.is_empty() {
                                theme::message(ui, Tone::Done, "A level: the exit can be reached from the start.");
                            } else {
                                theme::message(ui, Tone::Warning, warnings.join(" "));
                            }
                        }
                    });
                });
            });
            ui.add_space(space::S);
        }
        let list = &mut self.levels.levels.list;
        if let Some(i) = swap {
            list.swap(i, i + 1);
        }
        if let Some(i) = remove {
            list.remove(i);
        }
        if let Some(map) = edit {
            self.pending = Some(Action::OpenPath(self.root.join("maps").join(format!("{map}.txt"))));
        }
    }

    /// Save maps/levels.txt, if it changed and the cart takes it.
    pub(crate) fn try_save_levels(&mut self) {
        if !self.levels.dirty() {
            self.say(Tone::Info, "maps/levels.txt has no changes to save.");
            return;
        }
        let verdict = levels::verdict(&self.levels.levels.text(), &self.root, &self.rules);
        if verdict != "ok" {
            self.say(Tone::Error, format!("Not saved: the cart won't take it: {verdict}"));
            return;
        }
        self.save_levels();
    }

    fn save_levels(&mut self) {
        let path = self.root.join("maps").join("levels.txt");
        if let Err(e) = std::fs::write(&path, self.levels.levels.text()) {
            self.say(Tone::Error, format!("maps/levels.txt: {e}"));
            return;
        }
        self.levels.saved = self.levels.levels.clone();
        self.levels.error = None;
        self.start_job("Saved maps/levels.txt; remaking the title, the cards and the cart's tables", "tables.py", &[]);
    }
}

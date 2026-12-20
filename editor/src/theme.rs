//! The design system: the editor's colours, type, spacing and shared widgets, in one place,
//! as GC COMplete Studio's editor has them (its `theme.rs`), on this editor's egui. Views take
//! their colours from `palette(ui)` and their buttons, lists and section headers from the
//! helpers here, not from numbers of their own, so a change here changes the whole editor, in
//! the dark theme and the light one alike.
//!
//! Canvas content keeps its own colours: the console's LCD pens (`art::PENS`), the map's cells,
//! the walk-through's picture.

use std::sync::Arc;

use eframe::egui::{
    self, text::LayoutJob, Align, Color32, CornerRadius, FontData, FontFamily, FontId, Margin, Rect, Response, RichText, Sense, Shape, Stroke,
    TextFormat, TextStyle, Theme, ThemePreference, Ui, Vec2, WidgetText,
};

/// The icons: Phosphor's Regular weight.
pub use egui_phosphor::regular as icons;

/// The colour tokens. Text pairs (`text` on `panel`, `on_accent` on `accent`, ...) meet WCAG AA
/// contrast in both themes (`tests::text_meets_aa_contrast`).
#[derive(Clone, Copy, Debug)]
pub struct Palette {
    /// The window's panels.
    pub panel: Color32,
    /// Buttons and other controls at rest; cards.
    pub raised: Color32,
    pub hover: Color32,
    pub pressed: Color32,
    /// Lines between panels and around controls.
    pub border: Color32,
    /// Text fields, wells, the canvas's surround.
    pub field: Color32,
    pub text: Color32,
    /// Hints, captions, units.
    pub weak: Color32,
    /// The primary action (one per view), and what is chosen.
    pub accent: Color32,
    pub on_accent: Color32,
    /// The selected item in a list.
    pub selection: Color32,
    pub on_selection: Color32,
    pub success: Color32,
    pub warning: Color32,
    pub danger: Color32,
}

/// The dark theme: near-black with a little of the LCD's green in it, the LCD's light green for
/// the accent.
pub const DARK: Palette = Palette {
    panel: Color32::from_rgb(0x1a, 0x1d, 0x1b),
    raised: Color32::from_rgb(0x2b, 0x30, 0x2c),
    hover: Color32::from_rgb(0x37, 0x3d, 0x38),
    pressed: Color32::from_rgb(0x43, 0x4a, 0x44),
    border: Color32::from_rgb(0x3a, 0x40, 0x3b),
    field: Color32::from_rgb(0x12, 0x14, 0x12),
    text: Color32::from_rgb(0xe8, 0xeb, 0xe6),
    weak: Color32::from_rgb(0xa3, 0xab, 0xa1),
    accent: Color32::from_rgb(0xa6, 0xd4, 0x5c),
    on_accent: Color32::from_rgb(0x12, 0x17, 0x0c),
    selection: Color32::from_rgb(0x3e, 0x5a, 0x22),
    on_selection: Color32::from_rgb(0xf2, 0xf7, 0xea),
    success: Color32::from_rgb(0x7f, 0xd6, 0x8a),
    warning: Color32::from_rgb(0xe9, 0xbd, 0x52),
    danger: Color32::from_rgb(0xff, 0x7a, 0x6b),
};

/// The light theme: off-white with the same green, darkened to read on it.
pub const LIGHT: Palette = Palette {
    panel: Color32::from_rgb(0xf3, 0xf4, 0xf0),
    raised: Color32::from_rgb(0xff, 0xff, 0xff),
    hover: Color32::from_rgb(0xe6, 0xe9, 0xe2),
    pressed: Color32::from_rgb(0xd8, 0xdc, 0xd3),
    border: Color32::from_rgb(0xc6, 0xcc, 0xc1),
    field: Color32::from_rgb(0xff, 0xff, 0xff),
    text: Color32::from_rgb(0x1b, 0x1f, 0x1a),
    weak: Color32::from_rgb(0x58, 0x60, 0x55),
    accent: Color32::from_rgb(0x46, 0x74, 0x1a),
    on_accent: Color32::from_rgb(0xff, 0xff, 0xff),
    selection: Color32::from_rgb(0xd3, 0xe8, 0xb0),
    on_selection: Color32::from_rgb(0x1b, 0x1f, 0x1a),
    success: Color32::from_rgb(0x2b, 0x7a, 0x35),
    warning: Color32::from_rgb(0x85, 0x55, 0x00),
    danger: Color32::from_rgb(0xb4, 0x23, 0x18),
};

/// The palette of the theme `ui` is drawn in.
pub fn palette(ui: &Ui) -> &'static Palette {
    if ui.visuals().dark_mode {
        &DARK
    } else {
        &LIGHT
    }
}

/// The palette of the theme the window is in.
pub fn palette_of(ctx: &egui::Context) -> &'static Palette {
    if ctx.style().visuals.dark_mode {
        &DARK
    } else {
        &LIGHT
    }
}

/// Spacing, on a 4-pixel scale.
pub mod space {
    pub const XS: f32 = 4.0;
    pub const S: f32 = 8.0;
    pub const M: f32 = 12.0;
    pub const L: f32 = 16.0;
    pub const XL: f32 = 24.0;
}

/// Corner radii: controls, and windows and popups.
pub const RADIUS: u8 = 5;
pub const WINDOW_RADIUS: u8 = 8;

/// Type sizes, in points.
pub mod size {
    pub const SMALL: f32 = 11.0;
    pub const BODY: f32 = 13.0;
    pub const HEADING: f32 = 17.0;
    pub const MONO: f32 = 12.0;
    pub const ICON: f32 = 16.0;
}

/// The semibold face, for headings and strong labels.
pub const SEMIBOLD: &str = "inter-semibold";

/// The icon font's family. Icons are drawn in it alone, not as a fallback of the text font:
/// Inter has glyphs of its own in the private-use area Phosphor's icons are in.
pub const ICONS: &str = "icons";

pub fn semibold() -> FontFamily {
    FontFamily::Name(SEMIBOLD.into())
}

/// An icon, as text in the icon font.
pub fn icon(glyph: &str) -> RichText {
    RichText::new(glyph).family(FontFamily::Name(ICONS.into()))
}

/// The theme chosen: the system's, dark or light (View, Theme).
#[derive(Clone, Copy, Debug, PartialEq, Eq, Default)]
pub enum Choice {
    #[default]
    System,
    Dark,
    Light,
}

impl Choice {
    pub const ALL: [(Choice, &'static str); 3] = [(Choice::System, "Like the system"), (Choice::Dark, "Dark"), (Choice::Light, "Light")];

    pub fn as_str(self) -> &'static str {
        match self {
            Choice::System => "system",
            Choice::Dark => "dark",
            Choice::Light => "light",
        }
    }

    pub fn parse(s: &str) -> Choice {
        match s {
            "dark" => Choice::Dark,
            "light" => Choice::Light,
            _ => Choice::System,
        }
    }

    pub fn preference(self) -> ThemePreference {
        match self {
            Choice::System => ThemePreference::System,
            Choice::Dark => ThemePreference::Dark,
            Choice::Light => ThemePreference::Light,
        }
    }
}

/// Set up the fonts and both themes' styles. Once, before the first frame is laid out.
pub fn install(ctx: &egui::Context) {
    let font = |bytes: &'static [u8]| Arc::new(FontData::from_static(bytes));
    let mut fonts = egui::FontDefinitions::default();
    fonts.font_data.insert("inter".into(), font(include_bytes!("../fonts/Inter-Regular.ttf")));
    fonts.font_data.insert(SEMIBOLD.into(), font(include_bytes!("../fonts/Inter-SemiBold.ttf")));
    // Icons sit on the text's baseline; nudged down to centre on it.
    let icons = egui_phosphor::Variant::Regular.font_data().tweak(egui::FontTweak { y_offset_factor: 0.1, ..Default::default() });
    fonts.font_data.insert("phosphor".into(), Arc::new(icons));
    // Inter first, then egui's own fonts for anything else.
    let prop = fonts.families.entry(FontFamily::Proportional).or_default();
    prop.insert(0, "inter".into());
    let rest: Vec<String> = prop.iter().skip(1).cloned().collect();
    let mut strong = vec![SEMIBOLD.to_owned()];
    strong.extend(rest);
    fonts.families.insert(semibold(), strong);
    fonts.families.insert(FontFamily::Name(ICONS.into()), vec!["phosphor".into(), "inter".into()]);
    ctx.set_fonts(fonts);
    for (theme, p, dark) in [(Theme::Dark, &DARK, true), (Theme::Light, &LIGHT, false)] {
        ctx.set_style_of(theme, style(p, dark));
    }
}

/// A theme's whole style: type, spacing, and the palette applied to egui's widgets.
pub fn style(p: &Palette, dark: bool) -> egui::Style {
    let text_styles = [
        (TextStyle::Small, FontId::proportional(size::SMALL)),
        (TextStyle::Body, FontId::proportional(size::BODY)),
        (TextStyle::Button, FontId::proportional(size::BODY)),
        (TextStyle::Heading, FontId::new(size::HEADING, semibold())),
        (TextStyle::Monospace, FontId::monospace(size::MONO)),
    ]
    .into();
    let mut s = egui::Style { text_styles, ..Default::default() };

    let sp = &mut s.spacing;
    sp.item_spacing = Vec2::new(space::S, 6.0);
    sp.button_padding = Vec2::new(8.0, 3.0);
    sp.interact_size = Vec2::new(40.0, 22.0);
    sp.indent = space::L;
    sp.combo_height = 400.0;
    sp.menu_margin = Margin::same(space::S as i8);
    sp.window_margin = Margin::same(space::L as i8);
    sp.scroll.dormant_handle_opacity = 0.6;
    sp.scroll.dormant_background_opacity = 0.4;

    let mut v = if dark { egui::Visuals::dark() } else { egui::Visuals::light() };
    v.panel_fill = p.panel;
    v.window_fill = p.panel;
    v.window_stroke = Stroke::new(1.0_f32, p.border);
    v.window_corner_radius = CornerRadius::same(WINDOW_RADIUS);
    v.menu_corner_radius = CornerRadius::same(RADIUS);
    v.extreme_bg_color = p.field;
    v.faint_bg_color = p.raised;
    v.code_bg_color = p.raised;
    v.warn_fg_color = p.warning;
    v.error_fg_color = p.danger;
    v.selection.bg_fill = p.selection;
    v.selection.stroke = Stroke::new(1.0_f32, p.on_selection);
    v.text_cursor.stroke = Stroke::new(2.0_f32, p.accent);
    let shadow = if dark { 110 } else { 40 };
    v.window_shadow = egui::Shadow { offset: [0, 6], blur: 18, spread: 0, color: Color32::from_black_alpha(shadow) };
    v.popup_shadow = egui::Shadow { offset: [0, 3], blur: 10, spread: 0, color: Color32::from_black_alpha(shadow) };
    let radius = CornerRadius::same(RADIUS);
    let w = &mut v.widgets;
    w.noninteractive.bg_fill = p.panel;
    w.noninteractive.weak_bg_fill = p.panel;
    w.noninteractive.bg_stroke = Stroke::new(1.0_f32, p.border);
    w.noninteractive.fg_stroke = Stroke::new(1.0_f32, p.text);
    w.noninteractive.corner_radius = radius;
    // Controls: outlined in the light theme, where a white button on an off-white panel needs an
    // edge; filled alone in the dark one.
    let edge = if dark { Stroke::NONE } else { Stroke::new(1.0_f32, p.border) };
    for (wv, fill) in [(&mut w.inactive, p.raised), (&mut w.hovered, p.hover), (&mut w.active, p.pressed), (&mut w.open, p.hover)] {
        wv.bg_fill = fill;
        wv.weak_bg_fill = fill;
        wv.bg_stroke = edge;
        wv.fg_stroke = Stroke::new(1.0_f32, p.text);
        wv.corner_radius = radius;
        wv.expansion = 0.0;
    }
    w.hovered.bg_stroke = Stroke::new(1.0_f32, p.border);
    s.visuals = v;
    s
}

// ---------------------------------------------------------------------------------------------
// Text with an icon.

/// An icon and a text in one line, in the widget's own colour (or `color`), for a button.
pub fn with_icon(glyph: &str, text: &str, color: Option<Color32>, strong: bool) -> WidgetText {
    let color = color.unwrap_or(Color32::PLACEHOLDER);
    let mut job = LayoutJob::default();
    let icon = TextFormat { font_id: FontId::new(size::ICON - 1.0, FontFamily::Name(ICONS.into())), color, valign: Align::Center, ..Default::default() };
    job.append(glyph, 0.0, icon);
    if !text.is_empty() {
        let family = if strong { semibold() } else { FontFamily::Proportional };
        let body = TextFormat { font_id: FontId::new(size::BODY, family), color, valign: Align::Center, ..Default::default() };
        job.append(text, 6.0, body);
    }
    job.into()
}

// ---------------------------------------------------------------------------------------------
// Buttons.

/// The primary action: filled with the accent. One to a view.
pub fn primary_icon(ui: &mut Ui, glyph: &str, text: &str) -> Response {
    let p = palette(ui);
    let b = egui::Button::new(with_icon(glyph, text, Some(p.on_accent), true)).fill(p.accent).stroke(Stroke::NONE);
    ui.add(b)
}

/// A normal button with an icon before its text.
pub fn icon_text(ui: &mut Ui, glyph: &str, text: &str) -> Response {
    ui.add(egui::Button::new(with_icon(glyph, text, None, false)))
}

/// A button with no frame until the pointer is on it (or while `on`), for toolbars: egui 0.31
/// has no such button, so its fill goes in a slot painted under it once its state is known.
pub fn quiet(ui: &mut Ui, text: impl Into<WidgetText>, on: bool, min: Vec2) -> Response {
    let slot = ui.painter().add(Shape::Noop);
    let r = ui.add(egui::Button::new(text).fill(Color32::TRANSPARENT).stroke(Stroke::NONE).min_size(min));
    let p = palette(ui);
    let fill = if r.is_pointer_button_down_on() {
        Some(p.pressed)
    } else if on {
        Some(p.selection)
    } else if r.hovered() && r.enabled() {
        Some(p.hover)
    } else {
        None
    };
    if let Some(f) = fill {
        ui.painter().set(slot, Shape::rect_filled(r.rect, RADIUS, f));
    }
    r
}

/// An icon-only button, quiet, its name (and shortcut) in a tooltip and the status bar.
pub fn icon_button(ui: &mut Ui, glyph: &str, tip: &str) -> Response {
    let r = quiet(ui, icon(glyph).size(size::ICON), false, Vec2::new(28.0, 26.0));
    hint(r, tip).on_hover_text(tip)
}

/// A quiet button with an icon and text that stays lit while `on`.
pub fn toggle(ui: &mut Ui, on: bool, glyph: &str, text: &str, tip: &str) -> Response {
    let r = quiet(ui, with_icon(glyph, text, None, false), on, Vec2::new(0.0, 26.0));
    hint(r, tip).on_hover_text(tip)
}

/// A destructive action, quiet: its icon in the danger colour.
pub fn danger_icon(ui: &mut Ui, glyph: &str, tip: &str) -> Response {
    let c = palette(ui).danger;
    let r = quiet(ui, icon(glyph).size(size::ICON).color(c), false, Vec2::new(28.0, 26.0));
    hint(r, tip).on_hover_text(tip)
}

/// A segmented control: one of a few options side by side in one well, each `(value, icon,
/// label, tip)`. Returns the value clicked, if it isn't the one chosen.
pub fn segmented<T: PartialEq + Copy>(ui: &mut Ui, value: T, options: &[(T, &str, &str, &str)]) -> Option<T> {
    let p = palette(ui);
    let mut picked = None;
    egui::Frame::new().fill(p.field).corner_radius(CornerRadius::same(RADIUS + 1)).inner_margin(Margin::same(2)).show(ui, |ui| {
        ui.spacing_mut().item_spacing.x = 2.0;
        ui.horizontal(|ui| {
            for (v, glyph, label, tip) in options {
                let on = value == *v;
                let color = if on { Some(p.on_accent) } else { None };
                let text = if glyph.is_empty() { WidgetText::from(RichText::new(*label).color(color.unwrap_or(Color32::PLACEHOLDER))) } else { with_icon(glyph, label, color, on) };
                let b = egui::Button::new(text).fill(if on { p.accent } else { Color32::TRANSPARENT }).stroke(Stroke::NONE).min_size(Vec2::new(0.0, 24.0));
                let r = ui.add(b);
                let r = if tip.is_empty() { r } else { hint(r, tip).on_hover_text(*tip) };
                if r.clicked() && !on {
                    picked = Some(*v);
                }
            }
        });
    });
    picked
}

// ---------------------------------------------------------------------------------------------
// The status bar's hint.

fn hint_id() -> egui::Id {
    egui::Id::new("status-hint")
}

/// Put `text` in the status bar while the pointer is on `r` (shown from the next frame).
pub fn hint(r: Response, text: &str) -> Response {
    if r.hovered() {
        r.ctx.data_mut(|d| d.insert_temp(hint_id(), text.to_owned()));
    }
    r
}

/// The hint set during the last frame, taken (the status bar shows it this frame).
pub fn take_hint(ctx: &egui::Context) -> Option<String> {
    ctx.data_mut(|d| d.remove_temp::<String>(hint_id()))
}

// ---------------------------------------------------------------------------------------------
// Shared widgets.

/// A section of an inspector: a header that folds, remembering whether it is open.
pub fn section<R>(ui: &mut Ui, title: &str, add: impl FnOnce(&mut Ui) -> R) -> Option<R> {
    let r = egui::CollapsingHeader::new(RichText::new(title).family(semibold())).default_open(true).show(ui, add).body_returned;
    ui.add_space(space::XS);
    r
}

/// A small heading over a group, such as the paint list's kinds: weak, small capitals.
pub fn group_label(ui: &mut Ui, text: &str) -> Response {
    ui.add_space(space::XS);
    let r = ui.label(RichText::new(text.to_uppercase()).size(size::SMALL).color(palette(ui).weak).family(semibold()));
    ui.add_space(2.0);
    r
}

/// A heading at the top of a side panel, with room on its right for buttons.
pub fn panel_title(ui: &mut Ui, text: &str, right: impl FnOnce(&mut Ui)) {
    ui.add_space(space::S);
    ui.horizontal(|ui| {
        ui.label(RichText::new(text).size(size::BODY + 2.0).family(semibold()));
        ui.with_layout(egui::Layout::right_to_left(Align::Center), right);
    });
    ui.add_space(space::XS);
}

/// One row of a list (the paint tools, the art): full width, `height` tall, lit while
/// `selected`, lit fainter under the pointer. `draw` paints its content in the rect given, in
/// the text colour given.
pub fn list_row(ui: &mut Ui, selected: bool, height: f32, draw: impl FnOnce(&Ui, Rect, Color32)) -> Response {
    let p = palette(ui);
    let (rect, r) = ui.allocate_exact_size(Vec2::new(ui.available_width(), height), Sense::click());
    let fill = if selected {
        p.selection
    } else if r.hovered() {
        p.hover
    } else {
        Color32::TRANSPARENT
    };
    ui.painter().rect_filled(rect, RADIUS, fill);
    let color = if selected { p.on_selection } else { p.text };
    draw(ui, rect, color);
    if r.hovered() {
        ui.ctx().set_cursor_icon(egui::CursorIcon::PointingHand);
    }
    r
}

/// Text cut to `width` with an ellipsis, laid out for painting.
pub fn one_line(ui: &Ui, text: &str, font: FontId, color: Color32, width: f32) -> Arc<egui::Galley> {
    let mut job = LayoutJob::simple_singleline(text.to_owned(), font, color);
    job.wrap = egui::text::TextWrapping { max_width: width.max(0.0), max_rows: 1, break_anywhere: true, overflow_character: Some('…') };
    ui.fonts(|f| f.layout_job(job))
}

/// How a message reads: information, a warning, a problem, or done and good.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Tone {
    Info,
    Warning,
    Error,
    Done,
}

/// A tone's icon and colour.
pub fn tone(ui: &Ui, t: Tone) -> (&'static str, Color32) {
    let p = palette(ui);
    match t {
        Tone::Info => (icons::INFO, p.weak),
        Tone::Warning => (icons::WARNING, p.warning),
        Tone::Error => (icons::WARNING_CIRCLE, p.danger),
        Tone::Done => (icons::CHECK_CIRCLE, p.success),
    }
}

/// A message with its tone's icon and colour, wrapped to the width there is.
pub fn message(ui: &mut Ui, t: Tone, text: impl Into<String>) -> Response {
    let (glyph, color) = tone(ui, t);
    let text = text.into();
    ui.horizontal_top(|ui| {
        ui.spacing_mut().item_spacing.x = space::S - 2.0;
        ui.label(icon(glyph).color(color).size(size::ICON - 1.0));
        let c = if t == Tone::Info { palette(ui).text } else { color };
        ui.add(egui::Label::new(RichText::new(text).color(c)).wrap())
    })
    .inner
}

/// A count against its limit: its label, a bar, `n of max`; amber when full, red over it.
pub fn meter(ui: &mut Ui, label: &str, n: usize, max: usize) {
    let p = palette(ui);
    ui.horizontal(|ui| {
        let size = Vec2::new(86.0, ui.spacing().interact_size.y);
        ui.allocate_ui_with_layout(size, egui::Layout::left_to_right(Align::Center), |ui| {
            ui.set_min_size(size);
            ui.label(RichText::new(label).color(p.weak));
        });
        let (rect, _) = ui.allocate_exact_size(Vec2::new((ui.available_width() - 70.0).max(40.0), 6.0), Sense::hover());
        ui.painter().rect_filled(rect, 3.0, p.field);
        let k = if max == 0 { 1.0 } else { (n as f32 / max as f32).min(1.0) };
        let fill = if n > max {
            p.danger
        } else if n == max {
            p.warning
        } else {
            p.accent
        };
        let mut bar = rect;
        bar.set_width(rect.width() * k);
        ui.painter().rect_filled(bar, 3.0, fill);
        ui.label(RichText::new(format!("{n} of {max}")).color(p.weak).size(size::SMALL + 1.0));
    });
}

/// A frame for a group of controls: a card, raised a little from the panel.
pub fn card(p: &Palette) -> egui::Frame {
    egui::Frame::new()
        .fill(p.raised)
        .stroke(Stroke::new(1.0_f32, p.border))
        .corner_radius(CornerRadius::same(WINDOW_RADIUS))
        .inner_margin(Margin::symmetric(space::M as i8, space::S as i8 + 2))
}

/// A sunken well, for the canvases.
pub fn well(p: &Palette) -> egui::Frame {
    egui::Frame::new().fill(p.field).inner_margin(Margin::same(space::M as i8))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// WCAG 2 relative luminance and contrast ratio.
    fn luminance(c: Color32) -> f64 {
        let ch = |v: u8| {
            let s = v as f64 / 255.0;
            if s <= 0.03928 {
                s / 12.92
            } else {
                ((s + 0.055) / 1.055).powf(2.4)
            }
        };
        0.2126 * ch(c.r()) + 0.7152 * ch(c.g()) + 0.0722 * ch(c.b())
    }

    fn contrast(a: Color32, b: Color32) -> f64 {
        let (x, y) = (luminance(a), luminance(b));
        (x.max(y) + 0.05) / (x.min(y) + 0.05)
    }

    #[test]
    fn text_meets_aa_contrast() {
        for (name, p) in [("dark", DARK), ("light", LIGHT)] {
            let pairs = [
                ("text on panel", p.text, p.panel),
                ("text on a control", p.text, p.raised),
                ("text on a hovered control", p.text, p.hover),
                ("text in a field", p.text, p.field),
                ("weak text on panel", p.weak, p.panel),
                ("on accent", p.on_accent, p.accent),
                ("on selection", p.on_selection, p.selection),
                ("success", p.success, p.panel),
                ("warning", p.warning, p.panel),
                ("danger", p.danger, p.panel),
                ("danger on a card", p.danger, p.raised),
            ];
            for (what, fg, bg) in pairs {
                let c = contrast(fg, bg);
                assert!(c >= 4.5, "{name} theme, {what}: {c:.2}:1, under AA's 4.5:1");
            }
        }
    }

    #[test]
    fn choices_round_trip() {
        for (c, _) in Choice::ALL {
            assert_eq!(Choice::parse(c.as_str()), c);
        }
        assert_eq!(Choice::parse("anything else"), Choice::System);
    }
}

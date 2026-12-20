//! Pictures of the window, drawn headless (egui_kittest on wgpu): the Map, Art and Levels
//! sides, dark and light, in out/editor/. Not a test of anything; run it to look at the editor:
//!
//! cargo test --release --manifest-path editor/Cargo.toml -- --ignored shots

use std::path::Path;

use eframe::egui;
use egui_kittest::Harness;

use crate::{find_root, rules::Rules, view::Arts, Editor, Mode};

#[test]
#[ignore = "writes pictures to look at, asserts nothing"]
fn shots() {
    let root = find_root().expect("the repo");
    let out = root.join("out/editor");
    std::fs::create_dir_all(&out).unwrap();
    for (theme, pref) in [("dark", egui::ThemePreference::Dark), ("light", egui::ThemePreference::Light)] {
        for (mode, name) in [(Mode::Map, "map"), (Mode::Art, "art"), (Mode::Levels, "levels")] {
            let r = root.clone();
            let mut h = Harness::builder().with_size([1240.0, 760.0]).wgpu().build_eframe(move |cc| {
                let rules = Rules::load(&r).unwrap();
                let arts = Arts::load(&r, &rules).unwrap();
                let start = Some(r.join("maps/start.txt"));
                let mut ed = Editor::new(cc, r, rules, arts, start);
                ed.mode = mode;
                ed
            });
            h.ctx.set_theme(pref);
            h.run_steps(4);
            let img = h.render().expect("render");
            let path = out.join(format!("{name}-{theme}.png"));
            img.save(&path).unwrap();
            println!("{}", Path::new(&path).display());
        }
    }
}

//! The walk-through: the game's view of a map, drawn in floats the way src/cast.s draws it
//! (doors set into the middle of their cells with frames beside them, the dark side on
//! east-west faces, sprites one cell square), for looking round a level before building it.
//! Not the cart's exact maths (tools/model.py is that): a preview.

use crate::art::{Art, PENS};
use crate::rules::{Rules, SIZE, STARTS};

pub const W: usize = 200;
pub const H: usize = 144;
const HORIZON: f32 = (H / 2) as f32;
/// The projection distance in pixels: 100 columns to the edge at 30 degrees.
const PROJ: f32 = 173.205_08;
const RADIUS: f32 = 0.25;
pub const WALK: f32 = 2.8; // cells a second
pub const TURN: f32 = 2.95; // radians a second (169 degrees)

/// The art the view needs, by texture type (walls 1.., then door, frame, exit) and by cell letter.
pub struct Arts {
    pub walls: Vec<Art>,
    pub door: Art,
    pub frame: Art,
    pub exit: Art,
    /// (letter, art, its file's name) for sprites, monsters and pickups: '.' in their art is clear.
    pub things: Vec<(char, Art, String)>,
}

impl Arts {
    pub fn load(root: &std::path::Path, r: &Rules) -> Result<Arts, String> {
        let art = |n: &str| Art::load(&root.join("art").join(format!("{n}.txt")));
        let mut things = vec![];
        for (i, ch) in r.sprites.chars().enumerate() {
            let name = format!("sprite{}", i + 1);
            things.push((ch, art(&name)?, name));
        }
        for (ch, name) in r.monsters.chars().chain(r.pickups.chars()).zip(&r.art) {
            things.push((ch, art(name)?, name.clone()));
        }
        Ok(Arts {
            walls: (1..=r.walls).map(|n| art(&format!("wall{n}"))).collect::<Result<_, _>>()?,
            door: art("door")?,
            frame: art("frame")?,
            exit: art("exit")?,
            things,
        })
    }

    /// A cell letter's art and whether its pen 0 is clear.
    pub fn of(&self, ch: char) -> Option<(&Art, bool)> {
        match ch {
            '#' => self.walls.first().map(|a| (a, false)),
            '1'..='9' => self.walls.get(ch as usize - '1' as usize).map(|a| (a, false)),
            'D' | 'L' => Some((&self.door, false)),
            'X' => Some((&self.exit, false)),
            _ => self.things.iter().find(|t| t.0 == ch).map(|t| (&t.1, true)),
        }
    }

    /// The art read from art/<name>.txt, when the view shows it: to change it in place.
    pub fn named(&mut self, name: &str) -> Option<&mut Art> {
        match name {
            "door" => Some(&mut self.door),
            "frame" => Some(&mut self.frame),
            "exit" => Some(&mut self.exit),
            _ => match name.strip_prefix("wall").and_then(|n| n.parse::<usize>().ok()) {
                Some(n) => self.walls.get_mut(n.wrapping_sub(1)),
                None => self.things.iter_mut().find(|t| t.2 == name).map(|t| &mut t.1),
            },
        }
    }
}

/// Where the walker stands: x, y in cells (y down the map), the angle in radians (0 east,
/// a quarter turn south), and which doors stand open (by cell).
pub struct Walker {
    pub x: f32,
    pub y: f32,
    pub a: f32,
    pub open: Vec<bool>,
}

fn is_wall(c: char) -> bool {
    c == '#' || c == 'X' || c.is_ascii_digit()
}

fn is_door(c: char) -> bool {
    c == 'D' || c == 'L'
}

impl Walker {
    /// At the map's start (^ > v <), or the middle when it has none.
    pub fn start(grid: &[char]) -> Walker {
        let (mut x, mut y, mut a) = (8.0, 8.0, -std::f32::consts::FRAC_PI_2);
        if let Some(i) = grid.iter().position(|c| STARTS.iter().any(|s| s.0 == *c)) {
            let byte = STARTS.iter().find(|s| s.0 == grid[i]).unwrap().1;
            x = (i % SIZE) as f32 + 0.5;
            y = (i / SIZE) as f32 + 0.5;
            a = byte as f32 / 256.0 * std::f32::consts::TAU;
        }
        Walker { x, y, a, open: vec![false; SIZE * SIZE] }
    }

    fn solid(&self, grid: &[char], r: &Rules, x: f32, y: f32) -> bool {
        if x < 0.0 || y < 0.0 || x >= SIZE as f32 || y >= SIZE as f32 {
            return true;
        }
        let i = y as usize * SIZE + x as usize;
        let c = grid[i];
        is_wall(c) || (is_door(c) && !self.open[i]) || r.sprites.contains(c)
    }

    /// Walk `d` cells ahead (negative: back) and slide along walls, as the game does: each
    /// axis on its own, stopping RADIUS short.
    pub fn walk(&mut self, grid: &[char], r: &Rules, d: f32) {
        let (dx, dy) = (self.a.cos() * d, self.a.sin() * d);
        let nx = self.x + dx;
        if !self.solid(grid, r, nx + RADIUS * dx.signum(), self.y) {
            self.x = nx;
        }
        let ny = self.y + dy;
        if !self.solid(grid, r, self.x, ny + RADIUS * dy.signum()) {
            self.y = ny;
        }
    }

    /// Open or shut the door in the cell ahead (the way faced, to the nearest quarter turn),
    /// unless the walker stands in it.
    pub fn use_door(&mut self, grid: &[char]) {
        let q = (self.a / std::f32::consts::FRAC_PI_2).round() as i32;
        let (dx, dy) = [(1, 0), (0, 1), (-1, 0), (0, -1)][q.rem_euclid(4) as usize];
        let (cx, cy) = (self.x as i32 + dx, self.y as i32 + dy);
        if (0..SIZE as i32).contains(&cx) && (0..SIZE as i32).contains(&cy) {
            let i = cy as usize * SIZE + cx as usize;
            if is_door(grid[i]) {
                self.open[i] = !self.open[i];
            }
        }
    }

    /// The view: W x H pixels, RGBA.
    pub fn draw(&self, grid: &[char], arts: &Arts) -> Vec<u8> {
        let mut px = vec![0u8; W * H * 4];
        let mut put = |x: usize, y: usize, pen: u8| {
            let o = (y * W + x) * 4;
            px[o..o + 3].copy_from_slice(&PENS[pen as usize]);
            px[o + 3] = 255;
        };
        let mut depth = [f32::MAX; W];
        for c in 0..W {
            let ofs = ((c as f32 + 0.5 - W as f32 / 2.0) / PROJ).atan();
            let (hit, d) = self.cast(grid, arts, self.a + ofs);
            let perp = (d * ofs.cos()).max(0.01);
            depth[c] = perp;
            let half = PROJ / 2.0 / perp;
            for y in 0..H {
                let fy = y as f32 + 0.5;
                let pen = if (fy - HORIZON).abs() >= half {
                    if fy < HORIZON { 0 } else { 1 }
                } else {
                    let v = (fy - (HORIZON - half)) / (2.0 * half);
                    let p = hit.0.at(hit.1, v);
                    if hit.2 { hit.0.dark(p) } else { p }
                };
                put(c, y, pen);
            }
        }
        // the sprites, far ones first, behind the walls nearer than them
        let (cos, sin) = (self.a.cos(), self.a.sin());
        let mut things: Vec<(f32, f32, &Art)> = vec![];
        for (i, &ch) in grid.iter().enumerate() {
            if let Some((art, true)) = arts.of(ch) {
                let (rx, ry) = ((i % SIZE) as f32 + 0.5 - self.x, (i / SIZE) as f32 + 0.5 - self.y);
                let z = rx * cos + ry * sin;
                if z > 0.25 {
                    things.push((z, (rx * -sin + ry * cos) / z, art));
                }
            }
        }
        things.sort_by(|a, b| b.0.total_cmp(&a.0));
        for (z, side, art) in things {
            let size = PROJ / z;
            let left = W as f32 / 2.0 + side * PROJ - size / 2.0;
            let top = HORIZON - size / 2.0;
            let (x0, x1) = (left.max(0.0) as usize, ((left + size).ceil().max(0.0) as usize).min(W));
            let (y0, y1) = (top.max(0.0) as usize, ((top + size).ceil() as usize).min(H));
            for x in x0..x1 {
                if depth[x] < z {
                    continue;
                }
                let u = (x as f32 + 0.5 - left) / size;
                if !(0.0..1.0).contains(&u) {
                    continue;
                }
                for y in y0..y1 {
                    let v = (y as f32 + 0.5 - top) / size;
                    if (0.0..1.0).contains(&v) {
                        let p = art.at(u, v);
                        if p != 0 {
                            put(x, y, p);
                        }
                    }
                }
            }
        }
        px
    }

    /// A ray at angle `a`: what it hits (art, across 0-1, dark side) and how far.
    fn cast<'a>(&self, grid: &[char], arts: &'a Arts, a: f32) -> ((&'a Art, f32, bool), f32) {
        let (rdx, rdy) = (a.cos(), a.sin());
        let (mut cx, mut cy) = (self.x as i32, self.y as i32);
        let dx = if rdx == 0.0 { f32::MAX } else { (1.0 / rdx).abs() };
        let dy = if rdy == 0.0 { f32::MAX } else { (1.0 / rdy).abs() };
        let (step_x, mut sx) = if rdx < 0.0 { (-1, (self.x - cx as f32) * dx) } else { (1, (cx as f32 + 1.0 - self.x) * dx) };
        let (step_y, mut sy) = if rdy < 0.0 { (-1, (self.y - cy as f32) * dy) } else { (1, (cy as f32 + 1.0 - self.y) * dy) };
        let frac = |v: f32| v - v.floor();
        let wall = |c: char| arts.of(c).map(|t| t.0).unwrap_or(&arts.walls[0]);
        for _ in 0..64 {
            let x_side = sx < sy;
            let d = if x_side { sx } else { sy };
            if x_side {
                sx += dx;
                cx += step_x;
            } else {
                sy += dy;
                cy += step_y;
            }
            if !(0..SIZE as i32).contains(&cx) || !(0..SIZE as i32).contains(&cy) {
                break;
            }
            let i = cy as usize * SIZE + cx as usize;
            let c = grid[i];
            if is_door(c) {
                // the door's plane across the middle of the cell, the way the ray came in
                let mid = d + if x_side { dx } else { dy } / 2.0;
                let next = if x_side { sy } else { sx };
                if mid < next && !self.open[i] {
                    let f = frac(if x_side { self.y + rdy * mid } else { self.x + rdx * mid });
                    let f = if (x_side && step_x < 0) || (!x_side && step_y > 0) { 1.0 - f } else { f };
                    return ((&arts.door, f, !x_side), mid);
                }
                if (sx < sy) == x_side {
                    continue; // out by the far face
                }
                // the wall beside: the frame, on the other axis
                let e = if x_side { sy } else { sx };
                let f = frac(if x_side { self.x + rdx * e } else { self.y + rdy * e });
                let f = if (x_side && step_y > 0) || (!x_side && step_x < 0) { 1.0 - f } else { f };
                return ((&arts.frame, f, x_side), e);
            }
            if is_wall(c) {
                let f = frac(if x_side { self.y + rdy * d } else { self.x + rdx * d });
                let f = if (x_side && step_x < 0) || (!x_side && step_y > 0) { 1.0 - f } else { f };
                return ((wall(c), f, !x_side), d);
            }
        }
        ((&arts.walls[0], 0.0, false), 64.0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::f32::consts::{FRAC_PI_2, PI};

    fn root() -> &'static std::path::Path {
        std::path::Path::new(env!("CARGO_MANIFEST_DIR")).parent().unwrap()
    }

    /// A box of brick with `cells` set: (x, y, letter).
    fn grid(cells: &[(usize, usize, char)]) -> Vec<char> {
        let mut g: Vec<char> = (0..SIZE * SIZE)
            .map(|i| if i % SIZE == 0 || i % SIZE == 15 || i / SIZE == 0 || i / SIZE == 15 { '#' } else { '.' })
            .collect();
        for &(x, y, c) in cells {
            g[y * SIZE + x] = c;
        }
        g
    }

    fn setup() -> (Rules, Arts) {
        let r = Rules::load(root()).unwrap();
        let a = Arts::load(root(), &r).unwrap();
        (r, a)
    }

    #[test]
    fn starts_at_the_start() {
        let w = Walker::start(&grid(&[(2, 14, '^')]));
        assert_eq!((w.x, w.y), (2.5, 14.5));
        assert!((w.a - 1.5 * PI).abs() < 1e-6, "north");
        assert_eq!(Walker::start(&grid(&[(3, 4, '>')])).a, 0.0);
    }

    #[test]
    fn walls_stop_the_walker_short() {
        let (r, _) = setup();
        let g = grid(&[]);
        let mut w = Walker { x: 1.5, y: 1.5, a: PI, open: vec![false; 256] };
        for _ in 0..20 {
            w.walk(&g, &r, 0.05);
        }
        assert!(w.x >= 1.25 && w.x < 1.3, "{}", w.x);
        // a solid sprite stops it too; a monster doesn't
        for (thing, stops) in [('a', true), ('M', false)] {
            let g = grid(&[(3, 1, thing)]);
            let mut w = Walker { x: 1.5, y: 1.5, a: 0.0, open: vec![false; 256] };
            for _ in 0..40 {
                w.walk(&g, &r, 0.05);
            }
            assert_eq!(w.x < 2.8, stops, "{thing}: {}", w.x);
        }
        // a shut door stops it; opened, it walks through
        let g = grid(&[(3, 0, '#'), (3, 2, '#'), (3, 1, 'D')]);
        for open in [false, true] {
            let mut w = Walker { x: 1.5, y: 1.5, a: 0.0, open: vec![false; 256] };
            w.open[SIZE + 3] = open;
            for _ in 0..60 {
                w.walk(&g, &r, 0.05);
            }
            assert_eq!(w.x > 4.0, open, "{}", w.x);
        }
    }

    #[test]
    fn rays_meet_walls_and_doors() {
        let (_, arts) = setup();
        let g = grid(&[(8, 7, '3'), (8, 9, '3'), (8, 8, 'D')]);
        let mut w = Walker { x: 1.5, y: 8.5, a: 0.0, open: vec![false; 256] };
        // the shut door, set into the middle of its cell
        let ((art, f, dark), d) = w.cast(&g, &arts, 0.0);
        assert!(std::ptr::eq(art, &arts.door) && !dark);
        assert!((d - 7.0).abs() < 1e-4 && (f - 0.5).abs() < 1e-4, "{d} {f}");
        // a ray steep enough to leave the door's cell by its side: the frame, dark
        let ((art, _, dark), d) = w.cast(&g, &arts, 0.075);
        assert!(std::ptr::eq(art, &arts.frame) && dark, "{d}");
        // Space in front of it opens it: on to the far wall
        w.x = 7.5;
        w.use_door(&g);
        assert!(w.open[8 * SIZE + 8]);
        let ((art, _, _), d) = w.cast(&g, &arts, 0.0);
        assert!(std::ptr::eq(art, &arts.walls[0]) && (d - 7.5).abs() < 1e-4, "{d}");
        // north-south faces are the dark side
        let ((_, _, dark), d) = w.cast(&g, &arts, -FRAC_PI_2);
        assert!(dark && (d - 7.5).abs() < 1e-4, "{d}");
    }

    #[test]
    fn walls_in_the_view_shrink_with_distance() {
        let (_, arts) = setup();
        let g = grid(&[]);
        // the height of the middle column's wall, in rows not ceiling or floor pens
        let tall = |x: f32| {
            let px = Walker { x, y: 8.5, a: 0.0, open: vec![false; 256] }.draw(&g, &arts);
            let col: Vec<&[u8]> = (0..H).map(|y| &px[(y * W + 100) * 4..(y * W + 100) * 4 + 3]).collect();
            let top = col.iter().position(|p| *p != PENS[0]).unwrap();
            let bottom = H - col.iter().rev().position(|p| *p != PENS[1]).unwrap();
            bottom - top
        };
        // half-height PROJ / 2 / distance either side of the horizon (less any rows of the
        // art in the ceiling's or floor's pen at its top or bottom, a texel row each at most)
        for d in [1.5, 4.5, 9.5] {
            let (want, got) = (PROJ / d, tall(15.0 - d) as f32);
            assert!(got <= want + 1.0 && got >= want * 14.0 / 16.0, "{d}: {got} of {want}");
        }
    }
}

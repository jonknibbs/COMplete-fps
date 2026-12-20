//! The game's art (art/*.txt: rows of '.' '-' '+' '#', pens 0-3) and the LCD's pens. A wall
//! file can instead be a shade, the one line `shade L D`: a plain wall, pen L on its light
//! side and D on its dark (tools/tables.py's read_wall).

use std::path::Path;

/// The emulator's LCD pens 0-3, lightest first.
pub const PENS: [[u8; 3]; 4] = [[0xDF, 0xFF, 0x8F], [0x6F, 0x8F, 0x4F], [0x0F, 0x4F, 0x2F], [0, 0, 0]];
/// A wall's dark side (PEN_DARK): each pen one darker but pen 0.
pub const DARK: [u8; 4] = [0, 2, 3, 3];
/// The characters for pens 0-3.
pub const CHARS: [char; 4] = ['.', '-', '+', '#'];
/// A wall's size, in texels: a shade's rows are this, all its light pen.
pub const TEX_W: usize = 8;
pub const TEX_H: usize = 16;

/// A picture: rows of pens.
#[derive(Clone, PartialEq)]
pub struct Art {
    pub rows: Vec<Vec<u8>>,
    /// A shade's light and dark pens (its rows are all the light one), or None: a picture.
    pub shade: Option<(u8, u8)>,
    /// The file's comment lines (';'), kept when it is saved.
    pub notes: Vec<String>,
}

fn pen(c: char) -> u8 {
    match c {
        '-' => 1,
        '+' => 2,
        '#' => 3,
        _ => 0,
    }
}

impl Art {
    pub fn load(path: &Path) -> Result<Art, String> {
        let text = std::fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
        Art::parse(&text).map_err(|e| format!("{}: {e}", path.display()))
    }

    pub fn parse(text: &str) -> Result<Art, String> {
        let notes = text.lines().filter(|l| l.starts_with(';')).map(String::from).collect();
        let body: Vec<&str> = text.lines().filter(|l| !l.starts_with(';') && !l.trim().is_empty()).collect();
        if let Some(rest) = body.first().and_then(|l| l.strip_prefix("shade")) {
            let p: Vec<char> = rest.split_whitespace().flat_map(|w| w.chars()).collect();
            if body.len() != 1 || p.len() != 2 || p.iter().any(|c| !CHARS.contains(c)) {
                return Err("a shade is one line, `shade L D`, L and D each . - + or #".into());
            }
            let (light, dark) = (pen(p[0]), pen(p[1]));
            return Ok(Art { rows: vec![vec![light; TEX_W]; TEX_H], shade: Some((light, dark)), notes });
        }
        let rows: Vec<Vec<u8>> = body.iter().map(|l| l.chars().map(pen).collect()).collect();
        if rows.is_empty() {
            return Err("no rows".into());
        }
        Ok(Art { rows, shade: None, notes })
    }

    /// The file's text: its notes, then its rows (or its shade's line).
    pub fn text(&self) -> String {
        let mut out = String::new();
        for n in &self.notes {
            out.push_str(n);
            out.push('\n');
        }
        match self.shade {
            Some((l, d)) => out.push_str(&format!("shade {} {}\n", CHARS[l as usize], CHARS[d as usize])),
            None => {
                for row in &self.rows {
                    out.extend(row.iter().map(|&p| CHARS[p as usize]));
                    out.push('\n');
                }
            }
        }
        out
    }

    pub fn w(&self) -> usize {
        self.rows[0].len()
    }

    pub fn h(&self) -> usize {
        self.rows.len()
    }

    /// The pen at (u, v) in 0..1.
    pub fn at(&self, u: f32, v: f32) -> u8 {
        let x = ((u * self.w() as f32) as usize).min(self.w() - 1);
        let y = ((v * self.h() as f32) as usize).min(self.h() - 1);
        self.rows[y][x]
    }

    /// Pen p on a wall's dark side: a shade's dark pen, else each pen one darker.
    pub fn dark(&self, p: u8) -> u8 {
        match self.shade {
            Some((_, d)) => d,
            None => DARK[p as usize],
        }
    }

    /// The first comment line's words up to its first stop: what it is.
    pub fn describe(path: &Path) -> String {
        let text = std::fs::read_to_string(path).unwrap_or_default();
        let first = text.lines().next().unwrap_or("").trim_start_matches(';').trim();
        let what = first.split_once(':').map(|(_, w)| w).unwrap_or(first);
        let what = what.split(['(', '.', ',']).next().unwrap_or("").trim();
        what.trim_start_matches("a ").trim_start_matches("an ").to_string()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_picture_and_a_shade_read_and_write_back() {
        let pic = "; a note\n-+\n#-\n";
        let a = Art::parse(pic).unwrap();
        assert_eq!((a.rows.clone(), a.shade), (vec![vec![1, 2], vec![3, 1]], None));
        assert_eq!(a.text(), pic);
        let shade = "; slate\nshade + #\n";
        let s = Art::parse(shade).unwrap();
        assert_eq!(s.shade, Some((2, 3)));
        assert_eq!((s.w(), s.h(), s.rows[5][3]), (TEX_W, TEX_H, 2));
        assert_eq!((s.dark(2), a.dark(1)), (3, 2));
        assert_eq!(s.text(), shade);
        assert!(Art::parse("shade + x\n").is_err());
        assert!(Art::parse("shade + #\n--\n").is_err());
    }

    #[test]
    fn the_repos_shades_parse() {
        let root = Path::new(env!("CARGO_MANIFEST_DIR")).parent().unwrap();
        for n in 1..=9 {
            let p = root.join(format!("art/wall{n}.txt"));
            if p.exists() {
                let a = Art::load(&p).unwrap();
                assert_eq!((a.w(), a.h()), (TEX_W, TEX_H), "wall{n}");
            }
        }
    }
}

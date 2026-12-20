//! The game's art (art/*.txt: rows of '.' '-' '+' '#', pens 0-3) and the LCD's pens.

use std::path::Path;

/// The emulator's LCD pens 0-3, lightest first.
pub const PENS: [[u8; 3]; 4] = [[0xDF, 0xFF, 0x8F], [0x6F, 0x8F, 0x4F], [0x0F, 0x4F, 0x2F], [0, 0, 0]];
/// A wall's dark side (PEN_DARK): each pen one darker but pen 0.
pub const DARK: [u8; 4] = [0, 2, 3, 3];

/// A picture: rows of pens.
#[derive(Clone)]
pub struct Art {
    pub rows: Vec<Vec<u8>>,
}

impl Art {
    pub fn load(path: &Path) -> Result<Art, String> {
        let text = std::fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
        let rows: Vec<Vec<u8>> = text
            .lines()
            .filter(|l| !l.starts_with(';') && !l.is_empty())
            .map(|l| l.chars().map(|c| match c { '-' => 1, '+' => 2, '#' => 3, _ => 0 }).collect())
            .collect();
        if rows.is_empty() {
            return Err(format!("{}: no rows", path.display()));
        }
        Ok(Art { rows })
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

    /// The first comment line's words up to its first stop: what it is.
    pub fn describe(path: &Path) -> String {
        let text = std::fs::read_to_string(path).unwrap_or_default();
        let first = text.lines().next().unwrap_or("").trim_start_matches(';').trim();
        let what = first.split_once(':').map(|(_, w)| w).unwrap_or(first);
        let what = what.split(['(', '.', ',']).next().unwrap_or("").trim();
        what.trim_start_matches("a ").trim_start_matches("an ").to_string()
    }
}

//! Per-combo equity for the scorer: hero's showdown share against each villain
//! holding, over every runout (or one shared sample of runouts when the work
//! exceeds the budget). Cards are indexed rank * 4 + suit, deuce = 0.

use pyo3::prelude::*;

/// Suit masks and rank counts of some cards; shared board cards are added
/// once per runout and each holding is added to a copy.
#[derive(Clone, Copy, Default)]
struct Cards {
    suit: [u16; 4],
    count: [u8; 13],
}

impl Cards {
    fn add(&mut self, c: u8) {
        self.suit[(c & 3) as usize] |= 1 << (c >> 2);
        self.count[(c >> 2) as usize] += 1;
    }
    fn with(mut self, a: u8, b: u8) -> u32 {
        self.add(a);
        self.add(b);
        value(&self.suit, &self.count)
    }
}

fn rank7(cards: &[u8; 7]) -> u32 {
    let mut h = Cards::default();
    for &c in cards {
        h.add(c);
    }
    value(&h.suit, &h.count)
}

/// Hand value; higher wins. Category in the top bits, then ranks 4 bits each.
fn value(suit: &[u16; 4], count: &[u8; 13]) -> u32 {
    for &m in suit {
        if m.count_ones() >= 5 {
            if let Some(hi) = straight(m) {
                return (8 << 24) | hi;
            }
            return (5 << 24) | top(m, 5);
        }
    }
    let (mut any, mut pairs, mut trips, mut quads) = (0u16, 0u16, 0u16, 0u16);
    for r in 0..13 {
        let bit = 1 << r;
        match count[r] {
            0 => continue,
            1 => {}
            2 => pairs |= bit,
            3 => trips |= bit,
            _ => quads |= bit,
        }
        any |= bit;
    }
    if quads != 0 {
        let q = high(quads);
        return (7 << 24) | (q << 4) | top(any & !(1 << q), 1);
    }
    if trips != 0 {
        let t = high(trips);
        let rest = (trips & !(1 << t)) | pairs;
        if rest != 0 {
            return (6 << 24) | (t << 4) | high(rest);
        }
    }
    if let Some(hi) = straight(any) {
        return (4 << 24) | hi;
    }
    if trips != 0 {
        let t = high(trips);
        return (3 << 24) | (t << 8) | top(any & !(1 << t), 2);
    }
    if pairs.count_ones() >= 2 {
        let a = high(pairs);
        let b = high(pairs & !(1 << a));
        return (2 << 24) | (a << 8) | (b << 4) | top(any & !(1 << a) & !(1 << b), 1);
    }
    if pairs != 0 {
        let p = high(pairs);
        return (1 << 24) | (p << 12) | top(any & !(1 << p), 3);
    }
    top(any, 5)
}

fn high(m: u16) -> u32 {
    15 - m.leading_zeros()
}

/// The `n` highest ranks in `m`, packed 4 bits each, highest first.
fn top(mut m: u16, n: u32) -> u32 {
    let mut out = 0;
    for _ in 0..n {
        let r = high(m);
        out = (out << 4) | r;
        m &= !(1 << r);
    }
    out
}

/// Highest card of the best straight in a rank mask; the wheel counts as a five.
fn straight(m: u16) -> Option<u32> {
    let s = ((m as u32) << 1) | ((m as u32 >> 12) & 1); // ace also plays low
    let run = s & (s >> 1) & (s >> 2) & (s >> 3) & (s >> 4);
    if run == 0 { None } else { Some(31 - run.leading_zeros() + 4) }
}

struct Rng(u64);
impl Rng {
    fn below(&mut self, n: usize) -> usize {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 % n as u64) as usize
    }
}

fn choose(n: u64, k: u64) -> u64 {
    (0..k).fold(1, |acc, i| acc * (n - i) / (i + 1))
}

/// Runouts are split into this many chunks, each with its own RNG stream,
/// so a sampled table is the same whatever the core count.
const CHUNKS: usize = 16;

/// Hero's equity against each combo, in input order.
#[pyfunction]
fn combo_equities(py: Python<'_>, hero: Vec<u8>, board: Vec<u8>, combos: Vec<(u8, u8)>,
                  budget: u64, seed: u64) -> PyResult<Vec<f64>> {
    py.allow_threads(|| Ok(table(&hero, &board, &combos, budget, seed)))
}

fn table(hero: &[u8], board: &[u8], combos: &[(u8, u8)], budget: u64, seed: u64) -> Vec<f64> {
    let dead: u64 = hero.iter().chain(board).fold(0, |m, &c| m | 1 << c);
    let pool: Vec<u8> = (0..52).filter(|c| dead & (1 << c) == 0).collect();
    let need = 5 - board.len();
    let n = combos.len();
    let total = choose(pool.len() as u64, need as u64);
    let exact = total * n as u64 <= budget;
    let runouts: Vec<Vec<u8>> = if exact {
        combinations(&pool, need)
    } else {
        let samples = (budget / n.max(1) as u64).max(1) as usize;
        let mut out = Vec::with_capacity(samples);
        for chunk in 0..CHUNKS {
            let mut rng = Rng((seed ^ (chunk as u64 + 1)).wrapping_mul(0x9E3779B97F4A7C15) | 1);
            let mut deck = pool.clone();
            for _ in 0..(samples + CHUNKS - 1 - chunk) / CHUNKS {
                for k in 0..need {
                    let j = k + rng.below(deck.len() - k);
                    deck.swap(k, j);
                }
                out.push(deck[..need].to_vec());
            }
        }
        out
    };
    let threads = std::thread::available_parallelism().map_or(1, |t| t.get()).min(CHUNKS);
    let per = runouts.len().div_ceil(threads).max(1);
    let parts: Vec<(Vec<f64>, Vec<u32>)> = std::thread::scope(|sc| {
        runouts.chunks(per).map(|part| sc.spawn(move || {
            let mut score = vec![0.0f64; n];
            let mut seen = vec![0u32; n];
            for extra in part {
                let mut shared = Cards::default();
                for &c in board.iter().chain(extra) {
                    shared.add(c);
                }
                let drawn = extra.iter().fold(0u64, |m, &c| m | 1 << c);
                let hv = shared.with(hero[0], hero[1]);
                for (j, &(a, b)) in combos.iter().enumerate() {
                    if drawn & ((1u64 << a) | (1u64 << b)) != 0 {
                        continue;
                    }
                    let vv = shared.with(a, b);
                    score[j] += if hv > vv { 1.0 } else if hv == vv { 0.5 } else { 0.0 };
                    seen[j] += 1;
                }
            }
            (score, seen)
        })).collect::<Vec<_>>().into_iter().map(|t| t.join().unwrap()).collect()
    });
    (0..n).map(|j| {
        let s: f64 = parts.iter().map(|p| p.0[j]).sum();
        let k: u32 = parts.iter().map(|p| p.1[j]).sum();
        if k > 0 { s / k as f64 } else { 0.5 }
    }).collect()
}

/// Every `k`-card subset of `pool`.
fn combinations(pool: &[u8], k: usize) -> Vec<Vec<u8>> {
    let mut out = Vec::new();
    let mut idx: Vec<usize> = (0..k).collect();
    if k > pool.len() {
        return out;
    }
    loop {
        out.push(idx.iter().map(|&i| pool[i]).collect());
        let Some(i) = (0..k).rev().find(|&i| idx[i] < pool.len() - k + i) else { break };
        idx[i] += 1;
        for j in i + 1..k {
            idx[j] = idx[j - 1] + 1;
        }
    }
    out
}

#[pyfunction]
fn rank(cards: Vec<u8>) -> u32 {
    let mut c = [0u8; 7];
    c.copy_from_slice(&cards[..7]);
    rank7(&c)
}

#[pymodule]
fn poker_native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(combo_equities, m)?)?;
    m.add_function(wrap_pyfunction!(rank, m)?)?;
    Ok(())
}

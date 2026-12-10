/// Count undirected edges using their lexicographically ordered 32-bit endpoints.
pub fn packed_edge_counts(edges: &[u32]) -> Result<(Vec<u64>, Vec<isize>), &'static str> {
    let pairs = edges.chunks_exact(2);
    if !pairs.remainder().is_empty() {
        return Err("Each edge must have two endpoints.");
    }
    let mut keys: Vec<_> = pairs
        .map(|edge| (u64::from(edge[0].min(edge[1])) << 32) | u64::from(edge[0].max(edge[1])))
        .collect();
    keys.sort_unstable();

    let mut unique = Vec::new();
    let mut counts = Vec::new();
    for run in keys.chunk_by(|left, right| left == right) {
        unique.push(run[0]);
        counts.push(run.len() as isize);
    }
    Ok((unique, counts))
}

#[cfg(test)]
mod tests {
    use super::packed_edge_counts;

    #[test]
    fn counts_reversed_and_maximum_endpoints_in_order() {
        let (edges, counts) = packed_edge_counts(&[u32::MAX, 0, 8, 3, 0, u32::MAX]).unwrap();
        assert_eq!(edges, [u32::MAX as u64, (3 << 32) | 8]);
        assert_eq!(counts, [2, 1]);
    }
}

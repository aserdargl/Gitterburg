"""Find the nearest plate-plane alignment along each axis during a drag."""

ALIGNMENT_TOLERANCE_PX = 5
ALIGNMENT_NEIGHBOR_PX = 42
ALIGNMENT_EXTENSION_PX = 16


def alignment_guides(moving, targets, scale):
    """Return up to two short guides in plate scene coordinates."""
    targets = tuple(targets)
    tolerance = ALIGNMENT_TOLERANCE_PX / scale
    neighbor = ALIGNMENT_NEIGHBOR_PX / scale
    extension = ALIGNMENT_EXTENSION_PX / scale
    guides = []
    for vertical in (True, False):
        start, end, cross_start, cross_end = _axes(moving, vertical)
        best = None
        segment = None
        for target in targets:
            first, last, cross_first, cross_last = _axes(target, vertical)
            gap = max(cross_start - cross_last, cross_first - cross_end, 0)
            if gap > neighbor:
                continue
            center = ((start + end) / 2, (first + last) / 2)
            edges = ((a, b) for a in (start, end) for b in (first, last))
            for source, reference in (center, *edges):
                distance = abs(source - reference)
                score = (distance, gap)
                if distance <= tolerance and (best is None or score < best):
                    best = score
                    low = min(cross_start, cross_first) - extension
                    high = max(cross_end, cross_last) + extension
                    segment = ((reference, low), (reference, high)) if vertical else ((low, reference), (high, reference))
        if segment is not None:
            guides.append(segment)
    return tuple(guides)


def _axes(bounds, vertical):
    x = bounds.left(), bounds.right()
    y = bounds.top(), bounds.bottom()
    return (*x, *y) if vertical else (*y, *x)

"""Deterministic layout for the negotiation map, in normalized [0, 1] coordinates.

No physics: the same graph state always produces the same picture, so a before/after
comparison shows only what actually changed. The user is always on the left.

- Principals sit at the left and right edges of the center line; their BATNAs sit below them.
- Issues sit on the center line; x shows which side is predicted to win them.
- Stakeholders sit above and below (alternating by their order, so a stakeholder never
  jumps rows); x shows which side they lean toward.
"""

from __future__ import annotations

from .case_schemas import GraphNode, GraphState

USER_X, COUNTERPART_X = 0.08, 0.92
CENTER_Y = 0.5
BATNA_Y = 0.8
STAKEHOLDER_ROWS = {"top": (0.14, 0.3), "bottom": (0.86, 0.7)}  # outer lane first
STAKEHOLDER_SPAN = (0.22, 0.78)
ISSUE_SPAN = (0.24, 0.76)
MIN_GAP_STAKEHOLDER = 0.15
MIN_GAP_ISSUE = 0.17  # chips are up to 160 units wide on a 1000-wide canvas
LANE_CAPACITY = 3


def toward_user(leaning: float, user_side: str) -> float:
    """-1 = fully with the user, +1 = fully with the counterpart."""
    return leaning if user_side == "p1" else -leaning


def _spread(xs: list[float], lo: float, hi: float, gap: float) -> list[float]:
    """Push sorted positions apart to at least `gap`, keeping them inside [lo, hi]."""
    if not xs:
        return xs
    order = sorted(range(len(xs)), key=lambda i: (xs[i], i))
    placed = [min(max(xs[i], lo), hi) for i in order]
    for j in range(1, len(placed)):
        placed[j] = max(placed[j], placed[j - 1] + gap)
    overflow = placed[-1] - hi
    if overflow > 0:
        placed = [x - overflow for x in placed]
        for j in range(len(placed) - 2, -1, -1):
            placed[j] = min(placed[j], placed[j + 1] - gap)
    if placed[0] < lo:  # Too many to fit with the full gap: distribute evenly.
        step = (hi - lo) / max(1, len(placed) - 1)
        placed = [lo + j * step for j in range(len(placed))]
    result = [0.0] * len(xs)
    for rank, i in enumerate(order):
        result[i] = round(placed[rank], 4)
    return result


def _axis_x(node: GraphNode, user_side: str, span: tuple[float, float]) -> float:
    mid, half = (span[0] + span[1]) / 2, (span[1] - span[0]) / 2
    return mid + half * toward_user(node.leaning, user_side)


def layout(graph: GraphState) -> GraphState:
    user = graph.user_side
    nodes = [n.model_copy() for n in graph.nodes]

    for n in nodes:
        if n.kind == "principal":
            n.x, n.y = (USER_X if n.owner == user else COUNTERPART_X), CENTER_Y
        elif n.kind == "batna":
            n.x, n.y = (USER_X if n.owner == user else COUNTERPART_X), BATNA_Y

    issues = [n for n in nodes if n.kind == "issue"]
    for n, x in zip(issues, _spread([_axis_x(n, user, ISSUE_SPAN) for n in issues], *ISSUE_SPAN, MIN_GAP_ISSUE)):
        n.x, n.y = x, CENTER_Y

    stakeholders = [n for n in nodes if n.kind == "stakeholder"]
    rows: dict[str, list[GraphNode]] = {"top": [], "bottom": []}
    for index, n in enumerate(stakeholders):
        rows["top" if index % 2 == 0 else "bottom"].append(n)
    for row, members in rows.items():
        outer_y, inner_y = STAKEHOLDER_ROWS[row]
        lanes = [members[:LANE_CAPACITY], members[LANE_CAPACITY:]]
        for lane, y in zip(lanes, (outer_y, inner_y)):
            xs = _spread([_axis_x(n, user, STAKEHOLDER_SPAN) for n in lane], *STAKEHOLDER_SPAN, MIN_GAP_STAKEHOLDER)
            for n, x in zip(lane, xs):
                n.x, n.y = x, y

    return graph.model_copy(update={"nodes": nodes})

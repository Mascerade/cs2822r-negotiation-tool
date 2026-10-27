from __future__ import annotations

import itertools

from app.case_schemas import DealStrip, GraphNode, GraphState
from app.graph_layout import COUNTERPART_X, USER_X, layout


def _graph(user_side="p1", leanings=(-0.9, -0.45, 0.0, 0.45, 0.9, 0.0), issues=(0.0, 0.0, 0.45, -0.45)) -> GraphState:
    nodes = [
        GraphNode(id="p1", kind="principal", label="P1", owner="p1", size=1, leaning=-1),
        GraphNode(id="p2", kind="principal", label="P2", owner="p2", size=1, leaning=1),
        GraphNode(id="batna_p1", kind="batna", label="B1", owner="p1", size=0.5),
        GraphNode(id="batna_p2", kind="batna", label="B2", owner="p2", size=0.5),
    ]
    nodes += [GraphNode(id=f"s{i}", kind="stakeholder", label=f"S{i}", size=0.5, leaning=v) for i, v in enumerate(leanings)]
    nodes += [GraphNode(id=f"i{i}", kind="issue", label=f"I{i}", size=0.5, leaning=v) for i, v in enumerate(issues)]
    return GraphState(user_side=user_side, nodes=nodes, edges=[], deal=DealStrip(user_walkaway=0.6, counterpart_band=(0.3, 0.5), predicted=0.4))


def _pos(graph: GraphState) -> dict[str, tuple[float, float]]:
    return {n.id: (n.x, n.y) for n in graph.nodes}


def test_layout_is_deterministic():
    assert _pos(layout(_graph())) == _pos(layout(_graph()))


def test_user_is_always_on_the_left():
    assert _pos(layout(_graph(user_side="p1")))["p1"][0] == USER_X
    assert _pos(layout(_graph(user_side="p2")))["p2"][0] == USER_X
    assert _pos(layout(_graph(user_side="p2")))["p1"][0] == COUNTERPART_X


def test_stakeholder_x_follows_leaning_toward_user():
    pos = _pos(layout(_graph(leanings=(-0.9, 0.9))))
    assert pos["s0"][0] < pos["s1"][0]  # s0 leans to p1, the user
    flipped = _pos(layout(_graph(user_side="p2", leanings=(-0.9, 0.9))))
    assert flipped["s0"][0] > flipped["s1"][0]


def test_stakeholders_keep_their_row_when_leaning_changes():
    before = _pos(layout(_graph(leanings=(-0.9, 0.0))))
    after = _pos(layout(_graph(leanings=(0.9, 0.0))))
    assert before["s0"][1] == after["s0"][1]


def test_no_overlaps_at_maximum_size():
    graph = layout(_graph(leanings=(0.0,) * 6, issues=(0.0,) * 4))
    for a, b in itertools.combinations(graph.nodes, 2):
        if a.y == b.y:
            assert abs(a.x - b.x) >= 0.1, (a.id, b.id)


def test_positions_stay_in_bounds():
    for n in layout(_graph(leanings=(0.9,) * 6, issues=(0.9,) * 4)).nodes:
        assert 0 <= n.x <= 1 and 0 <= n.y <= 1

"""Verify one Split groups warnings for every broken Tack."""

import sys

import scriptcontext as sc

sys.modules.pop("common", None)
from common import run_flow_step

STICKY_KEY = "Tack.SplitMultipleWarning"


def collect_split_multiple_warning():
    from tack.links import repository, state

    doc = sc.doc
    info = sc.sticky.pop(STICKY_KEY)
    remaining_link_ids = [
        link_id
        for link_id in info["link_ids"]
        if repository.read_link(doc, link_id, include_invalid=True) is not None
    ]
    assert info["warning"]["calls"] == [2], (
        "Expected one grouped invalid-Tack warning for two relationships"
    )
    assert not remaining_link_ids, "Split left active Tacks"
    assert not state.states(doc, create=False), "Split left runtime Tack state active"
    return {
        "warning_calls": info["warning"]["calls"],
        "remaining_link_ids": remaining_link_ids,
        "runtime_count": len(state.states(doc, create=False)),
    }


run_flow_step("split_multiple_warning_collect", collect_split_multiple_warning)

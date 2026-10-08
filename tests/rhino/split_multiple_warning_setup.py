"""Prepare two Tacks sharing a Split endpoint and capture grouped warning."""

import sys

import Rhino
import rhinoscriptsyntax as rs
import scriptcontext as sc

sys.modules.pop("common", None)
from common import (
    add_circle,
    circular_plane_definition,
    cleanup,
    mark_test_object,
    run_flow_step,
)

STICKY_KEY = "Tack.SplitMultipleWarning"


def setup_split_multiple_warning():
    from tack.links import repository, runtime, solver, state

    doc = sc.doc
    cleanup(doc)
    parent_id = add_circle(doc, Rhino.Geometry.Point3d(0, 0, 0), radius=5.0)
    child_ids = (
        add_circle(doc, Rhino.Geometry.Point3d(0, 0, 0), radius=1.0),
        add_circle(doc, Rhino.Geometry.Point3d(10, 0, 0), radius=1.0),
    )
    links = []
    for child_id in child_ids:
        link = repository.create(
            doc,
            parent_id,
            child_id,
            circular_plane_definition(parent_id),
            circular_plane_definition(child_id),
        )
        assert link is not None, "Could not create Tack"
        assert runtime.install(doc, link) is not None, "Could not install Tack"
        links.append(link)
    cutter_id = doc.Objects.AddLine(
        Rhino.Geometry.Point3d(-6, 0, 0),
        Rhino.Geometry.Point3d(6, 0, 0),
    )
    mark_test_object(doc, cutter_id)
    assert len(state.states(doc, create=False)) == 2, "Expected two active Tacks"

    warning = {"calls": []}

    def record_warning(count=1):
        warning["calls"].append(count)

    solver._show_invalid_alert = record_warning  # ty: ignore[invalid-assignment]
    sc.sticky[STICKY_KEY] = {
        "link_ids": [link.link_id for link in links],
        "warning": warning,
    }

    rs.UnselectAllObjects()
    assert rs.SelectObject(parent_id), "Could not select shared parent"
    return {"cutter_id": str(cutter_id)}


run_flow_step("split_multiple_warning_setup", setup_split_multiple_warning)

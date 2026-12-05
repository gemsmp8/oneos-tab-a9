#!/usr/bin/env python3
"""Regression check for the recovery buttons in every setup activity layout variant."""

from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "app-android/app/src/full/res"

actions = RES / "layout/setup_actions.xml"
action_root = ET.parse(actions).getroot()
ids = {element.attrib.get("{http://schemas.android.com/apk/res/android}id", "") for element in action_root.iter()}
assert any(value.endswith("/setup_primary") for value in ids), "setup primary action is missing"
assert any(value.endswith("/setup_secondary") for value in ids), "setup secondary action is missing"

layouts = sorted(RES.glob("layout*/activity_setup_progress.xml"))
assert layouts, "no setup activity layouts found"
for path in layouts:
    root = ET.parse(path).getroot()
    includes = {
        element.attrib.get("layout", "").removeprefix("@layout/")
        for element in root.iter()
        if element.tag == "include"
    }
    assert "setup_actions" in includes, f"{path.relative_to(ROOT)} omits the setup recovery/action footer"

print(f"Verified setup actions in {len(layouts)} activity layout variants.")

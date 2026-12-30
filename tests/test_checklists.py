from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
BASE_URL = "https://inst.yablonskyy.com/"


def load(name):
    return yaml.safe_load((ROOT / "config" / name).read_text(encoding="utf-8"))


def test_checklist_mapping_is_deliverable():
    offers = {o["id"]: o for o in load("brand.yml")["offers"]}
    seen = set()
    for c in load("checklists.yml")["checklists"]:
        assert (ROOT / c["file"]).read_bytes().startswith(b"%PDF")
        text = c["dm_text"].replace("{link}", BASE_URL + c["file"])
        assert len(text.encode()) <= 1000   # Instagram Messaging API limit
        assert all(k == k.lower() for k in c["keywords"])
        assert not seen & set(c["keywords"])
        seen |= set(c["keywords"])
        cta = offers[c["offer"]]["caption_cta"].lower()
        assert any(k in cta for k in c["keywords"])   # the promised word works

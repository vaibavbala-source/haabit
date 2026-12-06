"""Checks for the phone <-> PC merge. Run: python pc/test_merge.py"""
from habitloop_pc import merge

H = lambda i, u, name="x": {"id": i, "name": name, "u": u}

# newest edit of the same habit wins, new items from both sides are kept
m = merge({"habits": [H("a", 5, "old")]}, {"habits": [H("a", 9, "new"), H("b", 1)]})
assert [h["name"] for h in m["habits"]] == ["new", "x"]

# a deletion beats older edits but not newer ones (undo / re-add after delete)
m = merge({"habits": [H("a", 5)], "del": {}}, {"habits": [], "del": {"a": 7}})
assert m["habits"] == [] and m["del"]["a"] == 7
m = merge({"habits": [H("a", 9)]}, {"habits": [], "del": {"a": 7}})
assert len(m["habits"]) == 1

# log cells: newer timestamp wins, including un-ticking
a = {"habits": [], "log": {"2026-12-05": {"a": 1}}, "lu": {"2026-12-05|a": 10}}
b = {"habits": [], "log": {}, "lu": {"2026-12-05|a": 20}}
assert merge(a, b)["log"] == {}
b["lu"]["2026-12-05|a"] = 5
assert merge(a, b)["log"] == {"2026-12-05": {"a": 1}}
# untimestamped legacy ticks on either side are kept
assert merge({"habits": [], "log": {"2026-12-01": {"a": 0.5}}}, {"habits": []})["log"] == {"2026-12-01": {"a": 0.5}}

# focus sessions are unioned by id, never double counted
s = {"id": "s1", "day": "2026-12-05", "min": 25, "task": None}
m = merge({"habits": [], "sessions": [s]}, {"habits": [], "sessions": [s, {**s, "id": "s2"}]})
assert sorted(x["id"] for x in m["sessions"]) == ["s1", "s2"]

# merging is stable: syncing the result again changes nothing
again = merge(m, m)
assert again == m

# junk input does not crash
assert merge({}, {"habits": [None, 3, {"no": "id"}], "log": "x", "lu": [], "del": None})["habits"] == []
print("all merge tests pass")

"""Exercise the same queue model as --demo. No files or network required."""
from rtorrent_pro_mcp.monitor import Monitor, demo_source

view = Monitor(demo_source(), demo=True)
first = view.refresh()
assert first["total"] == 3 and first["outstanding"] == 3
assert view.budget(5, None)["available"] is None
assert view.budget(5, 1)["available"] == 1
second = view.refresh()
assert view.changes()["completed"] == 1
assert view.budget(5, 1)["available"] == 2
print("Three synthetic rows. One completion. Available slots: 1 -> 2.")

# tests/test_calendar_diagnose.py
from lowass_sync.calendar.diagnose import diagnose, mask_name
from lowass_sync.uia.tree import Node


def n(ct, name="", cls="", aid="", depth=0):
    return Node(ct, name, aid, cls, (0, 0, 1, 1), "p", depth, "enabled")


def test_mask_hides_title_and_organizer():
    masked = mask_name("Secret plan, 9:00 do 9:30, pondeli, 4. kvetna 2026, Od: Jan Fakeovy, Busy, Opakovana udalost")
    assert "Secret" not in masked and "Fakeovy" not in masked and "Busy" in masked


def test_diagnose_reports_samples_and_today():
    nodes = [n("Group", aid="inDayScrollContainer"), n("Button", "Secret, 9:00 do 10:00, pondeli, 4. kvetna 2026, Busy", "x content-1", depth=1),
             n("DataGrid", "Tyden, Dnešní datum: 4. května 2026")]
    text = "\n".join(diagnose(nodes))
    assert "Secret" not in text and "sample 1" in text and "today?" in text and "inDayScrollContainer: 1" in text

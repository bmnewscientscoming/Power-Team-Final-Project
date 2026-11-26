"""Exercise the operator journey with Streamlit's real widget and rerun machinery."""

from streamlit.testing.v1 import AppTest
from app import store
from src.config import ROOT


def test_operator_journey(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB", tmp_path / "workspace.sqlite3")
    monkeypatch.setattr(store, "LOG", tmp_path / "old.jsonl")
    monkeypatch.setenv("PALMROUTE_USER", "operator")
    monkeypatch.setenv("PALMROUTE_PASSWORD", "PalmDemo26!")
    app = AppTest.from_file(str(ROOT / "app/dashboard.py"), default_timeout=20).run()

    def field(kind, label):
        return next(item for item in getattr(app, kind) if item.label == label)

    def click(label):
        field("button", label).click().run()
        assert not app.exception

    def sign_in():
        app.text_input[0].set_value("operator")
        app.text_input[1].set_value("PalmDemo26!")
        click("Sign in")

    click("Sign in")
    assert app.error
    sign_in()
    click("Add batch")
    click("Add and evaluate")
    assert app.error
    field("selectbox", "Collection region").select("Madinah")
    readings = {
        "Batch weight (t)": 11.0,
        "Moisture (%)": 39.9,
        "Contamination (%)": 4.0,
        "Fibre length (cm, optional)": 7.8,
        "Whole frond (%)": 0.1,
        "Frond stem (%)": 12.9,
        "Leaflets (%)": 84.8,
        "Palm fibre (%)": 1.6,
        "Date pits (%)": 0.6,
    }
    for name, value in readings.items():
        field("number_input", name).set_value(value)
    click("Add and evaluate")
    bid = app.session_state["bid"]
    assert any("Ship to Madinah Plant" in m.value for m in app.markdown)
    click("Compare costs")
    field("number_input", "Fixed trip charge (SAR)").set_value(100.0)
    click("Compare estimates")
    assert not store.costs(bid)
    click("Apply trial to this batch")
    assert store.costs(bid)["trip_sar"] == 100
    click("Save decision")
    (entry,) = store.history()
    assert entry["inputs"]["batch_id"] == bid and not entry["confirmed_by"]
    assert field("button", "Confirm shipment plan").disabled
    app.checkbox[0].check().run()
    click("Confirm shipment plan")
    click("Decision history")
    assert any(bid in e.label for e in app.expander)
    click("Sign out")
    assert [b.label for b in app.button] == ["Sign in"]
    sign_in()
    click("Batches")
    cards = [button for button in app.button if button.label == "Open"]
    assert len(cards) == 301
    chosen = cards[242].key.removeprefix("open_")
    cards[242].click().run()
    assert not app.exception and app.session_state["bid"] == chosen
    click("Batches")
    field("text_input", "Search by batch ID or region").set_value(bid).run()
    click("Open")
    assert any("confirmed by operator" in entry.value for entry in app.caption)
    click("Batches")
    field("text_input", "Search by batch ID or region").set_value("B0012").run()
    click("Open")
    click("Update measurements")
    field("number_input", "Moisture (%)").set_value(17.0)
    click("Update and evaluate")
    assert store.batches()["B0012"].moisture_pct == 17
    click("Batches")
    field("text_input", "Search by batch ID or region").set_value("B0029").run()
    click("Open")
    click("Compare costs")
    field("number_input", "Fixed trip charge (SAR)").set_value(400.0)
    click("Compare estimates")
    assert any("Combine loads" in m.value and "B0213" in m.value for m in app.markdown)

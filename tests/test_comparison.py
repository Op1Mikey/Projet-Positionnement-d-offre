import pytest
from streamlit.testing.v1 import AppTest

import frontend.services.api as api
from frontend.components.comparison import build_comparison_table


def offer(offer_id, operator, name):
    return {
        "id": offer_id, "operator": operator, "name": name,
        "category": "internet", "family": "data",
        "price_ariary": 1000 * offer_id, "internet_mb": 100,
        "calls_minutes": None, "validity": {"value": 1, "unit": "days"},
    }


OFFERS = [
    offer(1, "YAS", "A"), offer(2, "ORANGE", "B"), offer(3, "AIRTEL", "C")
]


def test_table_contains_only_selected_offers():
    table = build_comparison_table(OFFERS[:2])

    assert list(table.columns) == [
        "Caractéristique", "1. YAS · A", "2. ORANGE · B"
    ]
    assert "Appels (min)" in set(table["Caractéristique"])


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(api, "check_api_health", lambda: {"status": "ok"})
    monkeypatch.setattr(
        api, "get_offers", lambda: {"total": 3, "offers": OFFERS}
    )
    monkeypatch.setattr(api, "get_categories", lambda: {"categories": []})
    monkeypatch.setattr(api, "get_new_offers", lambda: {"offers": []})

    at = AppTest.from_file("../frontend/streamlit_app_v2.py")
    at.session_state["page"] = "Offres"
    return at


def compare_button(at):
    return next(b for b in at.button if b.label == "Comparer la sélection")


@pytest.mark.parametrize(
    "selected, disabled", [({1}, True), ({1, 2}, False), ({1, 2, 3}, False)]
)
def test_compare_button_state(app, selected, disabled):
    app.session_state["selected_ids"] = selected
    app.run(timeout=30)

    assert not app.error
    assert compare_button(app).disabled is disabled


def test_hidden_offer_leaves_selection(app):
    app.session_state["selected_ids"] = {1, 2}
    app.run(timeout=30)

    app.selectbox[0].select("YAS").run(timeout=30)

    assert app.session_state["selected_ids"] == {1}
    assert compare_button(app).disabled


def test_click_opens_comparison(app):
    app.session_state["selected_ids"] = {1, 3}
    app.run(timeout=30)
    compare_button(app).click().run(timeout=30)

    assert not app.error
    content = " ".join(element.value for element in app.markdown)
    assert "1. YAS · A" in content
    assert "2. AIRTEL · C" in content
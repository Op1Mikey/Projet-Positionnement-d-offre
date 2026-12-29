import pytest
from streamlit.testing.v1 import AppTest

import frontend.services.api as api
import streamlit as st
from frontend.components.comparison import build_comparison_table


def offer(offer_id, operator, name, category="internet"):
    return {
        "id": offer_id,
        "operator": operator,
        "name": name,
        "category": category,
        "family": "data",
        "price_ariary": 1000 * offer_id,
        "internet_mb": 100,
        "calls_minutes": None,
        "validity": {"value": 1, "unit": "days"},
    }


OFFERS = [
    offer(1, "YAS", "A"),
    offer(2, "ORANGE", "B", category="mixte"),
    offer(3, "AIRTEL", "C"),
]


def test_table_contains_only_selected_offers():
    table = build_comparison_table(OFFERS[:2])

    assert list(table.columns) == [
        "Caractéristique", "1. YAS · A", "2. ORANGE · B"
    ]
    assert "Appels (min)" in set(table["Caractéristique"])

def test_table_displays_voice_sms_unit_prices():
    offers = [
        {
            **offer(1, "YAS", "Forfait Voix"),
            "family": "voix_sms",
            "calls_minutes": 100,
            "sms": {
                "same_network": 50,
                "other_networks": 50,
            },
            "calculated_metrics": {
                "price_per_minute_ariary": 10,
                "price_per_sms_known_ariary": 6.6667,
            },
        }
    ]

    table = build_comparison_table(offers)

    rows = table.set_index("Caractéristique")

    assert rows.loc["Prix par minute (Ar/min)", "1. YAS · Forfait Voix"] == "10"
    assert rows.loc["Prix par SMS connu (Ar/SMS)", "1. YAS · Forfait Voix"] == "6,6667"


def test_table_hides_unavailable_voice_sms_unit_prices():
    offers = [
        {
            **offer(1, "YAS", "Forfait Voix"),
            "family": "voix_sms",
            "calculated_metrics": {
                "price_per_minute_ariary": None,
                "price_per_sms_known_ariary": None,
            },
        }
    ]

    table = build_comparison_table(offers)

    rows = set(table["Caractéristique"])

    assert "Prix par minute (Ar/min)" not in rows
    assert "Prix par SMS connu (Ar/SMS)" not in rows


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(api, "check_api_health", lambda: {"status": "ok"})
    monkeypatch.setattr(
        api, "get_offers", lambda: {"total": 3, "offers": OFFERS}
    )
    monkeypatch.setattr(
        api,
        "get_categories",
        lambda: {"categories": ["internet", "mixte"]}
    )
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

def test_category_filter(app):
    app.run(timeout=30)

    app.selectbox[1].select("mixte").run(timeout=30)

    assert not app.error
    assert any(
        "1 offre(s) affichée(s) sur 3" in element.value
        for element in app.caption
    )


def test_search_filter_case_insensitive(app):
    app.run(timeout=30)

    app.text_input[0].set_value("a").run(timeout=30)

    assert not app.error
    assert any(
        "1 offre(s) affichée(s) sur 3" in element.value
        for element in app.caption
    )

def test_combined_operator_category_and_search_filters(app):
    app.run(timeout=30)

    app.selectbox[0].select("YAS")
    app.selectbox[1].select("internet")
    app.text_input[0].set_value("A")

    app.run(timeout=30)

    assert not app.error
    assert any(
        "1 offre(s) affichée(s) sur 3" in element.value
        for element in app.caption
    )

def test_click_opens_comparison(app):
    app.session_state["selected_ids"] = {1, 3}
    app.run(timeout=30)
    compare_button(app).click().run(timeout=30)

    assert not app.error
    content = " ".join(element.value for element in app.markdown)
    assert "1. YAS · A" in content
    assert "2. AIRTEL · C" in content

def test_csv_download_button_exists(app):
    app.run(timeout=30)

    assert not app.error
    assert any(
        button.label == "Télécharger les offres au format CSV"
        for button in app.get("download_button")
    )

def test_csv_export_contains_only_filtered_offers(app, monkeypatch):
    captured = {}
    original_download_button = st.download_button

    def capture_download_button(*args, **kwargs):
        captured["data"] = kwargs["data"]
        captured["file_name"] = kwargs["file_name"]
        captured["mime"] = kwargs["mime"]

        return original_download_button(*args, **kwargs)

    monkeypatch.setattr(
        st,
        "download_button",
        capture_download_button
    )

    app.run(timeout=30)

    app.selectbox[0].select("YAS").run(timeout=30)

    assert not app.error
    assert "data" in captured

    csv_data = captured["data"]

    assert isinstance(csv_data, bytes)
    assert csv_data.startswith(b"\xef\xbb\xbf")

    csv_content = csv_data.decode("utf-8-sig")

    assert "YAS" in csv_content
    assert "ORANGE" not in csv_content
    assert "AIRTEL" not in csv_content

    assert captured["file_name"] == "offres_telecom_madagascar.csv"
    assert captured["mime"] == "text/csv"

def test_backend_unavailable_displays_error(app, monkeypatch):
    monkeypatch.setattr(
        api,
        "check_api_health",
        lambda: {"status": "error"}
    )

    app.run(timeout=30)

    assert any(
        "Le backend n'est pas opérationnel." in element.value
        for element in app.error
    )


def test_api_error_displays_message(app, monkeypatch):
    def raise_api_error():
        raise api.APIError("Backend indisponible pour le test.")

    monkeypatch.setattr(
        api,
        "check_api_health",
        raise_api_error
    )

    app.run(timeout=30)

    assert any(
        "Erreur API : Backend indisponible pour le test."
        in element.value
        for element in app.error
    )

def test_refresh_button_increments_refresh_count(app):
    app.run(timeout=30)

    assert app.session_state["refresh_count"] == 0

    refresh_button = next(
        button
        for button in app.button
        if button.label == "↻ Actualiser"
    )

    refresh_button.click().run(timeout=30)

    assert not app.error
    assert app.session_state["refresh_count"] == 1


def test_refresh_button_reloads_dashboard_data(app, monkeypatch):
    calls = {
        "offers": 0,
        "categories": 0,
        "new_offers": 0,
    }

    def fake_get_offers():
        calls["offers"] += 1
        return {"offers": OFFERS}

    def fake_get_categories():
        calls["categories"] += 1
        return {"categories": ["internet", "mixte"]}

    def fake_get_new_offers():
        calls["new_offers"] += 1
        return {"new_offers": []}

    monkeypatch.setattr(api, "get_offers", fake_get_offers)
    monkeypatch.setattr(api, "get_categories", fake_get_categories)
    monkeypatch.setattr(api, "get_new_offers", fake_get_new_offers)

    # Isoler le test des éventuelles données mises en cache précédemment.
    st.cache_data.clear()

    app.run(timeout=30)

    assert calls == {
        "offers": 1,
        "categories": 1,
        "new_offers": 1,
    }

    refresh_button = next(
        button
        for button in app.button
        if button.label == "↻ Actualiser"
    )

    refresh_button.click().run(timeout=30)

    assert not app.error

    assert calls == {
        "offers": 2,
        "categories": 2,
        "new_offers": 2,
    }

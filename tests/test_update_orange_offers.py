
import ast
import importlib
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

orange = importlib.import_module(
    "app.database.update_orange_offers"
)


# ============================================================
# OUTILS DE TEST
# ============================================================

def make_offer_data(
    name="Offre Orange",
    validity_value=7,
    validity_unit="days",
    activation_code="*123#",
    internet_mb=1000,
):
    return {
        "name": name,
        "validity": {
            "value": validity_value,
            "unit": validity_unit,
        },
        "activation_code": activation_code,
        "internet_mb": internet_mb,
    }


def make_json_offers(count=27):
    return {
        f"orange-offer-{i}": make_offer_data(
            name=f"Offre Orange {i}",
            internet_mb=1000 if i % 2 == 0 else None,
        )
        for i in range(count)
    }


def make_db_offers(json_offers):
    return [
        SimpleNamespace(
            id=i + 1,
            offer_key=key,
        )
        for i, key in enumerate(json_offers)
    ]


def make_mock_session(db_offers, versions=None):
    session = MagicMock()
    session.__enter__.return_value = session
    session.begin.return_value.__enter__.return_value = None

    session.scalars.return_value.all.return_value = db_offers

    if versions is None:
        versions = [
            SimpleNamespace(id=i + 1)
            for i in range(len(db_offers))
        ]

    session.scalar.side_effect = versions

    return session


def run_update(monkeypatch, json_offers, db_offers, versions=None):
    session = make_mock_session(db_offers, versions)

    session_factory = MagicMock()
    session_factory.return_value = session

    monkeypatch.setattr(orange, "Session", session_factory)
    monkeypatch.setattr(
        orange,
        "prepare_orange_offers",
        lambda: json_offers,
    )

    orange.update_orange_offers()

    return session


# ============================================================
# TESTS is_numeric
# ============================================================

@pytest.mark.parametrize(
    "value",
    [0, 1, 12, 1.5, 0.5],
)
def test_is_numeric_valid(value):
    assert orange.is_numeric(value) is True


@pytest.mark.parametrize(
    "value",
    [-1, -0.5, True, False, "12", None, [], {}],
)
def test_is_numeric_invalid(value):
    assert orange.is_numeric(value) is False


# ============================================================
# TESTS prepare_orange_offers
# ============================================================

def test_prepare_orange_offers_filters_orange(monkeypatch):
    offers = [
        {"name": "Offre Airtel"},
        {"name": "Offre Orange"},
        {"name": "Offre YAS"},
        {"name": "Autre Orange"},
    ]

    monkeypatch.setattr(
        orange,
        "load_offers",
        lambda: offers,
    )

    monkeypatch.setattr(
        orange,
        "get_source_info",
        lambda offer: (
            "ORANGE" if "Orange" in offer["name"]
            else "AIRTEL" if "Airtel" in offer["name"]
            else "YAS",
            "source",
        ),
    )

    generated = []

    def fake_generate(name, operator, used_keys):
        generated.append((name, operator))
        return f"{operator}-{name}"

    monkeypatch.setattr(
        orange,
        "generate_offer_key",
        fake_generate,
    )

    result = orange.prepare_orange_offers()

    assert len(result) == 2
    assert "ORANGE-Offre Orange" in result
    assert "ORANGE-Autre Orange" in result
    assert all(key.startswith("ORANGE-") for key in result)

    # Toutes les offres sont traitées dans l'ordre des groupes.
    assert len(generated) == 4
    assert generated[0][1] == "AIRTEL"
    assert generated[1][1] == "ORANGE"


def test_prepare_orange_offers_empty(monkeypatch):
    monkeypatch.setattr(
        orange,
        "load_offers",
        lambda: [],
    )

    result = orange.prepare_orange_offers()

    assert result == {}


def test_prepare_orange_offers_preserves_key_generation_order(
    monkeypatch,
):
    offers = [
        {"name": "Orange 1"},
        {"name": "YAS 1"},
        {"name": "Orange 2"},
    ]

    monkeypatch.setattr(
        orange,
        "load_offers",
        lambda: offers,
    )

    monkeypatch.setattr(
        orange,
        "get_source_info",
        lambda offer: (
            "ORANGE" if offer["name"].startswith("Orange")
            else "YAS",
            "source",
        ),
    )

    received_keys = []

    def fake_generate(name, operator, used_keys):
        received_keys.append((name, operator, used_keys))
        return f"{operator}-{name}"

    monkeypatch.setattr(
        orange,
        "generate_offer_key",
        fake_generate,
    )

    result = orange.prepare_orange_offers()

    assert list(result) == [
        "ORANGE-Orange 1",
        "ORANGE-Orange 2",
    ]

    assert len(received_keys) == 3
    assert received_keys[0][2] is received_keys[1][2]
    assert isinstance(received_keys[0][2], defaultdict)


# ============================================================
# TESTS update_orange_offers : VALIDATIONS GÉNÉRALES
# ============================================================

def test_update_orange_offers_wrong_json_count(monkeypatch):
    json_offers = make_json_offers(26)

    monkeypatch.setattr(
        orange,
        "prepare_orange_offers",
        lambda: json_offers,
    )

    with pytest.raises(
        ValueError,
        match="27 offres attendues",
    ):
        orange.update_orange_offers()


def test_update_orange_offers_missing_and_extra_keys(monkeypatch):
    json_offers = make_json_offers()

    db_offers = make_db_offers(json_offers)

    # Une clé attendue est remplacée par une clé inconnue.
    db_offers[0].offer_key = "cle-inconnue"

    with pytest.raises(
        ValueError,
        match="Correspondance incorrecte",
    ):
        run_update(
            monkeypatch,
            json_offers,
            db_offers,
        )


def test_update_orange_offers_wrong_database_count(monkeypatch):
    json_offers = make_json_offers()
    db_offers = make_db_offers(json_offers)

    # La clé est dupliquée : le dictionnaire conserve 27 clés,
    # mais la base contient 28 lignes.
    duplicate = SimpleNamespace(
        id=100,
        offer_key=db_offers[0].offer_key,
    )
    db_offers.append(duplicate)

    with pytest.raises(
        ValueError,
        match="27 offres Orange attendues en base",
    ):
        run_update(
            monkeypatch,
            json_offers,
            db_offers,
        )


def test_update_orange_offers_missing_version(monkeypatch):
    json_offers = make_json_offers()
    db_offers = make_db_offers(json_offers)

    versions = [None] + [
        SimpleNamespace(id=i + 2)
        for i in range(26)
    ]

    with pytest.raises(
        ValueError,
        match="Version absente",
    ):
        run_update(
            monkeypatch,
            json_offers,
            db_offers,
            versions,
        )


# ============================================================
# TESTS VALIDITÉ
# ============================================================

@pytest.mark.parametrize(
    "validity_value",
    [-1, -0.5, True, "7", None],
)
def test_update_orange_offers_invalid_validity_value(
    monkeypatch,
    validity_value,
):
    json_offers = make_json_offers()
    first_key = next(iter(json_offers))

    json_offers[first_key]["validity"]["value"] = validity_value

    with pytest.raises(
        ValueError,
        match="Validité incorrecte",
    ):
        run_update(
            monkeypatch,
            json_offers,
            make_db_offers(json_offers),
        )


@pytest.mark.parametrize(
    "validity_unit",
    ["minutes", "months", "", None, 7],
)
def test_update_orange_offers_invalid_validity_unit(
    monkeypatch,
    validity_unit,
):
    json_offers = make_json_offers()
    first_key = next(iter(json_offers))

    json_offers[first_key]["validity"]["unit"] = validity_unit

    with pytest.raises(
        ValueError,
        match="Unité incorrecte",
    ):
        run_update(
            monkeypatch,
            json_offers,
            make_db_offers(json_offers),
        )


def test_update_orange_offers_validity_hours(monkeypatch):
    json_offers = make_json_offers()
    first_key = next(iter(json_offers))

    json_offers[first_key]["validity"]["unit"] = "hours"

    session = run_update(
        monkeypatch,
        json_offers,
        make_db_offers(json_offers),
    )

    assert session.scalar.call_count == 27


def test_update_orange_offers_missing_validity(monkeypatch):
    json_offers = make_json_offers()
    first_key = next(iter(json_offers))

    json_offers[first_key]["validity"] = None

    with pytest.raises(
        ValueError,
        match="Validité incorrecte",
    ):
        run_update(
            monkeypatch,
            json_offers,
            make_db_offers(json_offers),
        )


# ============================================================
# TESTS CODE USSD
# ============================================================

@pytest.mark.parametrize(
    "activation_code",
    [123, 12.5, True, [], {}],
)
def test_update_orange_offers_invalid_activation_code(
    monkeypatch,
    activation_code,
):
    json_offers = make_json_offers()
    first_key = next(iter(json_offers))

    json_offers[first_key]["activation_code"] = activation_code

    with pytest.raises(
        ValueError,
        match="Code USSD incorrect",
    ):
        run_update(
            monkeypatch,
            json_offers,
            make_db_offers(json_offers),
        )


def test_update_orange_offers_activation_code_none(monkeypatch):
    json_offers = make_json_offers()
    first_key = next(iter(json_offers))

    json_offers[first_key]["activation_code"] = None

    session = run_update(
        monkeypatch,
        json_offers,
        make_db_offers(json_offers),
    )

    assert session.scalar.call_count == 27


def test_update_orange_offers_activation_code_empty(monkeypatch):
    json_offers = make_json_offers()
    first_key = next(iter(json_offers))

    json_offers[first_key]["activation_code"] = "   "

    session = run_update(
        monkeypatch,
        json_offers,
        make_db_offers(json_offers),
    )

    assert session.scalar.call_count == 27


# ============================================================
# TESTS VOLUME INTERNET
# ============================================================

@pytest.mark.parametrize(
    "internet_mb",
    [-1, -0.5, True, "1000", [], {}],
)
def test_update_orange_offers_invalid_internet_volume(
    monkeypatch,
    internet_mb,
):
    json_offers = make_json_offers()
    first_key = next(iter(json_offers))

    json_offers[first_key]["internet_mb"] = internet_mb

    with pytest.raises(
        ValueError,
        match="Volume Internet incorrect",
    ):
        run_update(
            monkeypatch,
            json_offers,
            make_db_offers(json_offers),
        )


def test_update_orange_offers_internet_volume_none(monkeypatch):
    json_offers = make_json_offers()
    first_key = next(iter(json_offers))

    json_offers[first_key]["internet_mb"] = None

    session = run_update(
        monkeypatch,
        json_offers,
        make_db_offers(json_offers),
    )

    # En mode simulation, aucun droit n'est ajouté.
    session.add.assert_not_called()
    session.execute.assert_not_called()


# ============================================================
# TESTS MODE SIMULATION
# ============================================================

def test_update_orange_offers_simulation(monkeypatch):
    json_offers = make_json_offers()
    db_offers = make_db_offers(json_offers)

    monkeypatch.setattr(
        orange,
        "APPLY_CHANGES",
        False,
    )

    session = run_update(
        monkeypatch,
        json_offers,
        db_offers,
    )

    session.add.assert_not_called()
    session.execute.assert_not_called()
    session.flush.assert_not_called()


# ============================================================
# TESTS MODE APPLICATION
# ============================================================

def test_update_orange_offers_apply_changes(monkeypatch):
    json_offers = make_json_offers()
    db_offers = make_db_offers(json_offers)

    versions = [
        SimpleNamespace(
            id=i + 1,
            validity_value=None,
            validity_unit=None,
            activation_code=None,
        )
        for i in range(27)
    ]

    monkeypatch.setattr(
        orange,
        "APPLY_CHANGES",
        True,
    )

    session = run_update(
        monkeypatch,
        json_offers,
        db_offers,
        versions,
    )

    # Les 27 versions doivent être mises à jour.
    for version in versions:
        assert version.validity_value == 7
        assert version.validity_unit == "days"

    # 14 offres ont un volume Internet numérique.
    assert session.add.call_count == 14

    # Une suppression des anciens droits Internet par offre
    # contenant un volume.
    assert session.execute.call_count == 14

    session.flush.assert_called_once()


def test_update_orange_offers_apply_without_internet_data(
    monkeypatch,
):
    json_offers = make_json_offers()

    for offer_data in json_offers.values():
        offer_data["internet_mb"] = None

    db_offers = make_db_offers(json_offers)

    versions = [
        SimpleNamespace(
            id=i + 1,
            validity_value=None,
            validity_unit=None,
            activation_code=None,
        )
        for i in range(27)
    ]

    monkeypatch.setattr(
        orange,
        "APPLY_CHANGES",
        True,
    )

    session = run_update(
        monkeypatch,
        json_offers,
        db_offers,
        versions,
    )

    assert session.add.call_count == 0
    assert session.execute.call_count == 0
    session.flush.assert_called_once()


def test_update_orange_offers_apply_trims_activation_code(
    monkeypatch,
):
    json_offers = make_json_offers()
    first_key = next(iter(json_offers))

    json_offers[first_key]["activation_code"] = "  *123#  "

    db_offers = make_db_offers(json_offers)

    versions = [
        SimpleNamespace(
            id=i + 1,
            validity_value=None,
            validity_unit=None,
            activation_code=None,
        )
        for i in range(27)
    ]

    monkeypatch.setattr(
        orange,
        "APPLY_CHANGES",
        True,
    )

    run_update(
        monkeypatch,
        json_offers,
        db_offers,
        versions,
    )

    assert versions[0].activation_code == "*123#"


def test_update_orange_offers_apply_empty_activation_code(
    monkeypatch,
):
    json_offers = make_json_offers()
    first_key = next(iter(json_offers))

    json_offers[first_key]["activation_code"] = "   "

    db_offers = make_db_offers(json_offers)

    versions = [
        SimpleNamespace(
            id=i + 1,
            validity_value=None,
            validity_unit=None,
            activation_code=None,
        )
        for i in range(27)
    ]

    monkeypatch.setattr(
        orange,
        "APPLY_CHANGES",
        True,
    )

    run_update(
        monkeypatch,
        json_offers,
        db_offers,
        versions,
    )

    assert versions[0].activation_code is None


# ============================================================
# TEST POINT D'ENTRÉE
# ============================================================

def test_main_entry_point():
    source_path = Path(orange.__file__)
    source = source_path.read_text(encoding="utf-8")

    tree = ast.parse(source)
    entry_point = tree.body[-1]

    mock_update = MagicMock()

    namespace = {
        "__name__": "__main__",
        "update_orange_offers": mock_update,
    }

    compiled = compile(
        ast.Module(
            body=[entry_point],
            type_ignores=[],
        ),
        str(source_path),
        "exec",
    )

    exec(compiled, namespace)

    mock_update.assert_called_once()

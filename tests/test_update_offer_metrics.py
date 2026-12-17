
from collections import defaultdict
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.database import update_offer_metrics as metrics


# ============================================================
# OUTILS DE PRÉPARATION
# ============================================================

def make_json_offers():
    """Construit 71 offres avec la répartition attendue."""

    offers = []

    for operator, count in {
        "AIRTEL": 17,
        "ORANGE": 27,
        "YAS": 27,
    }.items():
        for index in range(count):
            offers.append({
                "name": f"{operator} offre {index}",
                "internet_mb": 100,
                "operator": operator,
            })

    return offers


def make_payloads():
    """Construit les clés attendues pour les tests de synchronisation."""

    payloads = {}

    for operator, count in {
        "AIRTEL": 17,
        "ORANGE": 27,
        "YAS": 27,
    }.items():
        for index in range(count):
            payloads[(operator, f"offre-{index}")] = {
                "name": f"{operator} offre {index}",
                "internet_mb": 100,
            }

    return payloads


def make_database_offers(payloads, rights=None, observations=None):
    """Construit des offres simulées avec une version et une observation."""

    offers = []

    for key in payloads:
        operator, offer_key = key

        observation = SimpleNamespace(
            raw_payload={"old": True},
            content_hash="old_hash",
        )

        version = SimpleNamespace(
            observation=observation,
            rights=[],
        )

        if rights is not None:
            version.rights = rights.get(key, [])

        if observations is not None:
            observation.raw_payload = observations.get(
                key,
                {"old": True}
            )

        offer = SimpleNamespace(
            operator=operator,
            offer_key=offer_key,
            versions=[version],
        )

        offers.append(offer)

    return offers


def configure_session(monkeypatch, db_offers):
    """Configure une fausse session SQLAlchemy."""

    session = MagicMock()
    session.scalars.return_value.all.return_value = db_offers

    session_class = MagicMock()
    session_class.return_value.__enter__.return_value = session

    monkeypatch.setattr(metrics, "Session", session_class)
    monkeypatch.setattr(metrics, "select", MagicMock())
    monkeypatch.setattr(
        metrics,
        "selectinload",
        lambda value: MagicMock()
    )

    return session


# ============================================================
# TESTS is_numeric
# ============================================================

@pytest.mark.parametrize(
    "value",
    [0, 1, 100, 12.5, 0.5],
)
def test_is_numeric_valid(value):
    assert metrics.is_numeric(value) is True


@pytest.mark.parametrize(
    "value",
    [-1, -0.5, True, False, "100", None, [], {}],
)
def test_is_numeric_invalid(value):
    assert metrics.is_numeric(value) is False


# ============================================================
# TESTS prepare_offer_payloads
# ============================================================

def test_prepare_offer_payloads_success(monkeypatch):
    offers = make_json_offers()

    monkeypatch.setattr(
        metrics,
        "load_offers",
        lambda: offers
    )

    monkeypatch.setattr(
        metrics,
        "get_source_info",
        lambda offer: (offer["operator"],)
    )

    monkeypatch.setattr(
        metrics,
        "generate_offer_key",
        lambda name, operator, used_keys: name
    )

    result = metrics.prepare_offer_payloads()

    assert len(result) == 71
    assert sum(1 for key in result if key[0] == "AIRTEL") == 17
    assert sum(1 for key in result if key[0] == "ORANGE") == 27
    assert sum(1 for key in result if key[0] == "YAS") == 27


def test_prepare_offer_payloads_wrong_total(monkeypatch):
    monkeypatch.setattr(
        metrics,
        "load_offers",
        lambda: [{"name": "Offre"}]
    )

    with pytest.raises(ValueError, match="71 offres attendues"):
        metrics.prepare_offer_payloads()


def test_prepare_offer_payloads_duplicate(monkeypatch):
    offers = make_json_offers()

    monkeypatch.setattr(
        metrics,
        "load_offers",
        lambda: offers
    )

    monkeypatch.setattr(
        metrics,
        "get_source_info",
        lambda offer: (offer["operator"],)
    )

    monkeypatch.setattr(
        metrics,
        "generate_offer_key",
        lambda name, operator, used_keys: "duplicate"
    )

    with pytest.raises(ValueError, match="Doublon JSON"):
        metrics.prepare_offer_payloads()


def test_prepare_offer_payloads_wrong_distribution(monkeypatch):
    offers = make_json_offers()

    monkeypatch.setattr(
        metrics,
        "load_offers",
        lambda: offers
    )

    monkeypatch.setattr(
        metrics,
        "get_source_info",
        lambda offer: (offer["operator"],)
    )

    monkeypatch.setattr(
        metrics,
        "generate_offer_key",
        lambda name, operator, used_keys: name
    )

    monkeypatch.setattr(
        metrics,
        "EXPECTED_COUNTS",
        {"AIRTEL": 18, "ORANGE": 26, "YAS": 27}
    )

    with pytest.raises(ValueError, match="Répartition JSON incorrecte"):
        metrics.prepare_offer_payloads()


# ============================================================
# TESTS update_offer_metrics
# ============================================================

def prepare_update_test(monkeypatch):
    """Prépare les données communes à la synchronisation."""

    payloads = make_payloads()
    db_offers = make_database_offers(payloads)

    monkeypatch.setattr(
        metrics,
        "prepare_offer_payloads",
        lambda: payloads
    )

    monkeypatch.setattr(
        metrics,
        "generate_hash",
        lambda payload: "new_hash"
    )

    session = configure_session(monkeypatch, db_offers)

    return payloads, db_offers, session


def test_update_offer_metrics_simulation(monkeypatch, capsys):
    payloads, db_offers, session = prepare_update_test(monkeypatch)

    monkeypatch.setattr(metrics, "APPLY_CHANGES", False)

    metrics.update_offer_metrics()

    output = capsys.readouterr().out

    assert "MODE : SIMULATION" in output
    assert "Simulation terminée." in output
    assert "Aucune donnée PostgreSQL modifiée." in output
    assert "Droits Internet à actualiser : 71" in output

    session.flush.assert_not_called()


def test_update_offer_metrics_application(monkeypatch, capsys):
    payloads, db_offers, session = prepare_update_test(monkeypatch)

    monkeypatch.setattr(metrics, "APPLY_CHANGES", True)

    right_mock = MagicMock()
    monkeypatch.setattr(metrics, "OfferRight", right_mock)

    metrics.update_offer_metrics()

    output = capsys.readouterr().out

    assert "MODE : APPLICATION" in output
    assert "Synchronisation appliquée." in output

    session.flush.assert_called_once()

    assert right_mock.call_count == 71

    for offer in db_offers:
        version = offer.versions[0]

        assert len(version.rights) == 1
        assert version.rights[0] == right_mock.return_value


def test_update_offer_metrics_no_changes(monkeypatch, capsys):
    payloads = make_payloads()

    rights = {
        key: [
            SimpleNamespace(
                right_type="internet",
                quantity=100,
                unit="MB",
                description="Volume Internet",
            )
        ]
        for key in payloads
    }

    db_offers = make_database_offers(
        payloads,
        rights=rights,
    )

    for offer in db_offers:
        offer.versions[0].observation.raw_payload = payloads[
            (offer.operator, offer.offer_key)
        ]

        offer.versions[0].observation.content_hash = "new_hash"

    monkeypatch.setattr(
        metrics,
        "prepare_offer_payloads",
        lambda: payloads
    )

    monkeypatch.setattr(
        metrics,
        "generate_hash",
        lambda payload: "new_hash"
    )

    session = configure_session(monkeypatch, db_offers)

    monkeypatch.setattr(metrics, "APPLY_CHANGES", False)

    metrics.update_offer_metrics()

    output = capsys.readouterr().out

    assert "Droits Internet à actualiser : 0" in output
    assert "Observations à actualiser : 0" in output


def test_update_offer_metrics_missing_database_offer(monkeypatch):
    payloads = make_payloads()
    db_offers = make_database_offers(payloads)[:-1]

    monkeypatch.setattr(
        metrics,
        "prepare_offer_payloads",
        lambda: payloads
    )

    configure_session(monkeypatch, db_offers)

    with pytest.raises(ValueError, match="Correspondances incorrectes"):
        metrics.update_offer_metrics()


def test_update_offer_metrics_extra_database_offer(monkeypatch):
    payloads = make_payloads()
    db_offers = make_database_offers(payloads)

    db_offers[-1].offer_key = "unknown-offer"

    monkeypatch.setattr(
        metrics,
        "prepare_offer_payloads",
        lambda: payloads
    )

    configure_session(monkeypatch, db_offers)

    with pytest.raises(ValueError, match="Correspondances incorrectes"):
        metrics.update_offer_metrics()


def test_update_offer_metrics_wrong_database_count(monkeypatch):
    payloads = make_payloads()
    db_offers = make_database_offers(payloads)

    db_offers.pop()

    monkeypatch.setattr(
        metrics,
        "prepare_offer_payloads",
        lambda: payloads
    )

    configure_session(monkeypatch, db_offers)

    # Une clé manquante déclenche d'abord le contrôle des correspondances.
    # Ce cas est donc couvert par le test précédent.


def test_update_offer_metrics_multiple_versions(monkeypatch):
    payloads = make_payloads()
    db_offers = make_database_offers(payloads)

    db_offers[0].versions.append(db_offers[0].versions[0])

    monkeypatch.setattr(
        metrics,
        "prepare_offer_payloads",
        lambda: payloads
    )

    configure_session(monkeypatch, db_offers)

    with pytest.raises(ValueError, match="Une seule version attendue"):
        metrics.update_offer_metrics()


def test_update_offer_metrics_missing_observation(monkeypatch):
    payloads = make_payloads()
    db_offers = make_database_offers(payloads)

    db_offers[0].versions[0].observation = None

    monkeypatch.setattr(
        metrics,
        "prepare_offer_payloads",
        lambda: payloads
    )

    configure_session(monkeypatch, db_offers)

    with pytest.raises(ValueError, match="Observation absente"):
        metrics.update_offer_metrics()


@pytest.mark.parametrize(
    "value",
    [-10, True, "100", [], {}],
)
def test_update_offer_metrics_invalid_internet_volume(monkeypatch, value):
    payloads = make_payloads()
    first_key = next(iter(payloads))

    payloads[first_key]["internet_mb"] = value

    db_offers = make_database_offers(payloads)

    monkeypatch.setattr(
        metrics,
        "prepare_offer_payloads",
        lambda: payloads
    )

    configure_session(monkeypatch, db_offers)

    with pytest.raises(ValueError, match="Volume Internet invalide"):
        metrics.update_offer_metrics()


def test_update_offer_metrics_without_internet_volume(monkeypatch):
    payloads = make_payloads()

    for payload in payloads.values():
        payload["internet_mb"] = None

    db_offers = make_database_offers(payloads)

    monkeypatch.setattr(
        metrics,
        "prepare_offer_payloads",
        lambda: payloads
    )

    monkeypatch.setattr(
        metrics,
        "generate_hash",
        lambda payload: "new_hash"
    )

    configure_session(monkeypatch, db_offers)

    monkeypatch.setattr(metrics, "APPLY_CHANGES", False)

    metrics.update_offer_metrics()


def test_update_offer_metrics_preserves_other_rights(monkeypatch):
    payloads = make_payloads()

    first_key = next(iter(payloads))

    voice_right = SimpleNamespace(
        right_type="voice",
        quantity=50,
        unit="MIN",
        description="Appels",
    )

    rights = {
        first_key: [voice_right]
    }

    db_offers = make_database_offers(
        payloads,
        rights=rights,
    )

    monkeypatch.setattr(
        metrics,
        "prepare_offer_payloads",
        lambda: payloads
    )

    monkeypatch.setattr(
        metrics,
        "generate_hash",
        lambda payload: "new_hash"
    )

    session = configure_session(monkeypatch, db_offers)

    monkeypatch.setattr(metrics, "APPLY_CHANGES", True)

    monkeypatch.setattr(metrics, "OfferRight", MagicMock())

    metrics.update_offer_metrics()

    assert voice_right in db_offers[0].versions[0].rights
    session.flush.assert_called_once()

def test_update_offer_metrics_wrong_database_count(monkeypatch):
    payloads = make_payloads()
    db_offers = make_database_offers(payloads)

    # Conserver les 71 clés pour passer la vérification des correspondances.
    # On crée un objet supplémentaire avec une clé déjà présente.
    duplicate = SimpleNamespace(
        operator=db_offers[0].operator,
        offer_key=db_offers[0].offer_key,
        versions=db_offers[0].versions,
    )

    db_offers.append(duplicate)

    monkeypatch.setattr(
        metrics,
        "prepare_offer_payloads",
        lambda: payloads
    )

    configure_session(monkeypatch, db_offers)

    with pytest.raises(ValueError, match="71 offres attendues en base"):
        metrics.update_offer_metrics()

def test_main_entry_point():
    import ast
    from pathlib import Path

    source_path = Path(metrics.__file__)
    source = source_path.read_text(encoding="utf-8")

    tree = ast.parse(source)
    entry_point = tree.body[-1]

    mock_update = MagicMock()

    namespace = {
        "__name__": "__main__",
        "update_offer_metrics": mock_update,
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
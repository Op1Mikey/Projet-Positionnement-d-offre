
import json

import pytest

import app.database.import_offers as sync_module


@pytest.fixture
def pipeline_status_environment(tmp_path, monkeypatch):
    """Prépare des statuts temporaires pour tester la validation."""

    operators = ["AIRTEL", "YAS", "ORANGE"]

    collection_files = {}
    processing_files = {}

    offers = []

    for operator in operators:
        collection_path = tmp_path / f"{operator.lower()}_collection.json"
        processing_path = tmp_path / f"{operator.lower()}_processing.json"

        collection_data = {
            "operator": operator,
            "source_name": f"Collecte {operator}",
            "status": "success",
            "offers_found": 1,
            "collected_at": "2026-12-14T08:15:00+00:00",
            "error_message": None,
            "empty_result_confirmed": False,
        }

        if operator == "YAS":
            collection_data.pop("offers_found")
            collection_data["collections"] = [
                {
                    "operator": "YAS",
                    "source_name": "Site officiel YAS - internet",
                    "status": "success",
                    "offers_found": 1,
                    "collected_at": "2026-12-14T08:15:00+00:00",
                    "error_message": None,
                    "empty_result_confirmed": False,
                }
            ]

        processing_data = {
            "operator": operator,
            "source_name": f"Traitement {operator}",
            "status": "success",
            "offers_found": 1,
            "collected_at": "2026-12-14T08:17:00+00:00",
            "error_message": None,
            "empty_result_confirmed": False,
        }

        collection_path.write_text(
            json.dumps(collection_data),
            encoding="utf-8",
        )

        processing_path.write_text(
            json.dumps(processing_data),
            encoding="utf-8",
        )

        collection_files[operator] = collection_path
        processing_files[operator] = processing_path

        offers.append({
            "operator": operator,
            "name": f"Offre test {operator}",
        })

    monkeypatch.setattr(
        sync_module,
        "COLLECTION_STATUS_FILES",
        collection_files,
    )

    monkeypatch.setattr(
        sync_module,
        "PROCESSING_STATUS_FILES",
        processing_files,
    )

    return {
        "collection_files": collection_files,
        "processing_files": processing_files,
        "offers": offers,
    }


def read_status(path):
    """Lit un fichier de statut JSON."""

    return json.loads(path.read_text(encoding="utf-8"))


def write_status(path, data):
    """Réécrit un fichier de statut JSON."""

    path.write_text(
        json.dumps(data),
        encoding="utf-8",
    )


def test_valid_pipeline_statuses_are_accepted(
    pipeline_status_environment,
):
    """Une collecte et un traitement valides doivent être acceptés."""

    sync_module.validate_pipeline_statuses(
        pipeline_status_environment["offers"]
    )


@pytest.mark.parametrize("status", ["partial", "failed"])
def test_non_success_collection_is_rejected(
    pipeline_status_environment,
    status,
):
    """Une collecte partielle ou échouée doit bloquer la validation."""

    path = pipeline_status_environment["collection_files"]["AIRTEL"]
    data = read_status(path)

    data["status"] = status
    write_status(path, data)

    with pytest.raises(ValueError, match="Collecte AIRTEL non réussie"):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )


def test_non_success_yas_subcollection_is_rejected(
    pipeline_status_environment,
):
    """Une sous-collecte YAS non réussie doit bloquer la validation."""

    path = pipeline_status_environment["collection_files"]["YAS"]
    data = read_status(path)

    data["collections"][0]["status"] = "partial"
    write_status(path, data)

    with pytest.raises(ValueError, match="Une collecte YAS n'est pas réussie"):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )


@pytest.mark.parametrize("status", ["partial", "failed"])
def test_non_success_processing_is_rejected(
    pipeline_status_environment,
    status,
):
    """Un traitement partiel ou échoué doit bloquer la validation."""

    path = pipeline_status_environment["processing_files"]["ORANGE"]
    data = read_status(path)

    data["status"] = status
    write_status(path, data)

    with pytest.raises(ValueError, match="Traitement ORANGE non réussi"):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )


def test_collection_processing_count_mismatch_is_rejected(
    pipeline_status_environment,
):
    """Un écart entre collecte et traitement doit être rejeté."""

    path = pipeline_status_environment["processing_files"]["AIRTEL"]
    data = read_status(path)

    data["offers_found"] = 2
    write_status(path, data)

    with pytest.raises(ValueError, match="Écart entre collecte et traitement"):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )


def test_processing_before_collection_is_rejected(
    pipeline_status_environment,
):
    """Un traitement antérieur à la collecte doit être rejeté."""

    path = pipeline_status_environment["processing_files"]["AIRTEL"]
    data = read_status(path)

    data["collected_at"] = "2026-12-14T08:10:00+00:00"
    write_status(path, data)

    with pytest.raises(ValueError, match="est antérieur à sa collecte"):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )


def test_consolidated_count_mismatch_is_rejected(
    pipeline_status_environment,
):
    """Le nombre d'offres consolidées doit correspondre au traitement."""

    offers = pipeline_status_environment["offers"]

    offers.pop()

    with pytest.raises(ValueError, match="Écart dans le fichier consolidé"):
        sync_module.validate_pipeline_statuses(offers)

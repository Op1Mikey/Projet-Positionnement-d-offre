
import json

import pytest

import app.database.import_offers as sync_module
from app.database.import_offers import generate_hash
from app.database.import_offers import extract_external_id
from app.database.import_offers import load_offers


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

@pytest.mark.parametrize(
    "file_type",
    ["collection_files", "processing_files"],
)
def test_missing_status_file_is_rejected(
    pipeline_status_environment,
    file_type,
):
    """Un fichier de statut absent doit bloquer la validation."""

    path = pipeline_status_environment[file_type]["AIRTEL"]
    path.unlink()

    with pytest.raises(FileNotFoundError, match="Fichier de statut introuvable"):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )

@pytest.mark.parametrize(
    "invalid_data",
    [
        [],
        "invalid",
        None,
    ],
)
def test_invalid_collection_structure_is_rejected(
    pipeline_status_environment,
    invalid_data,
):
    """Une structure de collecte autre qu'un dictionnaire est rejetée."""

    path = pipeline_status_environment["collection_files"]["AIRTEL"]

    path.write_text(
        json.dumps(invalid_data),
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Statut de collecte invalide pour AIRTEL",
    ):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )

@pytest.mark.parametrize(
    "invalid_data",
    [
        [],
        "invalid",
        None,
    ],
)
def test_invalid_processing_structure_is_rejected(
    pipeline_status_environment,
    invalid_data,
):
    """Une structure de traitement autre qu'un dictionnaire est rejetée."""

    path = pipeline_status_environment["processing_files"]["ORANGE"]

    path.write_text(
        json.dumps(invalid_data),
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Statut de traitement invalide pour ORANGE",
    ):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )

@pytest.mark.parametrize(
    "file_type, expected_message",
    [
        (
            "collection_files",
            "Opérateur incorrect dans la collecte AIRTEL",
        ),
        (
            "processing_files",
            "Opérateur incorrect dans le traitement ORANGE",
        ),
    ],
)
def test_incorrect_operator_is_rejected(
    pipeline_status_environment,
    file_type,
    expected_message,
):
    """Un opérateur incorrect dans un statut doit bloquer la validation."""

    operator = "AIRTEL" if file_type == "collection_files" else "ORANGE"
    path = pipeline_status_environment[file_type][operator]

    data = read_status(path)
    data["operator"] = "UNKNOWN"
    write_status(path, data)

    with pytest.raises(ValueError, match=expected_message):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )

@pytest.mark.parametrize(
    "file_type, operator",
    [
        ("collection_files", "AIRTEL"),
        ("processing_files", "ORANGE"),
    ],
)
def test_invalid_status_date_is_rejected(
    pipeline_status_environment,
    file_type,
    operator,
):
    """Une date invalide dans un statut doit être rejetée."""

    path = pipeline_status_environment[file_type][operator]
    data = read_status(path)

    data["collected_at"] = "date-invalide"
    write_status(path, data)

    with pytest.raises(ValueError):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )

@pytest.mark.parametrize(
    "file_type, operator",
    [
        ("collection_files", "AIRTEL"),
        ("processing_files", "ORANGE"),
    ],
)
def test_missing_status_date_is_rejected(
    pipeline_status_environment,
    file_type,
    operator,
):
    """Une date de statut absente doit être rejetée."""

    path = pipeline_status_environment[file_type][operator]
    data = read_status(path)

    data.pop("collected_at")
    write_status(path, data)

    with pytest.raises(ValueError):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )

@pytest.mark.parametrize(
    "invalid_collections",
    [
        None,
        [],
        "invalid",
    ],
)
def test_missing_yas_collections_are_rejected(
    pipeline_status_environment,
    invalid_collections,
):
    """Les détails des sous-collectes YAS doivent être présents."""

    path = pipeline_status_environment["collection_files"]["YAS"]
    data = read_status(path)

    data["collections"] = invalid_collections
    write_status(path, data)

    with pytest.raises(
        ValueError,
        match="Les détails des collectes YAS sont absents",
    ):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )

@pytest.mark.parametrize(
    "invalid_collection",
    [
        None,
        [],
        "invalid",
    ],
)
def test_invalid_yas_collection_entry_is_rejected(
    pipeline_status_environment,
    invalid_collection,
):
    """Chaque entrée de sous-collecte YAS doit être un dictionnaire."""

    path = pipeline_status_environment["collection_files"]["YAS"]
    data = read_status(path)

    data["collections"] = [invalid_collection]
    write_status(path, data)

    with pytest.raises(
        ValueError,
        match="Une entrée de collecte YAS est invalide",
    ):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )

@pytest.mark.parametrize(
    "offers_found",
    [
        -1,
        "invalid",
        None,
    ],
)
def test_invalid_yas_collection_offer_count_is_rejected(
    pipeline_status_environment,
    offers_found,
):
    """Le nombre d'offres d'une sous-collecte YAS doit être valide."""

    path = pipeline_status_environment["collection_files"]["YAS"]
    data = read_status(path)

    data["collections"][0]["offers_found"] = offers_found
    write_status(path, data)

    with pytest.raises(ValueError):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )


def test_generate_hash_returns_sha256_hash():
    """L'empreinte générée doit être un SHA-256 valide."""
    data = {"operator": "YAS", "offers_found": 27}

    result = generate_hash(data)

    assert isinstance(result, str)
    assert len(result) == 64


def test_generate_hash_is_deterministic():
    """Deux données identiques doivent produire la même empreinte."""
    data = {"operator": "YAS", "offers_found": 27}

    first_hash = generate_hash(data)
    second_hash = generate_hash(data)

    assert first_hash == second_hash


@pytest.mark.parametrize(
    "detail_url, expected",
    [
        ("https://yas.mg/offer?offer_id=4020", "4020"),
        ("https://yas.mg/offer?other=1&offer_id=4022", "4022"),
        ("https://yas.mg/offer?other=1", None),
        (None, None),
    ],
)
def test_extract_external_id_for_yas(detail_url, expected):
    """L'identifiant officiel YAS doit être extrait de l'URL."""
    offer_data = {"detail_url": detail_url}

    assert extract_external_id(offer_data, "YAS") == expected


@pytest.mark.parametrize(
    "orange_details, expected",
    [
        ({"id": 123}, "123"),
        ({"id": "ABC123"}, "ABC123"),
        ({}, None),
        (None, None),
        ("invalid", None),
    ],
)
def test_extract_external_id_for_orange(orange_details, expected):
    """L'identifiant officiel Orange doit être extrait correctement."""
    offer_data = {"orange_details": orange_details}

    assert extract_external_id(offer_data, "ORANGE") == expected


def test_extract_external_id_for_airtel_returns_none():
    """Airtel ne possède pas encore d'identifiant officiel exploitable."""
    offer_data = {"name": "Forfait Airtel"}

    assert extract_external_id(offer_data, "AIRTEL") is None


def test_load_offers_returns_valid_offers(tmp_path, monkeypatch):
    """Le chargement retourne les offres du JSON."""
    import json
    import app.database.import_offers as sync_module

    json_file = tmp_path / "all_offers.json"
    expected_offers = [{"operator": "YAS", "name": "First Premium"}]

    json_file.write_text(
        json.dumps({"offers": expected_offers}),
        encoding="utf-8",
    )

    monkeypatch.setattr(sync_module, "JSON_FILE", json_file)

    assert load_offers() == expected_offers


def test_load_offers_raises_when_file_is_missing(tmp_path, monkeypatch):
    """Un fichier absent déclenche FileNotFoundError."""
    import app.database.import_offers as sync_module

    json_file = tmp_path / "missing.json"
    monkeypatch.setattr(sync_module, "JSON_FILE", json_file)

    with pytest.raises(FileNotFoundError):
        load_offers()


@pytest.mark.parametrize(
    "content",
    [
        {"offers": []},
        {"offers": "invalid"},
        {},
    ],
)
def test_load_offers_rejects_invalid_offers(
    tmp_path, monkeypatch, content
):
    """Les données absentes, vides ou invalides sont rejetées."""
    import json
    import app.database.import_offers as sync_module

    json_file = tmp_path / "all_offers.json"
    json_file.write_text(json.dumps(content), encoding="utf-8")

    monkeypatch.setattr(sync_module, "JSON_FILE", json_file)

    with pytest.raises(ValueError):
        load_offers()



@pytest.mark.parametrize(
    "invalid_count",
    [-1, "invalid", None, 1.5],
)
def test_invalid_collection_count_is_rejected(
    pipeline_status_environment,
    invalid_count,
):
    """Un nombre d'offres collectées invalide doit être rejeté."""

    path = pipeline_status_environment["collection_files"]["AIRTEL"]
    data = read_status(path)

    data["offers_found"] = invalid_count
    write_status(path, data)

    with pytest.raises(ValueError):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )


@pytest.mark.parametrize(
    "invalid_count",
    [-1, "invalid", None, 1.5],
)
def test_invalid_processing_count_is_rejected(
    pipeline_status_environment,
    invalid_count,
):
    """Un nombre d'offres traitées invalide doit être rejeté."""

    path = pipeline_status_environment["processing_files"]["AIRTEL"]
    data = read_status(path)

    data["offers_found"] = invalid_count
    write_status(path, data)

    with pytest.raises(ValueError):
        sync_module.validate_pipeline_statuses(
            pipeline_status_environment["offers"]
        )

def test_generate_offer_key_handles_multiple_collisions():
    """La troisième stratégie doit résoudre une collision persistante."""

    name = "Forfait Internet"
    operator = "YAS"

    used_keys = {
        "YAS": {
            "forfait-internet",
        }
    }

    first_suffix = sync_module.hashlib.sha256(
        name.encode("utf-8")
    ).hexdigest()[:8]

    second_key = f"forfait-internet-{first_suffix}"
    used_keys["YAS"].add(second_key)

    generated_key = sync_module.generate_offer_key(
        name,
        operator,
        used_keys,
    )

    expected_identity = f"{operator}:{name}:"

    expected_suffix = sync_module.hashlib.sha256(
        expected_identity.encode("utf-8")
    ).hexdigest()[:12]

    assert generated_key == f"forfait-internet-{expected_suffix}"
    assert generated_key in used_keys["YAS"]

def test_generate_offer_key_uses_counter_after_persistent_collision():
    """Le compteur doit résoudre une collision persistante."""

    name = "Forfait Internet"
    operator = "YAS"

    first_key = "forfait-internet"

    second_suffix = sync_module.hashlib.sha256(
        name.encode("utf-8")
    ).hexdigest()[:8]

    second_key = f"forfait-internet-{second_suffix}"

    third_identity = f"{operator}:{name}:"

    third_suffix = sync_module.hashlib.sha256(
        third_identity.encode("utf-8")
    ).hexdigest()[:12]

    third_key = f"forfait-internet-{third_suffix}"

    used_keys = {
        "YAS": {
            first_key,
            second_key,
            third_key,
            f"{third_key}-2",
        }
    }

    generated_key = sync_module.generate_offer_key(
        name,
        operator,
        used_keys,
    )

    assert generated_key == f"{third_key}-3"
    assert generated_key in used_keys["YAS"]

@pytest.mark.parametrize(
    "invalid_value",
    [
        "abc",
        "12.3.4",
        object(),
    ],
)
def test_is_numeric_rejects_values_that_raise_conversion_errors(
    invalid_value,
):
    """Les erreurs de conversion doivent retourner False."""

    assert sync_module.is_numeric(invalid_value) is False

@pytest.mark.parametrize(
    "offer, expected",
    [
        (
            {
                "operator": "AIRTEL",
                "source_url": "https://airtel.mg/forfaits",
            },
            (
                "AIRTEL",
                "Site officiel Airtel - Forfaits appels",
                "website",
                "https://airtel.mg/forfaits",
            ),
        ),
        (
            {
                "operator": "YAS",
                "source_url": "https://yas.mg/forfaits",
            },
            (
                "YAS",
                "Site officiel YAS - Forfaits Internet",
                "website",
                "https://yas.mg/forfaits",
            ),
        ),
        (
            {
                "operator": "YAS",
                "source_url": "https://yas.mg/forfaits-mixte",
            },
            (
                "YAS",
                "Site officiel YAS - Forfaits mixtes",
                "website",
                "https://yas.mg/forfaits-mixte",
            ),
        ),
    ],
)
def test_get_source_info_identifies_official_operator_sources(
    offer,
    expected,
):
    """Identifie correctement les sources officielles des opérateurs."""

    assert sync_module.get_source_info(offer) == expected

def test_get_source_info_handles_unknown_operator():
    """Une source inconnue utilise un nom générique."""

    offer = {
        "operator": "TELMA",
        "source_url": "https://example.mg/offres",
    }

    result = sync_module.get_source_info(offer)

    assert result == (
        "TELMA",
        "Source web - TELMA",
        "website",
        "https://example.mg/offres",
    )

@pytest.mark.parametrize(
    "invalid_value",
    ["abc", "12.3.4", object()],
)
def test_normalize_numeric_returns_none_for_invalid_values(invalid_value):
    """Une valeur non numérique doit retourner None."""

    assert sync_module.normalize_numeric(invalid_value) is None

def test_all_yas_subcollections_are_counted(
    pipeline_status_environment,
):
    """Le total YAS doit additionner toutes les sous-collectes."""

    collection_path = pipeline_status_environment["collection_files"]["YAS"]
    processing_path = pipeline_status_environment["processing_files"]["YAS"]

    data = read_status(collection_path)
    data["collections"].append(dict(data["collections"][0]))
    write_status(collection_path, data)

    processing = read_status(processing_path)
    processing["offers_found"] = 2
    write_status(processing_path, processing)

    offers = pipeline_status_environment["offers"] + [
        {"operator": "YAS", "name": "Offre test YAS 2"}
    ]

    sync_module.validate_pipeline_statuses(offers)
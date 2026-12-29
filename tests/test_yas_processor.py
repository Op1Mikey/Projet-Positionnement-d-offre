
import json

import pytest

import app.processors.yas as yas_processor

from app.processors.yas import (
    save_processing_status,
    load_offers,
    extract_internet_mb,
    extract_sms,
    extract_call_credit,
    extract_calls_minutes,
    extract_validity,
    normalize_category,
    normalize_offer,
    backup_existing_file,
    main
)

from app.scrapers.base import CollectionResult


def test_save_processing_status_success(tmp_path, monkeypatch):
    """Vérifie l'enregistrement d'un statut de traitement réussi."""

    monkeypatch.setattr(
        yas_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    processing = CollectionResult(
        operator="YAS",
        source_name="Forfaits Internet",
        status="success",
        offers_found=18
    )

    result = save_processing_status(processing)

    status_file = tmp_path / "processing_status.json"

    assert result == processing
    assert status_file.exists()

    data = json.loads(status_file.read_text(encoding="utf-8"))

    assert data["operator"] == "YAS"
    assert data["status"] == "success"
    assert data["offers_found"] == 18


def test_save_processing_status_invalid_status(tmp_path, monkeypatch):
    """Vérifie le rejet d'un statut invalide."""

    monkeypatch.setattr(
        yas_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    processing = CollectionResult(
        operator="YAS",
        source_name="Forfaits Internet",
        status="invalid",
        offers_found=18
    )

    with pytest.raises(ValueError, match="Statut invalide"):
        save_processing_status(processing)


def test_save_processing_status_negative_offers(tmp_path, monkeypatch):
    """Vérifie le rejet d'un nombre d'offres négatif."""

    monkeypatch.setattr(
        yas_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    processing = CollectionResult(
        operator="YAS",
        source_name="Forfaits Internet",
        status="success",
        offers_found=-1
    )

    with pytest.raises(
        ValueError,
        match="Le nombre d'offres ne peut pas être négatif"
    ):
        save_processing_status(processing)


def test_save_processing_status_failed_without_error(tmp_path, monkeypatch):
    """Vérifie qu'une collecte échouée doit préciser son erreur."""

    monkeypatch.setattr(
        yas_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    processing = CollectionResult(
        operator="YAS",
        source_name="Forfaits Internet",
        status="failed",
        offers_found=0
    )

    with pytest.raises(
        ValueError,
        match="Une collecte échouée doit préciser son erreur"
    ):
        save_processing_status(processing)


def test_save_processing_status_empty_not_confirmed(tmp_path, monkeypatch):
    """Vérifie qu'une collecte vide doit être explicitement confirmée."""

    monkeypatch.setattr(
        yas_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    processing = CollectionResult(
        operator="YAS",
        source_name="Forfaits Internet",
        status="success",
        offers_found=0,
        empty_result_confirmed=False
    )

    with pytest.raises(
        ValueError,
        match="Une collecte vide doit être explicitement confirmée"
    ):
        save_processing_status(processing)


def test_load_offers_success(tmp_path):
    """Vérifie le chargement d'une liste d'offres JSON."""

    file_path = tmp_path / "offers.json"

    offers = [
        {"name": "YAS Internet 100"},
        {"name": "YAS Internet 500"}
    ]

    file_path.write_text(
        json.dumps(offers, ensure_ascii=False),
        encoding="utf-8"
    )

    result = load_offers(file_path)

    assert result == offers
    assert len(result) == 2


def test_load_offers_file_not_found(tmp_path):
    """Vérifie l'erreur lorsqu'un fichier source est introuvable."""

    file_path = tmp_path / "missing.json"

    with pytest.raises(
        FileNotFoundError,
        match="Fichier source introuvable"
    ):
        load_offers(file_path)


def test_load_offers_invalid_structure(tmp_path):
    """Vérifie le rejet d'un JSON qui ne contient pas une liste."""

    file_path = tmp_path / "offers.json"

    file_path.write_text(
        json.dumps({"offers": []}),
        encoding="utf-8"
    )

    with pytest.raises(
        ValueError,
        match="ne contient pas une liste"
    ):
        load_offers(file_path)


def test_extract_internet_mb_mo():
    """Vérifie l'extraction d'un volume exprimé en Mo."""

    result = extract_internet_mb([
        "Internet 500 Mo"
    ])

    assert result == 500


def test_extract_internet_mb_go():
    """Vérifie la conversion d'un volume exprimé en Go vers Mo."""

    result = extract_internet_mb([
        "Internet 2 Go"
    ])

    assert result == 2000


def test_extract_internet_mb_decimal_comma():
    """Vérifie l'extraction d'un volume décimal avec une virgule."""

    result = extract_internet_mb([
        "Internet 1,5 Go"
    ])

    assert result == 1500


def test_extract_internet_mb_ambiguous_benefit():
    """Vérifie que les volumes ambigus contenant 'et/ou' sont ignorés."""

    result = extract_internet_mb([
        "500 Mo et/ou appels"
    ])

    assert result is None


def test_extract_internet_mb_no_volume():
    """Vérifie le résultat lorsqu'aucun volume Internet n'est détecté."""

    result = extract_internet_mb([
        "Appels illimités",
        "SMS vers tous les réseaux"
    ])

    assert result is None


def test_extract_sms_same_network():
    """Vérifie l'extraction des SMS vers le même réseau."""

    result = extract_sms([
        "100 SMS vers mon réseau"
    ])

    assert result == {
        "same_network": 100,
        "other_networks": None,
        "all_networks": None,
        "unspecified": None
    }


def test_extract_sms_other_networks():
    """Vérifie l'extraction des SMS vers les autres réseaux."""

    result = extract_sms([
        "50 SMS vers les autres réseaux"
    ])

    assert result == {
        "same_network": None,
        "other_networks": 50,
        "all_networks": None,
        "unspecified": None
    }


def test_extract_sms_all_networks():
    """Vérifie l'extraction des SMS vers tous les réseaux."""

    result = extract_sms([
        "200 SMS vers tous les réseaux"
    ])

    assert result == {
        "same_network": None,
        "other_networks": None,
        "all_networks": 200,
        "unspecified": None
    }


def test_extract_sms_unspecified_network():
    """Vérifie que les SMS sans réseau précisé restent non classés"""

    result = extract_sms([
        "75 SMS inclus"
    ])

    assert result == {
        "same_network": None,
        "other_networks": None,
        "all_networks": None,
        "unspecified": 75
    }


def test_extract_sms_ambiguous_benefit():
    """Vérifie que les SMS ambigus ne sont pas interprétés."""

    result = extract_sms([
        "100 SMS et/ou appels vers tous les réseaux"
    ])

    assert result == {
        "same_network": None,
        "other_networks": None,
        "all_networks": None,
        "unspecified": None
    }


def test_extract_call_credit_simple():
    """Vérifie l'extraction d'un crédit d'appels simple."""

    result = extract_call_credit([
        "500 Ar de crédit d'appels"
    ])

    assert result == 500


def test_extract_call_credit_with_spaces():
    """Vérifie l'extraction d'un crédit avec des espaces dans le montant."""

    result = extract_call_credit([
        "10 000 Ar de crédit d'appels"
    ])

    assert result == 10000


def test_extract_call_credit_non_breaking_space():
    """Vérifie l'extraction d'un crédit avec un espace insécable."""

    result = extract_call_credit([
        "10\u00a0000 Ar de crédit d'appels"
    ])

    assert result == 10000


def test_extract_call_credit_not_found():
    """Vérifie le résultat lorsqu'aucun crédit d'appels n'est présent."""

    result = extract_call_credit([
        "Appels illimités",
        "SMS vers tous les réseaux"
    ])

    assert result is None


# ============================================================
# TESTS DE extract_calls_minutes()
# ============================================================

def test_extract_calls_minutes():
    """Vérifie l'extraction des minutes d'appels."""

    assert extract_calls_minutes([
        "120 minutes d'appels nationaux"
    ]) == 120


def test_extract_calls_minutes_min():
    """Vérifie l'extraction avec l'abréviation min."""

    assert extract_calls_minutes([
        "45 min d'appel"
    ]) == 45


def test_extract_calls_minutes_ignore_international():
    """Vérifie que les minutes internationales sont ignorées."""

    assert extract_calls_minutes([
        "120 minutes d'appels internationaux"
    ]) is None


def test_extract_calls_minutes_not_found():
    """Vérifie l'absence de minutes d'appels."""

    assert extract_calls_minutes([
        "SMS illimités",
        "Internet 500 Mo"
    ]) is None


# ============================================================
# TESTS DE extract_validity()
# ============================================================

def test_extract_validity_hours():
    """Vérifie l'extraction d'une validité en heures."""

    assert extract_validity([
        "Valide 24 heures"
    ]) == {
        "value": 24,
        "unit": "hours"
    }


def test_extract_validity_days():
    """Vérifie l'extraction d'une validité en jours."""

    assert extract_validity([
        "Valide 7 jours"
    ]) == {
        "value": 7,
        "unit": "days"
    }


def test_extract_validity_short_units():
    """Vérifie les unités abrégées h et j."""

    assert extract_validity([
        "Valide 12h"
    ]) == {
        "value": 12,
        "unit": "hours"
    }

    assert extract_validity([
        "Valide 3j"
    ]) == {
        "value": 3,
        "unit": "days"
    }


def test_extract_validity_not_found():
    """Vérifie le résultat lorsqu'aucune validité n'est présente."""

    assert extract_validity([
        "Internet 500 Mo",
        "SMS illimités"
    ]) == {
        "value": None,
        "unit": None
    }


# ============================================================
# TESTS DE normalize_category()
# ============================================================

def test_normalize_category_sms():
    """Vérifie la détection d'une offre SMS uniquement."""

    offer = {
        "name": "SMS 100",
        "benefits": ["100 SMS vers tous les réseaux"],
        "category": "mixte"
    }

    assert normalize_category(offer) == "sms"


def test_normalize_category_sms_with_internet():
    """Vérifie qu'une offre SMS contenant Internet n'est pas classée SMS."""

    offer = {
        "name": "SMS Internet",
        "benefits": ["500 Mo Internet"],
        "category": "mixte"
    }

    assert normalize_category(offer) == "mixte"


def test_normalize_category_sms_with_call_credit():
    """Vérifie qu'une offre SMS avec crédit d'appels reste mixte."""

    offer = {
        "name": "SMS Bonus",
        "benefits": ["500 Ar de crédit d'appels"],
        "category": "mixte"
    }

    assert normalize_category(offer) == "mixte"


def test_normalize_category_international():
    """Vérifie la catégorie des offres internationales."""

    offer = {
        "name": "International",
        "benefits": ["30 minutes internationales"],
        "category": "mixte"
    }

    assert normalize_category(offer) == "appels"


def test_normalize_category_default():
    """Vérifie la catégorie par défaut."""

    offer = {
        "name": "Forfait classique",
        "benefits": []
    }

    assert normalize_category(offer) == "mixte"


def test_normalize_category_preserves_category():
    """Vérifie la conservation de la catégorie existante."""

    offer = {
        "name": "Internet",
        "benefits": ["500 Mo"],
        "category": "internet"
    }

    assert normalize_category(offer) == "internet"


# ============================================================
# TESTS DE normalize_offer()
# ============================================================

def test_normalize_offer_complete():
    """Vérifie la normalisation complète d'une offre."""

    offer = {
        "name": "YAS Internet",
        "category": "internet",
        "subcategory": "Forfait Internet",
        "price_ariary": 5000,
        "price_raw": "5 000 Ar",
        "benefits": [
            "1 Go Internet",
            "100 SMS vers tous les réseaux",
            "Valide 7 jours"
        ],
        "activation_code": "*123#",
        "source_url": "https://example.com",
        "detail_url": "https://example.com/detail"
    }

    result = normalize_offer(offer)

    assert result["operator"] == "YAS"
    assert result["category"] == "internet"
    assert result["name"] == "YAS Internet"
    assert result["price_ariary"] == 5000
    assert result["internet_mb"] == 1000
    assert result["sms"]["all_networks"] == 100
    assert result["validity"] == {
        "value": 7,
        "unit": "days"
    }
    assert result["activation_code"] == "*123#"
    assert result["activation_code_airtel_money"] is None
    assert result["balance_code"] is None
    assert result["source_url"] == "https://example.com"
    assert result["detail_url"] == "https://example.com/detail"


def test_normalize_offer_missing_benefits():
    """Vérifie la normalisation sans avantages."""

    result = normalize_offer({
        "name": "Offre YAS",
        "category": "mixte"
    })

    assert result["operator"] == "YAS"
    assert result["benefits"] == []
    assert result["internet_mb"] is None
    assert result["calls_minutes"] is None
    assert result["call_credit_ariary"] is None
    assert result["validity"] == {
        "value": None,
        "unit": None
    }


def test_normalize_offer_invalid_benefits():
    """Vérifie le remplacement des avantages non conformes."""

    result = normalize_offer({
        "name": "Offre YAS",
        "benefits": "Internet 500 Mo"
    })

    assert result["benefits"] == []
    assert result["internet_mb"] is None


# ============================================================
# TESTS DE backup_existing_file()
# ============================================================

def test_backup_existing_file(tmp_path, monkeypatch):
    """Vérifie la sauvegarde d'un fichier existant."""

    output_file = tmp_path / "yas_offers.json"
    output_file.write_text(
        '{"total_offers": 27}',
        encoding="utf-8"
    )

    monkeypatch.setattr(
        yas_processor,
        "OUTPUT_FILE",
        output_file
    )

    backup_existing_file()

    backups = list(
        tmp_path.glob("yas_offers_backup_*.json")
    )

    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == (
        '{"total_offers": 27}'
    )

    assert output_file.exists()


def test_backup_existing_file_missing(tmp_path, monkeypatch):
    """Vérifie qu'aucune sauvegarde n'est créée si le fichier est absent."""

    output_file = tmp_path / "yas_offers.json"

    monkeypatch.setattr(
        yas_processor,
        "OUTPUT_FILE",
        output_file
    )

    backup_existing_file()

    assert not output_file.exists()
    assert list(tmp_path.glob("yas_offers_backup_*.json")) == []


# ============================================================
# TESTS DE main()
# ============================================================

def test_main_success(tmp_path, monkeypatch):
    """Vérifie le traitement complet de deux sources YAS."""

    output_file = tmp_path / "yas_offers.json"

    monkeypatch.setattr(
        yas_processor,
        "INPUT_FILES",
        ["internet.json", "mixte.json"]
    )

    monkeypatch.setattr(
        yas_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    monkeypatch.setattr(
        yas_processor,
        "OUTPUT_FILE",
        output_file
    )

    def fake_load_offers(file_path):
        if file_path == "internet.json":
            return [
                {
                    "name": "Internet 1",
                    "category": "internet",
                    "benefits": ["1 Go Internet"]
                }
            ]

        return [
            {
                "name": "SMS 100",
                "category": "mixte",
                "benefits": ["100 SMS vers tous les réseaux"]
            }
        ]

    monkeypatch.setattr(
        yas_processor,
        "load_offers",
        fake_load_offers
    )

    result = main()

    assert result.status == "success"
    assert result.offers_found == 2
    assert output_file.exists()

    data = json.loads(
        output_file.read_text(encoding="utf-8")
    )

    assert data["operator"] == "YAS"
    assert data["country"] == "Madagascar"
    assert data["total_offers"] == 2
    assert len(data["offers"]) == 2
    assert "internet" in data["categories"]
    assert "sms" in data["categories"]

    status_file = tmp_path / "processing_status.json"
    assert status_file.exists()


def test_main_empty_sources(tmp_path, monkeypatch):
    """Vérifie le traitement lorsque les sources sont vides."""

    monkeypatch.setattr(
        yas_processor,
        "INPUT_FILES",
        ["internet.json", "mixte.json"]
    )

    monkeypatch.setattr(
        yas_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    monkeypatch.setattr(
        yas_processor,
        "load_offers",
        lambda file_path: []
    )

    result = main()

    assert result.status == "failed"
    assert "Aucune offre trouvée" in result.error_message

    assert (
        tmp_path / "processing_status.json"
    ).exists()


def test_main_source_error(tmp_path, monkeypatch):
    """Vérifie la gestion d'une erreur de chargement."""

    monkeypatch.setattr(
        yas_processor,
        "INPUT_FILES",
        ["internet.json"]
    )

    monkeypatch.setattr(
        yas_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    def raise_error(file_path):
        raise FileNotFoundError("Source introuvable")

    monkeypatch.setattr(
        yas_processor,
        "load_offers",
        raise_error
    )

    result = main()

    assert result.status == "failed"
    assert result.error_message == "Source introuvable"

    assert (
        tmp_path / "processing_status.json"
    ).exists()

def test_main_exactly_27_offers(tmp_path, monkeypatch):
    """Vérifie le traitement des 27 offres attendues."""

    monkeypatch.setattr(
        yas_processor,
        "INPUT_FILES",
        ["source.json"]
    )

    monkeypatch.setattr(
        yas_processor,
        "load_offers",
        lambda file_path: [{"name": f"Offre {i}"} for i in range(27)]
    )

    monkeypatch.setattr(
        yas_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    monkeypatch.setattr(
        yas_processor,
        "OUTPUT_FILE",
        tmp_path / "yas_offers.json"
    )

    monkeypatch.setattr(
        yas_processor,
        "backup_existing_file",
        lambda: None
    )

    statuses = []

    monkeypatch.setattr(
        yas_processor,
        "save_processing_status",
        lambda processing: statuses.append(processing)
    )

    result = main()

    assert result.status == "success"
    assert result.offers_found == 27
    assert statuses[-1].status == "success"

def test_normalize_offers_success():
    """Vérifie la normalisation d'une liste d'offres."""

    offers = [
        {"name": "Offre 1", "benefits": []},
        {"name": "Offre 2", "benefits": []}
    ]

    result = yas_processor.normalize_offers(offers)

    assert len(result) == 2
    assert all(offer["operator"] == "YAS" for offer in result)


def test_normalize_offers_empty():
    """Vérifie la normalisation d'une liste vide."""

    result = yas_processor.normalize_offers([])

    assert result == []

def test_normalize_offers_success():
    """Vérifie la normalisation d'une liste d'offres."""

    offers = [
        {"name": "Offre 1", "benefits": []},
        {"name": "Offre 2", "benefits": []}
    ]

    result = yas_processor.normalize_offers(offers)

    assert len(result) == 2
    assert all(offer["operator"] == "YAS" for offer in result)


def test_normalize_offers_empty():
    """Vérifie la normalisation d'une liste vide."""

    result = yas_processor.normalize_offers([])

    assert result == []

def test_main_no_processed_offers(tmp_path, monkeypatch):
    """Vérifie le rejet des offres après une normalisation vide."""

    monkeypatch.setattr(
        yas_processor,
        "INPUT_FILES",
        ["source.json"]
    )

    monkeypatch.setattr(
        yas_processor,
        "load_offers",
        lambda file_path: [{"name": "Offre test"}]
    )

    monkeypatch.setattr(
        yas_processor,
        "normalize_offers",
        lambda offers: []
    )

    statuses = []

    monkeypatch.setattr(
        yas_processor,
        "save_processing_status",
        lambda processing: statuses.append(processing)
    )

    result = main()

    assert result.status == "failed"
    assert "Aucune offre exploitable" in result.error_message
    assert statuses[-1].status == "failed"
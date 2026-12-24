import json

from app.processors.orange import (
    save_processing_status,
    load_source,
    extract_price,
    extract_price_raw,
    extract_internet_mb,
    extract_calls_minutes,
    extract_sms_count,
    extract_sms_from_text,
    get_category,
    normalize_variant,
    backup_existing_file,
    main
)

import app.processors.orange as orange_processor
from app.scrapers.base import CollectionResult

def test_extract_price_returns_integer():
    variant = {
        "price": {
            "applicable": {
                "price": "5000"
            }
        }
    }

    assert extract_price(variant) == 5000


def test_extract_price_returns_float():
    variant = {
        "price": {
            "applicable": {
                "price": "1500.50"
            }
        }
    }

    assert extract_price(variant) == 1500.50


def test_extract_price_returns_none_when_missing():
    assert extract_price({}) is None


def test_extract_price_returns_none_for_invalid_price():
    variant = {
        "price": {
            "applicable": {
                "price": "invalid"
            }
        }
    }

    assert extract_price(variant) is None


def test_extract_price_returns_none_when_price_data_is_not_dict():
    assert extract_price({"price": "5000"}) is None


def test_extract_price_returns_none_when_applicable_is_not_dict():
    variant = {
        "price": {
            "applicable": "5000"
        }
    }

    assert extract_price(variant) is None

def test_extract_price_raw_returns_formatted_price():
    variant = {
        "price": {
            "applicable": {
                "price_formatted": "5 000 Ar"
            }
        }
    }

    assert extract_price_raw(variant) == "5 000 Ar"


def test_extract_price_raw_returns_none_when_missing():
    assert extract_price_raw({}) is None


def test_extract_price_raw_returns_none_when_price_data_is_not_dict():
    assert extract_price_raw({"price": "5000"}) is None


def test_extract_price_raw_returns_none_when_applicable_is_not_dict():
    variant = {
        "price": {
            "applicable": "5000"
        }
    }

    assert extract_price_raw(variant) is None

def test_extract_internet_mb_converts_go_to_mo():
    assert extract_internet_mb("Forfait 2 Go") == 2000.0


def test_extract_internet_mb_returns_mo():
    assert extract_internet_mb("Forfait 500 Mo") == 500.0


def test_extract_internet_mb_handles_decimal_comma():
    assert extract_internet_mb("Forfait 1,5 Go") == 1500.0


def test_extract_internet_mb_handles_decimal_point():
    assert extract_internet_mb("Forfait 1.5 Go") == 1500.0


def test_extract_internet_mb_is_case_insensitive():
    assert extract_internet_mb("Forfait 2 GO") == 2000.0


def test_extract_internet_mb_returns_none_without_volume():
    assert extract_internet_mb("Forfait appels et SMS") is None

def test_extract_calls_minutes_returns_integer_value():
    assert extract_calls_minutes("100 minutes") == 100.0


def test_extract_calls_minutes_accepts_min_abbreviation():
    assert extract_calls_minutes("Forfait 50 min") == 50.0


def test_extract_calls_minutes_handles_decimal_comma():
    assert extract_calls_minutes("1,5 minutes") == 1.5


def test_extract_calls_minutes_handles_decimal_point():
    assert extract_calls_minutes("2.5 min") == 2.5


def test_extract_calls_minutes_is_case_insensitive():
    assert extract_calls_minutes("100 MINUTES") == 100.0


def test_extract_calls_minutes_returns_none_without_duration():
    assert extract_calls_minutes("Forfait Internet et SMS") is None

def test_extract_calls_minutes_excludes_international_calls():
    assert extract_calls_minutes(
        "120 minutes d'appels internationaux"
    ) is None


def test_extract_calls_minutes_accepts_national_calls():
    assert extract_calls_minutes(
        "120 minutes d'appels nationaux"
    ) == 120.0

def test_extract_sms_count_returns_integer():
    assert extract_sms_count("100 SMS") == 100


def test_extract_sms_count_accepts_lowercase():
    assert extract_sms_count("250 sms") == 250


def test_extract_sms_count_accepts_mixed_case():
    assert extract_sms_count("75 Sms") == 75


def test_extract_sms_count_returns_none_without_sms():
    assert extract_sms_count("Forfait 2 Go") is None


def test_extract_sms_count_returns_none_without_number():
    assert extract_sms_count("SMS illimités") is None

def test_extract_sms_from_text_returns_sms_count():
    assert extract_sms_from_text("100 SMS vers tous les opérateurs") == 100


def test_extract_sms_from_text_accepts_without_accent():
    assert extract_sms_from_text("250 SMS vers tous les operateurs") == 250


def test_extract_sms_from_text_is_case_insensitive():
    assert extract_sms_from_text("75 sms VERS TOUS LES OPÉRATEURS") == 75


def test_extract_sms_from_text_returns_none_without_matching_phrase():
    assert extract_sms_from_text("100 SMS vers Orange uniquement") is None


def test_extract_sms_from_text_returns_none_without_sms_number():
    assert extract_sms_from_text("SMS vers tous les opérateurs") is None

def test_get_category_returns_sms():
    assert get_category("sms", "SMS 100") == "sms"


def test_get_category_returns_internet():
    assert get_category("akama_be_connect", "Internet 2 Go") == "internet"


def test_get_category_returns_mixte():
    assert get_category("mix_kompoze", "Mix 500") == "mixte"


def test_get_category_returns_appels():
    assert get_category("allo", "Appels 100 minutes") == "appels"


def test_get_category_returns_mixte_for_unknown_source():
    assert get_category("unknown", "Offre spéciale") == "mixte"


def test_get_category_accepts_empty_variant_name():
    assert get_category("sms", "") == "sms"

def test_normalize_variant_returns_expected_structure():
    variant = {
        "id": 123,
        "sku": "OR-123",
        "name": "Forfait 2 Go",
        "price": {
            "applicable": {
                "price": "5000",
                "price_formatted": "5 000 Ar"
            }
        },
        "main_features": ["Internet mobile", "Validité 30 jours"],
        "is_active": True,
        "in_stock": True
    }

    product_info = {
        "name": "Akama Be Connect"
    }

    result = normalize_variant(
        variant,
        "akama_be_connect",
        product_info
    )

    assert result["operator"] == "ORANGE"
    assert result["category"] == "internet"
    assert result["subcategory"] == "akama_be_connect"
    assert result["name"] == "Forfait 2 Go"
    assert result["price_ariary"] == 5000
    assert result["price_raw"] == "5 000 Ar"
    assert result["internet_mb"] == 2000.0
    assert result["benefits"] == [
        "Internet mobile",
        "Validité 30 jours",
        "Akama Be Connect"
    ]
    assert result["orange_details"]["id"] == 123
    assert result["orange_details"]["sku"] == "OR-123"


def test_normalize_variant_uses_default_name_when_missing():
    result = normalize_variant(
        {},
        "sms",
        {}
    )

    assert result["name"] == "Offre Orange sans nom"


def test_normalize_variant_handles_non_list_features():
    variant = {
        "name": "Offre spéciale",
        "main_features": "Internet illimité"
    }

    result = normalize_variant(
        variant,
        "mix_kompoze",
        {}
    )

    assert result["benefits"] == []


def test_normalize_variant_ignores_none_features():
    variant = {
        "name": "Offre spéciale",
        "main_features": [
            "Appels",
            None,
            "SMS"
        ]
    }

    result = normalize_variant(
        variant,
        "mix_kompoze",
        {}
    )

    assert result["benefits"] == ["Appels", "SMS"]


def test_normalize_variant_does_not_duplicate_product_name():
    variant = {
        "name": "Offre spéciale",
        "main_features": ["Akama Be Connect"]
    }

    result = normalize_variant(
        variant,
        "akama_be_connect",
        {"name": "Akama Be Connect"}
    )

    assert result["benefits"] == ["Akama Be Connect"]


def test_normalize_variant_extracts_sms_for_all_networks():
    variant = {
        "name": "Forfait spécial"
    }

    result = normalize_variant(
        variant,
        "sms",
        {"name": "100 SMS vers tous les opérateurs"}
    )

    assert result["sms"]["all_networks"] == 100
    assert result["sms"]["unspecified"] is None


def test_normalize_variant_extracts_unspecified_sms():
    variant = {
        "name": "250 SMS"
    }

    result = normalize_variant(
        variant,
        "sms",
        {"name": "Offre SMS"}
    )

    assert result["sms"]["unspecified"] == 250
    assert result["sms"]["all_networks"] is None


def test_normalize_variant_keeps_empty_optional_fields():
    result = normalize_variant(
        {"name": "Offre spéciale"},
        "mix_kompoze",
        {}
    )

    assert result["calls_minutes"] is None
    assert result["call_credit_ariary"] is None
    assert result["validity"] == {
        "value": None,
        "unit": None
    }
    assert result["activation_code"] is None
    assert result["source_url"] is None
    assert result["detail_url"] is None

def test_load_source_returns_json_list(tmp_path):
    file_path = tmp_path / "orange.json"
    data = [{"name": "Offre Orange"}, {"name": "Akama"}]

    file_path.write_text(
        json.dumps(data),
        encoding="utf-8"
    )

    result = load_source(file_path)

    assert result == data


def test_load_source_returns_json_dictionary(tmp_path):
    file_path = tmp_path / "orange.json"
    data = {"name": "Offre Orange"}

    file_path.write_text(
        json.dumps(data),
        encoding="utf-8"
    )

    result = load_source(file_path)

    assert result == data


def test_load_source_raises_error_when_file_missing(tmp_path):
    file_path = tmp_path / "missing.json"

    try:
        load_source(file_path)
        assert False, "Une erreur FileNotFoundError était attendue"
    except FileNotFoundError:
        pass


def test_load_source_raises_error_for_invalid_json(tmp_path):
    file_path = tmp_path / "invalid.json"
    file_path.write_text("{invalid json", encoding="utf-8")

    try:
        load_source(file_path)
        assert False, "Une erreur JSONDecodeError était attendue"
    except json.JSONDecodeError:
        pass

def test_save_processing_status_success(tmp_path, monkeypatch):
    monkeypatch.setattr(
        orange_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    processing = CollectionResult(
        operator="ORANGE",
        source_name="akama_be_connect",
        status="success",
        offers_found=20
    )

    result = save_processing_status(processing)

    status_file = tmp_path / "processing_status.json"
    saved_data = json.loads(status_file.read_text(encoding="utf-8"))

    assert result is processing
    assert status_file.exists()
    assert saved_data["operator"] == "ORANGE"
    assert saved_data["status"] == "success"
    assert saved_data["offers_found"] == 20


def test_save_processing_status_partial(tmp_path, monkeypatch):
    monkeypatch.setattr(
        orange_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    processing = CollectionResult(
        operator="ORANGE",
        source_name="sms",
        status="partial",
        offers_found=5
    )

    save_processing_status(processing)

    saved_data = json.loads(
        (tmp_path / "processing_status.json").read_text(encoding="utf-8")
    )

    assert saved_data["status"] == "partial"
    assert saved_data["offers_found"] == 5


def test_save_processing_status_failed(tmp_path, monkeypatch):
    monkeypatch.setattr(
        orange_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    processing = CollectionResult(
        operator="ORANGE",
        source_name="allo",
        status="failed",
        error_message="Erreur de collecte"
    )

    save_processing_status(processing)

    saved_data = json.loads(
        (tmp_path / "processing_status.json").read_text(encoding="utf-8")
    )

    assert saved_data["status"] == "failed"
    assert saved_data["error_message"] == "Erreur de collecte"


def test_save_processing_status_creates_directory(tmp_path, monkeypatch):
    processed_dir = tmp_path / "orange" / "processed"

    monkeypatch.setattr(
        orange_processor,
        "PROCESSED_DIR",
        processed_dir
    )

    processing = CollectionResult(
        operator="ORANGE",
        source_name="sms",
        status="partial",
        offers_found=3
    )

    save_processing_status(processing)

    assert (processed_dir / "processing_status.json").exists()


def test_save_processing_status_rejects_invalid_status(tmp_path, monkeypatch):
    monkeypatch.setattr(
        orange_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    processing = CollectionResult(
        operator="ORANGE",
        source_name="sms",
        status="invalid",
        offers_found=3
    )

    try:
        save_processing_status(processing)
        assert False, "Une ValueError était attendue"
    except ValueError as error:
        assert "Statut invalide" in str(error)


def test_save_processing_status_rejects_negative_offers(tmp_path, monkeypatch):
    monkeypatch.setattr(
        orange_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    processing = CollectionResult(
        operator="ORANGE",
        source_name="sms",
        status="partial",
        offers_found=-1
    )

    try:
        save_processing_status(processing)
        assert False, "Une ValueError était attendue"
    except ValueError as error:
        assert "négatif" in str(error)


def test_save_processing_status_rejects_unconfirmed_empty_success(tmp_path, monkeypatch):
    monkeypatch.setattr(
        orange_processor,
        "PROCESSED_DIR",
        tmp_path
    )

    processing = CollectionResult(
        operator="ORANGE",
        source_name="sms",
        status="success",
        offers_found=0
    )

    try:
        save_processing_status(processing)
        assert False, "Une ValueError était attendue"
    except ValueError as error:
        assert "explicitement confirmée" in str(error)

def test_backup_existing_file_does_nothing_when_output_missing(tmp_path, monkeypatch):
    output_file = tmp_path / "orange_offers.json"

    monkeypatch.setattr(
        orange_processor,
        "OUTPUT_FILE",
        output_file
    )

    backup_existing_file()

    assert not output_file.exists()
    assert list(tmp_path.iterdir()) == []


def test_backup_existing_file_creates_backup(tmp_path, monkeypatch):
    output_file = tmp_path / "orange_offers.json"
    output_file.write_text(
        '{"offers": []}',
        encoding="utf-8"
    )

    monkeypatch.setattr(
        orange_processor,
        "OUTPUT_FILE",
        output_file
    )

    backup_existing_file()

    backups = list(tmp_path.glob("orange_offers_backup_*.json"))

    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == '{"offers": []}'


def test_backup_existing_file_preserves_original(tmp_path, monkeypatch):
    output_file = tmp_path / "orange_offers.json"
    original_content = '{"total_offers": 27}'

    output_file.write_text(original_content, encoding="utf-8")

    monkeypatch.setattr(
        orange_processor,
        "OUTPUT_FILE",
        output_file
    )

    backup_existing_file()

    assert output_file.read_text(encoding="utf-8") == original_content

def test_main_processes_27_offers_successfully(tmp_path, monkeypatch):
    processed_dir = tmp_path / "processed"
    output_file = processed_dir / "orange_offers.json"

    input_files = {}

    for source_name in orange_processor.INPUT_FILES:
        file_path = tmp_path / f"{source_name}.json"

        if source_name == "akama_be_connect":
            data = [
                {
                    "id": index,
                    "name": f"Forfait {index} - 2 Go",
                    "price": {
                        "applicable": {
                            "price": "5000",
                            "price_formatted": "5 000 Ar"
                        }
                    }
                }
                for index in range(27)
            ]
        else:
            data = []

        file_path.write_text(
            json.dumps(data),
            encoding="utf-8"
        )

        input_files[source_name] = file_path

    monkeypatch.setattr(orange_processor, "INPUT_FILES", input_files)
    monkeypatch.setattr(orange_processor, "PROCESSED_DIR", processed_dir)
    monkeypatch.setattr(orange_processor, "OUTPUT_FILE", output_file)

    result = main()

    saved_data = json.loads(output_file.read_text(encoding="utf-8"))

    assert result.status == "success"
    assert result.offers_found == 27
    assert saved_data["operator"] == "ORANGE"
    assert saved_data["total_offers"] == 27
    assert len(saved_data["offers"]) == 27


def test_main_returns_partial_when_offer_count_is_not_27(tmp_path, monkeypatch):
    processed_dir = tmp_path / "processed"
    output_file = processed_dir / "orange_offers.json"

    input_files = {}

    for source_name in orange_processor.INPUT_FILES:
        file_path = tmp_path / f"{source_name}.json"

        data = (
            [{"name": "Forfait 2 Go"}]
            if source_name == "akama_be_connect"
            else []
        )

        file_path.write_text(
            json.dumps(data),
            encoding="utf-8"
        )

        input_files[source_name] = file_path

    monkeypatch.setattr(orange_processor, "INPUT_FILES", input_files)
    monkeypatch.setattr(orange_processor, "PROCESSED_DIR", processed_dir)
    monkeypatch.setattr(orange_processor, "OUTPUT_FILE", output_file)

    result = main()

    saved_data = json.loads(output_file.read_text(encoding="utf-8"))

    assert result.status == "partial"
    assert result.offers_found == 1
    assert saved_data["total_offers"] == 1


def test_main_returns_failed_when_no_offer_is_processed(tmp_path, monkeypatch):
    processed_dir = tmp_path / "processed"

    input_files = {}

    for source_name in orange_processor.INPUT_FILES:
        file_path = tmp_path / f"{source_name}.json"
        file_path.write_text("[]", encoding="utf-8")
        input_files[source_name] = file_path

    monkeypatch.setattr(orange_processor, "INPUT_FILES", input_files)
    monkeypatch.setattr(orange_processor, "PROCESSED_DIR", processed_dir)
    monkeypatch.setattr(
        orange_processor,
        "OUTPUT_FILE",
        processed_dir / "orange_offers.json"
    )

    result = main()

    assert result.status == "failed"
    assert result.offers_found == 0
    assert "Aucune offre Orange" in result.error_message

def test_main_processes_dictionary_source(tmp_path, monkeypatch):
    processed_dir = tmp_path / "processed"
    input_files = {}

    for source_name in orange_processor.INPUT_FILES:
        file_path = tmp_path / f"{source_name}.json"

        if source_name == "akama_be_connect":
            data = {
                "data": {
                    "product": {
                        "variants": [
                            {"name": "Forfait 2 Go"}
                        ],
                        "info": {
                            "name": "Akama Be Connect"
                        }
                    }
                }
            }
        else:
            data = []

        file_path.write_text(json.dumps(data), encoding="utf-8")
        input_files[source_name] = file_path

    monkeypatch.setattr(orange_processor, "INPUT_FILES", input_files)
    monkeypatch.setattr(orange_processor, "PROCESSED_DIR", processed_dir)
    monkeypatch.setattr(
        orange_processor,
        "OUTPUT_FILE",
        processed_dir / "orange_offers.json"
    )

    result = main()

    saved_data = json.loads(
        (processed_dir / "orange_offers.json").read_text(encoding="utf-8")
    )

    assert result.status == "partial"
    assert result.offers_found == 1
    assert saved_data["offers"][0]["benefits"] == ["Akama Be Connect"]


def test_main_rejects_unknown_json_format(tmp_path, monkeypatch):
    input_files = {}

    for source_name in orange_processor.INPUT_FILES:
        file_path = tmp_path / f"{source_name}.json"
        data = "texte invalide" if source_name == "akama_be_connect" else []
        file_path.write_text(json.dumps(data), encoding="utf-8")
        input_files[source_name] = file_path

    monkeypatch.setattr(orange_processor, "INPUT_FILES", input_files)
    monkeypatch.setattr(orange_processor, "PROCESSED_DIR", tmp_path)
    monkeypatch.setattr(
        orange_processor,
        "OUTPUT_FILE",
        tmp_path / "orange_offers.json"
    )

    result = main()

    assert result.status == "failed"
    assert "Format JSON non reconnu" in result.error_message


def test_main_rejects_non_list_variants(tmp_path, monkeypatch):
    input_files = {}

    for source_name in orange_processor.INPUT_FILES:
        file_path = tmp_path / f"{source_name}.json"

        if source_name == "akama_be_connect":
            data = {
                "data": {
                    "product": {
                        "variants": "format invalide",
                        "info": {}
                    }
                }
            }
        else:
            data = []

        file_path.write_text(json.dumps(data), encoding="utf-8")
        input_files[source_name] = file_path

    monkeypatch.setattr(orange_processor, "INPUT_FILES", input_files)
    monkeypatch.setattr(orange_processor, "PROCESSED_DIR", tmp_path)
    monkeypatch.setattr(
        orange_processor,
        "OUTPUT_FILE",
        tmp_path / "orange_offers.json"
    )

    result = main()

    assert result.status == "failed"
    assert "ne sont pas une liste" in result.error_message


def test_main_ignores_non_dictionary_variants(tmp_path, monkeypatch):
    input_files = {}

    for source_name in orange_processor.INPUT_FILES:
        file_path = tmp_path / f"{source_name}.json"

        data = (
            [
                None,
                "texte",
                123,
                {"name": "Forfait 2 Go"}
            ]
            if source_name == "akama_be_connect"
            else []
        )

        file_path.write_text(json.dumps(data), encoding="utf-8")
        input_files[source_name] = file_path

    monkeypatch.setattr(orange_processor, "INPUT_FILES", input_files)
    monkeypatch.setattr(orange_processor, "PROCESSED_DIR", tmp_path)
    monkeypatch.setattr(
        orange_processor,
        "OUTPUT_FILE",
        tmp_path / "orange_offers.json"
    )

    result = main()

    assert result.status == "partial"
    assert result.offers_found == 1
import pytest

from app.processors.consolidation import calculate_metrics

import json

from app.processors import consolidation


def test_calculate_metrics_complete_offer():
    offer = {
        "price_ariary": 1000,
        "internet_mb": 500,
        "calls_minutes": 100,
        "sms": {
            "same_network": 10,
            "other_networks": 20,
            "all_networks": 0,
            "unspecified": None,
        },
    }

    result = calculate_metrics(offer)

    assert result["price_per_mb_ariary"] == 2
    assert result["price_per_go_ariary"] == 2000
    assert result["price_per_minute_ariary"] == 10
    assert result["sms_count_known"] == 30
    assert result["price_per_sms_known_ariary"] == 33.3333

def test_calculate_metrics_converts_mb_to_go():
    offer = {
        "price_ariary": 5000,
        "internet_mb": 2500,
    }

    result = calculate_metrics(offer)

    assert result["price_per_mb_ariary"] == 2
    assert result["price_per_go_ariary"] == 2000

def test_calculate_metrics_ignores_unspecified_sms():
    offer = {
        "price_ariary": 1000,
        "sms": {
            "same_network": None,
            "other_networks": None,
            "all_networks": None,
            "unspecified": 100,
        },
    }

    result = calculate_metrics(offer)

    assert result["sms_count_known"] is None
    assert result["price_per_sms_known_ariary"] is None

@pytest.mark.parametrize(
    "price",
    [None, "1000", -100, True, False],
)
def test_calculate_metrics_invalid_price(price):
    offer = {
        "price_ariary": price,
        "internet_mb": 500,
        "calls_minutes": 100,
        "sms": {"same_network": 10},
    }

    result = calculate_metrics(offer)

    assert result == {
        "price_per_mb_ariary": None,
        "price_per_go_ariary": None,
        "price_per_minute_ariary": None,
        "sms_count_known": None,
        "price_per_sms_known_ariary": None,
    }

@pytest.mark.parametrize(
    "price",
    [float("nan"), float("inf"), float("-inf")],
)
def test_calculate_metrics_rejects_non_finite_price(price):
    offer = {
        "price_ariary": price,
        "internet_mb": 500,
        "calls_minutes": 100,
        "sms": {"same_network": 10},
    }

    result = calculate_metrics(offer)

    assert result["price_per_mb_ariary"] is None
    assert result["price_per_go_ariary"] is None
    assert result["price_per_minute_ariary"] is None
    assert result["sms_count_known"] is None
    assert result["price_per_sms_known_ariary"] is None

@pytest.mark.parametrize(
    "value",
    [float("nan"), float("inf"), float("-inf")],
)
def test_calculate_metrics_rejects_non_finite_quantities(value):
    offer = {
        "price_ariary": 1000,
        "internet_mb": value,
        "calls_minutes": value,
        "sms": {"same_network": value},
    }

    result = calculate_metrics(offer)

    assert result["price_per_mb_ariary"] is None
    assert result["price_per_go_ariary"] is None
    assert result.get("price_per_minute_ariary") is None
    assert result["sms_count_known"] is None
    assert result["price_per_sms_known_ariary"] is None


@pytest.mark.parametrize(
    "internet_mb",
    [None, 0, -100, "500", True],
)
def test_calculate_metrics_invalid_internet(internet_mb):
    offer = {
        "price_ariary": 1000,
        "internet_mb": internet_mb,
    }

    result = calculate_metrics(offer)

    assert result["price_per_mb_ariary"] is None
    assert result["price_per_go_ariary"] is None


@pytest.mark.parametrize(
    "calls_minutes",
    [None, 0, -10, "100", True],
)
def test_calculate_metrics_invalid_calls(calls_minutes):
    offer = {
        "price_ariary": 1000,
        "calls_minutes": calls_minutes,
    }

    result = calculate_metrics(offer)

    assert result.get("price_per_minute_ariary") is None


def test_calculate_metrics_invalid_sms_structure():
    offer = {
        "price_ariary": 1000,
        "sms": "non disponible",
    }

    result = calculate_metrics(offer)

    assert result["sms_count_known"] is None
    assert result["price_per_sms_known_ariary"] is None


def test_calculate_metrics_sms_with_zero_count():
    offer = {
        "price_ariary": 1000,
        "sms": {
            "same_network": 0,
            "other_networks": 0,
        },
    }

    result = calculate_metrics(offer)

    assert result["sms_count_known"] == 0
    assert result["price_per_sms_known_ariary"] is None


def test_calculate_metrics_sms_with_invalid_values():
    offer = {
        "price_ariary": 1000,
        "sms": {
            "same_network": "10",
            "other_networks": -5,
            "all_networks": True,
            "unspecified": None,
        },
    }

    result = calculate_metrics(offer)

    assert result["sms_count_known"] is None
    assert result["price_per_sms_known_ariary"] is None


def test_calculate_metrics_without_sms():
    offer = {
        "price_ariary": 1000,
    }

    result = calculate_metrics(offer)

    assert result["sms_count_known"] is None
    assert result["price_per_sms_known_ariary"] is None

@pytest.fixture
def status_environment(tmp_path, monkeypatch):
    status_files = {}

    for operator in ["AIRTEL", "YAS", "ORANGE"]:
        file_path = tmp_path / f"{operator.lower()}_status.json"

        file_path.write_text(
            json.dumps({
                "operator": operator,
                "status": "success",
                "offers_found": 10,
            }),
            encoding="utf-8",
        )

        status_files[operator] = file_path

    monkeypatch.setattr(
        consolidation,
        "STATUS_FILES",
        status_files,
    )

    return status_files


def test_validate_processing_statuses_success(status_environment):
    consolidation.validate_processing_statuses()


def test_validate_processing_statuses_missing_file(
    status_environment,
):
    status_environment["YAS"].unlink()

    with pytest.raises(FileNotFoundError):
        consolidation.validate_processing_statuses()


@pytest.mark.parametrize(
    "status_content",
    [
        [],
        None,
        "success",
        123,
    ],
)
def test_validate_processing_statuses_invalid_structure(
    status_environment,
    status_content,
):
    status_environment["YAS"].write_text(
        json.dumps(status_content),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Statut invalide"):
        consolidation.validate_processing_statuses()


def test_validate_processing_statuses_wrong_operator(
    status_environment,
):
    status_environment["YAS"].write_text(
        json.dumps({
            "operator": "AIRTEL",
            "status": "success",
            "offers_found": 10,
        }),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Opérateur incorrect"):
        consolidation.validate_processing_statuses()


@pytest.mark.parametrize(
    "status",
    ["failed", "partial", None, "unknown"],
)
def test_validate_processing_statuses_unsuccessful(
    status_environment,
    status,
):
    status_environment["YAS"].write_text(
        json.dumps({
            "operator": "YAS",
            "status": status,
            "offers_found": 10,
        }),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="n'est pas réussi"):
        consolidation.validate_processing_statuses()

def test_load_offers_success(tmp_path):
    file_path = tmp_path / "offers.json"

    offers = [
        {
            "operator": "AIRTEL",
            "offer_name": "Forfait Internet",
        },
        {
            "operator": "AIRTEL",
            "offer_name": "Forfait Mixte",
        },
    ]

    file_path.write_text(
        json.dumps({"offers": offers}),
        encoding="utf-8",
    )

    result = consolidation.load_offers("AIRTEL", file_path)

    assert result == offers
    assert len(result) == 2


def test_load_offers_empty_list(tmp_path):
    file_path = tmp_path / "offers.json"

    file_path.write_text(
        json.dumps({"offers": []}),
        encoding="utf-8",
    )

    result = consolidation.load_offers("YAS", file_path)

    assert result == []


def test_load_offers_missing_file(tmp_path):
    file_path = tmp_path / "missing.json"

    with pytest.raises(FileNotFoundError, match="Fichier introuvable"):
        consolidation.load_offers("YAS", file_path)


@pytest.mark.parametrize(
    "content",
    [
        [],
        None,
        "invalid",
        123,
    ],
)
def test_load_offers_invalid_json_structure(tmp_path, content):
    file_path = tmp_path / "offers.json"

    file_path.write_text(
        json.dumps(content),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Structure JSON invalide"):
        consolidation.load_offers("AIRTEL", file_path)


@pytest.mark.parametrize(
    "offers",
    [
        None,
        {},
        "invalid",
        123,
    ],
)
def test_load_offers_invalid_offers_field(tmp_path, offers):
    file_path = tmp_path / "offers.json"

    file_path.write_text(
        json.dumps({"offers": offers}),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="liste 'offers' valide"):
        consolidation.load_offers("AIRTEL", file_path)


@pytest.mark.parametrize(
    "offer",
    [
        None,
        [],
        "invalid",
        123,
    ],
)
def test_load_offers_invalid_offer_entry(tmp_path, offer):
    file_path = tmp_path / "offers.json"

    file_path.write_text(
        json.dumps({"offers": [offer]}),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Offre invalide"):
        consolidation.load_offers("AIRTEL", file_path)


def test_load_offers_wrong_operator(tmp_path):
    file_path = tmp_path / "offers.json"

    file_path.write_text(
        json.dumps({
            "offers": [
                {
                    "operator": "YAS",
                    "offer_name": "Forfait Internet",
                }
            ]
        }),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Opérateur incorrect"):
        consolidation.load_offers("AIRTEL", file_path)


def test_load_offers_operator_case_insensitive(tmp_path):
    file_path = tmp_path / "offers.json"

    file_path.write_text(
        json.dumps({
            "offers": [
                {
                    "operator": "airtel",
                    "offer_name": "Forfait Internet",
                }
            ]
        }),
        encoding="utf-8",
    )

    result = consolidation.load_offers("AIRTEL", file_path)

    assert len(result) == 1

def test_consolidate_offers_success(tmp_path, monkeypatch):
    source_files = {}
    status_files = {}

    sample_offers = {
        "AIRTEL": [
            {
                "operator": "AIRTEL",
                "offer_name": "Forfait Airtel",
                "category": "internet",
                "price_ariary": 1000,
                "internet_mb": 500,
            }
        ],
        "YAS": [
            {
                "operator": "YAS",
                "offer_name": "Forfait YAS",
                "category": "mixte",
                "price_ariary": 2000,
                "calls_minutes": 100,
            }
        ],
        "ORANGE": [
            {
                "operator": "ORANGE",
                "offer_name": "Forfait Orange",
                "category": "internet",
                "price_ariary": 1500,
                "internet_mb": 1000,
            }
        ],
    }

    for operator, offers in sample_offers.items():
        source_file = tmp_path / f"{operator.lower()}_offers.json"
        source_file.write_text(
            json.dumps({"offers": offers}),
            encoding="utf-8",
        )
        source_files[operator] = source_file

        status_file = tmp_path / f"{operator.lower()}_status.json"
        status_file.write_text(
            json.dumps({
                "operator": operator,
                "status": "success",
                "offers_found": len(offers),
            }),
            encoding="utf-8",
        )
        status_files[operator] = status_file

    output_file = tmp_path / "output" / "all_offers.json"

    monkeypatch.setattr(consolidation, "SOURCE_FILES", source_files)
    monkeypatch.setattr(consolidation, "STATUS_FILES", status_files)
    monkeypatch.setattr(consolidation, "OUTPUT_FILE", output_file)

    consolidation.consolidate_offers()

    assert output_file.exists()

    result = json.loads(output_file.read_text(encoding="utf-8"))

    assert result["total_offers"] == 3
    assert result["operators"] == {
        "AIRTEL": 1,
        "YAS": 1,
        "ORANGE": 1,
    }
    assert result["categories"] == {
        "internet": 2,
        "mixte": 1,
    }

    assert len(result["offers"]) == 3

    assert result["offers"][0]["calculated_metrics"]["price_per_mb_ariary"] == 2
    assert result["offers"][1]["calculated_metrics"]["price_per_minute_ariary"] == 20


def test_consolidate_offers_empty_sources(tmp_path, monkeypatch):
    source_files = {}
    status_files = {}

    for operator in ["AIRTEL", "YAS", "ORANGE"]:
        source_file = tmp_path / f"{operator.lower()}_offers.json"
        source_file.write_text(
            json.dumps({"offers": []}),
            encoding="utf-8",
        )
        source_files[operator] = source_file

        status_file = tmp_path / f"{operator.lower()}_status.json"
        status_file.write_text(
            json.dumps({
                "operator": operator,
                "status": "success",
                "offers_found": 0,
            }),
            encoding="utf-8",
        )
        status_files[operator] = status_file

    output_file = tmp_path / "output" / "all_offers.json"

    monkeypatch.setattr(consolidation, "SOURCE_FILES", source_files)
    monkeypatch.setattr(consolidation, "STATUS_FILES", status_files)
    monkeypatch.setattr(consolidation, "OUTPUT_FILE", output_file)

    consolidation.consolidate_offers()

    result = json.loads(output_file.read_text(encoding="utf-8"))

    assert result["total_offers"] == 0
    assert result["operators"] == {}
    assert result["categories"] == {}
    assert result["offers"] == []


def test_consolidate_offers_invalid_status_stops_process(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        consolidation,
        "STATUS_FILES",
        {"AIRTEL": tmp_path / "missing_status.json"},
    )

    monkeypatch.setattr(
        consolidation,
        "SOURCE_FILES",
        {},
    )

    with pytest.raises(FileNotFoundError):
        consolidation.consolidate_offers()

def test_calculate_metrics_prefers_all_networks_sms():
    offer = {
        "price_ariary": 1000,
        "sms": {
            "same_network": 100,
            "other_networks": 50,
            "all_networks": 150,
            "unspecified": None,
        },
    }

    result = calculate_metrics(offer)

    assert result["sms_count_known"] == 150
    assert result["price_per_sms_known_ariary"] == 6.6667


def test_calculate_metrics_uses_network_sms_when_all_networks_missing():
    offer = {
        "price_ariary": 1000,
        "sms": {
            "same_network": 100,
            "other_networks": 50,
            "all_networks": None,
            "unspecified": None,
        },
    }

    result = calculate_metrics(offer)

    assert result["sms_count_known"] == 150
    assert result["price_per_sms_known_ariary"] == 6.6667

def test_calculate_metrics_rejects_extremely_large_numbers():
    offer = {
        "price_ariary": 10 ** 1000,
        "internet_mb": 500,
        "calls_minutes": 100,
        "sms": {"same_network": 10},
    }

    result = calculate_metrics(offer)

    assert result["price_per_mb_ariary"] is None
    assert result["price_per_go_ariary"] is None
    assert result["price_per_minute_ariary"] is None
    assert result["sms_count_known"] is None
    assert result["price_per_sms_known_ariary"] is None

def test_calculate_metrics_calculates_price_per_minute():
    offer = {
        "price_ariary": 1000,
        "calls_minutes": 50,
    }

    result = calculate_metrics(offer)

    assert result["price_per_minute_ariary"] == 20.0

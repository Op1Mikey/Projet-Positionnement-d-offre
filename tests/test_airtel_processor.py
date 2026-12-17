import json

import app.processors.airtel as airtel_processor
from bs4 import BeautifulSoup

from app.processors.airtel import (
    normalize_text,
    parse_number,
    parse_validity,
    find_column,
    get_cell,
    extract_price,
    extract_benefits,
    process_table
)


def test_normalize_text_removes_accents_and_extra_spaces():
    assert normalize_text("  FORFAIT   ÉTÉ  ") == "forfait ete"


def test_parse_number_returns_none_for_empty_or_invalid_values():
    assert parse_number(None) is None
    assert parse_number("") is None
    assert parse_number("N/A") is None
    assert parse_number("-") is None


def test_parse_number_extracts_integer():
    assert parse_number("1 500 Ar") == 1500
    assert parse_number("500 minutes") == 500


def test_parse_validity_returns_none_for_empty_value():
    assert parse_validity(None) == {
        "value": None,
        "unit": None
    }


def test_parse_validity_extracts_hours():
    assert parse_validity("24 heures") == {
        "value": 24,
        "unit": "hours"
    }


def test_parse_validity_extracts_days():
    assert parse_validity("7 jours") == {
        "value": 7,
        "unit": "days"
    }


def test_parse_validity_returns_none_for_unknown_format():
    assert parse_validity("illimité") == {
        "value": None,
        "unit": None
    }


def test_find_column_returns_matching_index():
    headers = ["nom du forfait", "tarif", "validite"]

    assert find_column(headers, ["tarif"]) == 1
    assert find_column(headers, ["validite"]) == 2


def test_find_column_returns_none_when_not_found():
    headers = ["nom du forfait", "tarif"]

    assert find_column(headers, ["internet"]) is None


def test_get_cell_returns_text():
    soup = BeautifulSoup("<td>500 Ar</td>", "html.parser")
    cells = soup.find_all("td")

    assert get_cell(cells, 0) == "500 Ar"


def test_get_cell_returns_none_for_invalid_index():
    soup = BeautifulSoup("<td>500 Ar</td>", "html.parser")
    cells = soup.find_all("td")

    assert get_cell(cells, None) is None
    assert get_cell(cells, 2) is None


def test_extract_price_from_offer_name():
    assert extract_price("Forfait Mixte 500") == 500
    assert extract_price("Forfait Internet 1000") == 1000


def test_extract_price_returns_none_without_price():
    assert extract_price("Forfait Internet") is None


def test_extract_benefits_extracts_international_calls():
    html = """
    <table>
        <tr><th>International</th></tr>
        <tr><td>30</td></tr>
    </table>
    """
    soup = BeautifulSoup(html, "html.parser")

    benefits = extract_benefits(soup.find("table"), 0)

    assert benefits == [
        "Appels internationaux : 30 minutes"
    ]


def test_extract_benefits_returns_empty_list_without_index():
    html = "<table><tr><td>30</td></tr></table>"
    soup = BeautifulSoup(html, "html.parser")

    assert extract_benefits(soup.find("table"), None) == []


def test_process_table_extracts_mixed_offer():
    html = """
    <table>
        <tr>
            <th>Forfait</th>
            <th>Tarif</th>
            <th>Internet</th>
            <th>Appel tout opérateur (mn)</th>
            <th>Appel tout opérateur (Ar)</th>
            <th>SMS Airtel</th>
            <th>SMS vers autres</th>
            <th>SMS tout opérateur</th>
            <th>Validité</th>
            <th>Code</th>
            <th>International</th>
        </tr>
        <tr>
            <td>Forfait Mixte 1000</td>
            <td>1000 Ar</td>
            <td>500 MB</td>
            <td>30 mn</td>
            <td>200 Ar</td>
            <td>10</td>
            <td>5</td>
            <td>15</td>
            <td>7 jours</td>
            <td>*123#</td>
            <td>20</td>
        </tr>
    </table>
    """

    soup = BeautifulSoup(html, "html.parser")
    offers = process_table(soup.find("table"))

    assert len(offers) == 1

    offer = offers[0]

    assert offer["operator"] == "AIRTEL"
    assert offer["category"] == "mixte"
    assert offer["name"] == "Forfait Mixte 1000"
    assert offer["price_ariary"] == 1000
    assert offer["internet_mb"] == 500
    assert offer["calls_minutes"] == 30
    assert offer["call_credit_ariary"] == 200
    assert offer["sms"]["same_network"] == 10
    assert offer["sms"]["other_networks"] == 5
    assert offer["sms"]["all_networks"] == 15
    assert offer["validity"] == {
        "value": 7,
        "unit": "days"
    }
    assert offer["activation_code"] == "*123#"
    assert offer["benefits"] == [
        "Crédit d'appel : 200 Ar",
        "Appels internationaux : 20 minutes"
    ]


def test_process_table_extracts_sms_offer():
    html = """
    <table>
        <tr>
            <th>Forfait</th>
            <th>Tarif</th>
            <th>SMS Airtel</th>
            <th>SMS vers autres</th>
            <th>SMS tout opérateur</th>
            <th>Validité</th>
        </tr>
        <tr>
            <td>Forfait SMS 500</td>
            <td>500 Ar</td>
            <td>20</td>
            <td>10</td>
            <td>30</td>
            <td>24 heures</td>
        </tr>
    </table>
    """

    soup = BeautifulSoup(html, "html.parser")
    offers = process_table(soup.find("table"))

    assert len(offers) == 1
    assert offers[0]["category"] == "sms"
    assert offers[0]["subcategory"] == "Forfait SMS"
    assert offers[0]["price_ariary"] == 500
    assert offers[0]["sms"]["same_network"] == 20
    assert offers[0]["validity"] == {
        "value": 24,
        "unit": "hours"
    }


def test_process_table_returns_empty_list_without_rows():
    html = "<table></table>"

    soup = BeautifulSoup(html, "html.parser")

    assert process_table(soup.find("table")) == []


def test_process_table_ignores_rows_without_offer_name():
    html = """
    <table>
        <tr>
            <th>Forfait</th>
            <th>Tarif</th>
        </tr>
        <tr>
            <td></td>
            <td>500 Ar</td>
        </tr>
        <tr>
            <td>Forfait Mixte 1000</td>
            <td>1000 Ar</td>
        </tr>
    </table>
    """

    soup = BeautifulSoup(html, "html.parser")
    offers = process_table(soup.find("table"))

    assert len(offers) == 1
    assert offers[0]["name"] == "Forfait Mixte 1000"


def test_process_table_extracts_price_from_name_when_tariff_missing():
    html = """
    <table>
        <tr>
            <th>Forfait</th>
        </tr>
        <tr>
            <td>Forfait Mixte 1500</td>
        </tr>
    </table>
    """

    soup = BeautifulSoup(html, "html.parser")
    offers = process_table(soup.find("table"))

    assert len(offers) == 1
    assert offers[0]["price_ariary"] == 1500
    assert offers[0]["price_raw"] == "1500 Ar"


def test_process_table_recognizes_alternative_column_names():
    html = """
    <table>
        <tr>
            <th>Forfait</th>
            <th>Mo inclus</th>
            <th>SMS offerts</th>
            <th>SMS vers tous</th>
        </tr>
        <tr>
            <td>Forfait Mixte 2000</td>
            <td>1024 MB</td>
            <td>15</td>
            <td>30</td>
        </tr>
    </table>
    """

    soup = BeautifulSoup(html, "html.parser")
    offers = process_table(soup.find("table"))

    assert len(offers) == 1
    assert offers[0]["internet_mb"] == 1024
    assert offers[0]["sms"]["same_network"] == 15
    assert offers[0]["sms"]["all_networks"] == 30


def test_process_airtel_offers_processes_valid_json(tmp_path, monkeypatch):
    raw_dir = tmp_path / "raw"
    processed_dir = tmp_path / "processed"

    raw_dir.mkdir()

    html = """
    <table>
        <tr>
            <th>Forfait</th>
            <th>Tarif</th>
            <th>Internet</th>
        </tr>
        <tr>
            <td>Forfait Internet 1000</td>
            <td>1000 Ar</td>
            <td>500 MB</td>
        </tr>
    </table>
    """

    raw_file = raw_dir / "airtel_test.json"
    raw_file.write_text(
        json.dumps({"packageHtml": html}),
        encoding="utf-8"
    )

    monkeypatch.setattr(airtel_processor, "RAW_DIR", raw_dir)
    monkeypatch.setattr(airtel_processor, "PROCESSED_DIR", processed_dir)
    monkeypatch.setattr(
        airtel_processor,
        "OUTPUT_FILE",
        processed_dir / "airtel_offers.json"
    )

    result = airtel_processor.process_airtel_offers()

    assert result["operator"] == "AIRTEL"
    assert result["total_offers"] == 1
    assert len(result["offers"]) == 1
    assert result["offers"][0]["name"] == "Forfait Internet 1000"

    output_file = processed_dir / "airtel_offers.json"
    assert output_file.exists()

    saved_data = json.loads(output_file.read_text(encoding="utf-8"))

    assert saved_data["total_offers"] == 1
    assert saved_data["offers"][0]["price_ariary"] == 1000

    status_file = processed_dir / "processing_status.json"
    assert status_file.exists()


def test_process_airtel_offers_fails_when_raw_directory_missing(
    tmp_path,
    monkeypatch
):
    raw_dir = tmp_path / "missing"
    processed_dir = tmp_path / "processed"

    monkeypatch.setattr(airtel_processor, "RAW_DIR", raw_dir)
    monkeypatch.setattr(airtel_processor, "PROCESSED_DIR", processed_dir)
    monkeypatch.setattr(
        airtel_processor,
        "OUTPUT_FILE",
        processed_dir / "airtel_offers.json"
    )

    result = airtel_processor.process_airtel_offers()

    assert result.status == "failed"
    assert "Dossier introuvable" in result.error_message

    status_file = processed_dir / "processing_status.json"
    assert status_file.exists()


def test_process_airtel_offers_fails_when_no_json_files(
    tmp_path,
    monkeypatch
):
    raw_dir = tmp_path / "raw"
    processed_dir = tmp_path / "processed"

    raw_dir.mkdir()

    monkeypatch.setattr(airtel_processor, "RAW_DIR", raw_dir)
    monkeypatch.setattr(airtel_processor, "PROCESSED_DIR", processed_dir)
    monkeypatch.setattr(
        airtel_processor,
        "OUTPUT_FILE",
        processed_dir / "airtel_offers.json"
    )

    result = airtel_processor.process_airtel_offers()

    assert result.status == "failed"
    assert "Aucun fichier JSON trouvé" in result.error_message

    status_file = processed_dir / "processing_status.json"
    assert status_file.exists()


def test_process_airtel_offers_skips_invalid_json_and_uses_valid_file(
    tmp_path,
    monkeypatch
):
    raw_dir = tmp_path / "raw"
    processed_dir = tmp_path / "processed"

    raw_dir.mkdir()

    invalid_file = raw_dir / "invalid.json"
    invalid_file.write_text("{invalid json", encoding="utf-8")

    html = """
    <table>
        <tr>
            <th>Forfait</th>
            <th>Tarif</th>
        </tr>
        <tr>
            <td>Forfait Mixte 1000</td>
            <td>1000 Ar</td>
        </tr>
    </table>
    """

    valid_file = raw_dir / "valid.json"
    valid_file.write_text(
        json.dumps({"packageHtml": html}),
        encoding="utf-8"
    )

    monkeypatch.setattr(airtel_processor, "RAW_DIR", raw_dir)
    monkeypatch.setattr(airtel_processor, "PROCESSED_DIR", processed_dir)
    monkeypatch.setattr(
        airtel_processor,
        "OUTPUT_FILE",
        processed_dir / "airtel_offers.json"
    )

    result = airtel_processor.process_airtel_offers()

    assert result["total_offers"] == 1
    assert result["offers"][0]["name"] == "Forfait Mixte 1000"
    assert (processed_dir / "processing_status.json").exists()


def test_process_airtel_offers_fails_when_no_html_table_exists(
    tmp_path,
    monkeypatch
):
    raw_dir = tmp_path / "raw"
    processed_dir = tmp_path / "processed"

    raw_dir.mkdir()

    raw_file = raw_dir / "airtel_test.json"
    raw_file.write_text(
        json.dumps({
            "packageHtml": "<div>Aucun tableau disponible</div>"
        }),
        encoding="utf-8"
    )

    monkeypatch.setattr(airtel_processor, "RAW_DIR", raw_dir)
    monkeypatch.setattr(airtel_processor, "PROCESSED_DIR", processed_dir)
    monkeypatch.setattr(
        airtel_processor,
        "OUTPUT_FILE",
        processed_dir / "airtel_offers.json"
    )

    result = airtel_processor.process_airtel_offers()

    assert result.status == "failed"
    assert "Aucun fichier JSON valide" in result.error_message

    status_file = processed_dir / "processing_status.json"
    assert status_file.exists()


def test_process_airtel_offers_fails_when_no_offers_are_extracted(
    tmp_path,
    monkeypatch
):
    raw_dir = tmp_path / "raw"
    processed_dir = tmp_path / "processed"

    raw_dir.mkdir()

    html = """
    <table>
        <tr>
            <th>Forfait</th>
            <th>Tarif</th>
        </tr>
    </table>
    """

    raw_file = raw_dir / "airtel_test.json"
    raw_file.write_text(
        json.dumps({"packageHtml": html}),
        encoding="utf-8"
    )

    monkeypatch.setattr(airtel_processor, "RAW_DIR", raw_dir)
    monkeypatch.setattr(airtel_processor, "PROCESSED_DIR", processed_dir)
    monkeypatch.setattr(
        airtel_processor,
        "OUTPUT_FILE",
        processed_dir / "airtel_offers.json"
    )

    result = airtel_processor.process_airtel_offers()

    assert result.status == "failed"
    assert "Aucune offre n'a été extraite" in result.error_message

    status_file = processed_dir / "processing_status.json"
    assert status_file.exists()


def test_process_airtel_offers_skips_json_without_html_and_invalid_json(
    tmp_path,
    monkeypatch
):
    raw_dir = tmp_path / "raw"
    processed_dir = tmp_path / "processed"

    raw_dir.mkdir()

    (raw_dir / "without_html.json").write_text(
        json.dumps({"other_data": "test"}),
        encoding="utf-8"
    )

    (raw_dir / "invalid.json").write_text(
        "{invalid json",
        encoding="utf-8"
    )

    monkeypatch.setattr(airtel_processor, "RAW_DIR", raw_dir)
    monkeypatch.setattr(airtel_processor, "PROCESSED_DIR", processed_dir)
    monkeypatch.setattr(
        airtel_processor,
        "OUTPUT_FILE",
        processed_dir / "airtel_offers.json"
    )

    result = airtel_processor.process_airtel_offers()

    assert result.status == "failed"
    assert "Aucun fichier JSON valide" in result.error_message

    assert (processed_dir / "processing_status.json").exists()

def test_process_airtel_offers_fails_when_no_table_is_found(
    tmp_path,
    monkeypatch
):
    raw_dir = tmp_path / "raw"
    processed_dir = tmp_path / "processed"

    raw_dir.mkdir()

    (raw_dir / "airtel.json").write_text(
        json.dumps({"packageHtml": "<table></table>"}),
        encoding="utf-8"
    )

    class FakeSoup:
        def __init__(self):
            self.calls = 0

        def find_all(self, name):
            self.calls += 1
            return [object()] if self.calls == 1 else []

    fake_soup = FakeSoup()

    monkeypatch.setattr(
        airtel_processor,
        "RAW_DIR",
        raw_dir
    )
    monkeypatch.setattr(
        airtel_processor,
        "PROCESSED_DIR",
        processed_dir
    )
    monkeypatch.setattr(
        airtel_processor,
        "OUTPUT_FILE",
        processed_dir / "airtel_offers.json"
    )
    monkeypatch.setattr(
        airtel_processor,
        "BeautifulSoup",
        lambda html, parser: fake_soup
    )

    result = airtel_processor.process_airtel_offers()

    assert result.status == "failed"
    assert "Aucun tableau HTML détecté" in result.error_message

def test_process_airtel_offers_with_exactly_17_offers(
    tmp_path,
    monkeypatch
):
    raw_dir = tmp_path / "raw"
    processed_dir = tmp_path / "processed"

    raw_dir.mkdir()

    rows = "".join(
        f"<tr><td>Forfait {index}</td><td>1000 Ar</td></tr>"
        for index in range(1, 18)
    )

    html = (
        "<table>"
        "<tr><th>Forfait</th><th>Tarif</th></tr>"
        f"{rows}"
        "</table>"
    )

    (raw_dir / "airtel.json").write_text(
        json.dumps({"packageHtml": html}),
        encoding="utf-8"
    )

    monkeypatch.setattr(airtel_processor, "RAW_DIR", raw_dir)
    monkeypatch.setattr(airtel_processor, "PROCESSED_DIR", processed_dir)
    monkeypatch.setattr(
        airtel_processor,
        "OUTPUT_FILE",
        processed_dir / "airtel_offers.json"
    )

    result = airtel_processor.process_airtel_offers()

    output_file = processed_dir / "airtel_offers.json"

    assert output_file.exists()

    with output_file.open("r", encoding="utf-8") as file:
        processed_data = json.load(file)

    assert processed_data["total_offers"] == 17
    assert len(processed_data["offers"]) == 17

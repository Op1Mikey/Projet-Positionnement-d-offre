
import json
from unittest.mock import Mock

import pytest
import requests

from app.scrapers import airtel
from app.scrapers.base import CollectionResult


# ============================================================
# FIXTURES ET OUTILS
# ============================================================

@pytest.fixture
def scraper_environment(tmp_path, monkeypatch):
    """Prépare un environnement temporaire pour les tests."""

    monkeypatch.chdir(tmp_path)
    return tmp_path


def create_response(package_html="<table></table>"):
    """Crée une réponse HTTP simulée."""

    response = Mock()
    response.status_code = 200
    response.raise_for_status.return_value = None
    response.json.return_value = {
        "packageHtml": package_html
    }

    return response


def mock_airtel_request(monkeypatch, response=None, error=None):
    """Simule une requête HTTP vers Airtel."""

    mocked_get = Mock()

    if error:
        mocked_get.side_effect = error
    else:
        mocked_get.return_value = response

    monkeypatch.setattr(airtel.requests, "get", mocked_get)

    return mocked_get


def read_collection_status(base_dir):
    """Lit le statut de collecte enregistré."""

    status_file = (
        base_dir
        / "data"
        / "processed"
        / "airtel"
        / "collection_status.json"
    )

    assert status_file.exists()

    return json.loads(
        status_file.read_text(encoding="utf-8")
    )


# ============================================================
# TESTS DE save_collection_status()
# ============================================================

def test_save_collection_status_success(scraper_environment):
    """Vérifie la sauvegarde du statut de collecte."""

    collection = CollectionResult(
        operator="AIRTEL",
        source_name="Site officiel Airtel - Forfaits appels",
        status="success",
        offers_found=3
    )

    result = airtel.save_collection_status(collection)

    data = read_collection_status(scraper_environment)

    assert result == collection
    assert data["operator"] == "AIRTEL"
    assert data["status"] == "success"
    assert data["offers_found"] == 3


def test_save_collection_status_creates_directory(
    scraper_environment
):
    """Vérifie la création automatique du dossier."""

    collection = CollectionResult(
        operator="AIRTEL",
        source_name="Site officiel Airtel - Forfaits appels",
        status="success",
        offers_found=2
    )

    airtel.save_collection_status(collection)

    status_file = (
        scraper_environment
        / "data"
        / "processed"
        / "airtel"
        / "collection_status.json"
    )

    assert status_file.parent.exists()
    assert status_file.exists()


def test_save_collection_status_invalid_collection(
    scraper_environment
):
    """Vérifie qu'un statut invalide est rejeté."""

    collection = CollectionResult(
        operator="AIRTEL",
        source_name="Site officiel Airtel - Forfaits appels",
        status="invalid",
        offers_found=0
    )

    with pytest.raises(ValueError):
        airtel.save_collection_status(collection)


# ============================================================
# TESTS DES ERREURS HTTP
# ============================================================

def test_scrape_airtel_request_exception(
    scraper_environment,
    monkeypatch
):
    """Vérifie la gestion d'une erreur de connexion."""

    mock_airtel_request(
        monkeypatch,
        error=requests.ConnectionError("Erreur de connexion")
    )

    result = airtel.scrape_airtel_call_offers()

    data = read_collection_status(scraper_environment)

    assert result.status == "failed"
    assert result.offers_found == 0
    assert "Erreur de connexion" in result.error_message
    assert data["status"] == "failed"


def test_scrape_airtel_timeout(
    scraper_environment,
    monkeypatch
):
    """Vérifie la gestion d'un dépassement du délai."""

    mock_airtel_request(
        monkeypatch,
        error=requests.Timeout("Délai dépassé")
    )

    result = airtel.scrape_airtel_call_offers()

    assert result.status == "failed"
    assert "Délai dépassé" in result.error_message


def test_scrape_airtel_http_error(
    scraper_environment,
    monkeypatch
):
    """Vérifie la gestion d'une erreur HTTP."""

    response = create_response()

    response.raise_for_status.side_effect = requests.HTTPError(
        "Erreur HTTP 500"
    )

    mock_airtel_request(monkeypatch, response=response)

    result = airtel.scrape_airtel_call_offers()

    assert result.status == "failed"
    assert "Erreur HTTP 500" in result.error_message


def test_scrape_airtel_invalid_json(
    scraper_environment,
    monkeypatch
):
    """Vérifie la gestion d'une réponse JSON invalide."""

    response = create_response()

    response.json.side_effect = ValueError(
        "JSON invalide"
    )

    mock_airtel_request(monkeypatch, response=response)

    result = airtel.scrape_airtel_call_offers()

    assert result.status == "failed"
    assert "JSON invalide" in result.error_message


def test_scrape_airtel_request_parameters(
    scraper_environment,
    monkeypatch
):
    """Vérifie les paramètres transmis à l'API Airtel."""

    html = """
    <table>
        <tr><th>Nom</th><th>Prix</th></tr>
        <tr><td>Forfait Test</td><td>1000 Ar</td></tr>
    </table>
    """

    response = create_response(html)
    mocked_get = mock_airtel_request(
        monkeypatch,
        response=response
    )

    airtel.scrape_airtel_call_offers()

    mocked_get.assert_called_once()

    args, kwargs = mocked_get.call_args

    assert args[0] == (
        "https://airtel.mg/cms/webpage/activePackage"
    )

    assert kwargs["params"] == {
        "opco": "MG",
        "pageUrl": "/forfaits-appels"
    }

    assert kwargs["headers"]["Accept"] == "application/json"
    assert kwargs["timeout"] == 30


# ============================================================
# TESTS DE LA RÉPONSE JSON
# ============================================================

def test_scrape_airtel_missing_package_html(
    scraper_environment,
    monkeypatch
):
    """Vérifie une réponse sans packageHtml."""

    response = create_response()
    response.json.return_value = {}

    mock_airtel_request(monkeypatch, response=response)

    result = airtel.scrape_airtel_call_offers()

    assert result.status == "failed"
    assert result.offers_found == 0
    assert (
        result.error_message
        == "Aucun contenu HTML retourné par l'API Airtel."
    )


def test_scrape_airtel_empty_package_html(
    scraper_environment,
    monkeypatch
):
    """Vérifie une réponse avec un HTML vide."""

    response = create_response(package_html="")

    mock_airtel_request(monkeypatch, response=response)

    result = airtel.scrape_airtel_call_offers()

    assert result.status == "failed"
    assert result.offers_found == 0


# ============================================================
# TESTS DE L'EXTRACTION HTML
# ============================================================

def test_scrape_airtel_success(
    scraper_environment,
    monkeypatch
):
    """Vérifie une collecte contenant plusieurs offres."""

    html = """
    <table>
        <tr>
            <th>Nom</th>
            <th>Prix</th>
        </tr>
        <tr>
            <td>Forfait 1</td>
            <td>1000 Ar</td>
        </tr>
        <tr>
            <td>Forfait 2</td>
            <td>2000 Ar</td>
        </tr>
    </table>
    """

    response = create_response(html)

    mock_airtel_request(monkeypatch, response=response)

    result = airtel.scrape_airtel_call_offers()

    assert result.status == "success"
    assert result.offers_found == 2

    raw_dir = (
        scraper_environment
        / "data"
        / "raw"
        / "airtel"
    )

    json_files = list(raw_dir.glob("*.json"))
    html_files = list(raw_dir.glob("*.html"))

    assert len(json_files) == 1
    assert len(html_files) == 1

    saved_json = json.loads(
        json_files[0].read_text(encoding="utf-8")
    )

    saved_html = html_files[0].read_text(encoding="utf-8")

    assert saved_json["packageHtml"] == html
    assert "Forfait 1" in saved_html

    status = read_collection_status(scraper_environment)

    assert status["status"] == "success"
    assert status["offers_found"] == 2


def test_scrape_airtel_multiple_tables(
    scraper_environment,
    monkeypatch
):
    """Vérifie le comptage des offres dans plusieurs tableaux."""

    html = """
    <table>
        <tr><th>Nom</th><th>Prix</th></tr>
        <tr><td>Forfait A</td><td>1000 Ar</td></tr>
    </table>

    <table>
        <tr><th>Nom</th><th>Prix</th></tr>
        <tr><td>Forfait B</td><td>2000 Ar</td></tr>
        <tr><td>Forfait C</td><td>3000 Ar</td></tr>
    </table>
    """

    response = create_response(html)

    mock_airtel_request(monkeypatch, response=response)

    result = airtel.scrape_airtel_call_offers()

    assert result.status == "success"
    assert result.offers_found == 3


def test_scrape_airtel_table_without_header(
    scraper_environment,
    monkeypatch
):
    """Vérifie qu'un tableau sans en-têtes est ignoré."""

    html = """
    <table>
        <tr><td>Forfait A</td><td>1000 Ar</td></tr>
    </table>
    """

    response = create_response(html)

    mock_airtel_request(monkeypatch, response=response)

    result = airtel.scrape_airtel_call_offers()

    assert result.status == "failed"
    assert result.offers_found == 0


def test_scrape_airtel_table_without_valid_offers(
    scraper_environment,
    monkeypatch
):
    """Vérifie un tableau contenant uniquement des lignes invalides."""

    html = """
    <table>
        <tr><th>Nom</th><th>Prix</th></tr>
        <tr><td></td><td>1000 Ar</td></tr>
        <tr><td>Forfait incomplet</td></tr>
    </table>
    """

    response = create_response(html)

    mock_airtel_request(monkeypatch, response=response)

    result = airtel.scrape_airtel_call_offers()

    assert result.status == "failed"
    assert result.offers_found == 0


def test_scrape_airtel_empty_table(
    scraper_environment,
    monkeypatch
):
    """Vérifie un tableau sans aucune ligne d'offre."""

    html = """
    <table>
        <tr><th>Nom</th><th>Prix</th></tr>
    </table>
    """

    response = create_response(html)

    mock_airtel_request(monkeypatch, response=response)

    result = airtel.scrape_airtel_call_offers()

    assert result.status == "failed"
    assert result.offers_found == 0


def test_scrape_airtel_no_tables(
    scraper_environment,
    monkeypatch
):
    """Vérifie un HTML ne contenant aucun tableau."""

    html = """
    <div>
        <p>Aucune offre disponible.</p>
    </div>
    """

    response = create_response(html)

    mock_airtel_request(monkeypatch, response=response)

    result = airtel.scrape_airtel_call_offers()

    assert result.status == "failed"
    assert result.offers_found == 0

    assert (
        result.error_message
        == "Aucun tableau ou aucune offre exploitable dans le HTML Airtel."
    )


def test_scrape_airtel_mixed_valid_and_invalid_tables(
    scraper_environment,
    monkeypatch
):
    """Vérifie le traitement de tableaux valides et invalides."""

    html = """
    <table>
        <tr><th>Nom</th><th>Prix</th></tr>
    </table>

    <table>
        <tr><th>Nom</th><th>Prix</th></tr>
        <tr><td>Forfait A</td><td>1000 Ar</td></tr>
    </table>
    """

    response = create_response(html)

    mock_airtel_request(monkeypatch, response=response)

    result = airtel.scrape_airtel_call_offers()

    assert result.status == "success"
    assert result.offers_found == 1


def test_scrape_airtel_ignores_rows_without_enough_cells(
    scraper_environment,
    monkeypatch
):
    """Vérifie que les lignes incomplètes ne sont pas comptées."""

    html = """
    <table>
        <tr><th>Nom</th><th>Prix</th></tr>
        <tr><td>Forfait A</td></tr>
        <tr><td>Forfait B</td><td>2000 Ar</td></tr>
    </table>
    """

    response = create_response(html)

    mock_airtel_request(monkeypatch, response=response)

    result = airtel.scrape_airtel_call_offers()

    assert result.status == "success"
    assert result.offers_found == 1

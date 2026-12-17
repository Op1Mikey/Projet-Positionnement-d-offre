
import json
from unittest.mock import Mock

import pytest
import requests

from bs4 import BeautifulSoup

from app.scrapers import yas
from app.scrapers.base import CollectionResult


# ============================================================
# FIXTURES ET OUTILS
# ============================================================

@pytest.fixture
def scraper_environment(tmp_path, monkeypatch):
    """Prépare un environnement temporaire pour les tests."""

    raw_dir = tmp_path / "data" / "raw" / "yas"
    processed_dir = tmp_path / "data" / "processed" / "yas"

    raw_dir.mkdir(parents=True)
    processed_dir.mkdir(parents=True)

    monkeypatch.setattr(yas, "RAW_DIR", raw_dir)
    monkeypatch.setattr(yas, "PROCESSED_DIR", processed_dir)
    monkeypatch.setattr(
        yas,
        "STATUS_FILE",
        processed_dir / "collection_status.json"
    )

    return tmp_path


def create_offer(
    category="internet",
    name="Forfait Test",
    price=1000,
    benefits=None
):
    """Crée une offre YAS de test."""

    return {
        "operator": "YAS",
        "category": category,
        "subcategory": "Internet",
        "name": name,
        "price_ariary": price,
        "price_raw": "1 000 Ar",
        "benefits": benefits if benefits is not None else ["1 Go Internet"],
        "activation_code": "*123#",
        "detail_url": "https://www.yas.mg/details",
        "source_url": "https://www.yas.mg/forfaits",
    }


def create_html_card(
    name="Forfait Test",
    price="1 000 Ar",
    subcategory="Internet",
    benefits=None,
    detail_link="/details"
):
    """Construit une carte HTML YAS."""

    if benefits is None:
        benefits = ["1 Go Internet", "*123#"]

    benefits_html = "".join(
        f"<li>{benefit}</li>"
        for benefit in benefits
    )

    link_html = (
        f'<a class="card-btn" href="{detail_link}">Détails</a>'
        if detail_link is not None
        else ""
    )

    return f"""
    <div class="plan-card-top-wrapper">
        <div class="card">
            <div class="card-header">
                <h3>{name}</h3>
                <span class="sub-title">{subcategory}</span>
            </div>
            <div class="card-price">{price}</div>
            <div class="card-footer">
                <ul>{benefits_html}</ul>
            </div>
            {link_html}
        </div>
    </div>
    """


def create_mock_response(html):
    """Crée une réponse HTTP simulée."""

    response = Mock()
    response.text = html
    response.apparent_encoding = "utf-8"
    response.encoding = None
    response.raise_for_status.return_value = None

    return response


def mock_yas_get(monkeypatch, html=None, error=None):
    """Simule une requête GET vers YAS."""

    mocked_get = Mock()

    if error is not None:
        mocked_get.side_effect = error
    else:
        mocked_get.return_value = create_mock_response(html)

    monkeypatch.setattr(yas.requests, "get", mocked_get)

    return mocked_get


def create_success_result(category, offers_found=1):
    """Crée un résultat de collecte réussi."""

    return CollectionResult(
        operator="YAS",
        source_name=f"Site officiel YAS - {category}",
        status="success",
        offers_found=offers_found
    )


def create_failed_result(category, error="Erreur de collecte"):
    """Crée un résultat de collecte échoué."""

    return CollectionResult(
        operator="YAS",
        source_name=f"Site officiel YAS - {category}",
        status="failed",
        offers_found=0,
        error_message=error
    )


def read_json(path):
    """Lit un fichier JSON."""

    return json.loads(path.read_text(encoding="utf-8"))


# ============================================================
# TESTS DE clean_text()
# ============================================================

def test_clean_text_success():
    """Vérifie le nettoyage d'un texte HTML."""

    element = BeautifulSoup(
        "<span>  Forfait   Internet  </span>",
        "html.parser"
    ).span

    assert yas.clean_text(element) == "Forfait Internet"


def test_clean_text_none():
    """Vérifie le traitement d'un élément absent."""

    assert yas.clean_text(None) is None


def test_clean_text_empty():
    """Vérifie le traitement d'un élément vide."""

    element = BeautifulSoup(
        "<span>   </span>",
        "html.parser"
    ).span

    assert yas.clean_text(element) is None


def test_clean_text_multiple_spaces():
    """Vérifie la normalisation des espaces."""

    element = BeautifulSoup(
        "<span>Internet     Mobile   YAS</span>",
        "html.parser"
    ).span

    assert yas.clean_text(element) == "Internet Mobile YAS"


# ============================================================
# TESTS DE extract_price()
# ============================================================

def test_extract_price_success():
    """Vérifie l'extraction d'un prix."""

    assert yas.extract_price("1 000 Ar") == 1000


def test_extract_price_with_currency():
    """Vérifie l'extraction d'un prix avec devise."""

    assert yas.extract_price("5.000 Ariary") == 5000


def test_extract_price_without_spaces():
    """Vérifie l'extraction d'un prix sans espaces."""

    assert yas.extract_price("15000Ar") == 15000


def test_extract_price_none():
    """Vérifie le traitement d'un prix absent."""

    assert yas.extract_price(None) is None


def test_extract_price_without_digits():
    """Vérifie le traitement d'un texte sans chiffres."""

    assert yas.extract_price("Prix indisponible") is None


def test_extract_price_zero():
    """Vérifie l'extraction d'un prix égal à zéro."""

    assert yas.extract_price("0 Ar") == 0


# ============================================================
# TESTS DE extract_activation_code()
# ============================================================

def test_extract_activation_code_hash():
    """Vérifie l'extraction d'un code commençant par #."""

    assert yas.extract_activation_code(
        ["Composez #123# pour activer"]
    ) == "#123#"


def test_extract_activation_code_star():
    """Vérifie l'extraction d'un code commençant par *."""

    assert yas.extract_activation_code(
        ["Composez *123#"]
    ) == "*123#"


def test_extract_activation_code_multiple_parts():
    """Vérifie l'extraction d'un code avec plusieurs parties."""

    assert yas.extract_activation_code(
        ["Composez *123*45#"]
    ) == "*123*45#"


def test_extract_activation_code_multiple_benefits():
    """Vérifie la recherche dans plusieurs avantages."""

    benefits = [
        "1 Go Internet",
        "Appels illimités",
        "Code : *123#"
    ]

    assert yas.extract_activation_code(benefits) == "*123#"


def test_extract_activation_code_not_found():
    """Vérifie l'absence de code d'activation."""

    assert yas.extract_activation_code(
        ["1 Go Internet", "Appels illimités"]
    ) is None


def test_extract_activation_code_empty_list():
    """Vérifie une liste d'avantages vide."""

    assert yas.extract_activation_code([]) is None


# ============================================================
# TESTS DE scrape_page()
# ============================================================

def test_scrape_page_success(
    scraper_environment,
    monkeypatch
):
    """Vérifie l'extraction complète d'une carte YAS."""

    html = create_html_card()

    mock_yas_get(monkeypatch, html=html)

    result = yas.scrape_page(
        "internet",
        "https://www.yas.mg/internet/"
    )

    assert len(result) == 1

    offer = result[0]

    assert offer["operator"] == "YAS"
    assert offer["category"] == "internet"
    assert offer["name"] == "Forfait Test"
    assert offer["subcategory"] == "Internet"
    assert offer["price_ariary"] == 1000
    assert offer["price_raw"] == "1 000 Ar"
    assert offer["benefits"] == ["1 Go Internet", "*123#"]
    assert offer["activation_code"] == "*123#"
    assert offer["detail_url"] == (
        "https://www.yas.mg/details"
    )

    assert (
        scraper_environment
        / "data"
        / "raw"
        / "yas"
        / "internet.html"
    ).exists()

    json_file = (
        scraper_environment
        / "data"
        / "raw"
        / "yas"
        / "internet.json"
    )

    assert json_file.exists()
    assert read_json(json_file) == result


def test_scrape_page_multiple_cards(
    scraper_environment,
    monkeypatch
):
    """Vérifie l'extraction de plusieurs cartes."""

    html = (
        create_html_card(name="Forfait A")
        + create_html_card(name="Forfait B")
        + create_html_card(name="Forfait C")
    )

    mock_yas_get(monkeypatch, html=html)

    result = yas.scrape_page(
        "internet",
        "https://www.yas.mg/internet/"
    )

    assert len(result) == 3

    assert [
        offer["name"] for offer in result
    ] == [
        "Forfait A",
        "Forfait B",
        "Forfait C"
    ]


def test_scrape_page_no_cards(
    scraper_environment,
    monkeypatch
):
    """Vérifie l'erreur lorsqu'aucune carte n'est trouvée."""

    mock_yas_get(
        monkeypatch,
        html="<html><body>Aucune offre</body></html>"
    )

    with pytest.raises(
        RuntimeError,
        match="Aucune offre trouvée pour internet"
    ):
        yas.scrape_page(
            "internet",
            "https://www.yas.mg/internet/"
        )


def test_scrape_page_http_error(
    scraper_environment,
    monkeypatch
):
    """Vérifie la propagation d'une erreur HTTP."""

    response = create_mock_response("<html></html>")

    response.raise_for_status.side_effect = requests.HTTPError(
        "Erreur HTTP"
    )

    monkeypatch.setattr(
        yas.requests,
        "get",
        Mock(return_value=response)
    )

    with pytest.raises(requests.HTTPError):
        yas.scrape_page(
            "internet",
            "https://www.yas.mg/internet/"
        )


def test_scrape_page_connection_error(
    scraper_environment,
    monkeypatch
):
    """Vérifie une erreur de connexion."""

    mock_yas_get(
        monkeypatch,
        error=requests.ConnectionError("Connexion impossible")
    )

    with pytest.raises(requests.ConnectionError):
        yas.scrape_page(
            "internet",
            "https://www.yas.mg/internet/"
        )


def test_scrape_page_timeout(
    scraper_environment,
    monkeypatch
):
    """Vérifie un dépassement de délai."""

    mock_yas_get(
        monkeypatch,
        error=requests.Timeout("Délai dépassé")
    )

    with pytest.raises(requests.Timeout):
        yas.scrape_page(
            "internet",
            "https://www.yas.mg/internet/"
        )


def test_scrape_page_request_parameters(
    scraper_environment,
    monkeypatch
):
    """Vérifie les paramètres de la requête HTTP."""

    mocked_get = mock_yas_get(
        monkeypatch,
        html=create_html_card()
    )

    yas.scrape_page(
        "internet",
        "https://www.yas.mg/internet/"
    )

    mocked_get.assert_called_once_with(
        "https://www.yas.mg/internet/",
        headers=yas.HEADERS,
        timeout=30
    )


def test_scrape_page_without_detail_link(
    scraper_environment,
    monkeypatch
):
    """Vérifie une carte sans lien de détail."""

    html = create_html_card(detail_link=None)

    mock_yas_get(monkeypatch, html=html)

    result = yas.scrape_page(
        "internet",
        "https://www.yas.mg/internet/"
    )

    assert len(result) == 1
    assert result[0]["detail_url"] is None


def test_scrape_page_without_subcategory(
    scraper_environment,
    monkeypatch
):
    """Vérifie une carte sans sous-catégorie."""

    html = """
    <div class="plan-card-top-wrapper">
        <div class="card">
            <div class="card-header">
                <h3>Forfait Test</h3>
            </div>
            <div class="card-price">1000 Ar</div>
        </div>
    </div>
    """

    mock_yas_get(monkeypatch, html=html)

    result = yas.scrape_page(
        "internet",
        "https://www.yas.mg/internet/"
    )

    assert result[0]["subcategory"] is None


def test_scrape_page_without_price(
    scraper_environment,
    monkeypatch
):
    """Vérifie une carte sans prix."""

    html = """
    <div class="plan-card-top-wrapper">
        <div class="card">
            <div class="card-header">
                <h3>Forfait Test</h3>
            </div>
        </div>
    </div>
    """

    mock_yas_get(monkeypatch, html=html)

    result = yas.scrape_page(
        "internet",
        "https://www.yas.mg/internet/"
    )

    assert result[0]["price_raw"] is None
    assert result[0]["price_ariary"] is None


def test_scrape_page_without_benefits(
    scraper_environment,
    monkeypatch
):
    """Vérifie une carte sans avantages."""

    html = """
    <div class="plan-card-top-wrapper">
        <div class="card">
            <div class="card-header">
                <h3>Forfait Test</h3>
            </div>
            <div class="card-price">1000 Ar</div>
        </div>
    </div>
    """

    mock_yas_get(monkeypatch, html=html)

    result = yas.scrape_page(
        "internet",
        "https://www.yas.mg/internet/"
    )

    assert result[0]["benefits"] == []
    assert result[0]["activation_code"] is None


def test_scrape_page_without_card_name(
    scraper_environment,
    monkeypatch
):
    """Vérifie une carte sans nom."""

    html = """
    <div class="plan-card-top-wrapper">
        <div class="card">
            <div class="card-header"></div>
            <div class="card-price">1000 Ar</div>
        </div>
    </div>
    """

    mock_yas_get(monkeypatch, html=html)

    result = yas.scrape_page(
        "internet",
        "https://www.yas.mg/internet/"
    )

    assert result[0]["name"] is None


def test_scrape_page_relative_detail_url(
    scraper_environment,
    monkeypatch
):
    """Vérifie la conversion d'un lien relatif en URL absolue."""

    html = create_html_card(
        detail_link="/particulier/offres/test"
    )

    mock_yas_get(monkeypatch, html=html)

    result = yas.scrape_page(
        "internet",
        "https://www.yas.mg/particulier/forfaits/"
    )

    assert result[0]["detail_url"] == (
        "https://www.yas.mg/particulier/offres/test"
    )


def test_scrape_page_absolute_detail_url(
    scraper_environment,
    monkeypatch
):
    """Vérifie la conservation d'un lien absolu."""

    html = create_html_card(
        detail_link="https://www.yas.mg/details/test"
    )

    mock_yas_get(monkeypatch, html=html)

    result = yas.scrape_page(
        "internet",
        "https://www.yas.mg/internet/"
    )

    assert result[0]["detail_url"] == (
        "https://www.yas.mg/details/test"
    )


# ============================================================
# TESTS DE display_offers()
# ============================================================

def test_display_offers_complete_offer(capsys):
    """Vérifie l'affichage d'une offre complète."""

    offers = [
        create_offer()
    ]

    yas.display_offers("internet", offers)

    output = capsys.readouterr().out

    assert "DÉTAIL DES OFFRES INTERNET" in output
    assert "OFFRE 1" in output
    assert "Forfait Test" in output
    assert "Internet" in output
    assert "1000 Ar" in output
    assert "1 Go Internet" in output
    assert "*123#" in output
    assert "https://www.yas.mg/details" in output


def test_display_offers_missing_information(capsys):
    """Vérifie l'affichage des informations absentes."""

    offer = create_offer(
        name=None,
        price=None,
        benefits=[]
    )

    offer["subcategory"] = None
    offer["activation_code"] = None
    offer["detail_url"] = None

    yas.display_offers("internet", [offer])

    output = capsys.readouterr().out

    assert "Non renseigné" in output
    assert "Non renseignée" in output
    assert "Prix              : Non renseigné" in output
    assert "Aucun avantage renseigné" in output
    assert "Non disponible" in output


def test_display_offers_empty_list(capsys):
    """Vérifie l'affichage d'une liste vide."""

    yas.display_offers("internet", [])

    output = capsys.readouterr().out

    assert "DÉTAIL DES OFFRES INTERNET" in output


# ============================================================
# TESTS DE main()
# ============================================================

def test_main_success(
    scraper_environment,
    monkeypatch
):
    """Vérifie une collecte complète réussie."""

    internet_offers = [
        create_offer("internet", "Forfait Internet")
    ]

    mixed_offers = [
        create_offer("mixte", "Forfait Mixte")
    ]

    def fake_scrape_page(category, url):
        if category == "internet":
            return internet_offers

        return mixed_offers

    monkeypatch.setattr(
        yas,
        "scrape_page",
        fake_scrape_page
    )

    monkeypatch.setattr(
        yas,
        "display_offers",
        Mock()
    )

    result = yas.main()

    assert result["status"] == "success"
    assert len(result["collections"]) == 2

    assert all(
        collection["status"] == "success"
        for collection in result["collections"]
    )

    status_data = read_json(yas.STATUS_FILE)

    assert status_data["operator"] == "YAS"
    assert status_data["status"] == "success"
    assert len(status_data["collections"]) == 2

    output_file = yas.PROCESSED_DIR / "yas_offers.json"

    assert output_file.exists()

    processed_data = read_json(output_file)

    assert processed_data["operator"] == "YAS"
    assert processed_data["country"] == "Madagascar"
    assert processed_data["total_offers"] == 2
    assert processed_data["categories"] == ["internet", "mixte"]
    assert len(processed_data["offers"]) == 2


def test_main_partial(
    scraper_environment,
    monkeypatch
):
    """Vérifie une collecte partiellement réussie."""

    internet_offers = [
        create_offer("internet")
    ]

    def fake_scrape_page(category, url):
        if category == "internet":
            return internet_offers

        raise RuntimeError("Erreur de collecte mixte")

    monkeypatch.setattr(
        yas,
        "scrape_page",
        fake_scrape_page
    )

    monkeypatch.setattr(
        yas,
        "display_offers",
        Mock()
    )

    result = yas.main()

    assert result["status"] == "partial"

    assert result["collections"][0]["status"] == "success"
    assert result["collections"][1]["status"] == "failed"

    status_data = read_json(yas.STATUS_FILE)

    assert status_data["status"] == "partial"

    output_file = yas.PROCESSED_DIR / "yas_offers.json"

    assert not output_file.exists()


def test_main_all_failed(
    scraper_environment,
    monkeypatch
):
    """Vérifie l'échec de toutes les collectes."""

    def fake_scrape_page(category, url):
        raise RuntimeError(f"Erreur {category}")

    monkeypatch.setattr(
        yas,
        "scrape_page",
        fake_scrape_page
    )

    result = yas.main()

    assert result["status"] == "failed"

    assert all(
        collection["status"] == "failed"
        for collection in result["collections"]
    )

    status_data = read_json(yas.STATUS_FILE)

    assert status_data["status"] == "failed"

    output_file = yas.PROCESSED_DIR / "yas_offers.json"

    assert not output_file.exists()


def test_main_http_error(
    scraper_environment,
    monkeypatch
):
    """Vérifie la gestion d'une erreur réseau dans main()."""

    def fake_scrape_page(category, url):
        raise requests.ConnectionError("Connexion impossible")

    monkeypatch.setattr(
        yas,
        "scrape_page",
        fake_scrape_page
    )

    result = yas.main()

    assert result["status"] == "failed"

    for collection in result["collections"]:
        assert collection["status"] == "failed"
        assert "Connexion impossible" in collection["error_message"]


def test_main_does_not_overwrite_processed_file(
    scraper_environment,
    monkeypatch
):
    """Vérifie la conservation du fichier traité en cas d'échec."""

    output_file = yas.PROCESSED_DIR / "yas_offers.json"

    original_data = {
        "operator": "YAS",
        "total_offers": 27
    }

    output_file.write_text(
        json.dumps(original_data),
        encoding="utf-8"
    )

    monkeypatch.setattr(
        yas,
        "scrape_page",
        lambda category, url: (
            (_ for _ in ()).throw(RuntimeError("Erreur"))
        )
    )

    result = yas.main()

    assert result["status"] == "failed"
    assert read_json(output_file) == original_data


def test_main_empty_successful_collections(
    scraper_environment,
    monkeypatch
):
    """Vérifie que les collectes vides non confirmées échouent."""

    monkeypatch.setattr(
        yas,
        "scrape_page",
        lambda category, url: []
    )

    monkeypatch.setattr(
        yas,
        "display_offers",
        Mock()
    )

    result = yas.main()

    assert result["status"] == "failed"

    assert len(result["collections"]) == 2

    for collection in result["collections"]:
        assert collection["status"] == "failed"
        assert (
            "Une collecte vide doit être explicitement confirmée"
            in collection["error_message"]
        )


def test_main_uses_both_configured_pages(
    scraper_environment,
    monkeypatch
):
    """Vérifie que les deux catégories sont collectées."""

    mocked_scrape = Mock(return_value=[])

    monkeypatch.setattr(
        yas,
        "scrape_page",
        mocked_scrape
    )

    monkeypatch.setattr(
        yas,
        "display_offers",
        Mock()
    )

    yas.main()

    assert mocked_scrape.call_count == 2

    calls = mocked_scrape.call_args_list

    assert calls[0].args == (
        "internet",
        yas.PAGES["internet"]
    )

    assert calls[1].args == (
        "mixte",
        yas.PAGES["mixte"]
    )


# ============================================================
# TESTS DE CONFIGURATION
# ============================================================

def test_yas_pages_configuration():
    """Vérifie les pages configurées pour YAS."""

    assert set(yas.PAGES.keys()) == {
        "internet",
        "mixte"
    }

    for url in yas.PAGES.values():
        assert url.startswith("https://")


def test_yas_headers_configuration():
    """Vérifie la configuration des en-têtes HTTP."""

    assert "User-Agent" in yas.HEADERS
    assert "Accept-Language" in yas.HEADERS


def test_yas_card_selector():
    """Vérifie le sélecteur des cartes d'offres."""

    assert yas.CARD_SELECTOR == (
        ".plan-card-top-wrapper .card"
    )

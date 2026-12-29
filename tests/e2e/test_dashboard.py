
from playwright.sync_api import Page, expect


BASE_URL = "http://localhost:8501"


def open_offers_page(page: Page):
    page.goto(BASE_URL, wait_until="domcontentloaded")
    page.get_by_role("button", name="Offres").click()

    expect(
        page.locator(".st-key-topbar .brand")
    ).to_contain_text("OFFRES")


def get_offer_rows(page: Page):
    return page.locator(".offers-select table.dash tbody tr")


def test_dashboard_accessible(page: Page):
    page.goto(BASE_URL, wait_until="domcontentloaded")

    expect(page.get_by_text("Vue générale", exact=True)).to_be_visible()


def test_dashboard_navigation(page: Page):
    page.goto(BASE_URL, wait_until="domcontentloaded")

    pages = [
        ("Vue générale", "VUE GÉNÉRALE"),
        ("Offres", "OFFRES"),
        ("Comparaison", "COMPARAISON"),
        ("Administration", "ADMINISTRATION"),
    ]

    for page_name, expected_title in pages:
        page.get_by_role("button", name=page_name).click()

        expect(
            page.locator(".st-key-topbar .brand")
        ).to_contain_text(expected_title)


def test_filter_offers_by_operator(page: Page):
    open_offers_page(page)

    rows = get_offer_rows(page)
    expect(rows.first).to_be_visible()

    total = rows.count()

    expected_yas = sum(
        row.locator("td").nth(1).inner_text().strip() == "YAS"
        for row in rows.all()
    )

    operator_filter = page.get_by_label("Opérateur")
    operator_filter.click()
    page.get_by_role("option", name="YAS", exact=True).click()

    expect(
        page.get_by_text(
            f"{expected_yas} offre(s) affichée(s) "
            f"sur {total} offre(s) disponibles."
        )
    ).to_be_visible()

    expect(rows).to_have_count(expected_yas)

    for row in rows.all():
        assert row.locator("td").nth(1).inner_text().strip() == "YAS"


def test_filter_offers_by_category(page: Page):
    open_offers_page(page)

    rows = get_offer_rows(page)
    expect(rows.first).to_be_visible()

    total = rows.count()

    expected_internet = sum(
        row.locator("td").nth(3).inner_text().strip() == "internet"
        for row in rows.all()
    )

    category_filter = page.get_by_label("Catégorie")
    category_filter.click()
    page.get_by_role("option", name="internet", exact=True).click()

    expect(
        page.get_by_text(
            f"{expected_internet} offre(s) affichée(s) "
            f"sur {total} offre(s) disponibles."
        )
    ).to_be_visible()

    expect(rows).to_have_count(expected_internet)

    for row in rows.all():
        assert row.locator("td").nth(3).inner_text().strip() == "internet"


def test_search_offers_by_name(page: Page):
    open_offers_page(page)

    rows = get_offer_rows(page)
    expect(rows.first).to_be_visible()

    initial_count = rows.count()

    initial_names = [
        rows.nth(index).locator("td").nth(2).inner_text().strip()
        for index in range(initial_count)
    ]

    first_offer_name = initial_names[0]

    assert first_offer_name, "Le nom de la première offre est vide."

    search_term = first_offer_name[:5]

    expected_count = sum(
        search_term.casefold() in name.casefold()
        for name in initial_names
    )

    search_input = page.get_by_placeholder("Nom de l'offre...")
    search_input.fill(search_term)

    # Valider la recherche dans le formulaire Streamlit.
    search_input.press("Enter")

    expect(
        page.get_by_text(
            f"{expected_count} offre(s) affichée(s) "
            f"sur {initial_count} offre(s) disponibles."
        )
    ).to_be_visible()

    expect(rows).to_have_count(expected_count)

    row_texts = rows.all_inner_texts()

    for row_text in row_texts:
        assert search_term.casefold() in row_text.casefold(), (
            f"La ligne '{row_text}' ne correspond pas "
            f"à la recherche '{search_term}'."
        )

def test_comparison_of_two_selected_offers(page: Page):
    page.goto(BASE_URL, wait_until="domcontentloaded")
    page.get_by_role("button", name="Offres").click()

    first_checkbox = page.locator(
        'input[type="checkbox"][aria-label^="Sélectionner "]'
    ).first

    expect(first_checkbox).to_be_visible()

    compare_button = page.get_by_role(
        "button",
        name="Comparer la sélection"
    )

    expect(compare_button).to_be_disabled()

    checkboxes = page.locator(
        'input[type="checkbox"][aria-label^="Sélectionner "]'
    )

    checkboxes.nth(0).check()
    checkboxes.nth(1).check()

    expect(compare_button).to_be_enabled()

    compare_button.click()

    dialog = page.get_by_role("dialog")

    expect(dialog).to_be_visible()
    expect(
        dialog.get_by_text("Comparaison des offres")
    ).to_be_visible()

    expect(dialog.locator("table.dash")).to_be_visible()


def test_dashboard_kpis_displayed(page: Page):
    page.goto(BASE_URL, wait_until="domcontentloaded")

    kpi_labels = [
        "Total des offres",
        "Nouvelles offres",
        "Internet moyen (Mo)",
        "Appels moyens (min)",
    ]

    for label in kpi_labels:
        expect(
            page.locator(".kpi-label").filter(has_text=label)
        ).to_be_visible()

    expect(page.locator(".kpi")).to_have_count(4)



def test_offers_csv_download(page: Page, active_offer_count):
    open_offers_page(page)

    download_button = page.get_by_role(
        "button",
        name="Télécharger les offres au format CSV"
    )

    expect(download_button).to_be_visible()

    with page.expect_download() as download_info:
        download_button.click()

    download = download_info.value

    assert download.suggested_filename == (
        "offres_telecom_madagascar.csv"
    )

    import csv

    with open(
        download.path(),
        encoding="utf-8-sig",
        newline=""
    ) as csv_file:
        reader = csv.DictReader(csv_file)
        rows = list(reader)

    expected_columns = [
        "Opérateur",
        "Offre",
        "Catégorie",
        "Famille",
        "Prix (Ar)",
        "Internet (Mo)",
        "Appels (min)",
        "Validité",
    ]

    assert reader.fieldnames == expected_columns
    assert len(rows) == active_offer_count
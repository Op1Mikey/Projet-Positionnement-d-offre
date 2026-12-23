
from playwright.sync_api import Page, expect


BASE_URL = "http://localhost:8501"


def test_dashboard_accessible(page: Page):
    page.goto(BASE_URL, wait_until="domcontentloaded")

    expect(
        page.get_by_text("Vue générale", exact=True)
    ).to_be_visible()


def test_comparison_of_two_selected_offers(page: Page):
    page.goto(BASE_URL, wait_until="domcontentloaded")

    # Accéder à la section Offres
    page.get_by_role("button", name="Offres").click()

    # Vérifier que le tableau est affiché
    first_checkbox = page.locator(
        'input[type="checkbox"][aria-label^="Sélectionner "]'
    ).first

    expect(first_checkbox).to_be_visible()

    # Le bouton doit être désactivé sans sélection suffisante
    compare_button = page.get_by_role(
        "button",
        name="Comparer la sélection"
    )

    expect(compare_button).to_be_disabled()

    # Sélectionner deux offres
    checkboxes = page.locator(
        'input[type="checkbox"][aria-label^="Sélectionner "]'
    )

    checkboxes.nth(0).check()
    checkboxes.nth(1).check()

    # Vérifier que le bouton devient actif
    expect(compare_button).to_be_enabled()

    # Ouvrir la comparaison
    compare_button.click()

    # Vérifier la fenêtre de comparaison
    dialog = page.get_by_role("dialog")

    expect(dialog).to_be_visible()
    expect(
        dialog.get_by_text("Comparaison des offres")
    ).to_be_visible()

    # Vérifier que les deux offres sont présentes
    expect(
        dialog.locator("table.dash")
    ).to_be_visible()

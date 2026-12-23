
import re

from playwright.sync_api import Page, expect


BASE_URL = "http://localhost:8501"


def test_admin_login_with_valid_credentials(
    page: Page,
    admin_credentials,
):
    page.goto(BASE_URL, wait_until="domcontentloaded")

    page.get_by_role("button", name="Administration").click()

    page.get_by_label("Identifiant").fill(
        admin_credentials["username"]
    )

    page.get_by_label("Mot de passe").fill(
        admin_credentials["password"]
    )

    page.get_by_role("button", name="Se connecter").click()

    expect(
        page.get_by_text(
            re.compile(r"Connecté en tant que")
        )
    ).to_be_visible(timeout=15000)


def test_admin_login_with_invalid_credentials(page: Page):
    page.goto(BASE_URL, wait_until="domcontentloaded")

    page.get_by_role("button", name="Administration").click()

    page.get_by_label("Identifiant").fill("identifiant_invalide")

    page.get_by_label("Mot de passe").fill("mot_de_passe_invalide")

    page.get_by_role("button", name="Se connecter").click()

    expect(
        page.get_by_text("Erreur HTTP 401 : Identifiants administrateur invalides.")
    ).to_be_visible(timeout=15000)

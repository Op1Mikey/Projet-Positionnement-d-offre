
from playwright.sync_api import Page, expect

BASE_URL = "http://localhost:8501"


def test_admin_override_history_and_restore(
    page: Page,
    admin_credentials,
    e2e_offer,
):
    # 1. Ouvrir l'application et accéder à l'administration.
    page.goto(BASE_URL, wait_until="domcontentloaded")
    page.get_by_role("button", name="Administration").click()

    # 2. Se connecter.
    page.get_by_label("Identifiant").fill(
        admin_credentials["username"]
    )
    page.get_by_label("Mot de passe").fill(
        admin_credentials["password"]
    )
    page.get_by_role("button", name="Se connecter").click()

    expect(
        page.get_by_text("Connecté en tant", exact=False)
    ).to_be_visible(timeout=15000)

    # Fermer la bannière Streamlit si elle est présente.
    skills_nudge = page.locator(
        '[data-testid="stSkillsNudgeAnchor"]'
    )

    if skills_nudge.is_visible():
        page.keyboard.press("Escape")

    # 3. Sélectionner exclusivement notre offre fictive.
    offer_selector = page.get_by_label(
        "Choisir une offre à modifier"
    )

    offer_selector.click()
    offer_selector.fill(e2e_offer["name"])

    offer_option = page.get_by_text(
        f'YAS · {e2e_offer["name"]} (ID {e2e_offer["id"]})',
        exact=True,
    )

    expect(offer_option).to_be_visible(timeout=15000)
    offer_option.click()

    # Vérifier que l'offre fictive est réellement sélectionnée.
    page.wait_for_timeout(2000)

    expect(offer_selector).to_have_value(
        f'YAS · {e2e_offer["name"]} (ID {e2e_offer["id"]})',
        timeout=10000,
    )

    # 4. Attendre la fin du rerun lié à la sélection de l'offre.
    page.wait_for_timeout(2000)

    # 5. Modifier le nom et renseigner le motif.
    corrected_name = f'{e2e_offer["name"]} CORRIGEE'

    name_input = page.locator(
        'input[aria-label="Nom de l\'offre"]'
    ).last

    reason_input = page.get_by_label(
        "Motif de la correction (facultatif)"
    )

    name_input.fill(corrected_name)
    reason_input.fill("Test automatisé Playwright")

    # Vérifier que les valeurs restent présentes.
    expect(name_input).to_have_value(corrected_name)
    expect(reason_input).to_have_value(
        "Test automatisé Playwright"
    )

    # 6. Enregistrer les corrections.
    page.get_by_role(
        "button",
        name="Enregistrer les corrections"
    ).click()

    # 7. Vérifier l'historique des corrections.
    history_section = page.get_by_text(
        "Historique des corrections",
        exact=True,
    )

    expect(history_section).to_be_visible(timeout=15000)

    history_entry = page.get_by_text(
        "Create · admin",
        exact=False,
    )

    expect(history_entry).to_be_visible(timeout=15000)

    # Ouvrir l'entrée pour afficher son motif.
    history_entry.click()

    expect(
        page.get_by_text(
            "Motif : Test automatisé Playwright",
            exact=True,
        )
    ).to_be_visible(timeout=15000)

    # 8. Restaurer les données collectées.
    page.get_by_label("Motif de restauration").fill(
        "Fin du test automatisé Playwright"
    )

    # Vérifier que l'offre fictive est toujours sélectionnée
    expect(offer_selector).to_have_value(
        f'YAS · {corrected_name} (ID {e2e_offer["id"]})',
        timeout=10000,
    )

    restore_button = page.get_by_role(
        "button",
        name="Retirer les corrections manuelles",
        exact=True,
    )

    # Vérifier que le bouton de restauration est disponible.
    expect(restore_button).to_be_enabled()

    # Déclencher la restauration des données collectées.
    restore_button.click()

    # Vérifier que le nom original de l'offre est restauré.
    expect(
        page.get_by_text(e2e_offer["name"], exact=True)
    ).to_be_visible(timeout=15000)

    # Vérifier que l'historique conserve les traces de la correction
    # et de sa restauration.
    expect(
        page.get_by_text("Restore · admin", exact=False)
    ).to_be_visible(timeout=15000)

    expect(
        page.get_by_text("Create · admin", exact=False)
    ).to_be_visible(timeout=15000)
    expect(
        page.get_by_text(e2e_offer["name"], exact=True)
    ).to_be_visible(timeout=15000)

    # Vérifier que l'historique conserve les traces de la correction
    # et de sa restauration.
    expect(
        page.get_by_text("Restore · admin", exact=False)
    ).to_be_visible(timeout=15000)

    expect(
        page.get_by_text("Create · admin", exact=False)
    ).to_be_visible(timeout=15000)
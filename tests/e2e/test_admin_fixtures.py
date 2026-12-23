
def test_e2e_offer_fixture_is_created_and_cleaned(e2e_offer):
    assert e2e_offer["id"] is not None
    assert e2e_offer["operator"] == "YAS"
    assert e2e_offer["name"].startswith("E2E Playwright ")

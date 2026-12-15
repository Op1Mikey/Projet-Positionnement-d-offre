from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.database.import_offers import detect_absent_offers


@pytest.mark.parametrize("status", ["partial", "failed"])
def test_non_success_collection_does_not_detect_absences(status):
    """Une collecte non réussie ne doit pas modifier les absences."""

    session = Mock()
    source = SimpleNamespace(id=1)
    collection_run = SimpleNamespace(
        id=10,
        status=status,
    )
    now = datetime.now(timezone.utc)

    detect_absent_offers(
        session,
        source,
        collection_run,
        now,
    )

    session.scalars.assert_not_called()


def test_successful_collection_increments_absences():
    """Une collecte réussie incrémente le compteur d'absence."""

    tracking = SimpleNamespace(
        offer_id=42,
        consecutive_absences=0,
        last_checked_run_id=9,
        withdrawal_candidate_at=None,
        withdrawal_confirmed_at=None,
    )

    session = Mock()
    session.scalars.return_value.all.return_value = [tracking]

    source = SimpleNamespace(id=1)
    collection_run = SimpleNamespace(
        id=10,
        status="success",
    )
    now = datetime.now(timezone.utc)

    detect_absent_offers(
        session,
        source,
        collection_run,
        now,
    )

    assert tracking.consecutive_absences == 1
    assert tracking.last_checked_run_id == 10
    assert tracking.withdrawal_candidate_at is None


def test_second_absence_creates_withdrawal_candidate():
    """La deuxième absence crée une candidature au retrait."""

    tracking = SimpleNamespace(
        offer_id=42,
        consecutive_absences=1,
        last_checked_run_id=9,
        withdrawal_candidate_at=None,
        withdrawal_confirmed_at=None,
    )

    session = Mock()
    session.scalars.return_value.all.return_value = [tracking]

    source = SimpleNamespace(id=1)
    collection_run = SimpleNamespace(
        id=10,
        status="success",
    )
    now = datetime.now(timezone.utc)

    detect_absent_offers(
        session,
        source,
        collection_run,
        now,
    )

    assert tracking.consecutive_absences == 2
    assert tracking.withdrawal_candidate_at == now


def test_confirmed_withdrawal_is_not_overwritten():
    """Un retrait déjà confirmé reste préservé."""

    confirmed_at = datetime(2026, 12, 14, tzinfo=timezone.utc)

    tracking = SimpleNamespace(
        offer_id=42,
        consecutive_absences=1,
        last_checked_run_id=9,
        withdrawal_candidate_at=None,
        withdrawal_confirmed_at=confirmed_at,
    )

    session = Mock()
    session.scalars.return_value.all.return_value = [tracking]

    source = SimpleNamespace(id=1)
    collection_run = SimpleNamespace(
        id=10,
        status="success",
    )
    now = datetime.now(timezone.utc)

    detect_absent_offers(
        session,
        source,
        collection_run,
        now,
    )

    assert tracking.consecutive_absences == 2
    assert tracking.withdrawal_candidate_at is None
    assert tracking.withdrawal_confirmed_at == confirmed_at

import pytest
import requests
from unittest.mock import Mock

from frontend.services import api


@pytest.mark.parametrize(
    "detail, expected_message",
    [
        (
            {
                "code": "EXACT_DUPLICATE",
                "message": "Une offre portant le même nom existe déjà.",
                "offer_id": 10,
            },
            "Une offre portant le même nom existe déjà.",
        ),
        (
            {
                "code": "SIMILAR_NAME_CONFIRMATION_REQUIRED",
                "message": "Une offre au nom proche existe déjà.",
                "offer_id": 11,
                "similarity": 95.0,
            },
            "Une offre au nom proche existe déjà.",
        ),
        (
            "Accès refusé.",
            "Accès refusé.",
        ),
    ],
)
def test_api_request_preserves_http_error_details(
    monkeypatch,
    detail,
    expected_message,
):
    response = Mock()
    response.status_code = 409
    response.text = str(detail)
    response.json.return_value = {"detail": detail}
    response.raise_for_status.side_effect = requests.HTTPError(
        response=response
    )

    monkeypatch.setattr(
        api.requests,
        "request",
        Mock(return_value=response),
    )

    with pytest.raises(api.APIError) as error:
        api.api_request(
            "POST",
            "/admin/offers",
            json={"name": "Yellow200"},
        )

    assert error.value.status_code == 409
    assert error.value.detail == detail
    assert expected_message in str(error.value)


def test_api_request_sends_admin_token(monkeypatch):
    response = Mock()
    response.status_code = 200
    response.content = b'{"id": 123}'
    response.json.return_value = {"id": 123}
    response.raise_for_status.return_value = None

    request_mock = Mock(return_value=response)

    monkeypatch.setattr(
        api.requests,
        "request",
        request_mock,
    )

    result = api.api_request(
        "POST",
        "/admin/offers",
        json={"name": "Yellow200"},
        token="test-token",
    )

    assert result == {"id": 123}

    request_mock.assert_called_once_with(
        "POST",
        "http://127.0.0.1:8000/admin/offers",
        json={"name": "Yellow200"},
        headers={"Authorization": "Bearer test-token"},
        timeout=api.TIMEOUT,
    )

import random
import string
import uuid

from fastapi.testclient import TestClient

from app.core.config import settings

URL = f"{settings.API_V1_STR}/alert-subscriptions/"


def random_city() -> str:
    """A unique, already title-cased city name, so tests never clash."""
    return "".join(random.choices(string.ascii_lowercase, k=12)).title()


def create_subscription(
    client: TestClient,
    headers: dict[str, str],
    city: str | None = None,
    threshold: int = 200,
):
    return client.post(
        URL,
        headers=headers,
        json={
            "city": city if city is not None else random_city(),
            "aqi_threshold": threshold,
        },
    )


def test_create_subscription(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    city = random_city()
    response = create_subscription(client, superuser_token_headers, city, 250)
    assert response.status_code == 200
    content = response.json()
    assert content["city"] == city
    assert content["aqi_threshold"] == 250
    assert content["last_notified_at"] is None
    assert "id" in content
    assert "owner_id" in content


def test_create_subscription_normalizes_city(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    city = random_city()
    response = create_subscription(
        client, superuser_token_headers, f"  {city.lower()}  "
    )
    assert response.status_code == 200
    assert response.json()["city"] == city


def test_create_subscription_duplicate_city(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    city = random_city()
    assert create_subscription(client, superuser_token_headers, city).status_code == 200
    response = create_subscription(client, superuser_token_headers, city)
    assert response.status_code == 409
    assert response.json()["detail"] == "You already have an alert for this city"


def test_duplicate_city_check_ignores_case(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    city = random_city()
    assert create_subscription(client, superuser_token_headers, city).status_code == 200
    response = create_subscription(client, superuser_token_headers, city.upper())
    assert response.status_code == 409


def test_create_subscription_threshold_too_high(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = create_subscription(client, superuser_token_headers, threshold=501)
    assert response.status_code == 422


def test_create_subscription_threshold_negative(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = create_subscription(client, superuser_token_headers, threshold=-1)
    assert response.status_code == 422


def test_create_subscription_threshold_boundaries(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    assert create_subscription(client, superuser_token_headers, threshold=0).status_code == 200
    assert create_subscription(client, superuser_token_headers, threshold=500).status_code == 200


def test_create_subscription_blank_city(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    for city in ["", "   "]:
        response = create_subscription(client, superuser_token_headers, city=city)
        assert response.status_code == 422


def test_read_subscriptions(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    create_subscription(client, superuser_token_headers)
    create_subscription(client, superuser_token_headers)
    response = client.get(URL, headers=superuser_token_headers)
    assert response.status_code == 200
    content = response.json()
    assert len(content["data"]) >= 2
    assert content["count"] >= 2


def test_read_subscriptions_only_returns_own(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
) -> None:
    city = random_city()
    assert create_subscription(client, superuser_token_headers, city).status_code == 200
    response = client.get(URL, headers=normal_user_token_headers)
    assert response.status_code == 200
    assert city not in [s["city"] for s in response.json()["data"]]


def test_same_city_allowed_for_different_users(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
) -> None:
    city = random_city()
    assert create_subscription(client, superuser_token_headers, city).status_code == 200
    assert create_subscription(client, normal_user_token_headers, city).status_code == 200


def test_delete_subscription(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    created = create_subscription(client, superuser_token_headers).json()
    response = client.delete(f"{URL}{created['id']}", headers=superuser_token_headers)
    assert response.status_code == 200
    assert response.json()["message"] == "Subscription deleted successfully"
    listing = client.get(URL, headers=superuser_token_headers).json()["data"]
    assert created["id"] not in [s["id"] for s in listing]


def test_delete_subscription_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.delete(f"{URL}{uuid.uuid4()}", headers=superuser_token_headers)
    assert response.status_code == 404
    assert response.json()["detail"] == "Subscription not found"


def test_delete_subscription_not_enough_permissions(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
) -> None:
    created = create_subscription(client, superuser_token_headers).json()
    response = client.delete(f"{URL}{created['id']}", headers=normal_user_token_headers)
    assert response.status_code == 403
    assert response.json()["detail"] == "Not enough permissions"


def test_subscriptions_require_authentication(client: TestClient) -> None:
    assert client.get(URL).status_code == 401
    assert (
        client.post(URL, json={"city": "Delhi", "aqi_threshold": 200}).status_code
        == 401
    )


def test_run_check_requires_superuser(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    response = client.post(f"{URL}run-check", headers=normal_user_token_headers)
    assert response.status_code == 403


def test_run_check_as_superuser(
    client: TestClient, superuser_token_headers: dict[str, str], monkeypatch
) -> None:
    monkeypatch.setattr(
        "app.api.routes.alert_subscriptions.check_and_send_alerts",
        lambda session: 3,
    )
    response = client.post(f"{URL}run-check", headers=superuser_token_headers)
    assert response.status_code == 200
    assert response.json()["message"] == "Alert check complete: 3 email(s) sent"
"""المسار الكامل بـ mock provider: من صورة لحد جدول، من غير مفتاح ومن غير شبكة."""

from tests.conftest import make_blank_image, make_image


def test_read_returns_table_with_agreement(post_image):
    response = post_image(make_image(), variant="agree")
    assert response.status_code == 200
    body = response.json()
    assert [row["name"] for row in body["medicines"]] == ["Augmentin", "Panadol", "Ventolin"]
    assert body["stats"] == {"providers_ok": 3, "providers_failed": 0}
    assert body["unclear"] == []
    assert body["prompt_version"] == "reader_v1"
    augmentin = body["medicines"][0]
    assert augmentin["validation"]["status"] == "in_db"
    assert augmentin["confidence"] in {"high", "medium"}


def test_disagreement_ends_in_unclear_not_a_silent_pick(post_image):
    response = post_image(make_image(), variant="split")
    assert response.status_code == 200
    body = response.json()
    panadol = next(row for row in body["medicines"] if row["name"] == "Panadol")
    assert panadol["frequency"] == ""  # مش بنختار قراءة لوحدنا
    assert panadol["confidence"] == "medium"
    unclear = {item["text"]: item for item in body["unclear"]}
    assert "Panadol: عدد المرات" in unclear
    assert unclear["Panadol: عدد المرات"]["readings"]["mock-c"] == "3 times daily"


def test_unreadable_image_goes_to_unclear_box_without_empty_table(post_image):
    response = post_image(make_image(), variant="unreadable")
    assert response.status_code == 200
    body = response.json()
    assert body["medicines"] == []
    assert body["unclear"]
    assert any("S?rdal" in item["text"] or "Dr." in item["text"] for item in body["unclear"])


def test_low_quality_image_is_rejected_before_any_api_call(post_image):
    response = post_image(make_blank_image(), variant="agree")
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "low_quality"
    assert detail["can_continue"] is True
    assert {warning["code"] for warning in detail["warnings"]} >= {"too_bright"}


def test_user_can_continue_with_a_low_quality_image(post_image):
    response = post_image(make_blank_image(), variant="agree", allow_low_quality="true")
    assert response.status_code == 200
    assert response.json()["quality"]["passed"] is False


def test_non_image_is_rejected(post_image):
    response = post_image(b"this is not an image", variant="agree")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "not_an_image"


def test_second_identical_upload_comes_from_cache(post_image):
    image = make_image()
    first = post_image(image, variant="agree")
    assert first.status_code == 200
    assert first.json()["cached"] is False
    second = post_image(image, variant="agree")
    assert second.status_code == 200
    assert second.json()["cached"] is True
    assert second.json()["medicines"] == first.json()["medicines"]


def test_correction_is_stored_with_a_diff(client):
    with client("agree") as api:
        read = api.post("/api/v1/read", files={"image": ("rx.png", make_image(), "image/png")})
        assert read.status_code == 200
        body = read.json()
        corrected = {
            "medicines": [
                {
                    "name": "Augmentin",
                    "strength": "1 gm",
                    "form": "Tab",
                    "dose": "1 tablet",
                    "frequency": "1-0-2",
                    "duration": "7 days",
                }
            ],
            "unclear": [],
            "notes": "after food",
        }
        response = api.post(
            "/api/v1/corrections",
            json={
                "image_id": body["image_id"],
                "corrected_result": corrected,
                "consent": "synthetic",
            },
        )
        assert response.status_code == 201
        record = response.json()
        assert record["id"].startswith("ex-")
        assert record["consent"] == "synthetic"
        assert any(
            item["field"] == "frequency" and item["to"] == "1-0-2" for item in record["diff"]
        )
        assert record["features"]["lines"] == 1

        stats = api.get("/api/v1/examples/stats")
        assert stats.status_code == 200
        assert stats.json()["count"] == 1
        assert stats.json()["last_corrected_at"]


def test_correction_for_unknown_image_is_404(client):
    with client("agree") as api:
        response = api.post(
            "/api/v1/corrections",
            json={
                "image_id": "nope",
                "corrected_result": {"medicines": [], "unclear": [], "notes": ""},
                "consent": "none",
            },
        )
        assert response.status_code == 404


def test_bad_consent_is_rejected(client):
    with client("agree") as api:
        response = api.post(
            "/api/v1/corrections",
            json={
                "image_id": "whatever",
                "corrected_result": {"medicines": [], "unclear": [], "notes": ""},
                "consent": "public-domain",
            },
        )
        assert response.status_code == 422


def test_health_reports_mock_mode_and_database(client):
    with client("agree") as api:
        response = api.get("/api/v1/health")
        assert response.status_code == 200
        body = response.json()
        assert body["mode"] == "mock"
        assert body["ok"] is True
        assert body["database"]["available"] is True
        assert body["database"]["products"] > 10
        assert len(body["providers"]) == 3


def test_no_provider_configured_returns_clear_503(client):
    with client("agree", mock_mode="off") as api:
        response = api.post(
            "/api/v1/read", files={"image": ("rx.png", make_image(), "image/png")}
        )
        assert response.status_code == 503
        assert response.json()["detail"]["code"] == "no_providers"

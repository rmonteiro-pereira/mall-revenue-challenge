from fastapi.testclient import TestClient

from shopping_ai.api.main import app


def test_health_metadata_prediction_and_agent() -> None:
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.headers["X-Request-ID"].startswith("req_")

        metadata = client.get("/metadata")
        assert metadata.status_code == 200
        assert metadata.json()["target"] == "sales_per_sqm"

        row = client.get("/metrics/history").json()[0]
        prediction = client.post(
            "/predictions",
            json={
                "store_id": row["store_id"],
                "month_number": row["month_number"],
                "rent_per_sqm": row["rent_per_sqm"],
                "visitor_flow_thousands": row["visitor_flow_thousands"],
                "event_name": row["event_name"],
            },
        )
        assert prediction.status_code == 200
        assert prediction.json()["model_version"]

        validation = client.get("/models/validation-predictions")
        assert validation.status_code == 200
        assert len(validation.json()) == 60
        assert {item["model"] for item in validation.json()} == {
            prediction.json()["evidence"][0]["model"]
        }

        explanation = client.post(
            "/explanations",
            json={
                "store_id": row["store_id"],
                "month_number": row["month_number"],
                "rent_per_sqm": row["rent_per_sqm"],
                "visitor_flow_thousands": row["visitor_flow_thousands"],
                "event_name": row["event_name"],
            },
        )
        assert explanation.status_code == 200
        assert explanation.json()["global_feature_importance"]

        agent = client.post("/agent/query", json={"query": "Qual é o MAE do modelo?"})
        assert agent.status_code == 200
        assert agent.json()["tool_calls"][0]["name"] == "get_model_performance"

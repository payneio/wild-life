"""Tests for the liveness/readiness health endpoint.

Not the medical `health` router — this is `/health`, the probe castle uses to
decide whether to route to the app. It touches the database on purpose, so the
tests pin both that it reports the database's state and that an unreachable
database reads as unhealthy rather than as a cheerful "ok".
"""

from unittest.mock import patch

from fastapi.testclient import TestClient


class TestHealth:
    def test_health_reports_the_database(
        self, client: TestClient, require_db: None
    ) -> None:
        """With a reachable database, healthy — and it says the database is why."""
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {
            "status": "ok",
            "database": "ok",
            "tokens": "ok",
        }

    def test_a_dead_database_reads_as_unhealthy(self, client: TestClient) -> None:
        """The whole point: a database outage must not report healthy.

        The probe is what stands between "the process is up" and "the app can
        serve a request"; if the session fails, the answer is 503, not 200.
        """
        with patch(
            "wild_life.main.AsyncSessionLocal", side_effect=RuntimeError("no db")
        ):
            response = client.get("/health")
        assert response.status_code == 503
        assert response.json()["status"] == "unhealthy"

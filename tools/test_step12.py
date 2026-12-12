"""Offline contract checks; no Docker, PostgreSQL, secrets or uploads needed."""
import unittest
from pathlib import Path
from tools.validate_docker_env import validate

ROOT = Path(__file__).resolve().parents[1]


class DeploymentContractTests(unittest.TestCase):
    def test_dockerfiles_and_scripts_exist(self):
        for name in (
            "infra/docker/backend.Dockerfile",
            "infra/docker/frontend.Dockerfile",
            "infra/docker/compose.full.yml",
            "frontend/next.config.ts",
            "database/migrations/env.py",
            "backend/alembic.ini",
        ):
            with self.subTest(file=name):
                self.assertTrue((ROOT / name).is_file(), name)

    def test_compose_service_deps_and_named_volumes(self):
        text = (ROOT / "infra/docker/compose.full.yml").read_text("utf-8")
        for expected in (
            "postgres:", "migrate:", "backend:", "frontend:",
            "service_healthy", "service_completed_successfully",
            "postgres_data:", "../../backend/uploads:/app/backend/uploads",
            "127.0.0.1:3000:3000", "127.0.0.1:8000:8000", "127.0.0.1:5433:5432",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

    def test_frontend_same_origin_proxy(self):
        config = (ROOT / "frontend/next.config.ts").read_text("utf-8")
        self.assertIn('source: "/api/v1/:path*"', config)
        self.assertIn("BACKEND_INTERNAL_URL", config)
        dockerfile = (ROOT / "infra/docker/frontend.Dockerfile").read_text("utf-8")
        self.assertIn("NEXT_PUBLIC_API_BASE_URL=/api/v1", dockerfile)

    def test_example_secrets_rejected_and_good_secret_accepted(self):
        example = {
            "POSTGRES_PASSWORD": "REPLACE_WITH_LONG_URL_SAFE_RANDOM_PASSWORD",
            "JWT_SECRET_KEY": "REPLACE_WITH_INDEPENDENT_RANDOM_JWT_SECRET_32_CHARS",
        }
        self.assertTrue(validate(example))
        good = {"POSTGRES_PASSWORD": "A" * 26, "JWT_SECRET_KEY": "b" * 48,
                "ENVIRONMENT": "development", "LLM_MODE": "fixture_test", "EMBEDDING_MODE": "fixture_test"}
        self.assertEqual(validate(good), [])
        good["ENVIRONMENT"] = "production"
        self.assertTrue(validate(good))


if __name__ == "__main__":
    unittest.main()

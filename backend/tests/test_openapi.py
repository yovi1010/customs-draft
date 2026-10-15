from docuai.api.app import create_app


def test_auth_routes_are_published() -> None:
    paths = create_app().openapi()["paths"]
    assert {"/api/auth/login", "/api/auth/logout", "/api/auth/me", "/api/health"} <= set(paths)

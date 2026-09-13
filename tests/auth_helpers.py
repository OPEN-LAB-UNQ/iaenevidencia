from __future__ import annotations

import base64


def authenticate_test_client(app, client) -> None:
    """Configura Basic Auth sin duplicar la clave privada en los tests."""
    auth_hook = next(
        hook
        for hook in app.before_request_funcs.get(None, [])
        if hook.__name__ == "require_site_access"
    )
    closure = dict(zip(auth_hook.__code__.co_freevars, auth_hook.__closure__ or ()))
    password = closure["SITE_ACCESS_PASSWORD"].cell_contents
    token = base64.b64encode(f"test:{password}".encode("utf-8")).decode("ascii")
    client.environ_base["HTTP_AUTHORIZATION"] = f"Basic {token}"

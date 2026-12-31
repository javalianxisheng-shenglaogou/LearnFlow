"""后端测试：注册、登录与当前用户。"""
from fastapi.testclient import TestClient

API = "/api/v1"


def _register(
    client: TestClient,
    username: str = "alice",
    email: str = "alice@example.com",
    password: str = "secret123",
):
    return client.post(
        f"{API}/auth/register",
        json={"username": username, "email": email, "password": password},
    )


def test_register_login_and_me(client: TestClient) -> None:
    resp = _register(client)
    assert resp.status_code == 201
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["username"] == "alice"
    assert body["user"]["email"] == "alice@example.com"
    assert "password" not in body["user"]

    # 重复用户名 / 邮箱
    assert _register(client).status_code == 409
    dup_email = _register(client, username="alice2", email="alice@example.com")
    assert dup_email.status_code == 409

    # 未携带 token
    assert client.get(f"{API}/auth/me").status_code == 401

    token = body["access_token"]
    me = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["username"] == "alice"

    # 用户名登录
    login_name = client.post(
        f"{API}/auth/login", json={"account": "alice", "password": "secret123"}
    )
    assert login_name.status_code == 200
    assert login_name.json()["access_token"]

    # 邮箱登录（大小写不敏感）
    login_email = client.post(
        f"{API}/auth/login", json={"account": "ALICE@example.com", "password": "secret123"}
    )
    assert login_email.status_code == 200

    # 密码错误
    wrong = client.post(
        f"{API}/auth/login", json={"account": "alice", "password": "wrong-pass"}
    )
    assert wrong.status_code == 401


def test_register_validation(client: TestClient) -> None:
    bad_name = _register(client, username="a", email="a@example.com")
    assert bad_name.status_code == 422

    bad_email = _register(client, username="bob", email="not-an-email")
    assert bad_email.status_code == 422

    short_password = _register(client, username="bob", email="bob@example.com", password="123")
    assert short_password.status_code == 422

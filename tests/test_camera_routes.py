import app as app_module

REMOTE = {"REMOTE_ADDR": "10.0.0.5"}


def test_stream_refuses_a_remote_non_admin(client):
    assert client.get("/camera/stream", environ_base=REMOTE).status_code == 403


def test_stream_caps_open_streams(client, monkeypatch):
    monkeypatch.setattr(app_module.camera, "status", lambda: {"enabled": True})
    monkeypatch.setattr(app_module.camera, "jpeg", lambda: b"x")
    opened = [client.get("/camera/stream", buffered=False) for _ in range(2)]
    try:
        assert [r.status_code for r in opened] == [200, 200]
        assert client.get("/camera/stream").status_code == 503
    finally:
        for r in opened:
            r.close()  # frees the slot
    assert client.get("/camera/stream", buffered=False).status_code == 200

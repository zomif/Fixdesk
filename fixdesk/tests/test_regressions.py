import io
import uuid

from docx import Document
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import Role, User

client = TestClient(app)


def register(name, role=None):
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    data = client.post("/api/auth/register", json={"name": name, "email": email, "password": "password1"}).json()
    if role:
        with SessionLocal() as db:
            db.get(User, data["user"]["id"]).role = role
            db.commit()
        data = client.post("/api/auth/login", json={"email": email, "password": "password1"}).json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]["id"]


def new_ticket(headers):
    return client.post("/api/tickets", headers=headers, json={
        "title": "headphones dont work", "description": "they stopped working yesterday", "device": "headphones"}).json()


def test_timestamps_are_marked_utc():
    # Naive timestamps made browsers show every date shifted by the viewer's UTC offset.
    headers, _ = register("Cust")
    ticket = new_ticket(headers)
    assert ticket["created_at"].endswith("Z") or ticket["created_at"].endswith("+00:00")
    assert ticket["updated_at"].endswith("Z") or ticket["updated_at"].endswith("+00:00")


def test_superadmin_can_export_any_ticket():
    customer, _ = register("Cust")
    superadmin, _ = register("Super", Role.superadmin)
    ticket = new_ticket(customer)
    res = client.get(f"/api/tickets/{ticket['id']}/document", headers=superadmin)
    assert res.status_code == 200
    text = "\n".join(p.text for p in Document(io.BytesIO(res.content)).paragraphs)
    assert "headphones dont work" in text and "Cust" in text


def test_customer_cannot_export_someone_elses_ticket():
    owner, _ = register("Owner")
    other, _ = register("Other")
    ticket = new_ticket(owner)
    assert client.get(f"/api/tickets/{ticket['id']}/document", headers=other).status_code == 404


def test_names_in_ticket_payload_after_claim():
    customer, _ = register("Cust Name")
    admin, _ = register("Tech Name", Role.admin)
    ticket = new_ticket(customer)
    claimed = client.post(f"/api/tickets/{ticket['id']}/claim", headers=admin).json()
    assert claimed["customer_name"] == "Cust Name"
    assert claimed["assigned_admin_name"] == "Tech Name"
    listing = client.get("/api/tickets", headers=admin).json()
    assert any(t["assigned_admin_name"] == "Tech Name" for t in listing)



def test_demote_admin_unassigns_active_requests():
    customer, _ = register("Cust")
    admin, admin_id = register("Tech", Role.admin)
    superadmin, _ = register("Boss", Role.superadmin)
    active, done = new_ticket(customer), new_ticket(customer)
    client.post(f"/api/tickets/{active['id']}/claim", headers=admin)
    client.post(f"/api/tickets/{done['id']}/claim", headers=admin)
    client.patch(f"/api/tickets/{done['id']}/status", headers=admin, json={"status": "resolved"})

    res = client.post(f"/api/admin/users/{admin_id}/demote", headers=superadmin)
    assert res.status_code == 200 and res.json()["role"] == "customer"
    after = client.get(f"/api/tickets/{active['id']}", headers=superadmin).json()
    assert after["status"] == "open" and after["assigned_admin_id"] is None
    kept = client.get(f"/api/tickets/{done['id']}", headers=superadmin).json()
    assert kept["status"] == "resolved" and kept["assigned_admin_id"] == admin_id
    # the old admin loses staff access immediately, with the same token
    assert client.get("/api/admin/users", headers=admin).status_code == 403


def test_demote_rules():
    admin, admin_id = register("Tech", Role.admin)
    superadmin, super_id = register("Boss", Role.superadmin)
    customer, customer_id = register("Cust")
    assert client.post(f"/api/admin/users/{admin_id}/demote", headers=admin).status_code == 403
    assert client.post(f"/api/admin/users/{super_id}/demote", headers=superadmin).status_code == 400
    assert client.post(f"/api/admin/users/{customer_id}/demote", headers=superadmin).status_code == 409


def test_home_page_assets_are_served():
    page = client.get("/")
    assert page.status_code == 200 and 'id="home"' in page.text and "Support" in page.text
    assert client.get("/static/building.jpg").status_code == 200
    assert client.get("/static/home.js").status_code == 200


def test_telegram_is_notified_on_new_request_and_customer_reply_only(monkeypatch):
    import app.routers.tickets as tickets_router
    sent = []
    monkeypatch.setattr(tickets_router, "notify_staff", lambda text: sent.append(text))
    customer, _ = register("Anna W")
    admin, _ = register("Tech", Role.admin)

    ticket = new_ticket(customer)
    assert len(sent) == 1 and "New request" in sent[0] and "headphones dont work" in sent[0] and "Anna W" in sent[0]

    client.post(f"/api/tickets/{ticket['id']}/messages", headers=customer, json={"body": "Any news?"})
    assert len(sent) == 2 and "Any news?" in sent[1]

    client.post(f"/api/tickets/{ticket['id']}/messages", headers=admin, json={"body": "Looking into it"})
    assert len(sent) == 2  # staff replies do not notify


def test_telegram_failure_never_breaks_a_request(monkeypatch):
    import app.telegram as tg
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:SECRET-TOKEN")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    def boom(*a, **k): raise OSError("network down https://api.telegram.org/bot123:SECRET-TOKEN/sendMessage")
    monkeypatch.setattr(tg.urllib.request, "urlopen", boom)
    customer, _ = register("Cust")
    assert client.post("/api/tickets", headers=customer, json={
        "title": "still works", "description": "telegram is down", "device": "pc"}).status_code == 201
    ok, detail = tg.send_telegram("hi")
    assert not ok and "SECRET-TOKEN" not in detail


def test_telegram_sends_expected_payload(monkeypatch):
    import json
    import app.telegram as tg
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    captured = {}
    class Resp:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False
    def fake(request, timeout):
        captured["url"], captured["body"] = request.full_url, json.loads(request.data)
        return Resp()
    monkeypatch.setattr(tg.urllib.request, "urlopen", fake)
    assert tg.notify_staff("hello") is True
    assert captured["url"] == "https://api.telegram.org/bot123:abc/sendMessage"
    assert captured["body"] == {"chat_id": "42", "text": "hello"}


def test_telegram_unconfigured_is_a_noop(monkeypatch):
    import app.telegram as tg
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    assert tg.notify_staff("x") is False

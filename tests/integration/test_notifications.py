import pytest

from app.extensions import db
from app.models import Notification
from app.services.notifications import notify, recent, unread_count


def _add(user_id, title="Hello", link=None, read=False):
    note = notify(user_id, title, "Something happened.", link)
    note.is_read = read
    db.session.commit()
    return note


@pytest.mark.parametrize("role", ["student", "employer", "admin"])
def test_every_role_can_open_its_notifications(client, login, make_user, role):
    user_id = make_user(f"{role}@example.com", role=role)
    _add(user_id, "Welcome aboard")
    login(f"{role}@example.com")
    response = client.get("/notifications/")

    assert response.status_code == 200 and b"Welcome aboard" in response.data


def test_only_own_notifications_are_listed(client, login, make_user):
    mine = make_user("me@example.com")
    other = make_user("other@example.com")
    _add(mine, "For me")
    _add(other, "For someone else")
    login("me@example.com")
    page = client.get("/notifications/").data

    assert b"For me" in page and b"For someone else" not in page


def test_unread_badge_in_the_workspace_header(client, login, make_user):
    user_id = make_user("badge@example.com")
    _add(user_id)
    _add(user_id)
    _add(user_id, read=True)
    login("badge@example.com")
    page = client.get("/student/dashboard").data.decode()

    assert unread_count(user_id) == 2
    assert (
        'Notifications\n            <span class="badge text-bg-primary ms-1">2</span>'
        in page
    )


def test_mark_one_read_and_follow_its_link(client, login, make_user):
    user_id = make_user("one@example.com")
    note = _add(user_id, link="/student/applications")
    login("one@example.com")
    response = client.post(f"/notifications/{note.id}/read")

    assert response.status_code == 302 and response.headers["Location"].endswith(
        "/student/applications"
    )
    assert db.session.get(Notification, note.id).is_read is True


def test_mark_all_read(client, login, make_user):
    user_id = make_user("all@example.com")
    for _ in range(3):
        _add(user_id)
    login("all@example.com")
    client.post("/notifications/read-all")

    assert unread_count(user_id) == 0


def test_nobody_can_read_someone_elses_notification(client, login, make_user):
    other = make_user("victim@example.com")
    note = _add(other)
    make_user("attacker@example.com")
    login("attacker@example.com")

    assert client.post(f"/notifications/{note.id}/read").status_code == 404
    assert db.session.get(Notification, note.id).is_read is False
    client.post("/notifications/read-all")
    assert db.session.get(Notification, note.id).is_read is False


def test_notification_text_is_escaped(client, login, make_user):
    user_id = make_user("xss@example.com")
    _add(user_id, "<script>alert(1)</script>")
    login("xss@example.com")

    assert b"<script>alert(1)</script>" not in client.get("/notifications/").data


def test_newest_notifications_come_first(make_user):
    user_id = make_user("order@example.com")
    for title in ("first", "second", "third"):
        _add(user_id, title)

    assert [n.title for n in recent(user_id)] == ["third", "second", "first"]


def test_anonymous_visitors_are_sent_to_login(client):
    assert client.get("/notifications/").status_code == 302
    assert client.post("/notifications/read-all").status_code == 302

from app.constants import ROLE_ADMIN, ROLE_EMPLOYER
from app.extensions import db
from app.models import Course, User


def test_admin_dashboard_employers_courses_and_reports(client, make_user, login, app):
    make_user(email="admin_phase11@example.com", role=ROLE_ADMIN)
    emp_id = make_user(email="unverified_emp@example.com", role=ROLE_EMPLOYER)
    with app.app_context():
        emp = db.session.get(User, emp_id)
        emp.is_verified = False
        db.session.commit()

    login("admin_phase11@example.com")

    dash = client.get("/admin/dashboard")
    assert dash.status_code == 200
    assert b"Verify Employers" in dash.data

    emp_list = client.get("/admin/employers")
    assert emp_list.status_code == 200
    assert b"unverified_emp@example.com" in emp_list.data

    verify_resp = client.post(f"/admin/employers/{emp_id}/verify", follow_redirects=True)
    assert verify_resp.status_code == 200
    assert b"Verified employer" in verify_resp.data

    with app.app_context():
        emp = db.session.get(User, emp_id)
        assert emp.is_verified is True

    course_resp = client.post(
        "/admin/courses",
        data={
            "title": "Admin Added Course",
            "provider": "edX",
            "category": "Data & AI",
            "url": "https://example.com/edx",
            "description": "Test course",
        },
        follow_redirects=True,
    )
    assert course_resp.status_code == 200
    assert b"Admin Added Course" in course_resp.data

    with app.app_context():
        c = db.session.query(Course).filter_by(title="Admin Added Course").one()
        cid = c.id

    toggle_resp = client.post(f"/admin/courses/{cid}/toggle", follow_redirects=True)
    assert toggle_resp.status_code == 200
    assert b"disabled" in toggle_resp.data

    rep = client.get("/admin/reports")
    assert rep.status_code == 200

    csv_resp = client.get("/admin/reports/export.csv")
    assert csv_resp.status_code == 200
    assert csv_resp.mimetype == "text/csv"
    assert b"unverified_emp@example.com" in csv_resp.data

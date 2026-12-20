from app.extensions import db
from app.models import Course, CourseEnrollment


def test_student_courses_enroll_and_progress(client, make_user, login, app):
    make_user(email="course_student@example.com")
    with app.app_context():
        c = Course(
            title="Python Fundamentals",
            provider="Coursera",
            url="https://example.com/python",
            description="Learn Python basics.",
            category="Software Engineering",
            is_active=True,
        )
        db.session.add(c)
        db.session.commit()
        cid = c.id

    login("course_student@example.com")

    resp = client.get("/student/courses")
    assert resp.status_code == 200
    assert b"Python Fundamentals" in resp.data

    enr_resp = client.post(f"/student/courses/{cid}/enroll", follow_redirects=True)
    assert enr_resp.status_code == 200
    assert b"Enrolled in course." in enr_resp.data

    prog_resp = client.post(
        f"/student/courses/{cid}/progress",
        data={"progress": "100"},
        follow_redirects=True,
    )
    assert prog_resp.status_code == 200
    assert b"Course marked as completed!" in prog_resp.data

    with app.app_context():
        enrollment = db.session.query(CourseEnrollment).filter_by(course_id=cid).one()
        assert enrollment.progress == 100
        assert enrollment.is_completed is True
        assert enrollment.completed_at is not None

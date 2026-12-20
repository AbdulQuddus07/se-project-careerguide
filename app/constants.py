ROLE_STUDENT = "student"
ROLE_EMPLOYER = "employer"
ROLE_ADMIN = "admin"

APPLICATION_PENDING = "pending"
APPLICATION_SHORTLISTED = "shortlisted"
APPLICATION_INTERVIEW = "interview"
APPLICATION_ACCEPTED = "accepted"
APPLICATION_REJECTED = "rejected"

JOB_TYPE_FULL_TIME = "full-time"
JOB_TYPE_PART_TIME = "part-time"
JOB_TYPE_CONTRACT = "contract"
JOB_TYPE_INTERNSHIP = "internship"

PROFICIENCY_LEVELS = {
    1: "Beginner",
    2: "Basic",
    3: "Intermediate",
    4: "Advanced",
    5: "Expert",
}

SKILL_TECHNICAL = "technical"
SKILL_SOFT = "soft"

# Jobs and internships (Phase 6)
KIND_JOBS = "jobs"
KIND_INTERNSHIPS = "internships"
LISTING_KINDS = (KIND_JOBS, KIND_INTERNSHIPS)
JOB_TYPES = ("full-time", "part-time", "contract")
EXPERIENCE_LEVELS = ("entry", "junior", "mid", "senior")
APPLICATION_STATUSES = ("pending", "shortlisted", "interview", "accepted", "rejected")

# Application review (Phase 7): which status an application may move to from each status.
STATUS_TRANSITIONS = {
    "pending": ("shortlisted", "rejected"),
    "shortlisted": ("interview", "rejected"),
    "interview": ("accepted", "rejected"),
    "accepted": (),  # final
    "rejected": (),  # final
}
STATUS_ACTION_LABELS = {
    "shortlisted": "Shortlist",
    "interview": "Invite to interview",
    "accepted": "Accept",
    "rejected": "Reject",
}

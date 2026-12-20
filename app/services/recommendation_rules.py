"""Editable rules used by the recommendation engine (data only, no logic).

Keeping these in one place makes the engine easy to explain: every number a student sees
can be traced back to the weights in the database and the rules below.
"""

# Career category -> degree keywords. A "strong" keyword scores 1.0, a "related" one 0.5.
DEGREE_RULES = {
    "Technology": {
        "strong": [
            "computer science",
            "software engineering",
            "software",
            "information technology",
            "computing",
        ],
        "related": [
            "engineering",
            "mathematics",
            "data science",
            "electrical",
            "electronics",
        ],
    },
    "Data": {
        "strong": [
            "data science",
            "data analytics",
            "statistics",
            "artificial intelligence",
            "computer science",
            "mathematics",
            "business analytics",
        ],
        "related": [
            "software engineering",
            "information technology",
            "engineering",
            "economics",
            "business",
        ],
    },
    "Security": {
        "strong": [
            "cyber security",
            "cybersecurity",
            "information security",
            "computer science",
            "information technology",
            "networking",
        ],
        "related": ["software engineering", "engineering", "telecommunications"],
    },
    "Infrastructure": {
        "strong": [
            "information technology",
            "computer science",
            "networking",
            "telecommunications",
            "computer engineering",
        ],
        "related": ["software engineering", "electrical", "electronics", "engineering"],
    },
    "Design": {
        "strong": [
            "design",
            "graphic",
            "human computer interaction",
            "multimedia",
            "fine arts",
            "architecture",
        ],
        "related": [
            "computer science",
            "software engineering",
            "media",
            "communication",
            "information technology",
        ],
    },
    "Business": {
        "strong": [
            "business",
            "management",
            "business analytics",
            "commerce",
            "finance",
            "accounting",
            "economics",
            "mba",
            "bba",
        ],
        "related": [
            "information technology",
            "computer science",
            "software engineering",
            "marketing",
        ],
    },
    "Marketing": {
        "strong": [
            "marketing",
            "mass communication",
            "media",
            "communication",
            "advertising",
            "business",
            "bba",
            "mba",
        ],
        "related": ["design", "management", "commerce", "english"],
    },
}

# Skill name -> the course category (see data/courses.json) that teaches it.
SKILL_COURSE_CATEGORY = {
    **dict.fromkeys(["Python", "Django", "Flask", "Pandas", "NumPy"], "Python"),
    **dict.fromkeys(["JavaScript", "TypeScript", "React", "Node.js"], "JavaScript"),
    **dict.fromkeys(["HTML", "CSS", "REST APIs", "PHP"], "Web Development"),
    **dict.fromkeys(
        [
            "SQL",
            "MySQL",
            "PostgreSQL",
            "Database Management",
            "Statistics",
            "Excel",
            "Power BI",
            "Tableau",
            "Power Query",
            "Data Visualization",
            "Analytics",
            "Google Analytics",
        ],
        "Data",
    ),
    **dict.fromkeys(["Machine Learning", "TensorFlow"], "Machine Learning"),
    **dict.fromkeys(
        [
            "Java",
            "C++",
            "Agile/Scrum",
            "Testing",
            "Kotlin",
            "Android Development",
            "Mobile Development",
        ],
        "Computer Science",
    ),
    **dict.fromkeys(["Git", "CI/CD"], "Version Control"),
    **dict.fromkeys(
        [
            "Docker",
            "Kubernetes",
            "AWS",
            "Azure",
            "Cloud Computing",
            "Linux",
            "Bash",
            "Shell Scripting",
        ],
        "Cloud",
    ),
    "Networking": "Networking",
    **dict.fromkeys(
        ["Cybersecurity", "Penetration Testing", "API Security"], "Cybersecurity"
    ),
    **dict.fromkeys(["UI/UX", "Figma"], "Design"),
    **dict.fromkeys(["SEO", "Digital Marketing"], "Marketing"),
}

# Fallback when a missing skill has no matching course: courses for the career's category.
CAREER_CATEGORY_COURSES = {
    "Technology": ["Computer Science", "Python"],
    "Data": ["Data", "Machine Learning"],
    "Security": ["Cybersecurity", "Networking"],
    "Infrastructure": ["Networking", "Cloud"],
    "Design": ["Design"],
    "Business": ["Data"],
    "Marketing": ["Marketing"],
}

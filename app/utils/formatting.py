"""Small helpers used by templates."""


def salary_range(minimum: int | None, maximum: int | None) -> str:
    """'PKR 80,000 to 120,000 per month', or a friendly fallback when nothing is set."""
    if minimum and maximum:
        return f"PKR {minimum:,} to {maximum:,} per month"
    if minimum:
        return f"From PKR {minimum:,} per month"
    if maximum:
        return f"Up to PKR {maximum:,} per month"
    return "Salary not stated"


def stipend_text(stipend: int | None) -> str:
    return f"PKR {stipend:,} per month" if stipend else "Unpaid or not stated"

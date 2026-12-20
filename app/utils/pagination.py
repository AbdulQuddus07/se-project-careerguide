def page_window(page: int, total_pages: int, radius: int = 2) -> range:
    """Return a short inclusive range of page numbers around the current page."""
    if total_pages < 0:
        raise ValueError("Total pages cannot be negative.")
    if radius < 0:
        raise ValueError("Page window radius cannot be negative.")
    if total_pages == 0:
        return range(0)
    if page < 1 or page > total_pages:
        raise ValueError("Current page must be within the available pages.")

    start = max(1, page - radius)
    stop = min(total_pages, page + radius) + 1
    return range(start, stop)

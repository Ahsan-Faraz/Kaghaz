"""Counting days, for notices and for the agent."""

from datetime import date, timedelta


def calculate_deadline(issue_date: date, days: int) -> date:
    """The last day of a period of ``days`` days that starts the day after ``issue_date``."""
    return issue_date + timedelta(days=days)


def days_left(deadline: date | None, *, today: date) -> int | None:
    """Days from today to the deadline: 0 on the last day, negative once it has passed."""
    return (deadline - today).days if deadline else None

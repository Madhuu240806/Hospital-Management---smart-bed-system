from datetime import timedelta, timezone

# The database stores UTC. Patients and staff see Indian Standard Time.
IST = timezone(timedelta(hours=5, minutes=30))


def format_ist(dt) -> str | None:
    """UTC datetime (as stored in the DB) -> '03:45 PM' in IST."""
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc).astimezone(IST).strftime("%I:%M %p")

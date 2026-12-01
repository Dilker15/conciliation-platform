import re
from pathlib import Path


def build_date_prefix(key: str) -> str:
    file_name = Path(key).name

    match = re.search(r"(\d{4})-(\d{2})-(\d{2})", file_name)

    if not match:
        raise ValueError(
            f"Could not extract date from file name: {file_name}"
        )

    year, month, day = match.groups()

    return f"year={year}/month={month}/day={day}/"
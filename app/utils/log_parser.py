"""
utils/log_parser.py — Regex-based log line parser.

Expected log format:
    YYYY-MM-DD HH:MM:SS LEVEL ServiceName Message text here

Example:
    2026-02-20 14:23:10 ERROR PaymentService Database connection timeout
"""

import re
import hashlib
from datetime import datetime
from dataclasses import dataclass
from typing import Optional


# Regex pattern — anchored to expected format
# Groups: (timestamp)(level)(service)(message)
LOG_PATTERN = re.compile(
    r"^(\d{4}-\d{2}-\d{2}\s\d{2}:\d{2}:\d{2})"   # timestamp
    r"\s+(INFO|ERROR|WARNING|DEBUG|CRITICAL)"         # log level
    r"\s+(\S+)"                                       # service name (no spaces)
    r"\s+(.+)$"                                       # message (rest of line)
)

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class ParsedLogLine:
    """Holds a successfully parsed log line."""
    timestamp: datetime
    level: str
    service: str
    message: str
    hash: str


def parse_log_line(line: str) -> Optional[ParsedLogLine]:
    """
    Parse a single log line into structured fields.
    Returns None if the line doesn't match expected format.
    """
    line = line.strip()

    # Skip blank lines and comment lines
    if not line or line.startswith("#"):
        return None

    match = LOG_PATTERN.match(line)
    if not match:
        return None

    timestamp_str, level, service, message = match.groups()

    try:
        timestamp = datetime.strptime(timestamp_str, TIMESTAMP_FORMAT)
    except ValueError:
        return None  # malformed timestamp

    # Generate SHA256 hash for deduplication
    raw = f"{timestamp_str}|{level}|{service}|{message}"
    content_hash = hashlib.sha256(raw.encode()).hexdigest()

    return ParsedLogLine(
        timestamp=timestamp,
        level=level.upper(),
        service=service,
        message=message,
        hash=content_hash,
    )


def parse_log_file(content: str) -> tuple[list[ParsedLogLine], int, int]:
    """
    Parse all lines in a log file content string.

    Returns:
        (parsed_lines, total_lines, error_count)
    """
    lines = content.splitlines()
    parsed: list[ParsedLogLine] = []
    error_count = 0

    for line in lines:
        result = parse_log_line(line)
        if result:
            parsed.append(result)
        elif line.strip() and not line.strip().startswith("#"):
            # Non-empty line that failed parsing counts as error
            error_count += 1

    return parsed, len(lines), error_count

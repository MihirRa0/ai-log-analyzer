"""
tests/test_parser.py — Unit tests for the log parser utility.
Run with: pytest tests/test_parser.py -v
"""

import pytest
from datetime import datetime
from app.utils.log_parser import parse_log_line, parse_log_file


class TestParseLogLine:
    def test_valid_error_line(self):
        line = "2026-04-01 08:01:30 ERROR PaymentService Database connection timeout"
        result = parse_log_line(line)
        assert result is not None
        assert result.level == "ERROR"
        assert result.service == "PaymentService"
        assert result.message == "Database connection timeout"
        assert isinstance(result.timestamp, datetime)

    def test_valid_info_line(self):
        line = "2026-04-01 08:00:01 INFO AuthService User login successful: user_id=1042"
        result = parse_log_line(line)
        assert result is not None
        assert result.level == "INFO"
        assert result.service == "AuthService"

    def test_valid_warning_line(self):
        line = "2026-04-01 09:00:15 WARNING AuthService Unusual login pattern detected"
        result = parse_log_line(line)
        assert result is not None
        assert result.level == "WARNING"

    def test_invalid_format_returns_none(self):
        assert parse_log_line("this is not a log line") is None
        assert parse_log_line("") is None
        assert parse_log_line("   ") is None

    def test_blank_line_returns_none(self):
        assert parse_log_line("") is None
        assert parse_log_line("\n") is None

    def test_comment_line_returns_none(self):
        assert parse_log_line("# This is a comment") is None

    def test_hash_is_consistent(self):
        line = "2026-04-01 08:01:30 ERROR PaymentService Timeout"
        r1 = parse_log_line(line)
        r2 = parse_log_line(line)
        assert r1.hash == r2.hash  # same input → same hash

    def test_different_messages_different_hash(self):
        r1 = parse_log_line("2026-04-01 08:01:30 ERROR SvcA Message one")
        r2 = parse_log_line("2026-04-01 08:01:30 ERROR SvcA Message two")
        assert r1.hash != r2.hash

    def test_partial_line_missing_message(self):
        line = "2026-04-01 08:01:30 ERROR PaymentService"
        result = parse_log_line(line)
        assert result is None  # no message → no match


class TestParseLogFile:
    def test_basic_file(self):
        content = """2026-04-01 08:00:01 INFO AuthService Login ok
2026-04-01 08:00:15 ERROR PaymentService DB timeout
invalid line here
"""
        parsed, total, errors = parse_log_file(content)
        assert len(parsed) == 2
        assert errors == 1  # the invalid line

    def test_empty_file(self):
        parsed, total, errors = parse_log_file("")
        assert len(parsed) == 0
        assert errors == 0

    def test_all_comments(self):
        content = "# comment 1\n# comment 2\n"
        parsed, total, errors = parse_log_file(content)
        assert len(parsed) == 0
        assert errors == 0  # comments don't count as errors

    def test_mixed_levels(self):
        content = """2026-04-01 08:00:01 INFO Svc1 info msg
2026-04-01 08:00:02 WARNING Svc1 warn msg
2026-04-01 08:00:03 ERROR Svc1 error msg
2026-04-01 08:00:04 DEBUG Svc1 debug msg
2026-04-01 08:00:05 CRITICAL Svc1 critical msg
"""
        parsed, total, errors = parse_log_file(content)
        assert len(parsed) == 5
        levels = {p.level for p in parsed}
        assert levels == {"INFO", "WARNING", "ERROR", "DEBUG", "CRITICAL"}

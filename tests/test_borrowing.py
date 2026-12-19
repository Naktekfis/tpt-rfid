from datetime import datetime, timedelta

import pytest

from utils.models import Transaction, db


def test_borrow_and_return(database, student, tool):
    database.borrow_tool_atomic(student["student_id"], tool["tool_id"])
    assert database.get_all_tools_with_borrowers()[0]["status"] == "borrowed"

    database.return_tool_atomic(student["student_id"], tool["tool_id"])
    assert database.get_all_tools_with_borrowers()[0]["status"] == "available"


def test_double_borrow_rejected(database, student, tool):
    database.borrow_tool_atomic(student["student_id"], tool["tool_id"])
    with pytest.raises(ValueError):
        database.borrow_tool_atomic(student["student_id"], tool["tool_id"])


def test_return_without_borrow_rejected(database, student, tool):
    with pytest.raises(ValueError):
        database.return_tool_atomic(student["student_id"], tool["tool_id"])


def test_borrow_unknown_ids(database):
    with pytest.raises(ValueError):
        database.borrow_tool_atomic(999, 999)


def test_return_by_other_student_explains_why(database, student, tool):
    other = database.create_student(
        {
            "name": "Ani",
            "nim": "87654321",
            "email": "ani@example.com",
            "phone": "08111111111",
            "rfid_uid": "STU-002",
        }
    )
    database.borrow_tool_atomic(student["student_id"], tool["tool_id"])
    with pytest.raises(ValueError, match="mahasiswa lain"):
        database.return_tool_atomic(other["student_id"], tool["tool_id"])


def test_history_filter_dates_are_wib(database, student, tool):
    database.borrow_tool_atomic(student["student_id"], tool["tool_id"])
    day = datetime(2026, 12, 10)
    # 06:00 WIB on 10 Dec is 23:00 UTC on 9 Dec.
    Transaction.query.update({"borrow_time": datetime(2026, 12, 9, 23, 0)})
    db.session.commit()

    def count(d):
        return len(database.get_transactions_filtered(d, d + timedelta(hours=23, minutes=59, seconds=59)))

    assert count(day) == 1
    assert count(day - timedelta(days=1)) == 0

import smtplib
from datetime import datetime, timedelta

import flask_mail
import pytest

import app as app_module
from utils.loan_reminders import DUE, OVERDUE, LoanReminder, send_due_reminders
from utils.models import Student, Transaction, db

T0 = datetime(2026, 10, 1, 3, 0)  # borrow time (UTC)
DUE_AT = T0 + timedelta(days=2)


class FakeMail:
    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail

    def __call__(self, recipient, subject, body, handover=lambda: None):
        if self.fail:
            raise OSError("smtp down")
        handover()  # connected: the message goes to the server next
        self.sent.append((recipient, subject, body))


@pytest.fixture()
def borrow(student, tool):
    txn = Transaction(
        student_id=int(student["student_id"]),
        student_name=student["name"],
        tool_id=int(tool["tool_id"]),
        tool_name=tool["name"],
        borrow_time=T0,
        due_at=DUE_AT,
        status="borrowed",
    )
    db.session.add(txn)
    db.session.commit()
    return txn


def kinds():
    return sorted(r.kind for r in LoanReminder.query.all())


def test_nothing_before_due(borrow):
    mail = FakeMail()
    assert send_due_reminders(mail, now=DUE_AT - timedelta(minutes=1)) == 0
    assert mail.sent == []


def test_due_then_overdue_each_once(borrow):
    mail = FakeMail()
    assert send_due_reminders(mail, now=DUE_AT + timedelta(minutes=5)) == 1
    assert send_due_reminders(mail, now=DUE_AT + timedelta(hours=5)) == 0
    recipient, subject, body = mail.sent[0]
    assert recipient == "budi@example.com"
    assert "Batas waktu" in subject
    assert "Obeng" in body and "03-10-2026 pukul 10:00 WIB" in body

    assert send_due_reminders(mail, now=DUE_AT + timedelta(days=2, minutes=1)) == 1
    assert send_due_reminders(mail, now=DUE_AT + timedelta(days=5)) == 0
    assert "terlambat 2 hari" in mail.sent[1][2]
    assert len(mail.sent) == 2
    assert kinds() == [DUE, OVERDUE]


def test_first_seen_long_overdue_sends_only_overdue(borrow):
    mail = FakeMail()
    assert send_due_reminders(mail, now=DUE_AT + timedelta(days=9)) == 1
    assert send_due_reminders(mail, now=DUE_AT + timedelta(days=10)) == 0
    assert kinds() == [OVERDUE]


def test_returned_borrow_gets_nothing(borrow):
    borrow.status = "returned"
    borrow.return_time = DUE_AT
    db.session.commit()
    mail = FakeMail()
    assert send_due_reminders(mail, now=DUE_AT + timedelta(days=3)) == 0


def test_failed_send_is_retried_later(borrow):
    assert send_due_reminders(FakeMail(fail=True), now=DUE_AT + timedelta(hours=1)) == 0
    assert kinds() == []
    mail = FakeMail()
    assert send_due_reminders(mail, now=DUE_AT + timedelta(hours=2)) == 1
    assert kinds() == [DUE]


def test_row_without_due_at_uses_loan_days(borrow):
    borrow.due_at = None  # old rows: borrow_time + LOAN_DAYS (1)
    db.session.commit()
    mail = FakeMail()
    assert send_due_reminders(mail, now=T0 + timedelta(hours=12)) == 0
    assert send_due_reminders(mail, now=T0 + timedelta(days=1, minutes=1)) == 1


def test_sent_and_failed_reminders_are_logged_once(borrow, admin_client):
    from tests.conftest import TEST_PIN

    for hours in (1, 2):  # an outage retried every check leaves one failure row
        send_due_reminders(FakeMail(fail=True), now=DUE_AT + timedelta(hours=hours))
    send_due_reminders(FakeMail(), now=DUE_AT + timedelta(hours=3))

    assert admin_client.get("/api/admin/emails").status_code == 401
    admin_client.post("/api/admin/login", json={"pin": TEST_PIN})
    emails = admin_client.get("/api/admin/emails").get_json()["emails"]
    assert [(m["kind"], m["success"]) for m in emails] == [(DUE, True), (DUE, False)]
    assert emails[0]["recipient"] == "budi@example.com"
    assert emails[0]["tool_name"] == "Obeng"
    assert emails[1]["error"] == "OSError: smtp down"


def test_manual_warning_email_is_logged(admin_client, monkeypatch):
    import app as app_module
    from tests.conftest import TEST_PIN

    sent = []
    monkeypatch.setattr(app_module.mail, "send", sent.append)
    admin_client.post("/api/admin/login", json={"pin": TEST_PIN})
    resp = admin_client.post(
        "/api/admin/send_warning_email",
        json={
            "student_name": "Budi",
            "student_email": "budi@example.com",
            "tool_name": "Obeng",
            "borrow_date": "2026-10-01T10:00:00",
        },
    )
    assert resp.status_code == 200 and len(sent) == 1
    emails = admin_client.get("/api/admin/emails").get_json()["emails"]
    assert [(m["kind"], m["success"], m["student_name"]) for m in emails] == [
        ("manual", True, "Budi")
    ]


def second_borrow(first):
    """Another open loan by another student, after `first` in send order."""
    other = Student(
        nim="13300002",
        name="Sari",
        email="sari@example.com",
        phone="",
    )
    db.session.add(other)
    db.session.commit()
    txn = Transaction(
        student_id=other.id,
        student_name=other.name,
        tool_id=first.tool_id,
        tool_name=first.tool_name,
        borrow_time=T0,
        due_at=DUE_AT,
        status="borrowed",
    )
    db.session.add(txn)
    db.session.commit()
    return txn


def test_refused_recipient_does_not_block_the_others(borrow):
    second_borrow(borrow)
    mail = FakeMail()

    def send(recipient, subject, body, handover):
        if recipient == "budi@example.com":
            raise smtplib.SMTPRecipientsRefused({recipient: (550, b"no such user")})
        mail(recipient, subject, body, handover)

    assert send_due_reminders(send, now=DUE_AT + timedelta(hours=1)) == 1
    assert send_due_reminders(send, now=DUE_AT + timedelta(hours=2)) == 0
    assert [m[0] for m in mail.sent] == ["sari@example.com"]


@pytest.mark.parametrize(
    "error",
    [
        OSError("network down"),
        smtplib.SMTPAuthenticationError(535, b"bad credentials"),
        smtplib.SMTPRecipientsRefused({"budi@example.com": (421, b"closing")}),
    ],
)
def test_shared_mail_failure_stops_the_round(borrow, error):
    second_borrow(borrow)
    tried = []

    def send(recipient, subject, body, handover):
        tried.append(recipient)
        raise error

    assert send_due_reminders(send, now=DUE_AT + timedelta(hours=1)) == 0
    assert tried == ["budi@example.com"]
    assert kinds() == []


def test_borrow_returned_while_queued_gets_nothing(borrow):
    other = second_borrow(borrow)
    mail = FakeMail()

    def send(recipient, subject, body, handover):
        mail(recipient, subject, body, handover)
        other.status = "returned"  # the rack closes it while we are still sending
        other.return_time = DUE_AT
        db.session.commit()

    assert send_due_reminders(send, now=DUE_AT + timedelta(hours=1)) == 1
    assert [m[0] for m in mail.sent] == ["budi@example.com"]
    assert [r.transaction_id for r in LoanReminder.query.all()] == [borrow.id]


def killed(after_handover):
    def send(recipient, subject, body, handover=lambda: None):
        if after_handover:
            handover()
        raise SystemExit("worker killed")

    return send


def run_killed(after_handover):
    with pytest.raises(SystemExit):
        send_due_reminders(killed(after_handover), now=DUE_AT + timedelta(hours=1))
    db.session.remove()


def test_killed_before_handover_is_sent_once_later(borrow):
    run_killed(after_handover=False)
    mail = FakeMail()
    assert send_due_reminders(mail, now=DUE_AT + timedelta(hours=2)) == 1
    assert send_due_reminders(mail, now=DUE_AT + timedelta(hours=3)) == 0
    assert len(mail.sent) == 1 and kinds() == [DUE]


def test_killed_after_handover_is_never_sent_again(borrow):
    run_killed(after_handover=True)
    mail = FakeMail()
    assert send_due_reminders(mail, now=DUE_AT + timedelta(hours=2)) == 0
    assert mail.sent == []


def test_old_row_without_sent_at_is_never_sent_again(borrow):
    db.session.add(LoanReminder(transaction_id=borrow.id, kind=DUE))
    db.session.commit()
    mail = FakeMail()
    assert send_due_reminders(mail, now=DUE_AT + timedelta(hours=1)) == 0
    assert mail.sent == []


def test_second_sender_that_takes_over_sends_alone(borrow):
    first, second = FakeMail(), FakeMail()

    def slow(recipient, subject, body, handover):
        # While this one is still connecting, another process runs a full check.
        assert send_due_reminders(second, now=DUE_AT + timedelta(hours=1)) == 1
        first(recipient, subject, body, handover)

    assert send_due_reminders(slow, now=DUE_AT + timedelta(hours=1)) == 0
    assert first.sent == [] and len(second.sent) == 1 and kinds() == [DUE]


def test_app_hands_over_after_the_server_connection(monkeypatch, app):
    steps = []

    class Connection:
        def __enter__(self):
            steps.append("connect")
            return self

        def __exit__(self, *exc):
            return False

        def send(self, message):
            steps.append("send")

    monkeypatch.setattr(app_module.mail, "connect", Connection)
    app_module.send_reminder_mail("a@example.com", "s", "b", lambda: steps.append("handover"))
    assert steps == ["connect", "handover", "send"]


@pytest.mark.parametrize(
    "error, retried",
    [
        (smtplib.SMTPDataError(451, b"try again"), True),
        (smtplib.SMTPServerDisconnected("no reply"), False),
        (TimeoutError("no reply"), False),
    ],
)
def test_failure_after_handover_retries_only_a_clear_refusal(borrow, error, retried):
    def send(recipient, subject, body, handover):
        handover()
        raise error

    assert send_due_reminders(send, now=DUE_AT + timedelta(hours=1)) == 0
    mail = FakeMail()
    assert send_due_reminders(mail, now=DUE_AT + timedelta(hours=2)) == int(retried)


def test_421_hidden_by_a_failing_quit_is_sent_on_the_next_round(borrow, monkeypatch):
    """smtplib closes the connection on a 421, so Flask-Mail's quit fails too."""

    class Host:
        refuse = True
        sent = []

        def sendmail(self, sender, recipients, *args):
            if self.refuse:
                raise smtplib.SMTPRecipientsRefused({recipients[0]: (421, b"closing")})
            self.sent.append(recipients)

        def quit(self):
            if self.refuse:
                raise smtplib.SMTPServerDisconnected("please run connect() first")

    monkeypatch.setattr(app_module.mail, "suppress", False)
    monkeypatch.setattr(flask_mail.Connection, "configure_host", lambda self: Host())
    monkeypatch.setitem(app_module.app.config, "MAIL_USERNAME", "lab@example.com")
    send = app_module.send_reminder_mail
    with app_module.app.app_context():
        assert send_due_reminders(send, now=DUE_AT + timedelta(hours=1)) == 0
        Host.refuse = False
        assert send_due_reminders(send, now=DUE_AT + timedelta(hours=2)) == 1
        assert send_due_reminders(send, now=DUE_AT + timedelta(hours=3)) == 0
    assert Host.sent == [["budi@example.com"]]


def test_a_reused_claim_id_does_not_swap_two_reminders(borrow):
    """A waits with the claim of loan 1; B drops it (550) and gets the same id
    for loan 2. A may not take that one."""
    second_borrow(borrow)
    sent, outcome, waiting = [], [], []

    def b(recipient, subject, body, handover):
        if recipient == "budi@example.com":
            handover()
            raise smtplib.SMTPRecipientsRefused({recipient: (550, b"no such user")})
        try:
            waiting[0]()
            sent.append("budi@example.com")
        except Exception as exc:
            outcome.append(exc)
        handover()
        sent.append(recipient)

    def a(recipient, subject, body, handover):
        waiting.append(handover)
        send_due_reminders(b, now=DUE_AT + timedelta(hours=1))
        if outcome:
            raise outcome[0]

    send_due_reminders(a, now=DUE_AT + timedelta(hours=1))
    mail = FakeMail()
    send_due_reminders(mail, now=DUE_AT + timedelta(hours=2))
    sent += [m[0] for m in mail.sent]
    assert sorted(sent) == ["budi@example.com", "sari@example.com"]

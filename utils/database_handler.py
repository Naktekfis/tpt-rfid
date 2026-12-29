"""
Database handler for RFID Workshop Tool Monitoring System
Handles all database operations using SQLAlchemy
"""

import logging
import sqlite3
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from flask import current_app
from sqlalchemy import event, func
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import defer, joinedload

from .models import (
    db,
    Student,
    StudentNFCCard,
    Tool,
    ToolType,
    Transaction,
    AlarmEvent,
    BorrowerProfile,
    DeletedStudent,
    FaceEmbedding,
    FeatureFeedback,
    NFCCardProfile,
    PhoneCredential,
)
from .helpers import WIB_OFFSET, utc_to_wib

logger = logging.getLogger(__name__)


@event.listens_for(Engine, "connect")
def _set_sqlite_pragmas(dbapi_conn, connection_record):
    """Apply SQLite pragmas on every new connection (no-op for other DBs)."""
    if not isinstance(dbapi_conn, sqlite3.Connection):
        return
    cursor = dbapi_conn.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


class DatabaseHandler:
    """Handler for database operations via SQLAlchemy"""

    def __init__(self, app=None):
        """Initialize database handler, optionally with a Flask app"""
        if app is not None:
            self.init_app(app)

    def init_app(self, app):
        """Initialize with Flask app (for factory pattern support)"""
        db.init_app(app)
        with app.app_context():
            db.create_all()
        logger.info("Database handler initialized")

    def create_tables(self, app):
        """Create all tables (also called on startup by init_app)"""
        with app.app_context():
            db.create_all()
        logger.info("Database tables created")

    # ==================== Student Operations ====================

    @staticmethod
    def _active_students(query):
        """Hide soft-deleted students from a query on Student."""
        return query.filter(
            ~db.session.query(DeletedStudent.student_id)
            .filter(DeletedStudent.student_id == Student.id)
            .exists()
        )

    @staticmethod
    def _active_tools(query):
        """Hide soft-deleted tool units from a query on Tool."""
        return query.filter(Tool.status != "deleted")

    def delete_student(self, student_id: int) -> str:
        """Soft delete: 'ok', 'missing' (unknown or already deleted) or 'active'
        (open borrow). Transactions and the name/NIM stay for history."""
        try:
            student = db.session.get(Student, int(student_id))
            if student is None or db.session.get(DeletedStudent, student.id):
                return "missing"
            if Transaction.query.filter_by(
                student_id=student.id, status="borrowed"
            ).first():
                return "active"
            db.session.add(DeletedStudent(student_id=student.id))
            card = StudentNFCCard.query.filter_by(student_id=student.id).first()
            if card is not None:
                NFCCardProfile.query.filter_by(uid=card.uid).delete()
                db.session.delete(card)
            FaceEmbedding.query.filter_by(student_id=student.id).delete()
            student.rfid_uid = None
            student.photo_data = None
            student.photo_mimetype = None
            db.session.commit()
            logger.info(f"Deleted student {student_id}")
            return "ok"
        except Exception:
            db.session.rollback()
            raise

    def create_student(self, data: Dict, commit: bool = True) -> Dict:
        """
        Create a new student in the database

        Args:
            data (dict): Student data including name, nim, email, phone, rfid_uid
            commit (bool): False leaves the commit to the caller

        Returns:
            dict: Created student data with ID
        """
        try:
            student = Student.query.filter_by(nim=data["nim"]).first()
            marker = db.session.get(DeletedStudent, student.id) if student else None
            if marker is not None:
                # Re-registration of a deleted student: restore the record.
                db.session.delete(marker)
                student.name = data["name"]
                student.email = data["email"]
                student.phone = data["phone"]
                student.rfid_uid = data.get("rfid_uid")
            else:
                student = Student(
                    name=data["name"],
                    nim=data["nim"],
                    email=data["email"],
                    phone=data["phone"],
                    rfid_uid=data.get("rfid_uid"),
                )
                db.session.add(student)
            db.session.flush()
            if data.get("nfc_uid"):
                db.session.add(
                    StudentNFCCard(student_id=student.id, uid=data["nfc_uid"])
                )
            if data.get("profile"):
                db.session.add(
                    BorrowerProfile(student_id=student.id, **data["profile"])
                )
            if commit:
                db.session.commit()
            else:
                db.session.flush()

            result = student.to_dict()
            logger.info(
                f"Created student: {student.name[:3]}*** (NIM: ***{student.nim[-4:]})"
            )
            return result

        except Exception as e:
            db.session.rollback()
            logger.error("Error creating student (%s)", type(e).__name__)
            raise

    @staticmethod
    def next_non_student_id() -> str:
        """Next synthetic id for a non-student ("NM0001"); never starts with 133,
        so the Daftar NIM and angkatan code skip it. Counts deleted ones too."""
        ids = [
            n for (n,) in db.session.query(Student.nim).filter(Student.nim.like("NM%"))
        ]
        last = max((int(n[2:]) for n in ids if n[2:].isdigit()), default=0)
        return "NM{:04d}".format(last + 1)

    def get_student_by_nfc(self, uid):
        student = (
            self._active_students(
                Student.query.join(
                    StudentNFCCard, Student.id == StudentNFCCard.student_id
                )
            )
            .filter(StudentNFCCard.uid == uid)
            .first()
        )
        return student.to_dict() if student else None

    def bind_student_nfc(self, student_id, uid, policy=None):
        """Bind an unbound account, preserving all legacy student-card fields."""
        from sqlalchemy.exc import IntegrityError

        student = db.session.get(Student, int(student_id))
        if student is None or db.session.get(DeletedStudent, student.id):
            raise ValueError("Mahasiswa tidak ditemukan")
        if policy is not None:
            error = policy.check_student(uid, student.nim)
            if error:
                raise ValueError(error)
        if StudentNFCCard.query.filter_by(student_id=student.id).first():
            raise ValueError(
                "Mahasiswa sudah memiliki KTM terdaftar; penggantian perlu prosedur terpisah"
            )
        db.session.add(StudentNFCCard(student_id=student.id, uid=uid))
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            raise ValueError("KTM sudah terdaftar") from None

    def get_nfc_profile(self, uid):
        """None (no row: bound before profiles existed), else {"complete",
        "chip": (atqa, sak, ats)}."""
        row = NFCCardProfile.query.filter_by(uid=uid).first()
        if row is None:
            return None
        return {
            "complete": row.completed_at is not None,
            "chip": (row.atqa, row.sak, row.ats),
        }

    def save_nfc_profile(self, uid, chip=None, source=None, commit=True):
        """Store a card's (atqa, sak, ats) as complete, or pending if chip is
        None. A new row gets `source` ("legacy" if none); a row keeps its own."""
        row = NFCCardProfile.query.filter_by(uid=uid).first()
        if row is None:
            row = NFCCardProfile(uid=uid, source=source or "legacy")
            db.session.add(row)
        elif source:
            row.source = source
        row.atqa, row.sak, row.ats = chip or (None, None, None)
        row.completed_at = datetime.utcnow() if chip else None
        if commit:
            db.session.commit()

    def reset_nfc_profile(self, student_id):
        """Back to pending so the next station tap re-learns the chip; False if
        the student has no card."""
        card = StudentNFCCard.query.filter_by(student_id=int(student_id)).first()
        if card is None:
            return False
        self.save_nfc_profile(card.uid)
        return True

    def release_student_nfc(self, student_id):
        """Lepas kartu: drop the binding and the chip fingerprint; False if the
        student has no card."""
        card = StudentNFCCard.query.filter_by(student_id=int(student_id)).first()
        if card is None:
            return False
        NFCCardProfile.query.filter_by(uid=card.uid).delete()
        db.session.delete(card)
        db.session.commit()
        return True

    def get_student_by_uid(self, rfid_uid: str) -> Optional[Dict]:
        """
        Get student by RFID UID

        Args:
            rfid_uid (str): RFID card UID

        Returns:
            dict or None: Student data if found, None otherwise
        """
        try:
            student = self._active_students(
                Student.query.filter_by(rfid_uid=rfid_uid)
            ).first()

            if student:
                return student.to_dict()

            return None

        except Exception:
            logger.exception("Error getting student by UID")
            raise

    def get_student_by_nim(self, nim: str, include_deleted: bool = False):
        """
        Get student by NIM (for validation during registration)

        Args:
            nim (str): Student NIM
            include_deleted (bool): also return soft-deleted students

        Returns:
            dict or None: Student data if found, None otherwise
        """
        try:
            query = Student.query.filter_by(nim=nim)
            if not include_deleted:
                query = self._active_students(query)
            student = query.first()

            if student:
                return student.to_dict()

            return None

        except Exception:
            logger.exception("Error getting student by NIM")
            raise

    def get_student_by_id(self, student_id: str) -> Optional[Dict]:
        """
        Get student by ID

        Args:
            student_id (str): Student ID

        Returns:
            dict or None: Student data if found, None otherwise
        """
        try:
            student = db.session.get(Student, int(student_id))
            if student and db.session.get(DeletedStudent, student.id) is None:
                return student.to_dict()
            return None
        except Exception:
            logger.exception("Error getting student by ID")
            raise

    def update_student_photo(
        self, student_id: str, photo_data: bytes, mimetype: str, commit: bool = True
    ):
        """
        Update a student's photo (stored as binary in database)

        Args:
            student_id (str): Student ID
            photo_data (bytes): Binary photo data
            mimetype (str): MIME type of the photo (e.g. 'image/jpeg')
        """
        try:
            student = db.session.get(Student, int(student_id))
            if student:
                student.photo_data = photo_data
                student.photo_mimetype = mimetype
                if commit:
                    db.session.commit()
                logger.info(f"Updated photo for student {student_id}")
            else:
                raise ValueError(f"Student {student_id} not found")
        except Exception:
            db.session.rollback()
            logger.exception("Error updating student photo")
            raise

    def get_student_photo(self, student_id: str) -> Optional[tuple]:
        """
        Get student photo binary data

        Args:
            student_id (str): Student ID

        Returns:
            tuple or None: (photo_data, mimetype) if found, None otherwise
        """
        try:
            student = db.session.get(Student, int(student_id))
            if student and student.photo_data:
                return (student.photo_data, student.photo_mimetype)
            return None
        except Exception:
            logger.exception("Error getting student photo")
            raise

    # ==================== Face Data ====================

    def add_face_embeddings(
        self,
        student_id: int,
        engine: str,
        vectors: List[bytes],
        replace: bool = False,
    ) -> int:
        """Store float32 embedding bytes; replace=True drops this student's
        embeddings of the same engine first. Returns how many were stored."""
        try:
            if db.session.get(Student, int(student_id)) is None:
                raise ValueError(f"Student {student_id} not found")
            if replace:
                FaceEmbedding.query.filter_by(
                    student_id=int(student_id), engine=engine
                ).delete()
            for vec in vectors:
                db.session.add(
                    FaceEmbedding(student_id=int(student_id), engine=engine, vector=vec)
                )
            db.session.commit()
            return len(vectors)
        except Exception:
            db.session.rollback()
            logger.exception("Error adding face embeddings")
            raise

    def get_face_embeddings(self, engine: str) -> List[tuple]:
        """[(student_id, vector bytes)] for one engine."""
        rows = FaceEmbedding.query.filter_by(engine=engine).all()
        return [(r.student_id, bytes(r.vector)) for r in rows]

    def delete_face_data(self, student_id: int) -> bool:
        """Delete all embeddings and the profile photo. False if no such student."""
        try:
            student = db.session.get(Student, int(student_id))
            if student is None:
                return False
            FaceEmbedding.query.filter_by(student_id=student.id).delete()
            student.photo_data = None
            student.photo_mimetype = None
            db.session.commit()
            logger.info(f"Deleted face data for student {student_id}")
            return True
        except Exception:
            db.session.rollback()
            logger.exception("Error deleting face data")
            raise

    def student_has_face(self, student_id: int) -> bool:
        return (
            FaceEmbedding.query.filter_by(student_id=int(student_id)).first()
            is not None
        )

    # ==================== Tool Operations ====================

    def create_tool(self, data: Dict) -> Dict:
        """
        Create a new tool in the database

        Args:
            data (dict): Tool data including name, rfid_uid, category

        Returns:
            dict: Created tool data with ID
        """
        try:
            tool = Tool(
                name=data["name"],
                rfid_uid=data["rfid_uid"],
                category=data.get("category", "Uncategorized"),
                status=data.get("status", "available"),
                type_id=data.get("type_id"),
                unit_no=data.get("unit_no"),
            )
            db.session.add(tool)
            db.session.commit()

            result = tool.to_dict()
            logger.info(f"Created tool: {tool.name} (UID: {tool.rfid_uid})")
            return result

        except Exception:
            db.session.rollback()
            logger.exception("Error creating tool")
            raise

    def get_tool_by_uid(self, rfid_uid: str) -> Optional[Dict]:
        """
        Get tool by RFID UID

        Args:
            rfid_uid (str): RFID tag UID

        Returns:
            dict or None: Tool data if found, None otherwise
        """
        try:
            tool = Tool.query.filter_by(rfid_uid=rfid_uid).first()

            if tool:
                logger.info(f"Found tool by UID {rfid_uid}: {tool.name}")
                return tool.to_dict()

            logger.warning(f"No tool found with UID: {rfid_uid}")
            return None

        except Exception:
            logger.exception("Error getting tool by UID")
            raise

    def get_tool_by_name(self, name: str) -> Optional[Dict]:
        """
        Get tool by name (case-insensitive)

        Args:
            name (str): Tool name

        Returns:
            dict or None: Tool data if found, None otherwise
        """
        try:
            tool = self._active_tools(Tool.query.filter(Tool.name.ilike(name))).first()

            if tool:
                logger.info(f"Found tool by name: {tool.name}")
                return tool.to_dict()

            return None

        except Exception:
            logger.exception("Error getting tool by name")
            raise

    def update_tool_status(self, tool_id: str, status: str):
        """
        Update tool status (available/borrowed)

        Args:
            tool_id (str): Tool ID
            status (str): New status ('available' or 'borrowed')
        """
        try:
            tool = db.session.get(Tool, int(tool_id))
            if tool:
                tool.status = status
                db.session.commit()
                logger.info(f"Updated tool {tool_id} status to: {status}")
            else:
                raise ValueError(f"Tool {tool_id} not found")

        except Exception:
            db.session.rollback()
            logger.exception("Error updating tool status")
            raise

    # ==================== Presence / Alarm Operations ====================

    def create_tool_type(self, name: str) -> Dict:
        try:
            tool_type = ToolType(name=name)
            db.session.add(tool_type)
            db.session.commit()
            return tool_type.to_dict()
        except Exception:
            db.session.rollback()
            logger.exception("Error creating tool type")
            raise

    def get_tool_type_photo(self, type_id: int) -> Optional[tuple]:
        """(photo_data, mimetype) of a tool type, or None without a photo."""
        tool_type = db.session.get(ToolType, type_id)
        if tool_type is None or not tool_type.photo_data:
            return None
        return (tool_type.photo_data, tool_type.photo_mimetype)

    def get_tool_types(self) -> List[Dict]:
        """Tool types with their unit count and the next free unit number."""
        rows = (
            db.session.query(
                ToolType.id,
                ToolType.name,
                (func.length(ToolType.photo_data) > 0).label("type_has_photo"),
                db.func.count(Tool.id),
                db.func.max(Tool.unit_no),
            )
            .outerjoin(
                Tool, db.and_(Tool.type_id == ToolType.id, Tool.status != "deleted")
            )
            .group_by(ToolType.id)
            .order_by(db.func.lower(ToolType.name))
            .all()
        )
        result = []
        for type_id, name, has_photo, units, max_unit in rows:
            result.append(
                {
                    "type_id": str(type_id),
                    "name": name,
                    "photo_url": f"/api/tool_type/{type_id}/photo" if has_photo else "",
                    "units": units,
                    "next_unit_no": (max_unit or 0) + 1,
                }
            )
        return result

    def get_tool_type_by_name(self, name: str) -> Optional[Dict]:
        tool_type = ToolType.query.filter(ToolType.name.ilike(name)).first()
        return tool_type.to_dict() if tool_type else None

    def set_tool_type_photo(
        self, type_id: int, photo_data: bytes, mimetype: str
    ) -> bool:
        """Store the display photo of a tool type. False if there is no such type."""
        try:
            tool_type = db.session.get(ToolType, int(type_id))
            if tool_type is None:
                return False
            tool_type.photo_data = photo_data
            tool_type.photo_mimetype = mimetype
            db.session.commit()
            logger.info(f"Updated photo for tool type {type_id}")
            return True
        except Exception:
            db.session.rollback()
            raise

    def create_tool_unit(self, type_id: int, unit_no: int, epc: str) -> Dict:
        """One physical unit of a type: name "<Type> #<n>", tag = EPC.
        Raises ValueError for an unknown type, a taken EPC or unit number."""
        tool_type = db.session.get(ToolType, int(type_id))
        if tool_type is None:
            raise ValueError("Jenis alat tidak ditemukan")
        if Tool.query.filter_by(rfid_uid=epc).first() is not None:
            raise ValueError("Tag ini sudah terdaftar pada alat lain")
        if (
            Tool.query.filter_by(type_id=tool_type.id, unit_no=int(unit_no)).first()
            is not None
        ):
            raise ValueError(f"{tool_type.name} #{unit_no} sudah ada")
        # Category is legacy (exports still show it): reuse the type's.
        sibling = self._active_tools(Tool.query.filter_by(type_id=tool_type.id)).first()
        return self.create_tool(
            {
                "name": f"{tool_type.name} #{unit_no}",
                "rfid_uid": epc,
                "category": sibling.category if sibling else tool_type.name,
                "status": "available",
                "type_id": tool_type.id,
                "unit_no": int(unit_no),
            }
        )

    def rename_tool_type(self, type_id: int, name: str) -> bool:
        """Rename a type and its current units, preserving transaction snapshots."""
        tool_type = db.session.get(ToolType, type_id)
        if tool_type is None:
            return False
        duplicate = ToolType.query.filter(
            ToolType.name.ilike(name), ToolType.id != type_id
        ).first()
        if duplicate is not None:
            raise ValueError("Jenis alat dengan nama ini sudah ada")
        try:
            tool_type.name = name
            for unit in tool_type.tools.filter(Tool.status != "deleted"):
                unit.name = f"{name} #{unit.unit_no}" if unit.unit_no else name
            db.session.commit()
            return True
        except SQLAlchemyError:
            db.session.rollback()
            raise

    def update_tool_details(self, tool_id: int, name: str, category: str) -> bool:
        """Edit current display details without changing tags, loans or history."""
        tool = db.session.get(Tool, tool_id)
        if tool is None:
            return False
        try:
            tool.name = name
            tool.category = category
            db.session.commit()
            return True
        except SQLAlchemyError:
            db.session.rollback()
            raise

    def get_students_admin(self) -> List[Dict]:
        """Borrowers for the admin list: contact data, card (with the last two
        UID bytes), linked phone, face data state, open loans. Newest first."""
        cards = dict(db.session.query(StudentNFCCard.student_id, StudentNFCCard.uid))
        complete_ids = {
            sid
            for (sid,) in db.session.query(StudentNFCCard.student_id)
            .join(NFCCardProfile, NFCCardProfile.uid == StudentNFCCard.uid)
            .filter(NFCCardProfile.completed_at.isnot(None))
        }
        phones = dict(
            db.session.query(PhoneCredential.student_id, PhoneCredential.created_at)
            .filter(PhoneCredential.revoked_at.is_(None))
            .all()
        )
        face_ids = {
            sid for (sid,) in db.session.query(FaceEmbedding.student_id).distinct()
        }
        profiles = {p.student_id: p for p in BorrowerProfile.query}
        loans = dict(
            db.session.query(Transaction.student_id, db.func.count(Transaction.id))
            .filter(Transaction.status == "borrowed")
            .group_by(Transaction.student_id)
            .all()
        )
        students = (
            self._active_students(Student.query)
            .order_by(Student.created_at.desc())
            .all()
        )
        return [
            {
                "student_id": str(s.id),
                "name": s.name,
                "nim": s.nim,
                "email": s.email,
                "phone": s.phone,
                "photo_url": f"/api/student/{s.id}/photo" if s.photo_data else "",
                "has_face": s.id in face_ids,
                "has_nfc": s.id in cards,
                "card_tail": cards[s.id][-4:] if s.id in cards else "",
                "nfc_profile_complete": s.id in complete_ids,
                "phone_linked": s.id in phones,
                "phone_linked_at": utc_to_wib(phones[s.id]).isoformat()
                if s.id in phones
                else None,
                "open_loans": loans.get(s.id, 0),
                "created_at": utc_to_wib(s.created_at).isoformat(),
                # Non-students only; None marks a student.
                "category": profiles[s.id].category if s.id in profiles else None,
                "unit": profiles[s.id].unit if s.id in profiles else "",
            }
            for s in students
        ]

    def get_tool_presence_info(self, rfid_uid: str) -> Optional[Dict]:
        """id, status, presence of the tool with this tag, or None if unknown."""
        tool = (
            db.session.query(Tool.id, Tool.status, Tool.presence)
            .filter(Tool.rfid_uid == rfid_uid, Tool.status != "deleted")
            .first()
        )
        if tool is None:
            return None
        return {"id": tool.id, "status": tool.status, "presence": tool.presence}

    def set_tool_presence(
        self, tool_id: int, presence: str, last_seen_at: Optional[datetime] = None
    ) -> None:
        try:
            values = {"presence": presence}
            if last_seen_at is not None:
                values["last_seen_at"] = last_seen_at
            db.session.execute(
                db.update(Tool).where(Tool.id == tool_id).values(**values)
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

    def unseen_available_tags(self) -> List[str]:
        """Tags of available units whose presence is still "unknown"."""
        rows = db.session.query(Tool.rfid_uid).filter(
            Tool.status == "available",
            Tool.presence == "unknown",
            Tool.rfid_uid.isnot(None),
        )
        return [row.rfid_uid for row in rows]

    def reset_tool_presence(
        self, from_state: Optional[str] = None, to_state: str = "unknown"
    ) -> int:
        """Set presence of every non-deleted unit (or only those in
        `from_state`) to `to_state`; returns the number of rows changed."""
        try:
            query = db.update(Tool).where(Tool.status != "deleted")
            if from_state is not None:
                query = query.where(Tool.presence == from_state)
            result = db.session.execute(query.values(presence=to_state))
            db.session.commit()
            return result.rowcount or 0
        except Exception:
            db.session.rollback()
            raise

    def open_alarm_for_tool(self, tool_id: int) -> Optional[AlarmEvent]:
        return AlarmEvent.query.filter_by(tool_id=tool_id, ended_at=None).first()

    def create_alarm(self, tool_id: int) -> Optional[Dict]:
        """Open an alarm; None if the unit was deleted or borrowed meanwhile."""
        try:
            # Takes the write lock, so the check still holds at the commit.
            available = db.session.execute(
                db.update(Tool)
                .where(Tool.id == tool_id, Tool.status == "available")
                .values(status="available")
                .execution_options(synchronize_session=False)
            ).rowcount
            if available != 1:
                db.session.rollback()
                return None
            alarm = AlarmEvent(tool_id=tool_id)
            db.session.add(alarm)
            db.session.commit()
            return alarm.to_dict()
        except Exception:
            db.session.rollback()
            raise

    def close_alarms_for_tool(self, tool_id: int, ended_by: str) -> int:
        """Close every open alarm of a tool; returns how many were closed."""
        try:
            closed = self._close_alarms(tool_id, ended_by)
            db.session.commit()
            return closed
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def _close_alarms(tool_id: int, ended_by: str) -> int:
        """Inside the caller's transaction (caller commits)."""
        return db.session.execute(
            db.update(AlarmEvent)
            .where(AlarmEvent.tool_id == tool_id, AlarmEvent.ended_at.is_(None))
            .values(ended_at=datetime.utcnow(), ended_by=ended_by)
        ).rowcount

    def get_open_alarms(self) -> List[Dict]:
        alarms = (
            AlarmEvent.query.filter_by(ended_at=None)
            .options(joinedload(AlarmEvent.tool).load_only(Tool.name))
            .order_by(AlarmEvent.started_at)
            .all()
        )
        now = datetime.utcnow()
        return [
            {**a.to_dict(), "age_seconds": (now - a.started_at).total_seconds()}
            for a in alarms
        ]

    def get_open_markers(self) -> List[Dict]:
        """Open alarms as "Diambil tanpa izin" markers: {alarm_id, tool_id,
        tag, name, since} with since a short WIB display string. A marker
        closes when the tool is read on the rack again."""
        rows = (
            db.session.query(AlarmEvent.id, AlarmEvent.started_at, Tool.id, Tool.name, Tool.rfid_uid)
            .join(Tool, Tool.id == AlarmEvent.tool_id)
            .filter(AlarmEvent.ended_at.is_(None))
            .order_by(AlarmEvent.started_at)
            .all()
        )
        today = utc_to_wib(datetime.utcnow()).date()
        markers = []
        for alarm_id, started, tool_id, name, tag in rows:
            wib = utc_to_wib(started)
            since = wib.strftime("%H.%M" if wib.date() == today else "%d/%m %H.%M")
            markers.append(
                {"alarm_id": str(alarm_id), "tool_id": str(tool_id), "tag": tag,
                 "name": name, "since": since}
            )
        return markers

    def get_alarm_history(self, limit: int = 100) -> List[Dict]:
        alarms = (
            AlarmEvent.query.order_by(
                AlarmEvent.started_at.desc(), AlarmEvent.id.desc()
            )
            .limit(max(1, min(int(limit), 500)))
            .all()
        )
        return [alarm.to_dict() for alarm in alarms]

    def get_unit_history(self, tool_id: int, limit: int = 5) -> List[Dict]:
        """Newest loans and "Diambil tanpa izin" markers of one unit, merged:
        {at, kind ("loan"|"taken"), student_name, ended_at}, WIB strings."""
        loans = (
            Transaction.query.filter_by(tool_id=tool_id)
            .order_by(Transaction.borrow_time.desc())
            .limit(limit)
            .all()
        )
        alarms = (
            AlarmEvent.query.filter_by(tool_id=tool_id)
            .order_by(AlarmEvent.started_at.desc())
            .limit(limit)
            .all()
        )
        rows = [(t.borrow_time, "loan", t.student_name, t.return_time) for t in loans]
        rows += [(a.started_at, "taken", None, a.ended_at) for a in alarms]
        rows.sort(key=lambda r: r[0], reverse=True)
        return [
            {"at": utc_to_wib(at).isoformat(), "kind": kind, "student_name": name,
             "ended_at": utc_to_wib(ended).isoformat() if ended else None}
            for at, kind, name, ended in rows[:limit]
        ]

    def get_tools_presence(self) -> List[Dict]:
        return [
            t.to_dict()
            for t in self._active_tools(Tool.query).order_by(Tool.name).all()
        ]

    def get_tool_tags(self) -> List[Dict]:
        """Active units as {tool_id, name, epc}: no status, no photo."""
        rows = (
            self._active_tools(db.session.query(Tool.id, Tool.name, Tool.rfid_uid))
            .order_by(Tool.name)
            .all()
        )
        return [{"tool_id": r.id, "name": r.name, "epc": r.rfid_uid} for r in rows]

    def delete_tool_unit(self, tool_id: int) -> str:
        """Soft delete: 'ok', 'missing' (unknown or already deleted) or 'active'
        (open borrow). Frees the tag; transactions keep tool_id and tool_name."""
        try:
            tool_id = int(tool_id)
            epc = (
                db.session.query(Tool.rfid_uid)
                .filter(Tool.id == tool_id, Tool.status != "deleted")
                .scalar()
            )
            if epc is None:
                return "missing"
            # One conditional UPDATE: a borrow since the read above wins.
            claimed = db.session.execute(
                db.update(Tool)
                .where(
                    Tool.id == tool_id,
                    Tool.status.notin_(("borrowed", "deleted")),
                    ~db.select(Transaction.id)
                    .where(
                        Transaction.tool_id == tool_id,
                        Transaction.status == "borrowed",
                    )
                    .exists(),
                )
                .values(
                    rfid_uid=f"DELETED-{tool_id}-{epc}"[:100],
                    status="deleted",
                    unit_no=None,
                    presence="unknown",
                )
                .execution_options(synchronize_session=False)
            ).rowcount
            if claimed != 1:
                db.session.rollback()
                return "active"
            self._close_alarms(tool_id, "deleted")
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        logger.info(f"Deleted tool unit {tool_id}")
        return "ok"

    @staticmethod
    def _loan_period() -> timedelta:
        return timedelta(days=current_app.config.get("LOAN_DAYS", 2))

    # ==================== Transaction Operations ====================

    def create_transaction(self, data: Dict) -> Dict:
        """
        Create a transaction record (borrow or return)

        Args:
            data (dict): Transaction data

        Returns:
            dict: Created transaction data with ID
        """
        try:
            borrow_time = data.get("borrow_time", datetime.utcnow())
            transaction = Transaction(
                student_id=int(data["student_id"]),
                student_name=data["student_name"],
                tool_id=int(data["tool_id"]),
                tool_name=data["tool_name"],
                borrow_time=borrow_time,
                due_at=borrow_time + self._loan_period(),
                return_time=data.get("return_time"),
                status=data.get("status", "borrowed"),
            )
            db.session.add(transaction)
            db.session.commit()

            result = transaction.to_dict()
            logger.info(
                f"Created transaction: {transaction.status} - "
                f"Student: {transaction.student_name[:3]}***, Tool: {transaction.tool_name}"
            )
            return result

        except Exception:
            db.session.rollback()
            logger.exception("Error creating transaction")
            raise

    def get_recent_transactions(self, limit: int = 5) -> List[Dict]:
        """
        Get recent transactions ordered by creation time

        Args:
            limit (int): Maximum number of transactions to return

        Returns:
            list: List of recent transaction dicts
        """
        try:
            transactions = (
                Transaction.query.order_by(Transaction.created_at.desc())
                .limit(limit)
                .all()
            )

            result = [t.to_dict() for t in transactions]
            logger.info(f"Retrieved {len(result)} recent transactions")
            return result

        except Exception:
            logger.exception("Error getting recent transactions")
            raise

    def get_active_borrow(self, student_id: str, tool_id: str) -> Optional[Dict]:
        """
        Check if there's an active borrow transaction for a student-tool pair

        Args:
            student_id (str): Student ID
            tool_id (str): Tool ID

        Returns:
            dict or None: Active borrow transaction if found, None otherwise
        """
        try:
            transaction = Transaction.query.filter_by(
                student_id=int(student_id), tool_id=int(tool_id), status="borrowed"
            ).first()

            if transaction:
                return transaction.to_dict()

            return None

        except Exception:
            logger.exception("Error checking active borrow")
            raise

    def update_transaction_return(self, transaction_id: str):
        """
        Update transaction to mark tool as returned

        Args:
            transaction_id (str): Transaction ID
        """
        try:
            transaction = db.session.get(Transaction, int(transaction_id))
            if transaction:
                transaction.return_time = datetime.utcnow()
                transaction.status = "returned"
                db.session.commit()
                logger.info(f"Updated transaction {transaction_id} to returned")
            else:
                raise ValueError(f"Transaction {transaction_id} not found")

        except Exception:
            db.session.rollback()
            logger.exception("Error updating transaction return")
            raise

    def get_all_tools(self, limit: Optional[int] = None, offset: int = 0) -> List[Dict]:
        """
        Get all tools from database, with optional pagination.

        Args:
            limit (int, optional): Max number of tools to return. None = all.
            offset (int): Number of tools to skip (for pagination). Default 0.

        Returns:
            list: List of tool dicts
        """
        try:
            query = self._active_tools(Tool.query).order_by(Tool.name)

            if offset > 0:
                query = query.offset(offset)
            if limit is not None:
                query = query.limit(limit)

            tools = query.all()
            result = [t.to_dict() for t in tools]
            logger.info(f"Retrieved {len(result)} tools")
            return result

        except Exception:
            logger.exception("Error getting all tools")
            raise

    def get_active_transaction_by_tool(self, tool_id: str) -> Optional[Dict]:
        """
        Get active transaction for a specific tool

        Args:
            tool_id (str): Tool ID

        Returns:
            dict or None: Active transaction if found
        """
        try:
            transaction = Transaction.query.filter_by(
                tool_id=int(tool_id), status="borrowed"
            ).first()

            if transaction:
                return transaction.to_dict()

            return None

        except Exception:
            logger.exception("Error getting active transaction by tool")
            raise

    # ==================== Atomic Borrow/Return Operations ====================

    def borrow_tool_atomic(
        self, student_id: str, tool_id: str, alarm_id: Optional[int] = None
    ) -> Dict:
        """
        Atomically borrow a tool using a database transaction.
        Reads tool status and student data, validates, creates transaction,
        and updates tool status -- all within one atomic transaction.

        Args:
            student_id (str): Student ID
            tool_id (str): Tool ID
            alarm_id (int): Late identification: only while this alarm is open
                and the tool is off the rack; the same transaction closes it

        Returns:
            dict: Created transaction data with ID

        Raises:
            ValueError: If student/tool not found, tool not available, or already borrowed
        """
        try:
            # Use SELECT ... FOR UPDATE to lock the tool row
            student = db.session.get(Student, int(student_id))
            tool = db.session.execute(
                db.select(Tool).filter_by(id=int(tool_id)).with_for_update()
            ).scalar_one_or_none()

            if not student or db.session.get(DeletedStudent, student.id):
                raise ValueError("Data mahasiswa tidak ditemukan")
            if not tool or tool.status == "deleted":
                raise ValueError("Data tool tidak ditemukan")

            if tool.status != "available":
                raise ValueError("Tool sedang dipinjam")

            # Check for existing active borrow (same student + tool)
            existing = Transaction.query.filter_by(
                student_id=int(student_id), tool_id=int(tool_id), status="borrowed"
            ).first()
            if existing:
                raise ValueError("Anda sudah meminjam tool ini")

            # Claim the tool with a conditional UPDATE. SQLite ignores FOR UPDATE,
            # so this WHERE clause is what stops two concurrent borrows.
            claim = db.update(Tool).where(Tool.id == tool.id, Tool.status == "available")
            if alarm_id is not None:
                claim = claim.where(Tool.presence != "present")
            claimed = db.session.execute(
                claim.values(status="borrowed").execution_options(
                    synchronize_session=False
                )
            ).rowcount
            if claimed != 1:
                raise ValueError("Tool sedang dipinjam")

            now = datetime.utcnow()
            if alarm_id is not None:
                ended = db.session.execute(
                    db.update(AlarmEvent)
                    .where(AlarmEvent.id == alarm_id, AlarmEvent.ended_at.is_(None))
                    .values(
                        ended_at=now, ended_by="late_identify", student_id=student.id
                    )
                ).rowcount
                if ended != 1:
                    raise ValueError("Alarm sudah selesai")

            # All checks passed -- create transaction
            transaction = Transaction(
                student_id=student.id,
                student_name=student.name,
                tool_id=tool.id,
                tool_name=tool.name,
                borrow_time=now,
                due_at=now + self._loan_period(),
                return_time=None,
                status="borrowed",
            )
            db.session.add(transaction)
            db.session.commit()

            result = transaction.to_dict()
            logger.info(f"Atomic borrow: Student {student_id} borrowed tool {tool_id}")
            return result

        except ValueError:
            db.session.rollback()
            raise
        except Exception:
            db.session.rollback()
            logger.exception("Error in atomic borrow")
            raise

    def return_tool_atomic(self, student_id: str, tool_id: str) -> Dict:
        """
        Atomically return a tool using a database transaction.
        Finds active borrow, marks it returned, and sets tool available.

        Args:
            student_id (str): Student ID
            tool_id (str): Tool ID

        Returns:
            dict: Updated transaction info

        Raises:
            ValueError: If no active borrow found
        """
        try:
            # Lock the tool row for update
            tool = db.session.execute(
                db.select(Tool).filter_by(id=int(tool_id)).with_for_update()
            ).scalar_one_or_none()

            # Find active borrow transaction
            borrow_txn = Transaction.query.filter_by(
                student_id=int(student_id), tool_id=int(tool_id), status="borrowed"
            ).first()

            if not borrow_txn:
                other = Transaction.query.filter_by(
                    tool_id=int(tool_id), status="borrowed"
                ).first()
                if other:
                    raise ValueError(
                        "Alat ini dipinjam mahasiswa lain. "
                        "Hanya peminjam yang bisa mengembalikan."
                    )
                raise ValueError("Alat ini tidak sedang dipinjam")

            # Update transaction to returned
            borrow_txn.return_time = datetime.utcnow()
            borrow_txn.status = "returned"

            # Update tool status to available
            if tool:
                tool.status = "available"

            db.session.commit()

            result = {"transaction_id": str(borrow_txn.id), "status": "returned"}
            logger.info(f"Atomic return: Student {student_id} returned tool {tool_id}")
            return result

        except ValueError:
            db.session.rollback()
            raise
        except Exception:
            db.session.rollback()
            logger.exception("Error in atomic return")
            raise

    # ==================== Station session operations ====================

    def close_borrow(self, tool_id: int) -> Optional[Dict]:
        """A tool is back on the rack, whoever put it there (no session needed):
        in one transaction it becomes present, its open borrow is closed and its
        alarms end. Returns the borrow, None if there was none."""
        try:
            now = datetime.utcnow()
            # The UPDATE comes first: it takes SQLite's write lock, so no late
            # identification can slip in between the lookup and the commit.
            db.session.execute(
                db.update(Tool)
                .where(Tool.id == int(tool_id), Tool.status != "deleted")
                .values(presence="present", last_seen_at=now)
            )
            self._close_alarms(int(tool_id), "returned")
            txn = Transaction.query.filter_by(
                tool_id=int(tool_id), status="borrowed"
            ).first()
            if txn is None:
                db.session.commit()
                return None
            txn.return_time = now
            txn.status = "returned"
            txn.returned_by_id = txn.student_id
            txn.return_verified = True
            db.session.execute(
                db.update(Tool)
                .where(Tool.id == int(tool_id), Tool.status == "borrowed")
                .values(status="available")
            )
            db.session.commit()
            logger.info(f"Close borrow: tool {tool_id} back on the rack")
            return txn.to_dict()
        except Exception:
            db.session.rollback()
            raise

    def convert_recent_alarms_to_borrows(
        self, student_id: int, grace_seconds: float
    ) -> List[Dict]:
        """Open alarms that started within the grace window become borrows by
        the student (alarm ended_by='late_identify'). Returns the transactions."""
        cutoff = datetime.utcnow() - timedelta(seconds=grace_seconds)
        alarms = (
            AlarmEvent.query.filter(
                AlarmEvent.ended_at.is_(None), AlarmEvent.started_at >= cutoff
            )
            .order_by(AlarmEvent.started_at)
            .all()
        )
        converted = []
        for alarm_id, tool_id in [(a.id, a.tool_id) for a in alarms]:
            try:
                converted.append(
                    self.borrow_tool_atomic(str(student_id), str(tool_id), alarm_id)
                )
            except ValueError:
                continue  # tool back or no longer available: leave the alarm alone
        return converted

    def get_board(self) -> List[Dict]:
        """Tools grouped by type for the station board, with borrower and
        overdue info taken from the open transaction's due_at."""
        now = datetime.utcnow()
        rows = (
            db.session.query(
                Tool,
                ToolType,
                Transaction,
                Student,
                (func.length(ToolType.photo_data) > 0).label("type_has_photo"),
            )
            # Board polls need photo URLs, never the image bytes themselves.
            .options(
                defer(Tool.photo_data),
                defer(ToolType.photo_data),
                defer(Student.photo_data),
            )
            .outerjoin(ToolType, ToolType.id == Tool.type_id)
            .outerjoin(
                Transaction,
                db.and_(
                    Transaction.tool_id == Tool.id, Transaction.status == "borrowed"
                ),
            )
            .outerjoin(Student, Student.id == Transaction.student_id)
            .filter(Tool.status != "deleted")
            .all()
        )
        groups: Dict[object, Dict] = {}
        for tool, ttype, txn, student, type_has_photo in rows:
            key = ttype.id if ttype else None
            group = groups.setdefault(
                key,
                {
                    "type_id": str(ttype.id) if ttype else None,
                    "type_name": ttype.name if ttype else "Lainnya",
                    "photo_url": f"/api/tool_type/{ttype.id}/photo"
                    if ttype and type_has_photo
                    else "",
                    "units": [],
                },
            )
            due = txn.effective_due_at if txn else None
            group["units"].append(
                {
                    "tool_id": str(tool.id),
                    "name": tool.name,
                    "unit_no": tool.unit_no,
                    "presence": tool.presence,
                    "status": tool.status,
                    "borrower_name": txn.student_name if txn else None,
                    "borrower_nim": student.nim if student else None,
                    "due_at": utc_to_wib(due).isoformat() if due else None,
                    "is_overdue": bool(txn and txn.is_overdue(now)),
                }
            )
        for group in groups.values():
            group["units"].sort(key=lambda u: (u["unit_no"] or 0, u["name"]))
        return sorted(groups.values(), key=lambda g: g["type_name"].lower())

    # ==================== Monitor / Batch Operations ====================

    def get_all_tools_with_borrowers(
        self,
        include_email: bool = False,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> List[Dict]:
        """
        Get all tools with borrower info using efficient JOINs.

        Args:
            include_email (bool): If True, include borrower email and photo info (admin view)
            limit (int, optional): Max tools to return. None = all.
            offset (int): Number of tools to skip. Default 0.

        Returns:
            list: List of tool dicts with borrower info attached
        """
        try:
            # Build query with LEFT JOIN to get active transactions and student info
            query = (
                db.session.query(
                    Tool,
                    Transaction,
                    Student,
                    (func.length(Tool.photo_data) > 0).label("tool_has_photo"),
                    (func.length(Student.photo_data) > 0).label("student_has_photo"),
                )
                .options(defer(Tool.photo_data), defer(Student.photo_data))
                .outerjoin(
                    Transaction,
                    db.and_(
                        Transaction.tool_id == Tool.id, Transaction.status == "borrowed"
                    ),
                )
                .outerjoin(Student, Student.id == Transaction.student_id)
                .filter(Tool.status != "deleted")
                .order_by(Tool.name)
            )

            if offset > 0:
                query = query.offset(offset)
            if limit is not None:
                query = query.limit(limit)

            rows = query.all()

            tools = []
            for tool, txn, student, tool_has_photo, student_has_photo in rows:
                # Tool.to_dict() reads photo_data. Keep the same response while
                # leaving image BLOBs in SQLite on every monitor poll.
                tool_dict = {
                    "tool_id": str(tool.id),
                    "name": tool.name,
                    "rfid_uid": tool.rfid_uid,
                    "category": tool.category,
                    "status": tool.status,
                    "type_id": str(tool.type_id) if tool.type_id else None,
                    "unit_no": tool.unit_no,
                    "photo_url": f"/api/tool/{tool.id}/photo" if tool_has_photo else "",
                    "presence": tool.presence,
                    "last_seen_at": tool.last_seen_at,
                    "created_at": tool.created_at,
                    "updated_at": tool.updated_at,
                }

                tool_dict["borrower_name"] = None
                tool_dict["borrower_nim"] = None
                tool_dict["borrow_time"] = None
                tool_dict["due_at"] = None
                tool_dict["is_overdue"] = False

                if include_email:
                    tool_dict["borrower_email"] = None
                    tool_dict["borrower_photo_url"] = None

                if txn and student:
                    tool_dict["borrower_name"] = txn.student_name
                    # Convert borrow_time from UTC to WIB
                    tool_dict["borrow_time"] = utc_to_wib(txn.borrow_time)
                    tool_dict["due_at"] = utc_to_wib(txn.effective_due_at)
                    tool_dict["is_overdue"] = txn.is_overdue()

                    if student:
                        tool_dict["borrower_nim"] = student.nim
                        if include_email:
                            tool_dict["borrower_email"] = student.email
                            tool_dict["borrower_photo_url"] = (
                                f"/api/student/{student.id}/photo"
                                if student_has_photo
                                else ""
                            )

                tools.append(tool_dict)

            logger.info(f"Retrieved {len(tools)} tools with borrower info")
            return tools

        except Exception:
            logger.exception("Error getting tools with borrowers")
            raise

    def get_transactions_filtered(
        self, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None
    ) -> List[Dict]:
        """
        Get filtered transactions for admin history and export.

        Args:
            start_date (datetime, optional): Start date filter (inclusive)
            end_date (datetime, optional): End date filter (inclusive)

        Returns:
            list: List of transaction dicts with student and tool info
                  (timestamps converted to WIB timezone)
        """
        try:
            returner = db.aliased(Student)
            now = datetime.utcnow()
            # Build query with JOINs to get student and tool info
            query = (
                db.session.query(
                    Transaction.id,
                    Transaction.student_name,
                    Transaction.tool_name,
                    Transaction.borrow_time,
                    Transaction.return_time,
                    Transaction.status,
                    Transaction.due_at,
                    Transaction.return_verified,
                    Student.nim.label("student_nim"),
                    Tool.category.label("tool_category"),
                    returner.name.label("returned_by_name"),
                )
                .join(Student, Student.id == Transaction.student_id)
                .join(Tool, Tool.id == Transaction.tool_id)
                .outerjoin(returner, returner.id == Transaction.returned_by_id)
            )

            # Apply date filters if provided
            # Callers pass WIB; borrow_time is stored in UTC.
            if start_date:
                query = query.filter(Transaction.borrow_time >= start_date - WIB_OFFSET)
            if end_date:
                query = query.filter(Transaction.borrow_time <= end_date - WIB_OFFSET)

            # Order by borrow time descending (newest first)
            query = query.order_by(Transaction.borrow_time.desc())

            results = query.all()

            # Convert to list of dicts with timezone conversion
            transactions = []
            for row in results:
                due = row.due_at or row.borrow_time + self._loan_period()
                transactions.append(
                    {
                        "id": row.id,
                        "student_name": row.student_name,
                        "student_nim": row.student_nim,
                        "tool_name": row.tool_name,
                        "tool_category": row.tool_category,
                        # Convert UTC timestamps to WIB for display
                        "borrow_time": utc_to_wib(row.borrow_time),
                        "return_time": utc_to_wib(row.return_time)
                        if row.return_time
                        else None,
                        "status": row.status,
                        "due_at": utc_to_wib(due),
                        "is_overdue": row.status == "borrowed" and now > due,
                        "returned_by_name": row.returned_by_name,
                        "return_verified": bool(row.return_verified),
                    }
                )

            logger.info(
                f"Retrieved {len(transactions)} filtered transactions "
                f"(start: {start_date}, end: {end_date})"
            )
            return transactions

        except Exception:
            logger.exception("Error getting filtered transactions")
            raise

    # ---- Formulir Critical Feature ----

    def add_feature_feedback(self, nama, nip, answers_json, user_agent=None):
        row = FeatureFeedback(
            nama=nama, nip=nip, answers=answers_json, user_agent=(user_agent or "")[:300]
        )
        db.session.add(row)
        db.session.commit()
        return row

    def list_feature_feedback(self):
        return FeatureFeedback.query.order_by(FeatureFeedback.id).all()

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func, text

from core.database import Base


# Reference-only models for tables owned by other services.
# These keep SQLAlchemy metadata aware of FK targets during flush/commit.
class AcademicTermRef(Base):
    __tablename__ = "academic_terms"
    id = Column(Integer, primary_key=True)


class ClassSectionRef(Base):
    __tablename__ = "class_sections"
    id = Column(Integer, primary_key=True)


class SubjectRef(Base):
    __tablename__ = "subjects"
    id = Column(Integer, primary_key=True)


class TeacherRef(Base):
    __tablename__ = "teachers"
    id = Column(String(20), primary_key=True)


class UserRef(Base):
    __tablename__ = "users"
    id = Column(String(20), primary_key=True)


class StudentRef(Base):
    __tablename__ = "students"
    id = Column(String(20), primary_key=True)


class TimetablePeriod(Base):
    __tablename__ = "timetable_periods"

    id = Column(Integer, primary_key=True)
    academic_term_id = Column(Integer, ForeignKey("academic_terms.id", ondelete="CASCADE"), nullable=False)
    class_section_id = Column(Integer, ForeignKey("class_sections.id", ondelete="CASCADE"), nullable=False)
    weekday = Column(SmallInteger, nullable=False)
    period_no = Column(SmallInteger, nullable=False)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    period_type = Column(String(20), nullable=False, default="CLASS")
    is_active = Column(Boolean, nullable=False, server_default=text("true"))
    created_by = Column(String(20), ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("academic_term_id", "class_section_id", "weekday", "period_no", name="uq_timetable_period_slot"),
        CheckConstraint("weekday BETWEEN 1 AND 7", name="chk_timetable_period_weekday"),
        CheckConstraint("end_time > start_time", name="chk_timetable_period_time"),
        CheckConstraint("period_type IN ('CLASS','BREAK')", name="chk_timetable_period_type"),
    )


class TimetableEntry(Base):
    __tablename__ = "timetable_entries"

    id = Column(BigInteger, primary_key=True)
    academic_term_id = Column(Integer, ForeignKey("academic_terms.id", ondelete="CASCADE"), nullable=False)
    class_section_id = Column(Integer, ForeignKey("class_sections.id", ondelete="CASCADE"), nullable=False)
    weekday = Column(SmallInteger, nullable=False)
    period_no = Column(SmallInteger, nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False)
    teacher_id = Column(String(20), ForeignKey("teachers.id", ondelete="RESTRICT"), nullable=False)
    room_code = Column(String(30))
    entry_type = Column(String(20), nullable=False, default="REGULAR")
    is_active = Column(Boolean, nullable=False, server_default=text("true"))
    created_by = Column(String(20), ForeignKey("users.id", ondelete="SET NULL"))
    updated_by = Column(String(20), ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("academic_term_id", "class_section_id", "weekday", "period_no", name="uq_timetable_class_slot"),
        CheckConstraint("weekday BETWEEN 1 AND 7", name="chk_timetable_entry_weekday"),
        CheckConstraint("entry_type IN ('REGULAR','EXTRA','SUBSTITUTE')", name="chk_timetable_entry_type"),
        Index(
            "idx_timetable_teacher_slot",
            "academic_term_id",
            "teacher_id",
            "weekday",
            "period_no",
            unique=True,
            postgresql_where=text("is_active = true"),
        ),
        Index(
            "idx_timetable_room_slot",
            "academic_term_id",
            "room_code",
            "weekday",
            "period_no",
            unique=True,
            postgresql_where=text("is_active = true AND room_code IS NOT NULL"),
        ),
    )


class AttendanceSetting(Base):
    __tablename__ = "attendance_settings"

    id = Column(BigInteger, primary_key=True)
    class_section_id = Column(Integer, ForeignKey("class_sections.id", ondelete="CASCADE"), unique=True, nullable=False)
    min_attendance_percent = Column(Numeric(5, 2), nullable=False, default=75)
    require_justification = Column(Boolean, nullable=False, server_default=text("true"))
    allow_medical_leave = Column(Boolean, nullable=False, server_default=text("true"))
    lock_after_days = Column(Integer, nullable=False, default=7)
    correction_window_days = Column(Integer, nullable=False, default=2)
    special_leave_types = Column(JSONB)
    created_by = Column(String(20), ForeignKey("users.id", ondelete="SET NULL"))
    updated_by = Column(String(20), ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        CheckConstraint("min_attendance_percent >= 0 AND min_attendance_percent <= 100", name="chk_attendance_min_percent"),
        CheckConstraint("lock_after_days >= 0", name="chk_attendance_lock_days"),
        CheckConstraint("correction_window_days >= 0", name="chk_attendance_correction_days"),
    )


class AttendanceSession(Base):
    __tablename__ = "attendance_sessions"

    id = Column(BigInteger, primary_key=True)
    class_section_id = Column(Integer, ForeignKey("class_sections.id", ondelete="CASCADE"), nullable=False)
    academic_term_id = Column(Integer, ForeignKey("academic_terms.id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="SET NULL"))
    attendance_date = Column(Date, nullable=False)
    period_no = Column(SmallInteger)
    status = Column(String(20), nullable=False, default="OPEN")
    source = Column(String(20), nullable=False, default="MANUAL")
    marked_by = Column(String(20), ForeignKey("users.id", ondelete="SET NULL"), nullable=False)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint(
            "class_section_id",
            "academic_term_id",
            "subject_id",
            "attendance_date",
            "period_no",
            name="uq_attendance_session_slot",
        ),
        CheckConstraint("status IN ('OPEN','LOCKED')", name="chk_attendance_session_status"),
        CheckConstraint("source IN ('MANUAL','BULK','EXCEL')", name="chk_attendance_session_source"),
    )


class AttendanceAbsence(Base):
    __tablename__ = "attendance_absences"

    id = Column(BigInteger, primary_key=True)
    session_id = Column(BigInteger, ForeignKey("attendance_sessions.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(String(20), ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    absence_type = Column(String(20), nullable=False, default="UNEXCUSED")
    reason = Column(Text)
    document_url = Column(Text)
    is_justified = Column(Boolean, nullable=False, server_default=text("false"))
    marked_by = Column(String(20), ForeignKey("users.id", ondelete="SET NULL"), nullable=False)
    marked_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("session_id", "student_id", name="uq_attendance_absence_once"),
        CheckConstraint(
            "absence_type IN ('UNEXCUSED','JUSTIFIED','MEDICAL','HOLIDAY','SPECIAL_LEAVE')",
            name="chk_attendance_absence_type",
        ),
    )


class AttendanceOverride(Base):
    __tablename__ = "attendance_overrides"

    id = Column(BigInteger, primary_key=True)
    absence_id = Column(BigInteger, ForeignKey("attendance_absences.id", ondelete="CASCADE"), nullable=False)
    old_absence_type = Column(String(20), nullable=False)
    new_absence_type = Column(String(20), nullable=False)
    override_reason = Column(Text, nullable=False)
    approved_by = Column(String(20), ForeignKey("users.id", ondelete="SET NULL"), nullable=False)
    approved_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now())


class AttendanceAuditLog(Base):
    __tablename__ = "attendance_audit_logs"

    id = Column(BigInteger, primary_key=True)
    session_id = Column(BigInteger, ForeignKey("attendance_sessions.id", ondelete="SET NULL"))
    student_id = Column(String(20), ForeignKey("students.id", ondelete="SET NULL"))
    action = Column(String(50), nullable=False)
    actor_user_id = Column(String(20), ForeignKey("users.id", ondelete="SET NULL"), nullable=False)
    old_data = Column(JSONB)
    new_data = Column(JSONB)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now())


class TeacherAttendance(Base):
    __tablename__ = "teacher_attendance"

    id = Column(BigInteger, primary_key=True)
    teacher_id = Column(String(20), ForeignKey("teachers.id", ondelete="CASCADE"), nullable=False)
    attendance_date = Column(Date, nullable=False)
    status = Column(String(20), nullable=False, default="PRESENT")
    notes = Column(Text)
    marked_by = Column(String(20), ForeignKey("users.id", ondelete="SET NULL"), nullable=False)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("teacher_id", "attendance_date", name="uq_teacher_attendance_day"),
        CheckConstraint("status IN ('PRESENT','ABSENT','LATE','ON_LEAVE')", name="chk_teacher_attendance_status"),
        Index("idx_teacher_attendance_date", "attendance_date"),
    )


class TeacherLeaveRequest(Base):
    __tablename__ = "teacher_leave_requests"

    id = Column(BigInteger, primary_key=True)
    teacher_id = Column(String(20), ForeignKey("teachers.id", ondelete="CASCADE"), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    leave_type = Column(String(30), nullable=False, default="CASUAL")
    reason = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="PENDING")
    requested_by = Column(String(20), ForeignKey("users.id", ondelete="SET NULL"), nullable=False)
    approved_by = Column(String(20), ForeignKey("users.id", ondelete="SET NULL"))
    approved_at = Column(DateTime(timezone=False))
    remarks = Column(Text)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="chk_teacher_leave_date_range"),
        CheckConstraint("status IN ('PENDING','APPROVED','REJECTED','CANCELLED')", name="chk_teacher_leave_status"),
        CheckConstraint("leave_type IN ('CASUAL','SICK','EARNED','UNPAID','OTHER')", name="chk_teacher_leave_type"),
        Index("idx_teacher_leave_status", "status"),
    )

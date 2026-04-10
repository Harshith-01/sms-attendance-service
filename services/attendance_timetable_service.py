import io
import json
import logging
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

import openpyxl
from fastapi.encoders import jsonable_encoder
from fastapi import HTTPException, UploadFile
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from core.db_errors import db_integrity_http_exception

from models.sql_models import (
    AttendanceAbsence,
    AttendanceAuditLog,
    AttendanceOverride,
    AttendanceSession,
    AttendanceSetting,
    TimetableEntry,
    TimetablePeriod,
)
from schemas.dto import (
    AttendanceAbsenceRow,
    AttendanceBulkAbsencePayload,
    AttendanceOverridePayload,
    AttendanceSessionCreate,
    AttendanceSettingUpsert,
    TimetableEntryCreate,
    TimetablePeriodCreate,
)


logger = logging.getLogger(__name__)

MAX_UPLOAD_FILE_SIZE = 5 * 1024 * 1024
MAX_UPLOAD_ROWS = 3000
REQUIRED_ATTENDANCE_HEADERS = {"student_id", "absence_type", "reason"}


def _audit(db: Session, action: str, actor_user_id: str, session_id: int | None = None, student_id: str | None = None, old_data=None, new_data=None):
    db.add(
        AttendanceAuditLog(
            action=action,
            actor_user_id=actor_user_id,
            session_id=session_id,
            student_id=student_id,
            old_data=jsonable_encoder(old_data) if old_data is not None else None,
            new_data=jsonable_encoder(new_data) if new_data is not None else None,
        )
    )


def create_period(db: Session, payload: TimetablePeriodCreate, actor_user_id: str):
    if payload.end_time <= payload.start_time:
        raise HTTPException(status_code=400, detail="end_time must be later than start_time")

    model = TimetablePeriod(**payload.model_dump(), created_by=actor_user_id)
    try:
        db.add(model)
        db.commit()
        db.refresh(model)
        return model
    except IntegrityError as exc:
        db.rollback()
        raise db_integrity_http_exception(exc, fallback_status=409, fallback_detail="Period conflict for class-section slot")


def list_periods(db: Session, class_section_id: int, academic_term_id: int):
    return (
        db.query(TimetablePeriod)
        .filter(
            TimetablePeriod.class_section_id == class_section_id,
            TimetablePeriod.academic_term_id == academic_term_id,
            TimetablePeriod.is_active.is_(True),
        )
        .order_by(TimetablePeriod.weekday.asc(), TimetablePeriod.period_no.asc())
        .all()
    )


def _check_timetable_conflicts(db: Session, payload: TimetableEntryCreate):
    teacher_conflict = (
        db.query(TimetableEntry.id)
        .filter(
            TimetableEntry.academic_term_id == payload.academic_term_id,
            TimetableEntry.teacher_id == payload.teacher_id,
            TimetableEntry.weekday == payload.weekday,
            TimetableEntry.period_no == payload.period_no,
            TimetableEntry.is_active.is_(True),
        )
        .first()
    )
    if teacher_conflict:
        raise HTTPException(status_code=409, detail="Teacher conflict detected for selected slot")

    if payload.room_code:
        room_conflict = (
            db.query(TimetableEntry.id)
            .filter(
                TimetableEntry.academic_term_id == payload.academic_term_id,
                TimetableEntry.room_code == payload.room_code,
                TimetableEntry.weekday == payload.weekday,
                TimetableEntry.period_no == payload.period_no,
                TimetableEntry.is_active.is_(True),
            )
            .first()
        )
        if room_conflict:
            raise HTTPException(status_code=409, detail="Room conflict detected for selected slot")


def create_timetable_entry(db: Session, payload: TimetableEntryCreate, actor_user_id: str):
    _check_timetable_conflicts(db, payload)

    model = TimetableEntry(
        **payload.model_dump(),
        created_by=actor_user_id,
        updated_by=actor_user_id,
    )
    try:
        db.add(model)
        db.commit()
        db.refresh(model)
        return model
    except IntegrityError as exc:
        db.rollback()
        raise db_integrity_http_exception(exc, fallback_status=409, fallback_detail="Class slot is already allocated")


def list_class_timetable(db: Session, class_section_id: int, academic_term_id: int):
    return (
        db.query(TimetableEntry)
        .filter(
            TimetableEntry.class_section_id == class_section_id,
            TimetableEntry.academic_term_id == academic_term_id,
            TimetableEntry.is_active.is_(True),
        )
        .order_by(TimetableEntry.weekday.asc(), TimetableEntry.period_no.asc())
        .all()
    )


def list_teacher_timetable(db: Session, teacher_id: str, academic_term_id: int):
    return (
        db.query(TimetableEntry)
        .filter(
            TimetableEntry.teacher_id == teacher_id,
            TimetableEntry.academic_term_id == academic_term_id,
            TimetableEntry.is_active.is_(True),
        )
        .order_by(TimetableEntry.weekday.asc(), TimetableEntry.period_no.asc())
        .all()
    )


def upsert_attendance_setting(db: Session, payload: AttendanceSettingUpsert, actor_user_id: str):
    model = db.query(AttendanceSetting).filter(AttendanceSetting.class_section_id == payload.class_section_id).first()
    if not model:
        model = AttendanceSetting(
            **payload.model_dump(),
            special_leave_types={"values": payload.special_leave_types},
            created_by=actor_user_id,
            updated_by=actor_user_id,
        )
        db.add(model)
    else:
        updates = payload.model_dump()
        updates["special_leave_types"] = {"values": payload.special_leave_types}
        for key, value in updates.items():
            setattr(model, key, value)
        model.updated_by = actor_user_id

    db.commit()
    db.refresh(model)
    return model


def get_attendance_setting(db: Session, class_section_id: int):
    model = db.query(AttendanceSetting).filter(AttendanceSetting.class_section_id == class_section_id).first()
    if model:
        return model

    # Global-safe fallback defaults.
    default_model = AttendanceSetting(
        class_section_id=class_section_id,
        min_attendance_percent=Decimal("75.00"),
        require_justification=True,
        allow_medical_leave=True,
        lock_after_days=7,
        correction_window_days=2,
        special_leave_types={"values": []},
    )
    return default_model


def create_attendance_session(db: Session, payload: AttendanceSessionCreate, actor_user_id: str, actor_role: str | None = None):
    setting = get_attendance_setting(db, payload.class_section_id)

    if setting.lock_after_days >= 0:
        lock_cutoff = date.today() - timedelta(days=setting.lock_after_days)
        if payload.attendance_date < lock_cutoff:
            raise HTTPException(status_code=400, detail="Attendance date is locked by policy")

    if (actor_role or "").upper() == "TEACHER":
        teacher_id = _resolve_teacher_id_for_user(db, actor_user_id)
        if not teacher_id:
            raise HTTPException(status_code=403, detail="Teacher profile not found")
        _ensure_teacher_can_mark_attendance(
            db,
            teacher_id=teacher_id,
            class_section_id=payload.class_section_id,
            academic_term_id=payload.academic_term_id,
            attendance_date=payload.attendance_date,
            subject_id=payload.subject_id,
            period_no=payload.period_no,
        )

    model = AttendanceSession(
        **payload.model_dump(),
        marked_by=actor_user_id,
        status="OPEN",
    )

    try:
        db.add(model)
        db.commit()
        db.refresh(model)
        _audit(db, "ATTENDANCE_SESSION_CREATE", actor_user_id, session_id=model.id, new_data=payload.model_dump())
        db.commit()
        return model
    except IntegrityError as exc:
        db.rollback()
        raise db_integrity_http_exception(exc, fallback_status=409, fallback_detail="Attendance session already exists for slot")


def _validate_absence_type(absence_type: str) -> str:
    normalized = absence_type.strip().upper()
    allowed = {"UNEXCUSED", "JUSTIFIED", "MEDICAL", "HOLIDAY", "SPECIAL_LEAVE"}
    if normalized not in allowed:
        raise HTTPException(status_code=400, detail=f"Invalid absence_type: {absence_type}")
    return normalized


def _resolve_teacher_id_for_user(db: Session, user_id: str) -> str | None:
    row = db.execute(
        text("SELECT id FROM teachers WHERE user_id = :user_id LIMIT 1"),
        {"user_id": user_id},
    ).first()
    return row[0] if row else None


def _ensure_teacher_can_mark_attendance(
    db: Session,
    teacher_id: str,
    class_section_id: int,
    academic_term_id: int,
    attendance_date: date,
    subject_id: int | None,
    period_no: int | None,
) -> None:
    if subject_id is None or period_no is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Teachers must provide both subject_id and period_no when creating attendance sessions. "
                "Configure timetable first and submit attendance against an assigned slot."
            ),
        )

    weekday = attendance_date.isoweekday()

    class_slot_exists = (
        db.query(TimetableEntry.id)
        .filter(
            TimetableEntry.class_section_id == class_section_id,
            TimetableEntry.academic_term_id == academic_term_id,
            TimetableEntry.weekday == weekday,
            TimetableEntry.period_no == period_no,
            TimetableEntry.subject_id == subject_id,
            TimetableEntry.is_active.is_(True),
        )
        .first()
    )
    if not class_slot_exists:
        raise HTTPException(
            status_code=400,
            detail=(
                "No timetable entry found for the selected class, term, subject, date, and period. "
                "Create the timetable slot before marking attendance."
            ),
        )

    teacher_assignment = (
        db.query(TimetableEntry.id)
        .filter(
            TimetableEntry.class_section_id == class_section_id,
            TimetableEntry.academic_term_id == academic_term_id,
            TimetableEntry.weekday == weekday,
            TimetableEntry.period_no == period_no,
            TimetableEntry.subject_id == subject_id,
            TimetableEntry.teacher_id == teacher_id,
            TimetableEntry.is_active.is_(True),
        )
        .first()
    )
    if not teacher_assignment:
        raise HTTPException(
            status_code=403,
            detail="You are not assigned to this class/subject timetable slot and cannot mark attendance for it",
        )


def _upsert_absence_row(db: Session, session: AttendanceSession, row: AttendanceAbsenceRow, actor_user_id: str):
    normalized_type = _validate_absence_type(row.absence_type)

    existing = (
        db.query(AttendanceAbsence)
        .filter(
            AttendanceAbsence.session_id == session.id,
            AttendanceAbsence.student_id == row.student_id,
        )
        .first()
    )

    justified = normalized_type in {"JUSTIFIED", "MEDICAL", "HOLIDAY", "SPECIAL_LEAVE"}

    if existing:
        old_data = {
            "absence_type": existing.absence_type,
            "reason": existing.reason,
            "document_url": existing.document_url,
            "is_justified": existing.is_justified,
        }
        existing.absence_type = normalized_type
        existing.reason = row.reason
        existing.document_url = row.document_url
        existing.is_justified = justified

        _audit(
            db,
            "ATTENDANCE_ABSENCE_UPDATE",
            actor_user_id,
            session_id=session.id,
            student_id=row.student_id,
            old_data=old_data,
            new_data={
                "absence_type": normalized_type,
                "reason": row.reason,
                "document_url": row.document_url,
                "is_justified": justified,
            },
        )
        return

    model = AttendanceAbsence(
        session_id=session.id,
        student_id=row.student_id,
        absence_type=normalized_type,
        reason=row.reason,
        document_url=row.document_url,
        is_justified=justified,
        marked_by=actor_user_id,
    )
    db.add(model)
    _audit(
        db,
        "ATTENDANCE_ABSENCE_CREATE",
        actor_user_id,
        session_id=session.id,
        student_id=row.student_id,
        new_data={
            "absence_type": normalized_type,
            "reason": row.reason,
            "document_url": row.document_url,
            "is_justified": justified,
        },
    )


def bulk_upsert_absences(
    db: Session,
    session_id: int,
    payload: AttendanceBulkAbsencePayload,
    actor_user_id: str,
    actor_role: str | None = None,
):
    session = db.get(AttendanceSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Attendance session not found")
    if session.status == "LOCKED":
        raise HTTPException(status_code=400, detail="Attendance session is locked")

    if (actor_role or "").upper() == "TEACHER":
        teacher_id = _resolve_teacher_id_for_user(db, actor_user_id)
        if not teacher_id:
            raise HTTPException(status_code=403, detail="Teacher profile not found")
        if session.subject_id is None or session.period_no is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Attendance session is missing subject_id or period_no. "
                    "Ask an admin to create a valid session before uploading absences."
                ),
            )
        _ensure_teacher_can_mark_attendance(
            db,
            teacher_id=teacher_id,
            class_section_id=session.class_section_id,
            academic_term_id=session.academic_term_id,
            attendance_date=session.attendance_date,
            subject_id=session.subject_id,
            period_no=session.period_no,
        )

    unique_rows = {row.student_id: row for row in payload.rows}.values()
    for row in unique_rows:
        _upsert_absence_row(db, session, row, actor_user_id)

    db.commit()
    return len(list(unique_rows))


def parse_excel_absence_rows(file: UploadFile) -> list[AttendanceAbsenceRow]:
    filename = (file.filename or "").lower()
    if not filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Only .xlsx files are allowed")

    content = file.file.read()
    if len(content) > MAX_UPLOAD_FILE_SIZE:
        raise HTTPException(status_code=400, detail="File too large (max 5MB)")

    try:
        workbook = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid or corrupted Excel file") from exc

    sheet = workbook.active
    if sheet.max_row > MAX_UPLOAD_ROWS:
        raise HTTPException(status_code=400, detail="Maximum 3000 rows allowed")

    headers = [cell.value for cell in sheet[1]]
    normalized = {
        str(name).strip().lower(): idx
        for idx, name in enumerate(headers)
        if name is not None and str(name).strip()
    }

    missing = REQUIRED_ATTENDANCE_HEADERS - set(normalized.keys())
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing required headers: {', '.join(sorted(missing))}")

    rows: list[AttendanceAbsenceRow] = []
    errors: list[str] = []

    for row_idx, row in enumerate(sheet.iter_rows(min_row=2), start=2):
        def _val(key: str):
            idx = normalized.get(key)
            if idx is None:
                return None
            return row[idx].value

        student_id = str(_val("student_id") or "").strip()
        absence_type = str(_val("absence_type") or "UNEXCUSED").strip().upper()
        reason_raw = _val("reason")
        reason = str(reason_raw).strip() if reason_raw is not None else None

        if not student_id:
            errors.append(f"Row {row_idx}: student_id is required")
            continue

        try:
            _validate_absence_type(absence_type)
        except HTTPException as exc:
            errors.append(f"Row {row_idx}: {exc.detail}")
            continue

        rows.append(
            AttendanceAbsenceRow(
                student_id=student_id,
                absence_type=absence_type,
                reason=reason,
            )
        )

    if errors:
        raise HTTPException(status_code=400, detail={"message": "Excel validation failed", "errors": errors[:100]})

    return rows


def override_absence(db: Session, absence_id: int, payload: AttendanceOverridePayload, actor_user_id: str):
    absence = db.get(AttendanceAbsence, absence_id)
    if not absence:
        raise HTTPException(status_code=404, detail="Absence record not found")

    old_type = absence.absence_type
    new_type = _validate_absence_type(payload.new_absence_type)

    absence.absence_type = new_type
    absence.reason = payload.override_reason
    absence.is_justified = new_type in {"JUSTIFIED", "MEDICAL", "HOLIDAY", "SPECIAL_LEAVE"}

    db.add(
        AttendanceOverride(
            absence_id=absence_id,
            old_absence_type=old_type,
            new_absence_type=new_type,
            override_reason=payload.override_reason,
            approved_by=actor_user_id,
        )
    )

    _audit(
        db,
        "ATTENDANCE_OVERRIDE",
        actor_user_id,
        session_id=absence.session_id,
        student_id=absence.student_id,
        old_data={"absence_type": old_type},
        new_data={"absence_type": new_type, "reason": payload.override_reason},
    )

    db.commit()
    db.refresh(absence)
    return absence


def get_student_attendance_history(db: Session, student_id: str, page: int, page_size: int):
    query = (
        db.query(AttendanceAbsence, AttendanceSession)
        .join(AttendanceSession, AttendanceSession.id == AttendanceAbsence.session_id)
        .filter(AttendanceAbsence.student_id == student_id)
        .order_by(AttendanceSession.attendance_date.desc(), AttendanceSession.id.desc())
    )

    total = query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()

    data = []
    for absence, session in rows:
        data.append(
            {
                "absence_id": absence.id,
                "session_id": session.id,
                "attendance_date": session.attendance_date,
                "class_section_id": session.class_section_id,
                "academic_term_id": session.academic_term_id,
                "subject_id": session.subject_id,
                "period_no": session.period_no,
                "absence_type": absence.absence_type,
                "reason": absence.reason,
                "is_justified": absence.is_justified,
            }
        )

    return total, data


def get_student_attendance_summary(db: Session, student_id: str, class_section_id: int, academic_term_id: int):
    total_sessions = (
        db.query(func.count(AttendanceSession.id))
        .filter(
            AttendanceSession.class_section_id == class_section_id,
            AttendanceSession.academic_term_id == academic_term_id,
        )
        .scalar()
    ) or 0

    absent_sessions = (
        db.query(func.count(AttendanceAbsence.id))
        .join(AttendanceSession, AttendanceSession.id == AttendanceAbsence.session_id)
        .filter(
            AttendanceAbsence.student_id == student_id,
            AttendanceSession.class_section_id == class_section_id,
            AttendanceSession.academic_term_id == academic_term_id,
        )
        .scalar()
    ) or 0

    present_sessions = max(total_sessions - absent_sessions, 0)
    attendance_percent = Decimal("100.00")
    if total_sessions > 0:
        attendance_percent = (Decimal(present_sessions) * Decimal("100.00") / Decimal(total_sessions)).quantize(Decimal("0.01"))

    setting = get_attendance_setting(db, class_section_id)
    min_required = Decimal(setting.min_attendance_percent)
    status = "OK" if attendance_percent >= min_required else "BELOW_MINIMUM"

    return {
        "student_id": student_id,
        "total_sessions": total_sessions,
        "absent_sessions": absent_sessions,
        "attendance_percent": attendance_percent,
        "min_required_percent": min_required,
        "status": status,
    }

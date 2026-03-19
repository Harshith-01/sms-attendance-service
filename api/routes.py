from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from sqlalchemy import func as sa_func, text
from sqlalchemy.orm import Session

from core.database import get_db
from core.security import require_role
from schemas.dto import (
    AttendanceBulkAbsencePayload,
    AttendanceOverridePayload,
    AttendanceSessionCreate,
    AttendanceSessionOut,
    AttendanceSettingOut,
    AttendanceSettingUpsert,
    StudentAttendanceReportFilters,
    TeacherAttendanceBulkCreate,
    TeacherAttendanceCreate,
    TeacherAttendanceReportFilters,
    TeacherLeaveCreate,
    TeacherLeaveDecision,
    MessageResponse,
    PagedResponse,
    TimetableEntryCreate,
    TimetableEntryOut,
    TimetablePeriodCreate,
    TimetablePeriodOut,
)
from services import attendance_timetable_service


router = APIRouter(prefix="/timetable-attendance", tags=["Timetable Attendance Service"])


@router.post("/periods", response_model=TimetablePeriodOut)
def create_period(
    payload: TimetablePeriodCreate,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "TEACHER"])),
):
    return attendance_timetable_service.create_period(db, payload, user["user_id"])


@router.get("/periods", response_model=list[TimetablePeriodOut])
def list_periods(
    class_section_id: int,
    academic_term_id: int,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "TEACHER", "STUDENT", "SERVICE"])),
):
    return attendance_timetable_service.list_periods(db, class_section_id, academic_term_id)


@router.post("/entries", response_model=TimetableEntryOut)
def create_timetable_entry(
    payload: TimetableEntryCreate,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "TEACHER"])),
):
    return attendance_timetable_service.create_timetable_entry(db, payload, user["user_id"])


@router.get("/entries/class/{class_section_id}", response_model=PagedResponse)
def list_class_timetable(
    class_section_id: int,
    academic_term_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "TEACHER", "STUDENT", "SERVICE"])),
):
    rows = attendance_timetable_service.list_class_timetable(db, class_section_id, academic_term_id)
    total = len(rows)
    start = (page - 1) * page_size
    end = start + page_size
    return {"page": page, "page_size": page_size, "total": total, "data": rows[start:end]}


@router.get("/entries/teacher/{teacher_id}", response_model=PagedResponse)
def list_teacher_timetable(
    teacher_id: str,
    academic_term_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "TEACHER", "SERVICE"])),
):
    rows = attendance_timetable_service.list_teacher_timetable(db, teacher_id, academic_term_id)
    total = len(rows)
    start = (page - 1) * page_size
    end = start + page_size
    return {"page": page, "page_size": page_size, "total": total, "data": rows[start:end]}


@router.put("/attendance/settings", response_model=AttendanceSettingOut)
def upsert_attendance_setting(
    payload: AttendanceSettingUpsert,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN"])),
):
    return attendance_timetable_service.upsert_attendance_setting(db, payload, user["user_id"])


@router.get("/attendance/settings/{class_section_id}", response_model=AttendanceSettingOut)
def get_attendance_setting(
    class_section_id: int,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "TEACHER", "SERVICE"])),
):
    return attendance_timetable_service.get_attendance_setting(db, class_section_id)


@router.post("/attendance/sessions", response_model=AttendanceSessionOut)
def create_attendance_session(
    payload: AttendanceSessionCreate,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "TEACHER"])),
):
    return attendance_timetable_service.create_attendance_session(db, payload, user["user_id"], user.get("role"))


@router.post("/attendance/sessions/{session_id}/absences/bulk", response_model=MessageResponse)
def bulk_upsert_absences(
    session_id: int,
    payload: AttendanceBulkAbsencePayload,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "TEACHER"])),
):
    count = attendance_timetable_service.bulk_upsert_absences(
        db,
        session_id,
        payload,
        user["user_id"],
        user.get("role"),
    )
    return {"message": f"Absence rows processed: {count}"}


@router.post("/attendance/sessions/{session_id}/absences/upload", response_model=MessageResponse)
def upload_absences_excel(
    session_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "TEACHER"])),
):
    rows = attendance_timetable_service.parse_excel_absence_rows(file)
    payload = AttendanceBulkAbsencePayload(rows=rows)
    count = attendance_timetable_service.bulk_upsert_absences(
        db,
        session_id,
        payload,
        user["user_id"],
        user.get("role"),
    )
    return {"message": f"Excel rows processed: {count}"}


@router.patch("/attendance/absences/{absence_id}/override", response_model=MessageResponse)
def override_absence(
    absence_id: int,
    payload: AttendanceOverridePayload,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN"])),
):
    attendance_timetable_service.override_absence(db, absence_id, payload, user["user_id"])
    return {"message": "Attendance override applied"}


@router.get("/attendance/students/{student_id}/history", response_model=PagedResponse)
def student_attendance_history(
    student_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "STUDENT", "SERVICE"])),
):
    total, rows = attendance_timetable_service.get_student_attendance_history(db, student_id, page, page_size)
    return {"page": page, "page_size": page_size, "total": total, "data": rows}


@router.get("/attendance/students/{student_id}/summary")
def student_attendance_summary(
    student_id: str,
    class_section_id: int,
    academic_term_id: int,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "STUDENT", "SERVICE"])),
):
    return attendance_timetable_service.get_student_attendance_summary(
        db,
        student_id=student_id,
        class_section_id=class_section_id,
        academic_term_id=academic_term_id,
    )


# =====================================================================
# ATTENDANCE ANALYTICS
# =====================================================================

@router.get("/attendance/analytics/class/{class_section_id}")
def class_attendance_analytics(
    class_section_id: int,
    academic_term_id: int,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "TEACHER", "SERVICE"])),
):
    """
    Class-level attendance analytics for a given term.
    Returns total sessions, per-student present/absent counts, attendance %, and a
    low-attendance list (students below minimum threshold).
    """
    from models.sql_models import (
        AttendanceAbsence,
        AttendanceSession,
        AttendanceSetting,
        StudentRef,
    )

    # Total sessions for this class+term
    total_sessions = (
        db.query(sa_func.count(AttendanceSession.id))
        .filter(
            AttendanceSession.class_section_id == class_section_id,
            AttendanceSession.academic_term_id == academic_term_id,
        )
        .scalar()
    ) or 0

    if total_sessions == 0:
        return {
            "class_section_id": class_section_id,
            "academic_term_id": academic_term_id,
            "total_sessions": 0,
            "students": [],
            "low_attendance": [],
            "avg_attendance_percent": None,
        }

    # Min attendance threshold for this class
    setting = (
        db.query(AttendanceSetting)
        .filter(AttendanceSetting.class_section_id == class_section_id)
        .first()
    )
    min_pct = float(setting.min_attendance_percent) if setting else 75.0

    # Absence counts per student
    absence_rows = (
        db.query(
            AttendanceAbsence.student_id,
            sa_func.count(AttendanceAbsence.id).label("absences"),
        )
        .join(AttendanceSession, AttendanceSession.id == AttendanceAbsence.session_id)
        .filter(
            AttendanceSession.class_section_id == class_section_id,
            AttendanceSession.academic_term_id == academic_term_id,
        )
        .group_by(AttendanceAbsence.student_id)
        .all()
    )

    absence_map = {r.student_id: r.absences for r in absence_rows}

    # Get all students enrolled in this class section via their absences; if no absences
    # we can only surface students who have had at least one absence recorded.
    students_data = []
    total_pct_sum = 0.0

    for student_id, absences in absence_map.items():
        present = total_sessions - absences
        pct = round((present / total_sessions) * 100, 2) if total_sessions else 0.0
        total_pct_sum += pct
        students_data.append({
            "student_id": student_id,
            "total_sessions": total_sessions,
            "present": present,
            "absent": absences,
            "attendance_percent": pct,
            "is_low_attendance": pct < min_pct,
        })

    # Students with 0 absences still have 100% — not in absence_map
    # We cannot enumerate all enrolled students without cross-service call,
    # so we only return students who have at least one absence record.
    avg_pct = round(total_pct_sum / len(students_data), 2) if students_data else None
    low_attendance = [s for s in students_data if s["is_low_attendance"]]

    return {
        "class_section_id": class_section_id,
        "academic_term_id": academic_term_id,
        "total_sessions": total_sessions,
        "min_attendance_threshold_percent": min_pct,
        "avg_attendance_percent": avg_pct,
        "students_with_absences": len(students_data),
        "students": sorted(students_data, key=lambda x: x["attendance_percent"]),
        "low_attendance_count": len(low_attendance),
        "low_attendance": low_attendance,
    }


@router.get("/attendance/analytics/school")
def school_attendance_analytics(
    academic_term_id: int,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "SERVICE"])),
):
    """
    School-wide attendance analytics for a given term.
    Returns total sessions, total absence records, breakdown by class section.
    """
    from models.sql_models import AttendanceAbsence, AttendanceSession

    # Total sessions across the whole school for this term
    total_sessions = (
        db.query(sa_func.count(AttendanceSession.id))
        .filter(AttendanceSession.academic_term_id == academic_term_id)
        .scalar()
    ) or 0

    # Total absence records
    total_absences = (
        db.query(sa_func.count(AttendanceAbsence.id))
        .join(AttendanceSession, AttendanceSession.id == AttendanceAbsence.session_id)
        .filter(AttendanceSession.academic_term_id == academic_term_id)
        .scalar()
    ) or 0

    # Breakdown per class section: sessions + absences
    class_breakdown_q = (
        db.query(
            AttendanceSession.class_section_id,
            sa_func.count(AttendanceSession.id).label("sessions"),
        )
        .filter(AttendanceSession.academic_term_id == academic_term_id)
        .group_by(AttendanceSession.class_section_id)
        .all()
    )

    absence_by_class_q = (
        db.query(
            AttendanceSession.class_section_id,
            sa_func.count(AttendanceAbsence.id).label("absences"),
        )
        .join(AttendanceAbsence, AttendanceAbsence.session_id == AttendanceSession.id)
        .filter(AttendanceSession.academic_term_id == academic_term_id)
        .group_by(AttendanceSession.class_section_id)
        .all()
    )

    absence_class_map = {r.class_section_id: r.absences for r in absence_by_class_q}

    class_breakdown = []
    for r in class_breakdown_q:
        absences = absence_class_map.get(r.class_section_id, 0)
        # Total student-slots = sessions * students; we approximate avg pct from absences
        class_breakdown.append({
            "class_section_id": r.class_section_id,
            "total_sessions": r.sessions,
            "total_absence_records": absences,
        })

    return {
        "academic_term_id": academic_term_id,
        "total_sessions_school": total_sessions,
        "total_absence_records": total_absences,
        "class_breakdown": sorted(class_breakdown, key=lambda x: x["class_section_id"]),
    }


def _resolve_teacher_id_for_actor(db: Session, user: dict) -> str | None:
    actor_role = (user.get("role") or "").upper()
    if actor_role != "TEACHER":
        return None
    actor_user_id = user.get("user_id") or user.get("sub")
    if not actor_user_id:
        return None
    row = db.execute(text("SELECT id FROM teachers WHERE user_id = :user_id LIMIT 1"), {"user_id": actor_user_id}).fetchone()
    return row[0] if row else None


@router.post("/attendance/teachers/mark", response_model=MessageResponse)
def mark_teacher_attendance(
    payload: TeacherAttendanceCreate,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "NON_TEACHING_STAFF", "TEACHER"])),
):
    from models.sql_models import AttendanceAuditLog, TeacherAttendance

    actor_user_id = user.get("user_id") or user.get("sub")
    actor_role = (user.get("role") or "").upper()
    teacher_id = payload.teacher_id

    if actor_role == "TEACHER":
        own_teacher_id = _resolve_teacher_id_for_actor(db, user)
        if not own_teacher_id or own_teacher_id != teacher_id:
            raise HTTPException(403, "Teachers can only mark their own attendance")

    normalized = payload.status.upper()
    if normalized not in {"PRESENT", "ABSENT", "LATE", "ON_LEAVE"}:
        raise HTTPException(400, "Invalid status")

    row = (
        db.query(TeacherAttendance)
        .filter(
            TeacherAttendance.teacher_id == teacher_id,
            TeacherAttendance.attendance_date == payload.attendance_date,
        )
        .first()
    )

    if row:
        old = {"status": row.status, "notes": row.notes}
        row.status = normalized
        row.notes = payload.notes
        action = "TEACHER_ATTENDANCE_UPDATE"
    else:
        row = TeacherAttendance(
            teacher_id=teacher_id,
            attendance_date=payload.attendance_date,
            status=normalized,
            notes=payload.notes,
            marked_by=actor_user_id,
        )
        db.add(row)
        old = None
        action = "TEACHER_ATTENDANCE_CREATE"

    db.add(
        AttendanceAuditLog(
            action=action,
            actor_user_id=actor_user_id,
            old_data=old,
            new_data={"teacher_id": teacher_id, "date": str(payload.attendance_date), "status": normalized},
        )
    )
    db.commit()

    return {"message": "Teacher attendance saved"}


@router.post("/attendance/teachers/bulk-mark", response_model=MessageResponse)
def bulk_mark_teacher_attendance(
    payload: TeacherAttendanceBulkCreate,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "NON_TEACHING_STAFF"])),
):
    from models.sql_models import AttendanceAuditLog, TeacherAttendance

    actor_user_id = user.get("user_id") or user.get("sub")
    processed = 0
    for item in payload.rows:
        normalized = item.status.upper()
        if normalized not in {"PRESENT", "ABSENT", "LATE", "ON_LEAVE"}:
            raise HTTPException(400, f"Invalid status for teacher {item.teacher_id}")

        row = (
            db.query(TeacherAttendance)
            .filter(
                TeacherAttendance.teacher_id == item.teacher_id,
                TeacherAttendance.attendance_date == item.attendance_date,
            )
            .first()
        )
        if row:
            row.status = normalized
            row.notes = item.notes
        else:
            db.add(
                TeacherAttendance(
                    teacher_id=item.teacher_id,
                    attendance_date=item.attendance_date,
                    status=normalized,
                    notes=item.notes,
                    marked_by=actor_user_id,
                )
            )
        processed += 1

    db.add(
        AttendanceAuditLog(
            action="TEACHER_ATTENDANCE_BULK_MARK",
            actor_user_id=actor_user_id,
            new_data={"rows": processed},
        )
    )
    db.commit()
    return {"message": f"Teacher attendance rows processed: {processed}"}


@router.post("/attendance/teachers/leave-requests", response_model=MessageResponse)
def create_teacher_leave_request(
    payload: TeacherLeaveCreate,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "TEACHER"])),
):
    from models.sql_models import AttendanceAuditLog, TeacherLeaveRequest

    actor_user_id = user.get("user_id") or user.get("sub")
    actor_role = (user.get("role") or "").upper()

    if payload.end_date < payload.start_date:
        raise HTTPException(400, "end_date cannot be before start_date")

    if actor_role == "TEACHER":
        own_teacher_id = _resolve_teacher_id_for_actor(db, user)
        if not own_teacher_id or own_teacher_id != payload.teacher_id:
            raise HTTPException(403, "Teachers can only request leave for themselves")

    leave_type = payload.leave_type.upper()
    if leave_type not in {"CASUAL", "SICK", "EARNED", "UNPAID", "OTHER"}:
        raise HTTPException(400, "Invalid leave_type")

    row = TeacherLeaveRequest(
        teacher_id=payload.teacher_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        leave_type=leave_type,
        reason=payload.reason,
        requested_by=actor_user_id,
        status="PENDING",
    )
    db.add(row)
    db.flush()

    db.add(
        AttendanceAuditLog(
            action="TEACHER_LEAVE_REQUEST_CREATE",
            actor_user_id=actor_user_id,
            new_data={"leave_id": row.id, "teacher_id": payload.teacher_id, "leave_type": leave_type},
        )
    )
    db.commit()
    return {"message": "Leave request submitted"}


@router.patch("/attendance/teachers/leave-requests/{leave_id}", response_model=MessageResponse)
def decide_teacher_leave_request(
    leave_id: int,
    payload: TeacherLeaveDecision,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN"])),
):
    from models.sql_models import AttendanceAuditLog, TeacherLeaveRequest

    actor_user_id = user.get("user_id") or user.get("sub")
    row = db.query(TeacherLeaveRequest).filter(TeacherLeaveRequest.id == leave_id).first()
    if not row:
        raise HTTPException(404, "Leave request not found")

    new_status = payload.status.upper()
    if new_status not in {"APPROVED", "REJECTED", "CANCELLED"}:
        raise HTTPException(400, "Invalid status")

    old = {"status": row.status, "approved_by": row.approved_by}
    row.status = new_status
    row.remarks = payload.remarks
    row.approved_by = actor_user_id
    row.approved_at = datetime.now(timezone.utc).replace(tzinfo=None)

    db.add(
        AttendanceAuditLog(
            action="TEACHER_LEAVE_REQUEST_DECISION",
            actor_user_id=actor_user_id,
            old_data=old,
            new_data={"leave_id": leave_id, "status": new_status},
        )
    )
    db.commit()
    return {"message": "Leave request updated"}


@router.get("/attendance/teachers/{teacher_id}/summary")
def get_teacher_attendance_summary(
    teacher_id: str,
    start_date: date,
    end_date: date,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "NON_TEACHING_STAFF", "TEACHER", "SERVICE"])),
):
    from models.sql_models import TeacherAttendance

    role = (user.get("role") or "").upper()
    if role == "TEACHER":
        own_teacher_id = _resolve_teacher_id_for_actor(db, user)
        if not own_teacher_id or own_teacher_id != teacher_id:
            raise HTTPException(403, "Teachers can only read their own attendance summary")

    rows = (
        db.query(TeacherAttendance)
        .filter(
            TeacherAttendance.teacher_id == teacher_id,
            TeacherAttendance.attendance_date >= start_date,
            TeacherAttendance.attendance_date <= end_date,
        )
        .all()
    )
    total = len(rows)
    present = len([r for r in rows if r.status in {"PRESENT", "LATE"}])
    absent = len([r for r in rows if r.status == "ABSENT"])
    on_leave = len([r for r in rows if r.status == "ON_LEAVE"])
    percent = round((present / total) * 100, 2) if total > 0 else None
    return {
        "teacher_id": teacher_id,
        "start_date": start_date,
        "end_date": end_date,
        "total_days": total,
        "present_days": present,
        "absent_days": absent,
        "leave_days": on_leave,
        "attendance_percent": percent,
    }


@router.post("/attendance/reports/teachers")
def teacher_attendance_report(
    payload: TeacherAttendanceReportFilters,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "NON_TEACHING_STAFF", "SERVICE"])),
):
    from models.sql_models import TeacherAttendance

    if payload.end_date < payload.start_date:
        raise HTTPException(400, "end_date cannot be before start_date")

    query = db.query(TeacherAttendance).filter(
        TeacherAttendance.attendance_date >= payload.start_date,
        TeacherAttendance.attendance_date <= payload.end_date,
    )
    if payload.teacher_id:
        query = query.filter(TeacherAttendance.teacher_id == payload.teacher_id)

    rows = query.all()
    grouped: dict[str, dict] = {}
    for row in rows:
        item = grouped.setdefault(
            row.teacher_id,
            {"teacher_id": row.teacher_id, "total_days": 0, "present_days": 0, "absent_days": 0, "leave_days": 0},
        )
        item["total_days"] += 1
        if row.status in {"PRESENT", "LATE"}:
            item["present_days"] += 1
        elif row.status == "ABSENT":
            item["absent_days"] += 1
        elif row.status == "ON_LEAVE":
            item["leave_days"] += 1

    result = []
    for value in grouped.values():
        value["attendance_percent"] = round((value["present_days"] / value["total_days"]) * 100, 2) if value["total_days"] else None
        result.append(value)

    return {
        "start_date": payload.start_date,
        "end_date": payload.end_date,
        "total_teachers": len(result),
        "records": sorted(result, key=lambda x: x["teacher_id"]),
    }


@router.post("/attendance/reports/students")
def student_attendance_report(
    payload: StudentAttendanceReportFilters,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "SERVICE"])),
):
    from models.sql_models import AttendanceAbsence, AttendanceSession

    if payload.end_date < payload.start_date:
        raise HTTPException(400, "end_date cannot be before start_date")

    session_q = db.query(AttendanceSession).filter(
        AttendanceSession.attendance_date >= payload.start_date,
        AttendanceSession.attendance_date <= payload.end_date,
    )
    if payload.class_section_id is not None:
        session_q = session_q.filter(AttendanceSession.class_section_id == payload.class_section_id)
    if payload.academic_term_id is not None:
        session_q = session_q.filter(AttendanceSession.academic_term_id == payload.academic_term_id)

    sessions = session_q.all()
    if not sessions:
        return {
            "start_date": payload.start_date,
            "end_date": payload.end_date,
            "records": [],
            "total_students": 0,
        }

    session_ids = [s.id for s in sessions]
    absences = (
        db.query(AttendanceAbsence)
        .filter(AttendanceAbsence.session_id.in_(session_ids))
        .all()
    )

    absence_map: dict[str, int] = {}
    session_count_by_student: dict[str, int] = {}
    sessions_by_class_term: dict[tuple[int, int], int] = {}
    for s in sessions:
        key = (s.class_section_id, s.academic_term_id)
        sessions_by_class_term[key] = sessions_by_class_term.get(key, 0) + 1

    for a in absences:
        absence_map[a.student_id] = absence_map.get(a.student_id, 0) + 1

    for a in absences:
        session = next((x for x in sessions if x.id == a.session_id), None)
        if not session:
            continue
        key = (a.student_id, session.class_section_id, session.academic_term_id)
        session_count_by_student[a.student_id] = max(
            session_count_by_student.get(a.student_id, 0),
            sessions_by_class_term.get((session.class_section_id, session.academic_term_id), 0),
        )

    records = []
    for student_id, absent in absence_map.items():
        total = session_count_by_student.get(student_id, 0)
        present = max(total - absent, 0)
        records.append(
            {
                "student_id": student_id,
                "total_sessions": total,
                "present_sessions": present,
                "absent_sessions": absent,
                "attendance_percent": round((present / total) * 100, 2) if total else None,
            }
        )

    return {
        "start_date": payload.start_date,
        "end_date": payload.end_date,
        "records": sorted(records, key=lambda x: x["student_id"]),
        "total_students": len(records),
    }

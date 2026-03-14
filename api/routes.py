from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from sqlalchemy import func as sa_func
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

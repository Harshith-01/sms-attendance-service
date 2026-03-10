from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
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
    return attendance_timetable_service.create_attendance_session(db, payload, user["user_id"])


@router.post("/attendance/sessions/{session_id}/absences/bulk", response_model=MessageResponse)
def bulk_upsert_absences(
    session_id: int,
    payload: AttendanceBulkAbsencePayload,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role(["ADMIN", "TEACHER"])),
):
    count = attendance_timetable_service.bulk_upsert_absences(db, session_id, payload, user["user_id"])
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
    count = attendance_timetable_service.bulk_upsert_absences(db, session_id, payload, user["user_id"])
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

from datetime import date, time
from decimal import Decimal
from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class StrictBase(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


ShortStr20 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)]
ShortStr30 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=30)]
ShortStr50 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)]
LongStr500 = Annotated[str, StringConstraints(max_length=500)]


class MessageResponse(StrictBase):
    message: str


class PagedResponse(StrictBase):
    page: int
    page_size: int
    total: int
    data: list


class TimetablePeriodCreate(StrictBase):
    academic_term_id: int
    class_section_id: int
    weekday: int = Field(ge=1, le=7)
    period_no: int = Field(ge=1, le=20)
    start_time: time
    end_time: time
    period_type: ShortStr20 = "CLASS"


class TimetablePeriodOut(StrictBase):
    id: int
    academic_term_id: int
    class_section_id: int
    weekday: int
    period_no: int
    start_time: time
    end_time: time
    period_type: str


class TimetableEntryCreate(StrictBase):
    academic_term_id: int
    class_section_id: int
    weekday: int = Field(ge=1, le=7)
    period_no: int = Field(ge=1, le=20)
    subject_id: int
    teacher_id: ShortStr20
    room_code: Optional[ShortStr30] = None
    entry_type: ShortStr20 = "REGULAR"


class TimetableEntryOut(StrictBase):
    id: int
    academic_term_id: int
    class_section_id: int
    weekday: int
    period_no: int
    subject_id: int
    teacher_id: str
    room_code: Optional[str] = None
    entry_type: str
    is_active: bool


class AttendanceSettingUpsert(StrictBase):
    class_section_id: int
    min_attendance_percent: Decimal = Field(ge=0, le=100)
    require_justification: bool = True
    allow_medical_leave: bool = True
    lock_after_days: int = Field(ge=0, le=120)
    correction_window_days: int = Field(ge=0, le=30)
    special_leave_types: list[str] = Field(default_factory=list)


class AttendanceSettingOut(StrictBase):
    id: int
    class_section_id: int
    min_attendance_percent: Decimal
    require_justification: bool
    allow_medical_leave: bool
    lock_after_days: int
    correction_window_days: int
    special_leave_types: Optional[dict] = None


class AttendanceSessionCreate(StrictBase):
    class_section_id: int
    academic_term_id: int
    subject_id: Optional[int] = None
    attendance_date: date
    period_no: Optional[int] = Field(default=None, ge=1, le=20)
    source: ShortStr20 = "MANUAL"


class AttendanceSessionOut(StrictBase):
    id: int
    class_section_id: int
    academic_term_id: int
    subject_id: Optional[int] = None
    attendance_date: date
    period_no: Optional[int] = None
    status: str
    source: str


class AttendanceAbsenceRow(StrictBase):
    student_id: ShortStr20
    absence_type: ShortStr20 = "UNEXCUSED"
    reason: Optional[LongStr500] = None
    document_url: Optional[LongStr500] = None


class AttendanceBulkAbsencePayload(StrictBase):
    rows: list[AttendanceAbsenceRow] = Field(min_length=1, max_length=1000)


class AttendanceOverridePayload(StrictBase):
    new_absence_type: ShortStr20
    override_reason: LongStr500


class AttendanceAbsenceOut(StrictBase):
    id: int
    session_id: int
    student_id: str
    absence_type: str
    reason: Optional[str] = None
    document_url: Optional[str] = None
    is_justified: bool


class AttendanceSummaryOut(StrictBase):
    student_id: str
    total_sessions: int
    absent_sessions: int
    attendance_percent: Decimal
    min_required_percent: Decimal
    status: str


class TeacherAttendanceCreate(StrictBase):
    teacher_id: ShortStr20
    attendance_date: date
    status: ShortStr20 = "PRESENT"
    notes: Optional[LongStr500] = None


class TeacherAttendanceBulkRow(StrictBase):
    teacher_id: ShortStr20
    attendance_date: date
    status: ShortStr20 = "PRESENT"
    notes: Optional[LongStr500] = None


class TeacherAttendanceBulkCreate(StrictBase):
    rows: list[TeacherAttendanceBulkRow] = Field(min_length=1, max_length=2000)


class TeacherLeaveCreate(StrictBase):
    teacher_id: ShortStr20
    start_date: date
    end_date: date
    leave_type: ShortStr30 = "CASUAL"
    reason: LongStr500


class TeacherLeaveDecision(StrictBase):
    status: ShortStr20
    remarks: Optional[LongStr500] = None


class TeacherAttendanceReportFilters(StrictBase):
    start_date: date
    end_date: date
    teacher_id: Optional[ShortStr20] = None


class StudentAttendanceReportFilters(StrictBase):
    start_date: date
    end_date: date
    class_section_id: Optional[int] = None
    academic_term_id: Optional[int] = None

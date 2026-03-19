-- SQL-first migration: timetable + attendance + role hierarchy additions
-- Safe for repeated execution where possible.

BEGIN;

-- ------------------------------------------------------------------
-- Role hierarchy expansion
-- ------------------------------------------------------------------
INSERT INTO public.roles (role_name)
SELECT 'SUPERADMIN'
WHERE NOT EXISTS (SELECT 1 FROM public.roles WHERE role_name = 'SUPERADMIN');

-- ------------------------------------------------------------------
-- Timetable tables
-- ------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.timetable_periods (
    id SERIAL PRIMARY KEY,
    academic_term_id INT NOT NULL REFERENCES public.academic_terms(id) ON DELETE CASCADE,
    class_section_id INT NOT NULL REFERENCES public.class_sections(id) ON DELETE CASCADE,
    weekday SMALLINT NOT NULL,
    period_no SMALLINT NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    period_type VARCHAR(20) NOT NULL DEFAULT 'CLASS',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by VARCHAR(20) REFERENCES public.users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_timetable_period_weekday CHECK (weekday BETWEEN 1 AND 7),
    CONSTRAINT chk_timetable_period_time CHECK (end_time > start_time),
    CONSTRAINT chk_timetable_period_type CHECK (period_type IN ('CLASS','BREAK')),
    CONSTRAINT uq_timetable_period_slot UNIQUE (academic_term_id, class_section_id, weekday, period_no)
);

CREATE TABLE IF NOT EXISTS public.timetable_entries (
    id BIGSERIAL PRIMARY KEY,
    academic_term_id INT NOT NULL REFERENCES public.academic_terms(id) ON DELETE CASCADE,
    class_section_id INT NOT NULL REFERENCES public.class_sections(id) ON DELETE CASCADE,
    weekday SMALLINT NOT NULL,
    period_no SMALLINT NOT NULL,
    subject_id INT NOT NULL REFERENCES public.subjects(id) ON DELETE RESTRICT,
    teacher_id VARCHAR(20) NOT NULL REFERENCES public.teachers(id) ON DELETE RESTRICT,
    room_code VARCHAR(30),
    entry_type VARCHAR(20) NOT NULL DEFAULT 'REGULAR',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by VARCHAR(20) REFERENCES public.users(id) ON DELETE SET NULL,
    updated_by VARCHAR(20) REFERENCES public.users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_timetable_entry_weekday CHECK (weekday BETWEEN 1 AND 7),
    CONSTRAINT chk_timetable_entry_type CHECK (entry_type IN ('REGULAR','EXTRA','SUBSTITUTE')),
    CONSTRAINT uq_timetable_class_slot UNIQUE (academic_term_id, class_section_id, weekday, period_no)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_timetable_teacher_slot
ON public.timetable_entries (academic_term_id, teacher_id, weekday, period_no)
WHERE is_active = TRUE;

CREATE UNIQUE INDEX IF NOT EXISTS idx_timetable_room_slot
ON public.timetable_entries (academic_term_id, room_code, weekday, period_no)
WHERE is_active = TRUE AND room_code IS NOT NULL;

-- ------------------------------------------------------------------
-- Attendance tables
-- ------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.attendance_settings (
    id BIGSERIAL PRIMARY KEY,
    class_section_id INT NOT NULL UNIQUE REFERENCES public.class_sections(id) ON DELETE CASCADE,
    min_attendance_percent NUMERIC(5,2) NOT NULL DEFAULT 75,
    require_justification BOOLEAN NOT NULL DEFAULT TRUE,
    allow_medical_leave BOOLEAN NOT NULL DEFAULT TRUE,
    lock_after_days INT NOT NULL DEFAULT 7,
    correction_window_days INT NOT NULL DEFAULT 2,
    special_leave_types JSONB,
    created_by VARCHAR(20) REFERENCES public.users(id) ON DELETE SET NULL,
    updated_by VARCHAR(20) REFERENCES public.users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_attendance_min_percent CHECK (min_attendance_percent >= 0 AND min_attendance_percent <= 100),
    CONSTRAINT chk_attendance_lock_days CHECK (lock_after_days >= 0),
    CONSTRAINT chk_attendance_correction_days CHECK (correction_window_days >= 0)
);

CREATE TABLE IF NOT EXISTS public.attendance_sessions (
    id BIGSERIAL PRIMARY KEY,
    class_section_id INT NOT NULL REFERENCES public.class_sections(id) ON DELETE CASCADE,
    academic_term_id INT NOT NULL REFERENCES public.academic_terms(id) ON DELETE CASCADE,
    subject_id INT REFERENCES public.subjects(id) ON DELETE SET NULL,
    attendance_date DATE NOT NULL,
    period_no SMALLINT,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    source VARCHAR(20) NOT NULL DEFAULT 'MANUAL',
    marked_by VARCHAR(20) NOT NULL REFERENCES public.users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_attendance_session_status CHECK (status IN ('OPEN','LOCKED')),
    CONSTRAINT chk_attendance_session_source CHECK (source IN ('MANUAL','BULK','EXCEL')),
    CONSTRAINT uq_attendance_session_slot UNIQUE (class_section_id, academic_term_id, subject_id, attendance_date, period_no)
);

CREATE INDEX IF NOT EXISTS idx_attendance_sessions_class_date
ON public.attendance_sessions (class_section_id, attendance_date);

CREATE TABLE IF NOT EXISTS public.attendance_absences (
    id BIGSERIAL PRIMARY KEY,
    session_id BIGINT NOT NULL REFERENCES public.attendance_sessions(id) ON DELETE CASCADE,
    student_id VARCHAR(20) NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
    absence_type VARCHAR(20) NOT NULL DEFAULT 'UNEXCUSED',
    reason TEXT,
    document_url TEXT,
    is_justified BOOLEAN NOT NULL DEFAULT FALSE,
    marked_by VARCHAR(20) NOT NULL REFERENCES public.users(id) ON DELETE SET NULL,
    marked_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_attendance_absence_type CHECK (absence_type IN ('UNEXCUSED','JUSTIFIED','MEDICAL','HOLIDAY','SPECIAL_LEAVE')),
    CONSTRAINT uq_attendance_absence_once UNIQUE (session_id, student_id)
);

CREATE INDEX IF NOT EXISTS idx_attendance_absences_student
ON public.attendance_absences (student_id, marked_at DESC);

CREATE TABLE IF NOT EXISTS public.attendance_overrides (
    id BIGSERIAL PRIMARY KEY,
    absence_id BIGINT NOT NULL REFERENCES public.attendance_absences(id) ON DELETE CASCADE,
    old_absence_type VARCHAR(20) NOT NULL,
    new_absence_type VARCHAR(20) NOT NULL,
    override_reason TEXT NOT NULL,
    approved_by VARCHAR(20) NOT NULL REFERENCES public.users(id) ON DELETE SET NULL,
    approved_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS public.attendance_audit_logs (
    id BIGSERIAL PRIMARY KEY,
    session_id BIGINT REFERENCES public.attendance_sessions(id) ON DELETE SET NULL,
    student_id VARCHAR(20) REFERENCES public.students(id) ON DELETE SET NULL,
    action VARCHAR(50) NOT NULL,
    actor_user_id VARCHAR(20) NOT NULL REFERENCES public.users(id) ON DELETE SET NULL,
    old_data JSONB,
    new_data JSONB,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_attendance_audit_logs_created
ON public.attendance_audit_logs (created_at DESC);

-- ------------------------------------------------------------------
-- Teacher attendance + leave management
-- ------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.teacher_attendance (
    id BIGSERIAL PRIMARY KEY,
    teacher_id VARCHAR(20) NOT NULL REFERENCES public.teachers(id) ON DELETE CASCADE,
    attendance_date DATE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PRESENT',
    notes TEXT,
    marked_by VARCHAR(20) NOT NULL REFERENCES public.users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_teacher_attendance_day UNIQUE (teacher_id, attendance_date),
    CONSTRAINT chk_teacher_attendance_status CHECK (status IN ('PRESENT','ABSENT','LATE','ON_LEAVE'))
);

CREATE INDEX IF NOT EXISTS idx_teacher_attendance_date
ON public.teacher_attendance (attendance_date);

CREATE TABLE IF NOT EXISTS public.teacher_leave_requests (
    id BIGSERIAL PRIMARY KEY,
    teacher_id VARCHAR(20) NOT NULL REFERENCES public.teachers(id) ON DELETE CASCADE,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    leave_type VARCHAR(30) NOT NULL DEFAULT 'CASUAL',
    reason TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    requested_by VARCHAR(20) NOT NULL REFERENCES public.users(id) ON DELETE SET NULL,
    approved_by VARCHAR(20) REFERENCES public.users(id) ON DELETE SET NULL,
    approved_at TIMESTAMP,
    remarks TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_teacher_leave_date_range CHECK (end_date >= start_date),
    CONSTRAINT chk_teacher_leave_status CHECK (status IN ('PENDING','APPROVED','REJECTED','CANCELLED')),
    CONSTRAINT chk_teacher_leave_type CHECK (leave_type IN ('CASUAL','SICK','EARNED','UNPAID','OTHER'))
);

CREATE INDEX IF NOT EXISTS idx_teacher_leave_status
ON public.teacher_leave_requests (status);

COMMIT;

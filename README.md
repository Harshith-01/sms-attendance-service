Initialize Attendance Service

## Overview

`attendance-service` provides timetable management and attendance tracking APIs used by admin, teacher, student, and internal service clients.

Local base URL: `http://127.0.0.1:8006`

API prefix: `/timetable-attendance`

Health endpoint: `/health`

## Features

- Timetable period management per class-section and term
- Timetable entry management (subject-teacher slot mapping)
- Class and teacher timetable listing with pagination
- Attendance policy settings per class-section
- Attendance session creation with locking rules
- Bulk absence upsert (JSON payload)
- Excel upload for absences (`.xlsx`)
- Admin-only absence override flow
- Student attendance history and summary endpoints
- Teacher attendance mark and bulk-mark endpoints
- Teacher leave request and approval workflow
- Teacher attendance summary and school-wide teacher attendance reports
- Class and school attendance analytics endpoints
- Teacher slot authorization for session creation and bulk absence upload

## Security and Guardrails

- JWT Bearer authentication
- Role-based access control (`ADMIN`, `TEACHER`, `STUDENT`, `NON_TEACHING_STAFF`, `SERVICE`)
- Internal service token support with caller identity header (`X-Internal-Service`)
- Global and route-level rate limiting via `slowapi`
- Trusted host middleware (`ALLOWED_HOSTS`)
- CORS restriction (`ALLOWED_ORIGINS`)
- Security headers middleware
- Request body size cap: `8 MB`

## Main API Endpoints

All routes are under `/timetable-attendance`.

- `POST /periods`
- `GET /periods`
- `POST /entries`
- `GET /entries/class/{class_section_id}`
- `GET /entries/teacher/{teacher_id}`
- `PUT /attendance/settings`
- `GET /attendance/settings/{class_section_id}`
- `POST /attendance/sessions`
- `POST /attendance/sessions/{session_id}/absences/bulk`
- `POST /attendance/sessions/{session_id}/absences/upload`
- `PATCH /attendance/absences/{absence_id}/override`
- `GET /attendance/students/{student_id}/history`
- `GET /attendance/students/{student_id}/summary`
- `POST /attendance/teachers/mark`
- `POST /attendance/teachers/bulk-mark`
- `POST /attendance/teachers/leave-requests`
- `PATCH /attendance/teachers/leave-requests/{leave_id}`
- `GET /attendance/teachers/{teacher_id}/summary`
- `GET /attendance/reports/teachers/school`
- `GET /attendance/analytics/class/{class_section_id}`
- `GET /attendance/analytics/school`

## Behavior Updates (2026)

- Teacher attendance operations are now timetable-bound.
	- When role is `TEACHER`, session creation and bulk uploads validate that the teacher is assigned to the same class/subject/period slot for the given date.
	- Teacher-created attendance sessions require both `subject_id` and `period_no`.
- Analytics endpoints were added for dashboard/reporting use:
	- Class analytics includes low-attendance detection against configured threshold.
	- School analytics provides term-level session/absence totals with class breakdown.
- Teacher attendance and leave management were added for operational HR/academic workflows:
	- Single and bulk teacher attendance marking supports `PRESENT`, `ABSENT`, `LATE`, `ON_LEAVE`.
	- Teachers can submit leave requests; admins can approve/reject/update leave lifecycle states.
	- Teacher summary/report endpoints expose present/absent/leave day rollups for dashboards.

## Environment Variables

Configure using `.env` in this folder.

- `DATABASE_URL` (required)
- `JWT_SECRET_KEY` or `SECRET_KEY` (one required)
- `ACCESS_TOKEN_EXPIRE_MINUTES` (default `60`)
- `ALLOWED_ORIGINS` (comma-separated)
- `ALLOWED_HOSTS` (comma-separated)
- `SERVICE_NAME` (default `timetable-attendance-service`)
- `INTERNAL_SERVICE_TOKEN`
- `INTERNAL_SERVICE_NAME`
- `INTERNAL_ALLOWED_SERVICES`

Reference: `.env.example`

## Local Setup

1. Create and activate virtual environment:

```bash
python -m venv .venv
source .venv/Scripts/activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Configure environment:

```bash
cp .env.example .env
```

4. Run service:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

Docker mapping exposes it as `8006` by default.

## Docker

Build and run locally:

```bash
docker build -t attendance-service:local .
docker run --rm -p 8006:8000 --env-file .env attendance-service:local
```

Production compose file: `docker-compose.prod.yml`

## Deployment

Deployment helper: `ops/deploy.sh`

Example:

```bash
sh ops/deploy.sh latest
```

The script pulls latest image and starts containers with compose.

## Operational Notes

- OpenAPI docs are available at `/docs` unless disabled by infrastructure.
- Health response:

```json
{"service":"timetable-attendance-service","status":"ok"}
```

- Ensure shared JWT/internal-token settings match other services.

## Production Readiness Checklist

- Use strong secrets for JWT and internal token
- Restrict allowed hosts/origins to production domains only
- Use managed Postgres with backups and monitoring
- Run behind TLS terminator/reverse proxy
- Enable centralized logs and alerts
- Complete full integration tests with auth, academic, student, teacher, assessment services
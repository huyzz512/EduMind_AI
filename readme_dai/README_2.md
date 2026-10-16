# EduMind AI - Backend Step 2

Backend FastAPI co API goc, health-check, cau hinh bien moi truong, CORS va pytest. 
Chua co ket noi database, API PDF, authentication hoac AI runtime.

## Windows - Command Prompt (tu goc repo)

```bat
cd /d E:\java1\EduMind_AI-main
copy backend\.env.example backend\.env
.\.venv\Scripts\python.exe -m pip install -e ".\backend[dev]"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --reload-dir backend --host 127.0.0.1 --port 8000
```

Truy cap:
- http://127.0.0.1:8000/
- http://127.0.0.1:8000/api/v1/health
- http://127.0.0.1:8000/docs

## Kiem thu

Mo terminal thu hai tai goc repo:

```bat
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

Luu y: API /health la liveness check cho HTTP server, KHONG dong nghia database hay AI da san sang.

## Giai doan tiep theo

Buoc 3 se bo sung PostgreSQL, SQLAlchemy/SQLModel va mot he migration; khong tao schema DB o buoc nay.

import json
import os
import sqlite3
import time
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Any, Iterable

from flask import Flask, Response, g, jsonify, request, session, send_file
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from datetime import datetime

# --- taruh di luar route, dekat helper lain (misal dekat normalize_id) ---
def parse_tgl_register(tgl_str: str) -> str | None:
    """Konversi berbagai format DD/MM/YYYY -> YYYY-MM-DD, toleran leading zero."""
    if not tgl_str:
        return None
    try:
        return datetime.strptime(tgl_str.strip(), "%d/%m/%Y").strftime("%Y-%m-%d")
    except ValueError:
        return None
try:
    import pandas as pd
except ImportError:  # pragma: no cover - upload endpoint will return a clear error.
    pd = None

try:
    import pyodbc
except ImportError:  # pragma: no cover - Access MDB is optional.
    pyodbc = None

try:
    import mmpi2_engine
    from mmpi2_engine import compute_scales_from_db2_integrated
except ImportError:  # pragma: no cover - result endpoint will return a clear error.
    mmpi2_engine = None
    compute_scales_from_db2_integrated = None


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("MMPI_SQLITE_PATH", BASE_DIR / "data.sqlite"))
MDB_PATH = Path(os.environ.get("MMPI_MDB_PATH", BASE_DIR / "MMPI-2" / "Data.mdb"))
MDB_PASSWORD = os.environ.get("MMPI_MDB_PASSWORD", "omoikane")
UPLOAD_FOLDER = Path(os.environ.get("MMPI_UPLOAD_FOLDER", BASE_DIR / "uploads"))
ALLOWED_UPLOAD_EXTENSIONS = {"xlsx", "xls"}
DATE_FORMAT_DB = "%d/%m/%Y"
DATE_FORMAT_INPUT = "%Y-%m-%d"

if mmpi2_engine is not None:
    mmpi2_engine.DB_PATH = str(DB_PATH)


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.update(
        DB_PATH=str(DB_PATH),
        JSON_SORT_KEYS=False,
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY", "dev-change-this-secret"),
        UPLOAD_FOLDER=str(UPLOAD_FOLDER),
        MAX_CONTENT_LENGTH=50 * 1024 * 1024,
    )

    register_hooks(app)
    register_routes(app)
    return app

def register_hooks(app: Flask) -> None:
    @app.after_request
    def add_cors_headers(response: Response) -> Response:
        origin = request.headers.get("Origin", "*")
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        return response

    @app.teardown_appcontext
    def close_db(_: Exception | None = None) -> None:
        db = g.pop("_database", None)
        if db is not None:
            db.close()

    @app.errorhandler(404)
    def not_found(_: Exception) -> tuple[Response, int]:
        return api_response(False, "Endpoint tidak ditemukan.", status_code=404)

    @app.errorhandler(405)
    def method_not_allowed(_: Exception) -> tuple[Response, int]:
        return api_response(False, "Method tidak diizinkan untuk endpoint ini.", status_code=405)

    @app.errorhandler(Exception)
    def unhandled_error(error: Exception) -> tuple[Response, int]:
        app.logger.exception(error)
        return api_response(False, "Terjadi kesalahan sistem.", errors=str(error), status_code=500)


def register_routes(app: Flask) -> None:
    @app.route("/api/health", methods=["GET", "OPTIONS"])
    def health() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)
        return api_response(
            True,
            "API aktif.",
            data={
                "service": "mmpi-api",
                "database": str(DB_PATH),
                "time": datetime.now().isoformat(timespec="seconds"),
            },
        )

    @app.route("/api/auth/login", methods=["POST", "OPTIONS"])
    def login() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)

        data = get_payload()
        username = str(data.get("username", "")).strip()
        password = str(data.get("password", ""))
        if not username or not password:
            return api_response(False, "Username dan password wajib diisi.", status_code=400)

        user = query_one("SELECT * FROM MEMBER WHERE is_active=1 AND username=?", (username,))
        if not user or not check_password_hash(str(user.get("password", "")), password):
            return api_response(False, "Username atau password salah.", status_code=401)

        session["user_id"] = user["IDNumber"]
        session["username"] = user["username"]
        session["role"] = user.get("role", "user")

        return api_response(
            True,
            "Login berhasil.",
            data={"user": public_member(user), "redirect": "/dashboard"},
        )

    @app.route("/api/auth/logout", methods=["POST", "OPTIONS"])
    def logout() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)
        session.clear()
        return api_response(True, "Logout berhasil.")

    @app.route("/api/auth/me", methods=["GET", "OPTIONS"])
    @login_required
    def me() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)
        user = get_member_or_none(session["user_id"])
        if not user:
            session.clear()
            return api_response(False, "Session tidak valid.", status_code=401)
        return api_response(True, "Data user aktif.", data={"user": public_member(user)})
    
    @app.route("/api/auth/menu", methods=["GET", "OPTIONS"])
    @login_required
    def get_menu() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)

        role = session.get("role", "user")

        base_menu = [
            {"icon": "home", "label": "Dashboard", "route": "/dashboard"},
        ]

        user_menu = [
            # {"icon": "clipboard-list", "label": "Tes MMPI", "route": "/test"},
            # {"icon": "document-chart-bar", "label": "Hasil Tes", "route": "/hasil"},
        ]

        admin_menu = [
            {"icon": "user-plus", "label": "Pendaftaran Peserta Baru", "route": "/admin/members/create"},
            {"icon": "user-group", "label": "Daftar Peserta", "route": "/admin/members"},
            {"icon": "shield-check", "label": "Daftar Admin", "route": "/admin/list"},
            {"icon": "arrow-down-tray", "label": "Laporan Hasil Test", "route": "/admin/download"},
        ]

        menu = base_menu + (admin_menu if role == "admin" else user_menu)

        return api_response(True, "Menu berhasil diambil.", data={"menu": menu, "role": role})
    
    @app.route("/api/auth/register", methods=["POST", "OPTIONS"])
    def register_member() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)
        payload = get_payload()
        payload["role"] = payload.get("role") or "user"
        return create_member(payload, auto_id=True)

    @app.route("/api/admin/register", methods=["POST", "OPTIONS"])
    @admin_required
    def register_admin() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)
        payload = get_payload()
        payload["role"] = payload.get("role") or "admin"
        return create_member(payload, auto_id=False)

    @app.route("/api/members", methods=["GET", "OPTIONS"])
    @login_required
    def list_members() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)

        role = request.args.get("role", "user").strip()
        page = positive_int(request.args.get("page"), 1)
        per_page = min(positive_int(request.args.get("per_page"), 30), 100)
        q = request.args.get("q", "").strip()
        start_date = request.args.get("start_date", "").strip()
        end_date = request.args.get("end_date", "").strip()

        rows, meta = paginate_members(role, page, per_page, q, start_date, end_date)
        return api_response(
            True,
            "Data member berhasil diambil.",
            data={"items": [public_member(row) for row in rows]},
            meta=meta,
        )

    @app.route("/api/members/<idnumber>", methods=["GET", "PUT", "PATCH", "DELETE", "OPTIONS"])
    @login_required
    def member_detail(idnumber: str) -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)

        member = get_member_or_none(idnumber)
        if not member:
            return api_response(False, "Member tidak ditemukan.", status_code=404)

        if request.method == "GET":
            return api_response(True, "Detail member berhasil diambil.", data={"member": public_member(member)})

        if request.method in {"PUT", "PATCH"}:
            return update_member(idnumber, get_payload())

        if not is_admin():
            return api_response(False, "Anda tidak punya akses.", status_code=403)
        delete_member_records([idnumber])
        return api_response(True, "Member berhasil dihapus.", data={"idnumber": normalize_id(idnumber)})

        return api_response(False, "Method tidak didukung.", status_code=405)

    @app.route("/api/members/<idnumber>/status", methods=["PATCH", "OPTIONS"])
    @admin_required
    def update_member_status(idnumber: str) -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)
        payload = get_payload()
        is_active = payload.get("is_active")
        action = payload.get("action")
        if action == "verifikasi":
            is_active = 1
        elif action == "batalkan_verifikasi":
            is_active = 0
        if is_active not in (0, 1, "0", "1", True, False):
            return api_response(False, "Status harus berupa 0/1 atau action verifikasi/batalkan_verifikasi.", status_code=400)

        update_status([idnumber], int(bool(int(is_active))))
        return api_response(True, "Status member berhasil diperbarui.", data={"idnumber": normalize_id(idnumber), "is_active": int(bool(int(is_active)))})

    @app.route("/api/members/bulk", methods=["POST", "OPTIONS"])
    @admin_required
    def bulk_action_members() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)

        payload = get_payload()
        ids = normalize_ids(payload.get("selected_ids", []))
        action = payload.get("action")
        if not ids:
            return api_response(False, "Tidak ada peserta yang dipilih.", status_code=400)

        if action == "verifikasi":
            update_status(ids, 1)
            message = f"{len(ids)} peserta berhasil diverifikasi."
        elif action == "batalkan_verifikasi":
            update_status(ids, 0)
            message = f"Verifikasi {len(ids)} peserta dibatalkan."
        elif action == "hapus":
            delete_member_records(ids)
            message = f"{len(ids)} peserta berhasil dihapus."
        else:
            return api_response(False, "Aksi tidak dikenal.", status_code=400)

        return api_response(True, message, data={"ids": ids, "action": action})

    @app.route("/api/data/sync-preview", methods=["GET", "OPTIONS"])
    @admin_required
    def sync_preview() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)

        sqlite_members = query_all("SELECT * FROM MEMBER")
        access_members = []
        access_error = None
        try:
            access_members = fetch_access_members()
        except Exception as error:
            access_error = str(error)

        return api_response(
            True,
            "Data preview berhasil diambil.",
            data={
                "sqlite": [public_member(row) for row in sqlite_members],
                "access_mdb": access_members,
            },
            meta={
                "count_sqlite": len(sqlite_members),
                "count_access_mdb": len(access_members),
                "access_error": access_error,
            },
        )
    @app.route("/api/admin/dashboard-summary", methods=["GET", "OPTIONS"])
    @admin_required
    def admin_dashboard_summary() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)

        db = get_db()

        total_peserta = db.execute(
            "SELECT COUNT(*) FROM MEMBER WHERE role='user'"
        ).fetchone()[0]

        belum_verifikasi = db.execute(
            "SELECT COUNT(*) FROM MEMBER WHERE role='user' AND is_active=0"
        ).fetchone()[0]

        # Tes selesai dihitung dari jumlah peserta yang punya baris di SCORE3
        # (SCORE3 adalah kelompok jawaban terakhir, artinya tes sudah dituntaskan)
        tes_selesai = 0
        if table_exists("SCORE3"):
            tes_selesai = db.execute("SELECT COUNT(DISTINCT IDNumber) FROM SCORE3").fetchone()[0]

        total_laporan = 0
        if table_exists("reports"):
            total_laporan = db.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
        elif table_exists("SCORE3"):
            total_laporan = tes_selesai

        # Ambil 5 peserta terbaru berdasarkan tanggal register yang benar-benar
        # paling baru (tgl_register disimpan sebagai teks DD/MM/YYYY, jadi harus
        # dikonversi dulu ke YYYY-MM-DD sebelum di-sort supaya urutannya akurat)
        recent_rows = query_all(
            """
            SELECT IDNumber, Name, is_active, tgl_register
            FROM MEMBER
            WHERE role='user'
              AND date(
                substr(tgl_register, 7, 4) || '-' ||
                substr(tgl_register, 4, 2) || '-' ||
                substr(tgl_register, 1, 2)
              ) = date('now', 'localtime')
            ORDER BY date(
                substr(tgl_register, 7, 4) || '-' ||
                substr(tgl_register, 4, 2) || '-' ||
                substr(tgl_register, 1, 2)
            ) DESC
            LIMIT 5
            """
        )

        recent_members = [
            {
                "id": normalize_id(row["IDNumber"]),
                "name": row.get("Name", ""),
                "status": "Terverifikasi" if row.get("is_active") else "Belum Verifikasi",
                "date": row.get("tgl_register", ""),
            }
            for row in recent_rows
        ]

        return api_response(
            True,
            "Ringkasan dashboard berhasil diambil.",
            data={
                "stats": {
                    "total_peserta": total_peserta,
                    "tes_selesai": tes_selesai,
                    "belum_verifikasi": belum_verifikasi,
                    "total_laporan": total_laporan,
                },
                "recent_members": recent_members,
            },
        )

    @app.route("/api/test/questions/<int:page>", methods=["GET", "OPTIONS"])
    @login_required
    def get_test_questions(page: int) -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)

        page = min(max(page, 1), 3)
        db = get_db()
        valid_range = page_range(page)
        start, end = min(valid_range), max(valid_range)

        questions = []
        try:
            rows = db.execute(
                "SELECT id, text FROM QUESTIONS WHERE id BETWEEN ? AND ? ORDER BY id",
                (start, end),
            ).fetchall()
            if rows:
                questions = [{"id": row["id"], "text": row["text"]} for row in rows]
        except sqlite3.OperationalError:
            questions = []

        if not questions:
            # Fallback dummy, sama seperti take_test() di 1app.py
            questions = [{"id": i, "text": f"Contoh item soal nomor {i}"} for i in valid_range]

        return api_response(
            True,
            "Soal berhasil diambil.",
            data={"page": page, "questions": questions},
            meta={"total_pages": 3, "count": len(questions)},
        )
    @app.route("/api/test/settings", methods=["POST", "OPTIONS"])
    @login_required
    def save_test_settings() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)
        payload = get_payload()
        session["TestSetting"] = payload.get("TestSetting") or payload.get("test_setting")
        session["ScoreInitial"] = payload.get("ScoreInitial") or payload.get("score_initial")
        session["TimeStart"] = datetime.now().strftime("%H.%M")
        return api_response(True, "Setting test berhasil disimpan.", data={"next": f"/test/{session['user_id']}/1"})
    
    @app.route("/api/test/progress", methods=["GET", "POST", "OPTIONS"])
    @login_required
    def test_progress() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)

        user_id = session.get("user_id")
        sess_key = f"mmpi_answers_{user_id}"

        if request.method == "GET":
            cached = session.get(sess_key, {})
            filled = {int(k): v for k, v in cached.items()}
            return api_response(True, "Progress jawaban berhasil diambil.", data={"answers": filled})

        # POST: merge jawaban baru ke cache (dipanggil tiap pindah halaman)
        payload = get_payload()
        new_answers = payload.get("answers", {})
        if not isinstance(new_answers, dict):
            return api_response(False, "Payload answers wajib berupa object.", status_code=400)

        cached = session.get(sess_key, {})
        for qno, value in new_answers.items():
            try:
                a = int(value)
            except (TypeError, ValueError):
                a = 1 if str(value).lower() in ("true", "1", "yes", "on") else 0
            cached[str(qno)] = a
        session[sess_key] = cached

        return api_response(True, "Progress jawaban berhasil disimpan.", data={"saved_count": len(new_answers)})
    
    @app.route("/api/answers", methods=["POST", "OPTIONS"])
    @login_required
    def submit_answers() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)
        payload = get_payload()
        answers = payload.get("answers", {})
        if not isinstance(answers, dict) or not answers:
            return api_response(False, "Payload answers wajib berupa object dan tidak boleh kosong.", status_code=400)

        meta = payload.get("meta", {})
        meta["user_id"] = payload.get("user_id") or session.get("user_id")
        store_answers(answers, meta)
        result = calculate_result_data(meta["user_id"], save_to_db=True)

        # --- Insert ke tabel reports, sama seperti action='finish' di take_test() ---
        report_id = None
        db = get_db()
        db.execute(
            "CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, meta TEXT)"
        )
        cur = db.execute(
            "INSERT INTO reports (date, meta) VALUES (?, ?)",
            (datetime.now().strftime(DATE_FORMAT_DB), json.dumps({"note": "test submit", "user_id": meta["user_id"]})),
        )
        db.commit()
        report_id = cur.lastrowid

        # Bersihkan cache progress halaman kalau ada
        session.pop(f"mmpi_answers_{meta['user_id']}", None)

        return api_response(
            True,
            "Jawaban berhasil disimpan.",
            data={"report_id": meta["user_id"], "report_row_id": report_id, "result": result},
        )
        
    @app.route("/api/results/<report_id>", methods=["GET", "OPTIONS"])
    @login_required
    def result_detail(report_id: str) -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)
        result = calculate_result_data(report_id, save_to_db=False)
        if not result:
            return api_response(False, "Data jawaban tidak ditemukan untuk ID tersebut.", status_code=404)
        return api_response(True, "Result berhasil dihitung.", data={"result": result})

    @app.route("/api/reports", methods=["GET", "OPTIONS"])
    @admin_required
    def list_reports() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)
        if not table_exists("reports"):
            return api_response(True, "Tabel reports belum tersedia.", data={"items": []}, meta={"total": 0})
        rows = query_all("SELECT * FROM reports ORDER BY rowid DESC")
        return api_response(True, "Data laporan berhasil diambil.", data={"items": rows}, meta={"total": len(rows)})

    @app.route("/api/charts/<chart_name>", methods=["GET", "OPTIONS"])
    @login_required
    def chart_data(chart_name: str) -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)
        report_id = request.args.get("report_id") or session.get("user_id")
        result = calculate_result_data(report_id, save_to_db=False)
        if not result:
            return api_response(False, "Data chart tidak ditemukan.", status_code=404)

        chart = extract_chart(result, chart_name)
        if chart is None:
            return api_response(False, "Jenis chart tidak dikenal.", status_code=404)
        return api_response(True, "Data chart berhasil diambil.", data=chart)
    @app.route("/api/answers/<report_id>", methods=["GET", "OPTIONS"])
    @login_required
    def get_answers(report_id: str) -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)

        idnumber = normalize_id(report_id)

        # Hanya admin atau pemilik data sendiri yang boleh akses
        if not is_admin() and str(session.get("user_id")) != str(idnumber):
            return api_response(False, "Anda tidak punya akses ke data ini.", status_code=403)

        member = get_member_or_none(idnumber)
        if not member:
            return api_response(False, "Peserta tidak ditemukan.", status_code=404)

        answers_data = fetch_raw_answers(idnumber)

        return api_response(
            True,
            "Data jawaban berhasil diambil.",
            data={
                "member": public_member(member),
                "test": {
                    "test_setting": answers_data["test_setting"],
                    "test_date": answers_data["test_date"],
                    "waktu_mulai": answers_data["waktu_mulai"],
                    "waktu_selesai": answers_data["waktu_selesai"],
                },
                "answers": answers_data["answers"],
            },
            meta={"answers_count": sum(1 for v in answers_data["answers"].values() if v is not None)},
        )
    @app.route("/api/upload/participants", methods=["POST", "OPTIONS"])
    @admin_required
    def upload_participants() -> tuple[Response, int]:
        if request.method == "OPTIONS":
            return api_response(True)
        if pd is None:
            return api_response(False, "Library pandas belum tersedia.", status_code=500)
        if "file" not in request.files:
            return api_response(False, "File wajib diupload dengan field name 'file'.", status_code=400)

        file = request.files["file"]
        if not file.filename:
            return api_response(False, "Tidak ada file yang dipilih.", status_code=400)
        if not allowed_file(file.filename):
            return api_response(False, "Format file harus .xlsx atau .xls.", status_code=400)

        UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
        filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{secure_filename(file.filename)}"
        file_path = UPLOAD_FOLDER / filename
        file.save(file_path)

        summary = import_participants_from_excel(file_path)
        return api_response(True, "Upload peserta selesai diproses.", data=summary)

    @app.route("/api/download/mdb", methods=["GET", "OPTIONS"])
    @admin_required
    def download_mdb() -> Any:
        if request.method == "OPTIONS":
            return api_response(True)
        if not MDB_PATH.exists():
            return api_response(False, "File MDB tidak ditemukan.", status_code=404)
        return send_file(MDB_PATH, as_attachment=True, download_name="Data.mdb", mimetype="application/octet-stream")


def api_response(
    success: bool,
    message: str = "",
    data: Any = None,
    meta: dict[str, Any] | None = None,
    errors: Any = None,
    status_code: int = 200,
) -> tuple[Response, int]:
    payload = {
        "success": success,
        "message": message,
        "data": data if data is not None else {},
        "meta": meta if meta is not None else {},
        "errors": errors,
    }
    return jsonify(payload), status_code


def get_payload() -> dict[str, Any]:
    if request.is_json:
        return request.get_json(silent=True) or {}
    return {**request.form.to_dict(), **request.args.to_dict()}


def get_db() -> sqlite3.Connection:
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DB_PATH, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout = 5000")
    return db


def get_mdb():
    if pyodbc is None:
        return None
    conn_str = (
        r"DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};"
        rf"DBQ={MDB_PATH};"
        rf"PWD={MDB_PASSWORD};"
    )
    try:
        return pyodbc.connect(conn_str)
    except Exception:
        return None


def query_one(sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
    row = get_db().execute(sql, tuple(params)).fetchone()
    return row_to_dict(row) if row else None


def query_all(sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
    return [row_to_dict(row) for row in get_db().execute(sql, tuple(params)).fetchall()]


def row_to_dict(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    if isinstance(row, dict):
        return dict(row)
    return {key: row[key] for key in row.keys()}


def public_member(member: dict[str, Any]) -> dict[str, Any]:
    data = dict(member)
    data.pop("password", None)
    data["IDNumber"] = normalize_id(data.get("IDNumber"))
    return data


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if request.method == "OPTIONS":
            return fn(*args, **kwargs)
        if not session.get("user_id"):
            return api_response(False, "Anda belum login.", status_code=401)
        return fn(*args, **kwargs)

    return wrapper


def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if request.method == "OPTIONS":
            return fn(*args, **kwargs)
        if not is_admin():
            return api_response(False, "Anda tidak punya akses admin.", status_code=403)
        return fn(*args, **kwargs)

    return wrapper


def is_admin() -> bool:
    return session.get("role") == "admin"


def get_member_or_none(idnumber: Any) -> dict[str, Any] | None:
    return query_one("SELECT * FROM MEMBER WHERE IDNumber=?", (normalize_id(idnumber),))


def create_member(payload: dict[str, Any], auto_id: bool) -> tuple[Response, int]:
    """
    Membuat member baru.

    - Peserta (role == "user"): ID Number SELALU auto-generate mengikuti pola
      YYMMDD + urutan 3 digit, persis konsep di route /register pada 1app.py
      (lihat generate_idnumber()). Username, Password, dan Ulangi Password
      SELALU diturunkan otomatis mengikuti konsep import Excel pada 1app.py
      (import_participants_from_excel / upload_file): username = IDNumber,
      password = repassword = tanggal lahir tanpa "/" (contoh 15/08/2001 -> 15082001).
    - Admin (role != "user"): ID Number, Username, dan Password tetap diisi manual
      seperti sebelumnya (auto_id param masih dihormati untuk kompatibilitas).
    """
    role = payload.get("role") or "user"
    is_peserta = role == "user"

    errors: dict[str, str] = {}
    if not payload.get("nama") and not payload.get("name"):
        errors["nama"] = "Nama wajib diisi."
    if payload.get("birthdate") and not to_db_date(payload.get("birthdate"), default=None):
        errors["birthdate"] = "Format tanggal harus YYYY-MM-DD atau DD/MM/YYYY."

    if is_peserta:
        # --- ID Number: konsep /register di 1app.py (prefix tanggal + urutan) ---
        # Jika ID Number sudah eksplisit dikirim (mis. dari import Excel yang memakai
        # kolom "No"), pakai itu apa adanya. Jika tidak, auto-generate seperti /register.
        idnumber = normalize_id(payload.get("idnumber")) if payload.get("idnumber") else generate_idnumber()

        # --- Password wajib bisa diturunkan dari Birthdate (konsep import Excel) ---
        birthdate_db = to_db_date(payload.get("birthdate"), default=None)
        if not birthdate_db:
            errors["birthdate"] = "Tanggal lahir wajib diisi untuk membuat Username & Password otomatis."
    else:
        if not auto_id and not payload.get("idnumber"):
            errors["idnumber"] = "ID Number wajib diisi."
        idnumber = generate_idnumber() if auto_id else normalize_id(payload.get("idnumber"))
        birthdate_db = to_db_date(payload.get("birthdate"))

        if not payload.get("username"):
            errors["username"] = "Username wajib diisi."
        if not payload.get("password"):
            errors["password"] = "Password wajib diisi."
        if payload.get("password") != payload.get("repassword", payload.get("password")):
            errors["repassword"] = "Password tidak sama."

    if errors:
        return api_response(False, "Validasi gagal.", errors=errors, status_code=400)

    if is_peserta:
        # Username = ID Number, Password = Ulangi Password = tanggal lahir tanpa "/"
        # (sama seperti setiap baris hasil import Excel di 1app.py)
        username = str(idnumber)
        password = birthdate_db.replace("/", "")
    else:
        username = str(payload["username"]).strip()
        password = str(payload["password"])

    if query_one("SELECT IDNumber FROM MEMBER WHERE username=?", (username,)):
        return api_response(False, "Username sudah terdaftar.", status_code=409)
    if query_one("SELECT IDNumber FROM MEMBER WHERE IDNumber=?", (idnumber,)):
        return api_response(False, "ID Number sudah terdaftar.", status_code=409)

    hashed_pw = generate_password_hash(password, method="pbkdf2:sha256")
    is_active = int(payload.get("is_active", 0 if is_peserta else 1))
    values = (
        idnumber,
        payload.get("nama") or payload.get("name") or "",
        payload.get("address", ""),
        payload.get("gender", ""),
        birthdate_db,
        payload.get("age", ""),
        payload.get("education", ""),
        payload.get("marital") or payload.get("marital_status") or "",
        payload.get("occupation", ""),
        payload.get("referredby") or payload.get("referred_by") or "",
        username,
        hashed_pw,
        role,
        datetime.now().strftime(DATE_FORMAT_DB),
        is_active,
    )

    execute_with_retry(
        """
        INSERT INTO MEMBER (
            IDNumber, Name, Address, Gender, Birthdate, Age, Education,
            MaritalStatus, Occupation, ReferredBy, username, password,
            role, tgl_register, is_active
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        values,
    )
    sync_access_insert(values)
    member = get_member_or_none(idnumber)
    data: dict[str, Any] = {"member": public_member(member)}
    if is_peserta:
        # Admin perlu tahu kredensial hasil auto-generate karena tidak diinput manual.
        data["credentials"] = {"username": username, "password": password}
    return api_response(True, "Registrasi berhasil.", data=data, status_code=201)


def generate_idnumber() -> int:
    prefix = datetime.now().strftime("%y%m%d")
    row = query_one("SELECT IDNumber FROM MEMBER WHERE IDNumber LIKE ? ORDER BY IDNumber DESC LIMIT 1", (f"{prefix}%",))
    last_num = int(str(row["IDNumber"])[-3:]) + 1 if row else 1
    return int(f"{prefix}{str(last_num).zfill(3)}")


def update_member(idnumber: str, payload: dict[str, Any]) -> tuple[Response, int]:
    member = get_member_or_none(idnumber)
    if not member:
        return api_response(False, "Member tidak ditemukan.", status_code=404)
    if not is_admin() and str(session.get("user_id")) != str(normalize_id(idnumber)):
        return api_response(False, "Anda tidak punya akses mengubah data ini.", status_code=403)

    name = payload.get("nama") or payload.get("name") or member.get("Name") or ""
    birthdate_db = to_db_date(payload.get("birthdate"), default=member.get("Birthdate", ""))
    role = payload.get("role", member.get("role", "user")) if is_admin() else member.get("role", "user")

    values = (
        name,
        payload.get("address", member.get("Address", "")),
        payload.get("gender", member.get("Gender", "")),
        birthdate_db,
        payload.get("age", member.get("Age", "")),
        payload.get("education", member.get("Education", "")),
        payload.get("marital") or payload.get("marital_status") or member.get("MaritalStatus", ""),
        payload.get("occupation", member.get("Occupation", "")),
        payload.get("referredby") or payload.get("referred_by") or member.get("ReferredBy", ""),
        role,
        normalize_id(idnumber),
    )
    execute_with_retry(
        """
        UPDATE MEMBER
        SET Name=?, Address=?, Gender=?, Birthdate=?, Age=?, Education=?,
            MaritalStatus=?, Occupation=?, ReferredBy=?, role=?
        WHERE IDNumber=?
        """,
        values,
    )
    sync_access_update(values[:-2] + values[-1:])
    return api_response(True, "Data member berhasil diperbarui.", data={"member": public_member(get_member_or_none(idnumber))})


def paginate_members(role: str, page: int, per_page: int, q: str, start_date: str, end_date: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    base_query = "FROM MEMBER WHERE 1=1"
    params: list[Any] = []
    if role:
        base_query += " AND role=?"
        params.append(role)
    if q:
        base_query += " AND (Name LIKE ? OR CAST(IDNumber AS TEXT) LIKE ? OR username LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
    if start_date:
        base_query += " AND date(substr(tgl_register, 7, 4) || '-' || substr(tgl_register, 4, 2) || '-' || substr(tgl_register, 1, 2)) >= ?"
        params.append(start_date)
    if end_date:
        base_query += " AND date(substr(tgl_register, 7, 4) || '-' || substr(tgl_register, 4, 2) || '-' || substr(tgl_register, 1, 2)) <= ?"
        params.append(end_date)

    total = get_db().execute(f"SELECT COUNT(*) {base_query}", params).fetchone()[0]
    offset = (page - 1) * per_page
    rows = query_all(f"SELECT * {base_query} ORDER BY Name ASC LIMIT ? OFFSET ?", [*params, per_page, offset])
    total_pages = (total + per_page - 1) // per_page
    return rows, {"page": page, "per_page": per_page, "total": total, "total_pages": total_pages}


def execute_with_retry(sql: str, params: Iterable[Any], retries: int = 5) -> None:
    db = get_db()
    for attempt in range(retries):
        try:
            db.execute(sql, tuple(params))
            db.commit()
            return
        except sqlite3.OperationalError as error:
            db.rollback()
            if "database is locked" not in str(error).lower() or attempt == retries - 1:
                raise
            time.sleep(0.1 * (attempt + 1))


def update_status(ids: list[Any], is_active: int) -> None:
    normalized_ids = normalize_ids(ids)
    placeholders = ",".join("?" for _ in normalized_ids)
    sql = f"UPDATE MEMBER SET is_active=? WHERE IDNumber IN ({placeholders})"
    get_db().execute(sql, [is_active, *normalized_ids])
    get_db().commit()
    sync_access_query(sql, [is_active, *normalized_ids])


def delete_member_records(ids: list[Any]) -> None:
    normalized_ids = normalize_ids(ids)
    placeholders = ",".join("?" for _ in normalized_ids)
    db = get_db()
    for table in ("SCORE1", "SCORE2", "SCORE3", "MEMBER"):
        if table_exists(table):
            db.execute(f"DELETE FROM {table} WHERE IDNumber IN ({placeholders})", normalized_ids)
    db.commit()
    for table in ("SCORE1", "SCORE2", "SCORE3", "MEMBER"):
        sync_access_query(f"DELETE FROM {table} WHERE IDNumber IN ({placeholders})", normalized_ids)


def _get_q_columns(conn: sqlite3.Connection, table_name: str, prefix: str = "Q") -> list[str]:
    try:
        columns = [row[1] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()]
    except sqlite3.OperationalError:
        return []
    q_columns = [column for column in columns if column.upper().startswith(prefix.upper())]
    return sorted(q_columns, key=lambda column: int(column[len(prefix):]) if column[len(prefix):].isdigit() else 999999)


def store_answers(answers: dict[str, Any], meta: dict[str, Any] | None = None) -> None:
    db = get_db()
    meta = meta or {}
    groups = (("SCORE1", range(1, 201)), ("SCORE2", range(201, 401)), ("SCORE3", range(401, 568)))

    for table, valid_range in groups:
        q_columns = _get_q_columns(db, table)
        if not q_columns:
            continue

        table_columns = [row[1] for row in db.execute(f"PRAGMA table_info({table})").fetchall()]
        row_data: dict[str, Any] = {}
        for column in q_columns:
            qno = int(column[1:]) if column[1:].isdigit() else None
            if qno not in valid_range:
                continue
            value = answers.get(str(qno), answers.get(qno))
            if value is not None:
                row_data[column] = int(value)

        if "IDNumber" in table_columns:
            row_data["IDNumber"] = normalize_id(meta.get("user_id") or session.get("user_id"))
        if "TestDate" in table_columns:
            row_data["TestDate"] = datetime.now().strftime(DATE_FORMAT_DB)
        if "TestSetting" in table_columns:
            row_data["TestSetting"] = meta.get("TestSetting") or session.get("TestSetting")
        if "ScorerInitials" in table_columns:
            row_data["ScorerInitials"] = meta.get("ScoreInitial") or session.get("ScoreInitial") or "-"
        if "TimeStart" in table_columns:
            row_data["TimeStart"] = meta.get("TimeStart") or session.get("TimeStart")
        if "TimeFinish" in table_columns:
            row_data["TimeFinish"] = datetime.now().strftime("%H.%M")

        if row_data:
            columns = list(row_data.keys())
            placeholders = ",".join("?" for _ in columns)
            db.execute(f"INSERT INTO {table} ({','.join(columns)}) VALUES ({placeholders})", [row_data[column] for column in columns])

    db.commit()


def calculate_result_data(report_id: Any, save_to_db: bool) -> Any:
    if compute_scales_from_db2_integrated is None:
        return None
    return compute_scales_from_db2_integrated(report_id, save_to_db=save_to_db)

def fetch_raw_answers(idnumber: Any) -> dict[str, Any]:
    """
    Ambil jawaban mentah (Q1..Q567) untuk satu peserta dari SCORE1/2/3,
    plus fallback ke tabel *_store kalau kolom Q tidak ada.
    Setara dengan route /answer/<report_id> di app.py, tapi return dict (bukan render HTML).
    """
    db = get_db()

    # --- Test setting & tanggal dari SCORE1 ---
    score1 = query_one("SELECT * FROM SCORE1 WHERE IDNumber=?", (idnumber,)) if table_exists("SCORE1") else None
    test_setting = score1.get("TestSetting") if score1 else ""
    test_date = score1.get("TestDate") if score1 else ""

    # --- Waktu mulai/selesai dari SCORE3 ---
    score3 = query_one("SELECT * FROM SCORE3 WHERE IDNumber=?", (idnumber,)) if table_exists("SCORE3") else None
    waktu_mulai = score3.get("TimeStart") if score3 else ""
    waktu_selesai = score3.get("TimeFinish") if score3 else ""

    # --- Kumpulkan semua jawaban ---
    answers: dict[int, Any] = {}
    groups = (("SCORE1", range(1, 201)), ("SCORE2", range(201, 401)), ("SCORE3", range(401, 568)))

    for table, valid_range in groups:
        q_columns = _get_q_columns(db, table)
        if q_columns:
            row = query_one(f"SELECT * FROM {table} WHERE IDNumber=?", (idnumber,))
            if row:
                for column in q_columns:
                    if not column[1:].isdigit():
                        continue
                    qno = int(column[1:])
                    if qno in valid_range:
                        answers[qno] = row.get(column)
        elif table_exists(f"{table}_store"):
            # fallback ke tabel companion *_store (qno, answer)
            try:
                rows = db.execute(
                    f"SELECT qno, answer FROM {table}_store WHERE IDNumber=? ORDER BY qno",
                    (idnumber,),
                ).fetchall()
                for r in rows:
                    qno = int(r["qno"])
                    if qno in valid_range:
                        answers[qno] = r["answer"]
            except sqlite3.OperationalError:
                continue

    # Isi soal yang belum terjawab dengan None
    for i in range(1, 568):
        answers.setdefault(i, None)

    # Urutkan berdasarkan nomor soal, key jadi string biar rapi di JSON
    ordered_answers = {str(k): answers[k] for k in sorted(answers.keys())}

    return {
        "test_setting": test_setting,
        "test_date": test_date,
        "waktu_mulai": waktu_mulai,
        "waktu_selesai": waktu_selesai,
        "answers": ordered_answers,
    }
    
def extract_chart(result: dict[str, Any], chart_name: str) -> dict[str, Any] | None:
    mapping = {
        "basic": "basic_t",
        "clinical_sub": "clinical_sub",
        "supplementary": "supplementary",
        "content": "content",
        "rc": "rc",
        "psy5": "psy5",
    }
    key = mapping.get(chart_name)
    if not key or key not in result or not isinstance(result[key], dict):
        return None
    return {"labels": list(result[key].keys()), "data": list(result[key].values())}


def import_participants_from_excel(file_path: Path) -> dict[str, Any]:
    df = pd.read_excel(file_path)
    required_columns = {"No", "Nama", "Tanggal Lahir", "Jenis Kelamin"}
    missing = sorted(required_columns.difference(df.columns))
    if missing:
        return {"success_count": 0, "error_count": 0, "errors": [{"row": None, "message": f"Kolom wajib tidak ada: {', '.join(missing)}"}]}

    success_count = 0
    error_count = 0
    errors = []
    for index, row in df.iterrows():
        try:
            id_number = normalize_imported_id(row["No"])
            if get_member_or_none(id_number):
                error_count += 1
                errors.append({"row": int(index) + 2, "idnumber": id_number, "message": "Peserta sudah ada."})
                continue

            birthdate, age = parse_birthdate_and_age(row["Tanggal Lahir"])
            password = birthdate.replace("/", "")
            payload = {
                "idnumber": id_number,
                "nama": str(row["Nama"]).strip(),
                "gender": str(row["Jenis Kelamin"]).strip(),
                "birthdate": birthdate,
                "age": age,
                "username": str(id_number),
                "password": password,
                "repassword": password,
                "role": "user",
                "is_active": 1,
            }
            create_member(payload, auto_id=False)
            success_count += 1
        except Exception as error:
            error_count += 1
            errors.append({"row": int(index) + 2, "message": str(error)})

    return {"success_count": success_count, "error_count": error_count, "errors": errors}


def sync_access_insert(values: tuple[Any, ...]) -> None:
    sql = """
        INSERT INTO MEMBER
        (IDNumber, Name, Address, Gender, BirthDate, Age, Education, MaritalStatus, Occupation, ReferredBy)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    sync_access_query(sql, values[:10])


def sync_access_update(values: tuple[Any, ...]) -> None:
    sql = """
        UPDATE MEMBER
        SET Name=?, Address=?, Gender=?, Birthdate=?, Age=?, Education=?,
            MaritalStatus=?, Occupation=?, ReferredBy=?
        WHERE IDNumber=?
    """
    sync_access_query(sql, values)


def sync_access_query(sql: str, params: Iterable[Any]) -> None:
    mdb = get_mdb()
    if not mdb:
        return
    try:
        cursor = mdb.cursor()
        cursor.execute(sql, tuple(params))
        mdb.commit()
    except Exception:
        try:
            mdb.rollback()
        except Exception:
            pass
    finally:
        try:
            mdb.close()
        except Exception:
            pass


def fetch_access_members() -> list[dict[str, Any]]:
    mdb = get_mdb()
    if not mdb:
        return []
    try:
        cursor = mdb.cursor()
        cursor.execute("SELECT * FROM MEMBER")
        columns = [column[0] for column in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]
    finally:
        mdb.close()


def table_exists(table_name: str) -> bool:
    row = get_db().execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,)).fetchone()
    return row is not None


def to_db_date(value: Any, default: str | None = "") -> str | None:
    if value is None or value == "":
        return default
    text = str(value).strip()
    for fmt in (DATE_FORMAT_INPUT, DATE_FORMAT_DB, "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).strftime(DATE_FORMAT_DB)
        except ValueError:
            continue
    return default


def parse_birthdate_and_age(value: Any) -> tuple[str, int]:
    if hasattr(value, "to_pydatetime"):
        date_value = value.to_pydatetime().date()
    else:
        parsed = to_db_date(value, default=None)
        if parsed is None:
            date_value = datetime.now().date()
            return str(value), 0
        date_value = datetime.strptime(parsed, DATE_FORMAT_DB).date()
    today = datetime.now().date()
    age = today.year - date_value.year - ((today.month, today.day) < (date_value.month, date_value.day))
    return date_value.strftime(DATE_FORMAT_DB), age


def normalize_imported_id(value: Any) -> int:
    text = str(value).strip()
    if text.endswith(".0"):
        text = text[:-2]
    return 251018000 + int(text) if len(text) < 9 else int(text)


def normalize_id(value: Any) -> Any:
    text = str(value).strip()
    return int(text) if text.isdigit() else text


def normalize_ids(values: Any) -> list[Any]:
    if isinstance(values, str):
        values = values.split(",")
    if not isinstance(values, list):
        return []
    return [normalize_id(value) for value in values if str(value).strip()]


def positive_int(value: Any, default: int) -> int:
    try:
        parsed = int(value)
        return parsed if parsed > 0 else default
    except (TypeError, ValueError):
        return default

def page_range(page: int) -> range:
    """Rentang nomor soal per halaman tes (1: 1-200, 2: 201-400, 3: 401-567)."""
    if page == 1:
        return range(1, 201)
    if page == 2:
        return range(201, 401)
    if page == 3:
        return range(401, 568)
    return range(1, 201)

def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_UPLOAD_EXTENSIONS


app = create_app()


if __name__ == "__main__":
    app.run(debug=True, host=os.environ.get("FLASK_HOST", "127.0.0.1"), port=int(os.environ.get("FLASK_PORT", "5000")))
from flask import (
    Flask, g, render_template, request, redirect, url_for,
    jsonify, send_file, session, flash, Response
)
import sqlite3
import openpyxl
import pandas as pd
import os
import json
import pyodbc
from io import BytesIO
from datetime import datetime
from functools import wraps 
from mmpi2_engine import compute_scales_from_db2_integrated
# Config
DB_PATH = os.path.join(os.getcwd(), "data.sqlite")  # change if needed
TEMPLATE_DIR = os.path.join(os.getcwd(), "templates")
STATIC_DIR = os.path.join(os.getcwd(), "static")
app = Flask(__name__)
app.config['DB_PATH'] = DB_PATH
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'dev-change-this-secret')
# Path dan password database Access
# DB_PATH = r"C:\Program Files (x86)\MMPI-2\Data.mdb"
UPLOAD_FOLDER = 'uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
MDB_PATH = r"MMPI-2/Data.mdb"
DB_PASSWORD = "omoikane"
def get_db():
    """Return sqlite3 connection attached to flask.g."""
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(app.config['DB_PATH'])
        db.row_factory = sqlite3.Row
    return db
def get_mdb():
  try:
      conn_str = (
          r"DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};"
          rf"DBQ={MDB_PATH};"
          rf"PWD={DB_PASSWORD};"
      )
      return pyodbc.connect(conn_str)
  except pyodbc.Error as e:
      print(f"Error connecting to Access database: {e}")
      return None
from werkzeug.security import generate_password_hash
import sqlite3
from datetime import datetime
import locale
import platform
@app.route("/data", methods=["GET"])
def select_members():
    # --- Database utama ---
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT * FROM MEMBER")
    columns = [column[0] for column in cur.description]
    rows = cur.fetchall()
    main_data = [dict(zip(columns, row)) for row in rows] if rows else []

    cur.close()
    db.close()  # Tutup SQLite connection juga (aman dilakukan per-request)

    # --- Database Access ---
    access_data = []
    mdb = None
    mcur = None

    try:
        mdb = get_mdb()
        if not mdb:
            raise Exception("Gagal konek ke Access DB")

        mcur = mdb.cursor()
        mcur.execute("SELECT * FROM MEMBER")
        mcolumns = [column[0] for column in mcur.description]
        mrows = mcur.fetchall()
        access_data = [dict(zip(mcolumns, row)) for row in mrows] if mrows else []

    except Exception as e:
        print("⚠️ Error Access DB:", e)
        access_data = []

    finally:
        if mcur:
            mcur.close()
        if mdb:
            mdb.close()

    # Buat JSON
    result = {
        "status": "success",
        "count_main_db": len(main_data),
        "count_access_db": len(access_data),
        "sqlite": main_data,
        "access_mdb": access_data
    }

    return Response(json.dumps(result, indent=2, ensure_ascii=False), mimetype='application/json')
@app.route("/data/delete_all", methods=["GET", "POST"])
def delete_all_members():
    try:
        # --- Hapus semua di database utama (SQLite) --- #
        db = get_db()
        cur = db.cursor()

        # Karena di SQLite IDNumber = INTEGER
        # cur.execute("DELETE FROM MEMBER")
        cur.execute("DELETE FROM MEMBER WHERE IDNumber = '984574346'")
        cur.execute("DELETE FROM SCORE1")
        cur.execute("DELETE FROM SCORE2")
        cur.execute("DELETE FROM SCORE3")

        db.commit()
        deleted_main = cur.rowcount

    except Exception as e:
        return jsonify({"status": "error", "message": f"SQLite error: {str(e)}"})

    try:
        # --- Hapus semua di database Access (MDB) --- #
        mdb = get_mdb()
        mcur = mdb.cursor()

        # Karena di Access IDNumber = TEXT, maka harus string
        mcur.execute("DELETE FROM MEMBER")
        mcur.execute("DELETE FROM SCORE1")
        mcur.execute("DELETE FROM SCORE2")
        mcur.execute("DELETE FROM SCORE3")

        mdb.commit()
        deleted_mdb = mcur.rowcount

    except Exception as e:
        return jsonify({"status": "error", "message": f"Access MDB error: {str(e)}"})

    return jsonify({
        "status": "success",
        "deleted_main_db": deleted_main,
        "deleted_access_db": deleted_mdb
    })

@app.route("/update_role", methods=["GET"])
def update_role():
    db = get_db()
    cur = db.cursor()
    cur.execute("UPDATE MEMBER SET role = ? WHERE IDNumber = ?", ('admin', 251115002))
    cur.execute("UPDATE MEMBER SET is_active = ? WHERE IDNumber = ?", ('1', 251115002))
    db.commit()
    return jsonify({"status": "success", "message": "Role updated to admin"})
@app.route("/fix_idnumber_format", methods=["GET"])
def fix_idnumber_format():
    db = get_db()
    cur = db.cursor()
    
    try:
        # Cara 1: Update semua IDNumber dengan CAST
        cur.execute("UPDATE MEMBER SET IDNumber = CAST(IDNumber AS INTEGER)")
        
        db.commit()
        return jsonify({
            "status": "success", 
            "message": "All IDNumber formats have been fixed to integer"
        })
    
    except Exception as e:
        db.rollback()
        return jsonify({
            "status": "error", 
            "message": str(e)
        }), 500
# @app.route("/register", methods=["GET", "POST"])
# def register():
#     if request.method == "POST":
#         idnumber = request.form["idnumber"]
#         name = request.form["nama"]
#         address = request.form["address"]
#         gender = request.form["gender"]
#         birthdate = request.form["birthdate"]
#         age = request.form["age"]
#         education = request.form["education"]
#         marital = request.form["marital"]
#         occupation = request.form["occupation"]
#         referredby = request.form["referredby"]
#         username = request.form["username"]
#         password = request.form["password"]
#         repassword = request.form["repassword"]
#         role = request.form["role"]
#         tgl_register = request.form["tgl_register"]
#         # --- Tambahkan di sini ---
#         tgl_register = datetime.now().strftime("%d/%m/%Y")
#         if password != repassword:
#             flash("Password tidak sama!", "danger")
#             return redirect(url_for("register"))
#         hashed_pw = generate_password_hash(password, method="pbkdf2:sha256")
#         # --- Konversi birthdate ke format d/m/Y ---
#         try:
#             birthdate = datetime.strptime(birthdate, "%Y-%m-%d").strftime("%d/%m/%Y")
#         except ValueError:
#             flash("Format tanggal lahir tidak valid!", "danger")
#             return redirect(url_for("register"))
        
#         db = get_db()
#         cur = db.cursor()
#         cur.execute("SELECT * FROM MEMBER WHERE IDNumber=?", (idnumber,))
#         user = cur.fetchone()
#         if not user:
#             flash("User sudah teregistrasi.", "danger")
#             return redirect(url_for('register'))

#         try:
#             cur.execute("""
#                 INSERT INTO MEMBER (IDNumber, Name, Address, Gender, Birthdate, Age, Education, MaritalStatus, Occupation, ReferredBy, username, password, role, tgl_register) 
#                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
#             """, (idnumber, name, address, gender, birthdate, age, education, marital, occupation, referredby, username, hashed_pw, role, tgl_register))
#             db.commit()
#             mdb = get_mdb()
#             curmdb = mdb.cursor()
#             sql = """
#                 INSERT INTO MEMBER 
#                 (IDNumber, Name, Address, Gender, BirthDate, Age, Education, MaritalStatus, Occupation, ReferredBy)
#                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
#             """
#             curmdb.execute(sql, (idnumber, name, address, gender, birthdate, age, education, marital, occupation, referredby))
#             mdb.commit()
#             flash("Registrasi berhasil, silakan login!", "success")
#             return redirect(url_for("register"))
#         except sqlite3.IntegrityError:
#             flash("Username sudah terdaftar", "danger")
#             return redirect(url_for("register"))
        
#     current_date = datetime.now().strftime("%d/%m/%Y")
#     return render_template("register.html", current_date=current_date)

@app.template_filter('datetimeformat')
def datetimeformat(value, format='%d %B %Y'):
    if not value:
        return ''
    
    # --- Set locale Indonesia ---
    try:
        if platform.system() == 'Windows':
            locale.setlocale(locale.LC_TIME, 'Indonesian')  # untuk Windows
        else:
            locale.setlocale(locale.LC_TIME, 'id_ID.UTF-8')  # untuk Linux/macOS
    except locale.Error:
        # fallback kalau locale belum diinstal di OS
        pass

    try:
        for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y'):
            try:
                dt = datetime.strptime(value, fmt)
                break
            except ValueError:
                dt = None

        if not dt:
            return value

        # Format tanggal dengan nama bulan lokal (Indonesia)
        return dt.strftime(format)
    except Exception:
        return value

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        
        try:
            # Collect form data
            # ==============================================================
            # >>> AUTO GENERATE IDNUMBER
            # ==============================================================
            db = get_db()
            cur = db.cursor()

            today_prefix = datetime.now().strftime("%y%m%d")  # contoh: 251113
            cur.execute("SELECT IDNumber FROM MEMBER WHERE IDNumber LIKE ? ORDER BY IDNumber DESC LIMIT 1", (f"{today_prefix}%",))
            last_row = cur.fetchone()

            if last_row:
                last_num = int(str(last_row["IDNumber"])[-3:]) + 1
            else:
                last_num = 1

            idnumber = int(f"{today_prefix}{str(last_num).zfill(3)}")

            # idnumber = request.form["idnumber"]
            name = request.form["nama"]
            address = request.form["address"]
            gender = request.form["gender"]
            birthdate = request.form["birthdate"]
            age = request.form["age"]
            education = request.form["education"]
            marital = request.form["marital"]
            occupation = request.form["occupation"]
            referredby = request.form["referredby"]
            username = request.form["username"]
            password = request.form["password"]
            repassword = request.form["repassword"]
            role = request.form["role"]
            
            # Validations
            if password != repassword:
                if is_ajax:
                    return jsonify({"success": False, "message": "Password tidak sama!"})
                else:
                    flash("Password tidak sama!", "danger")
                    return redirect(url_for("register"))
            
            # if len(idnumber) != 9 or not idnumber.isdigit():
            if len(str(idnumber)) != 9 or not str(idnumber).isdigit():

                if is_ajax:
                    return jsonify({"success": False, "message": "ID Number harus 9 digit angka!"})
                else:
                    flash("ID Number harus 9 digit angka!", "danger")
                    return redirect(url_for("register"))
            
            # Format dates
            try:
                birthdate_formatted = datetime.strptime(birthdate, "%Y-%m-%d").strftime("%d/%m/%Y")
                tgl_register = datetime.now().strftime("%d/%m/%Y")
            except ValueError:
                if is_ajax:
                    return jsonify({"success": False, "message": "Format tanggal tidak valid!"})
                else:
                    flash("Format tanggal tidak valid!", "danger")
                    return redirect(url_for("register"))
            
            hashed_pw = generate_password_hash(password, method="pbkdf2:sha256")
            
            # Database operations with retry mechanism for SQLite locked database
            max_retries = 5
            retry_count = 0
            
            while retry_count < max_retries:
                try:
                    db = get_db()
                    cur = db.cursor()
                    
                    # Set timeout untuk handle locked database
                    cur.execute("PRAGMA busy_timeout = 3000")  # 3 second timeout
                    
                    # Check if username already exists
                    cur.execute("SELECT username FROM MEMBER WHERE username = ?", (username,))
                    if cur.fetchone():
                        if is_ajax:
                            return jsonify({"success": False, "message": "Username sudah terdaftar!"})
                        else:
                            flash("Username sudah terdaftar!", "danger")
                            return redirect(url_for("register"))
                    
                    # Check if IDNumber already exists
                    cur.execute("SELECT IDNumber FROM MEMBER WHERE IDNumber = ?", (idnumber,))
                    if cur.fetchone():
                        if is_ajax:
                            return jsonify({"success": False, "message": "ID Number sudah terdaftar!"})
                        else:
                            flash("ID Number sudah terdaftar!", "danger")
                            return redirect(url_for("register"))
                    
                    # Insert to SQLite
                    cur.execute("""
                        INSERT INTO MEMBER (IDNumber, Name, Address, Gender, Birthdate, Age, Education, MaritalStatus, Occupation, ReferredBy, username, password, role, tgl_register) 
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (idnumber, name, address, gender, birthdate_formatted, age, education, marital, occupation, referredby, username, hashed_pw, role, tgl_register))
                    
                    db.commit()
                    
                    # Try to insert to MS Access (non-blocking)
                    try:
                        mdb = get_mdb()
                        if mdb:  # Pastikan koneksi MS Access tersedia
                            curmdb = mdb.cursor()
                            sql = """
                                INSERT INTO MEMBER 
                                (IDNumber, Name, Address, Gender, BirthDate, Age, Education, MaritalStatus, Occupation, ReferredBy)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """
                            curmdb.execute(sql, (idnumber, name, address, gender, birthdate_formatted, age, education, marital, occupation, referredby))
                            mdb.commit()
                    except Exception as access_error:
                        print(f"Warning: Failed to insert to MS Access: {access_error}")
                        # Continue even if MS Access fails
                    
                    # Success response
                    if is_ajax:
                        return jsonify({
                            "success": True, 
                            "message": "Registrasi berhasil, silakan login!",
                            # "redirect": url_for("register")
                        })
                    else:
                        flash("Registrasi berhasil, silakan login!", "success")
                        return redirect(url_for("register"))
                        
                except sqlite3.OperationalError as e:
                    if "database is locked" in str(e):
                        retry_count += 1
                        if retry_count < max_retries:
                            import time
                            wait_time = 0.1 * retry_count  # Exponential backoff
                            print(f"Database locked, retrying in {wait_time} seconds... (attempt {retry_count})")
                            time.sleep(wait_time)
                            continue
                        else:
                            error_msg = "Database sibuk. Silakan coba lagi dalam beberapa saat."
                            if is_ajax:
                                return jsonify({"success": False, "message": error_msg})
                            else:
                                flash(error_msg, "danger")
                                return redirect(url_for("register"))
                    else:
                        # Other SQLite errors
                        raise e
                except sqlite3.IntegrityError as e:
                    if "UNIQUE constraint" in str(e):
                        if "username" in str(e):
                            error_msg = "Username sudah terdaftar!"
                        elif "IDNumber" in str(e):
                            error_msg = "ID Number sudah terdaftar!"
                        else:
                            error_msg = "Data sudah terdaftar!"
                        
                        if is_ajax:
                            return jsonify({"success": False, "message": error_msg})
                        else:
                            flash(error_msg, "danger")
                            return redirect(url_for("register"))
                    else:
                        raise e
                break  # Exit retry loop if successful
                
        except Exception as e:
            error_msg = f"Terjadi kesalahan sistem: {str(e)}"
            print(f"Registration error: {e}")  # Log untuk debugging
            if is_ajax:
                return jsonify({"success": False, "message": error_msg})
            else:
                flash(error_msg, "danger")
                return redirect(url_for("register"))
    
    # GET request
    current_date = datetime.now().strftime("%d/%m/%Y")
    return render_template("register.html", current_date=current_date)
@app.route("/register_admin", methods=["GET", "POST"])
def register_admin():
    if request.method == "POST":
        # Ambil data dari form
        idnumber = int(request.form.get("idnumber"))
        name = request.form.get("nama")
        address = request.form.get("address")
        gender = request.form.get("gender")
        birthdate = request.form.get("birthdate")
        age = request.form.get("age")
        education = request.form.get("education")
        marital = request.form.get("marital")
        occupation = request.form.get("occupation")
        username = request.form.get("username")
        password = request.form.get("password")
        repassword = request.form.get("repassword")
        role = request.form.get("role", "admin")  # default admin
        tgl_register = request.form.get("tgl_register")
        # --- Tambahkan di sini ---
        tgl_register = datetime.now().strftime("%d/%m/%Y")
        # Validasi password
        if password != repassword:
            flash("Password tidak sama!", "danger")
            return redirect(url_for("register_admin"))
        hashed_pw = generate_password_hash(password, method="pbkdf2:sha256")
        # Konversi birthdate ke format d/m/Y
        try:
            birthdate_formatted = datetime.strptime(birthdate, "%Y-%m-%d").strftime("%d/%m/%Y")
        except ValueError:
            flash("Format tanggal lahir tidak valid!", "danger")
            return redirect(url_for("register_admin"))
        # Masukkan ke database
        mdb = get_mdb()
        curm = mdb.cursor()
        db = get_db()
        cur = db.cursor()
        try:
            cur.execute("""
                INSERT INTO MEMBER 
                (IDNumber, Name, Address, Gender, Birthdate, Age, Education, MaritalStatus, Occupation, username, password, role, tgl_register, is_active) 
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (idnumber, name, address, gender, birthdate_formatted, age, education, marital, occupation, username, hashed_pw, role, tgl_register, 1))
            db.commit()
            curm.execute("""
                INSERT INTO MEMBER 
                (IDNumber, Name, Address, Gender, Birthdate, Age, Education, MaritalStatus, Occupation) 
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (idnumber, name, address, gender, birthdate_formatted, age, education, marital, occupation))
            mdb.commit()
            flash("Registrasi Admin berhasil, silakan login!", "success")
            return redirect(url_for("list_admin"))
        except sqlite3.IntegrityError:
            flash("Username sudah terdaftar", "danger")
            return redirect(url_for("register_admin"))
    # GET request -> tampilkan form
    current_date = datetime.now().strftime("%d/%m/%Y")
    return render_template("register_admin.html", current_date=current_date)
from werkzeug.security import check_password_hash
from flask_login import current_user
@app.context_processor
def inject_user():
    return dict(current_user=current_user)
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        
        username = request.form["username"]
        password = request.form["password"]
        
        db = get_db()
        cur = db.execute("SELECT * FROM MEMBER WHERE is_active=1 AND username=?", (username,))
        user = cur.fetchone()
        
        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["IDNumber"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            
            redirect_url = url_for("admin_dashboard") if user["role"] == "admin" else url_for("dashboard")
            
            if is_ajax:
                return jsonify({
                    "success": True,
                    "message": "Login berhasil! Mengalihkan...",
                    "redirect": redirect_url
                })
            else:
                return redirect(redirect_url)
        else:
            if is_ajax:
                return jsonify({
                    "success": False,
                    "message": "Username atau password salah"
                })
            else:
                flash("Username atau password salah", "danger")
    
    return render_template("login.html")
@app.route('/logout')
def logout():
    session.clear()
    flash("Anda telah logout.", "info")
    return redirect(url_for('index'))
# def login_required(f):
#     @wraps(f)
#     def decorated_function(*args, **kwargs):
#         if 'user_id' not in session:
#             return redirect(url_for('login'))
#         return f(*args, **kwargs)
#     return decorated_function
# Gunakan konsisten 'user_id'
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function
@app.route("/dashboard")
@login_required
def dashboard():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))
    # Ambil nama dari DB
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT Name,Address,Occupation FROM MEMBER WHERE IDNumber=?", (user_id,))
    row = cur.fetchone()
    if not row:
        flash("User tidak ditemukan.", "danger")
        return redirect(url_for("login"))
    elif row['Address']=='' or row['Address']=='None' or row['Address']==None :
        return redirect(url_for('edit_profile'))  
    elif row['Occupation']=='' or row['Occupation']=='None' or row['Occupation']==None :
        return redirect(url_for('edit_profile'))    
    user_name = row["Name"]
    return render_template("dashboard.html", user_name=user_name, user_id=user_id)
@app.route("/take_testsetting", methods=['GET', 'POST'])
@login_required
def take_testsetting():
    if request.method == "POST":
        session['TestSetting'] = request.form.get("TestSetting")
        session['TimeStart'] = datetime.now().strftime("%H.%M")
        session['ScoreInitial'] = request.form.get("ScoreInitial")
        
        # Redirect ke halaman tes dengan page=1
        user_id = session.get('user_id')
        return redirect(url_for('take_test', user_id=user_id, page=1))  
@app.route("/profil_user/<user_id>")
@login_required
def profile_user(user_id):
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT * FROM MEMBER WHERE IDNumber=?", (user_id,))
    user = cur.fetchone()
    if not user:
        flash("User tidak ditemukan.", "danger")
        return redirect(url_for('dashboard'))
    elif user['Address']=='' or user['Address']==None :
        return redirect(url_for('edit_profile'))  
    elif user['Occupation']=='' or user['Occupation']==None :
        return redirect(url_for('edit_profile'))        
    return render_template("profile_user.html", user=user)
@app.route("/edit_profile", methods=["GET", "POST"])
def edit_profile():
    idnumber = session.get("user_id")
    if not idnumber:
        return redirect(url_for("login"))
    
    # === Hanya ambil dari database utama (SQLite) ===
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT * FROM MEMBER WHERE IDNumber = ?", (idnumber,))
    member = cur.fetchone()

    # Kalau tidak ditemukan
    if not member:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({"success": False, "message": "Peserta tidak ditemukan"})
        flash("Peserta tidak ditemukan", "danger")
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        try:
            idnumber_str = request.form.get("idnumber", "").strip()
            idnumber_new = int(idnumber_str) if idnumber_str else ""
            # idnumber_new = request.form.get("idnumber")
            name = request.form.get("nama")
            address = request.form.get("address")
            gender = request.form.get("gender")
            birthdate = request.form.get("birthdate")
            age = request.form.get("age")
            education = request.form.get("education")
            marital = request.form.get("marital")
            occupation = request.form.get("occupation")
            referredby = request.form.get("referredby")
            role = request.form.get("role", member["role"] if "role" in member.keys() else None)

            # Validasi minimal
            if not name or not idnumber_new:
                return jsonify({"success": False, "message": "Nama dan ID Number wajib diisi."}), 400

            # Konversi tanggal lahir ke format database (dd/mm/yyyy)
            try:
                birthdate_db = datetime.strptime(birthdate, "%Y-%m-%d").strftime("%d/%m/%Y")
            except ValueError:
                msg = "Format tanggal lahir tidak valid!"
                if is_ajax:
                    return jsonify({"success": False, "message": msg})
                flash(msg, "danger")
                return redirect(url_for("edit_profile"))

            # === Update ke SQLite ===
            cur.execute("""
                UPDATE MEMBER 
                SET IDNumber=?, Name=?, Address=?, Gender=?, Birthdate=?, Age=?, 
                    Education=?, MaritalStatus=?, Occupation=?, ReferredBy=? 
                WHERE IDNumber=?
            """, (idnumber_new, name, address, gender, birthdate_db, age, education, marital, occupation, referredby, idnumber))
            db.commit()

            # === Update ke MS Access (jika ada) ===
            try:
                mdb = get_mdb()
                mcur = mdb.cursor()
                mcur.execute("""
                    UPDATE MEMBER 
                    SET IDNumber=?, Name=?, Address=?, Gender=?, Birthdate=?, Age=?, 
                        Education=?, MaritalStatus=?, Occupation=?, ReferredBy=?
                    WHERE IDNumber=?
                """, (idnumber_new, name, address, gender, birthdate_db, age, education, marital, occupation, referredby, idnumber))
                mdb.commit()
            except Exception as e:
                print(f"Warning: Gagal update ke MS Access: {e}")

            # === Response ===
            if is_ajax:
                return jsonify({
                    "success": True, 
                    "message": "Data peserta berhasil diupdate!",
                    "redirect": url_for("dashboard")
                })
            else:
                flash("Data peserta berhasil diupdate", "success")
                return redirect(url_for("dashboard"))

        except Exception as e:
            error_msg = f"Terjadi kesalahan: {str(e)}"
            print(f"Edit profile error: {e}")
            if is_ajax:
                return jsonify({"success": False, "message": error_msg})
            else:
                flash(error_msg, "danger")
                return redirect(url_for("edit_profile"))

    else:
        # Konversi format tanggal untuk form input
        birthdate = ""
        if member["Birthdate"]:
            try:
                birthdate = datetime.strptime(member["Birthdate"], "%d/%m/%Y").strftime("%Y-%m-%d")
            except Exception:
                birthdate = ""
        
        return render_template("edit_profile.html", member=member, birthdate=birthdate)
# @app.route("/edit_profile", methods=["GET", "POST"])
# def edit_profile():
#     idnumber = session.get("user_id")
#     if not idnumber:
#         return redirect(url_for("login"))
    
#     db = get_db()
#     cur = db.cursor()
#     mdb = get_mdb()
#     mcur = mdb.cursor()
    
#     cur.execute("SELECT * FROM MEMBER WHERE IDNumber = ?", (idnumber,))
#     member = cur.fetchone()
#     if not member:
#         if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
#             return jsonify({"success": False, "message": "Peserta tidak ditemukan"})
#         flash("Peserta tidak ditemukan", "danger")
#         return redirect(url_for("dashboard"))
    
#     if request.method == "POST":
#         is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
#         try:
#             idnumber_new = request.form.get("idnumber")
#             name = request.form.get("nama")
#             address = request.form.get("address")
#             gender = request.form.get("gender")
#             birthdate = request.form.get("birthdate")
#             age = request.form.get("age")
#             education = request.form.get("education")
#             marital = request.form.get("marital")
#             occupation = request.form.get("occupation")
#             referredby = request.form.get("referredby")
#             role = request.form.get("role", member["role"] if "role" in member.keys() else None)

#             # Validasi minimal
#             if not name or not idnumber_new:
#                 return jsonify({"success": False, "message": "Nama dan ID Number wajib diisi."}), 400

#             # Konversi tanggal
#             try:
#                 birthdate_db = datetime.strptime(birthdate, "%Y-%m-%d").strftime("%d/%m/%Y")
#             except ValueError:
#                 msg = "Format tanggal lahir tidak valid!"
#                 if is_ajax:
#                     return jsonify({"success": False, "message": msg})
#                 flash(msg, "danger")
#                 return redirect(url_for("edit_profile"))

#             # Update ke SQLite
#             cur.execute("""
#                 UPDATE MEMBER 
#                 SET IDNumber=?, Name=?, Address=?, Gender=?, Birthdate=?, Age=?, 
#                     Education=?, MaritalStatus=?, Occupation=?, ReferredBy=? 
#                 WHERE IDNumber=?
#             """, (idnumber_new, name, address, gender, birthdate_db, age, education, marital, occupation, referredby, idnumber))
#             db.commit()

#             # Update ke MS Access (optional)
#             try:
#                 mcur.execute("""
#                     UPDATE MEMBER 
#                     SET IDNumber=?, Name=?, Address=?, Gender=?, Birthdate=?, Age=?, 
#                         Education=?, MaritalStatus=?, Occupation=?, ReferredBy=?
#                     WHERE IDNumber=?
#                 """, (idnumber_new, name, address, gender, birthdate_db, age, education, marital, occupation, referredby, idnumber))
#                 mdb.commit()
#             except Exception as e:
#                 print(f"Warning: Failed to update MS Access: {e}")

#             if is_ajax:
#                 return jsonify({
#                     "success": True, 
#                     "message": "Data peserta berhasil diupdate!",
#                     "redirect": url_for("dashboard")
#                 })
#             else:
#                 flash("Data peserta berhasil diupdate", "success")
#                 return redirect(url_for("dashboard"))

#         except Exception as e:
#             error_msg = f"Terjadi kesalahan: {str(e)}"
#             print(f"Edit profile error: {e}")
#             if is_ajax:
#                 return jsonify({"success": False, "message": error_msg})
#             else:
#                 flash(error_msg, "danger")
#                 return redirect(url_for("edit_profile"))

#     else:
#         birthdate = ""
#         if member["Birthdate"]:
#             try:
#                 birthdate = datetime.strptime(member["Birthdate"], "%d/%m/%Y").strftime("%Y-%m-%d")
#             except Exception:
#                 birthdate = ""
        
#         return render_template("edit_profile.html", member=member, birthdate=birthdate)
@app.route("/admin_dashboard")
@login_required
def admin_dashboard():
    if session.get("role") != "admin":
        flash("Anda tidak punya akses ke halaman admin!", "danger")
        return redirect(url_for("dashboard"))
    return render_template("admin_dashboard.html", user=session["username"])
@app.route('/download_mdb')
@login_required
def download_mdb():
    """Download Microsoft Access database file dengan security check"""    
    try:
        mdb_path = MDB_PATH
        
        # Security checks
        if not mdb_path:
            flash("Path database tidak dikonfigurasi.", "danger")
            return redirect(url_for("admin_dashboard"))
        
        # Normalize path untuk prevent directory traversal
        mdb_path = os.path.abspath(mdb_path)
        
        # Validasi file exists dan adalah file (bukan directory)
        if not os.path.exists(mdb_path) or not os.path.isfile(mdb_path):
            flash("File database tidak ditemukan.", "danger")
            return redirect(url_for("admin_dashboard"))
        
        # Cek extension file
        if not mdb_path.lower().endswith(('.mdb', '.accdb')):
            flash("File bukan database Access yang valid.", "danger")
            return redirect(url_for("admin_dashboard"))
        
        # Cek ukuran file (max 500MB)
        file_size = os.path.getsize(mdb_path)
        if file_size > 500 * 1024 * 1024:
            flash("File database terlalu besar untuk didownload.", "danger")
            return redirect(url_for("admin_dashboard"))
        
        # Generate secure filename
        timestamp = datetime.now().strftime('%Y%m%d_%H%M')
        filename = f"Data.mdb"
        
        return send_file(
            mdb_path,
            as_attachment=True,
            download_name=filename,
            mimetype='application/octet-stream'
        )
        
    except Exception as e:
        flash(f"Error downloading database: {str(e)}", "danger")
        return redirect(url_for("admin_dashboard"))
        
@app.route('/admin/peserta')
@login_required
def admin_list_peserta():
    db = get_db()
    cur = db.cursor()
    # Ambil parameter pencarian
    q = request.args.get("q", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()
    page = request.args.get("page", 1, type=int)
    per_page = 30
    # Base query
    base_query = "FROM MEMBER WHERE role='user' AND 1=1"
    params = []
    # Filter nama/ID
    if q:
        base_query += " AND (Name LIKE ? OR IDNumber LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%"])
    # Filter tanggal register
    if start_date and end_date:
        base_query += """
            AND date(substr(tgl_register, 7, 4) || '-' || substr(tgl_register, 4, 2) || '-' || substr(tgl_register, 1, 2))
            BETWEEN ? AND ?
        """
        params.extend([start_date, end_date])
    elif start_date:
        base_query += """
            AND date(substr(tgl_register, 7, 4) || '-' || substr(tgl_register, 4, 2) || '-' || substr(tgl_register, 1, 2)) >= ?
        """
        params.append(start_date)
    elif end_date:
        base_query += """
            AND date(substr(tgl_register, 7, 4) || '-' || substr(tgl_register, 4, 2) || '-' || substr(tgl_register, 1, 2)) <= ?
        """
        params.append(end_date)
    # Hitung total peserta
    cur.execute(f"SELECT COUNT(*) {base_query}", params)
    total = cur.fetchone()[0]
    # Ambil data sesuai halaman
    offset = (page - 1) * per_page
    cur.execute(f"SELECT * {base_query} ORDER BY Name ASC LIMIT ? OFFSET ?", params + [per_page, offset])
    peserta = cur.fetchall()
    total_pages = (total + per_page - 1) // per_page
    return render_template(
        "admin_list_peserta.html",
        peserta=peserta,
        q=q,
        start_date=start_date,
        end_date=end_date,
        page=page,
        total_pages=total_pages,
    )
@app.route('/admin/list-admin')
@login_required
def list_admin():
    db = get_db()
    cur = db.cursor()
    # Ambil parameter pencarian
    q = request.args.get("q", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()
    page = request.args.get("page", 1, type=int)
    per_page = 30
    # Base query
    base_query = "FROM MEMBER WHERE role='admin' AND 1=1"
    params = []
    # Filter nama/ID
    if q:
        base_query += " AND (Name LIKE ? OR IDNumber LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%"])
    # Filter tanggal register
    if start_date and end_date:
        base_query += """
            AND date(substr(tgl_register, 7, 4) || '-' || substr(tgl_register, 4, 2) || '-' || substr(tgl_register, 1, 2))
            BETWEEN ? AND ?
        """
        params.extend([start_date, end_date])
    elif start_date:
        base_query += """
            AND date(substr(tgl_register, 7, 4) || '-' || substr(tgl_register, 4, 2) || '-' || substr(tgl_register, 1, 2)) >= ?
        """
        params.append(start_date)
    elif end_date:
        base_query += """
            AND date(substr(tgl_register, 7, 4) || '-' || substr(tgl_register, 4, 2) || '-' || substr(tgl_register, 1, 2)) <= ?
        """
        params.append(end_date)
    # Hitung total peserta
    cur.execute(f"SELECT COUNT(*) {base_query}", params)
    total = cur.fetchone()[0]
    # Ambil data sesuai halaman
    offset = (page - 1) * per_page
    cur.execute(f"SELECT * {base_query} ORDER BY Name ASC LIMIT ? OFFSET ?", params + [per_page, offset])
    peserta = cur.fetchall()
    total_pages = (total + per_page - 1) // per_page
    return render_template(
        "list_admin.html",
        peserta=peserta,
        q=q,
        start_date=start_date,
        end_date=end_date,
        page=page,
        total_pages=total_pages,
    )
@app.route('/admin/hasil_test')
@login_required
def admin_hasil_test():
    # ambil data hasil test yang sudah submit
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT * FROM reports ORDER BY tgl_register DESC")
    hasil_test = cur.fetchall()
    return render_template('admin_hasil_test.html', hasil_test=hasil_test)
@app.route('/admin/list_member')
@login_required
def admin_list_member():
    db = get_db()
    cur = db.cursor()
    # ambil semua member, bisa tambahkan filter nanti
    cur.execute("SELECT * FROM MEMBER ORDER BY IDNumber")
    members = cur.fetchall()
    return render_template('register.html', members=members)
@app.route('/admin/laporan_test')
@login_required
def admin_laporan_test():
    db = get_db()
    cur = db.cursor()
    # ambil semua laporan test member, bisa filter berdasarkan tanggal nanti
    cur.execute("SELECT * FROM reports ORDER BY tgl_register DESC")
    reports = cur.fetchall()
    return render_template('admin_laporan_test.html', reports=reports)
# @app.route("/admin/edit_member/<idnumber>", methods=["GET", "POST"])
# def edit_member(idnumber):
#     db = get_db()
#     cur = db.cursor()
    
#     # Ambil data member
#     cur.execute("SELECT * FROM MEMBER WHERE IDNumber LIKE ?", (idnumber,))
#     member = cur.fetchone()
#     if not member:
#         flash("Peserta tidak ditemukan", "danger")
#         return redirect(url_for("admin_list_peserta"))
#     if request.method == "POST":
#         # Ambil data dari form
#         idnumber_new = request.form["idnumber"]
#         name = request.form["nama"]
#         address = request.form["address"]
#         gender = request.form["gender"]
#         birthdate = request.form["birthdate"]  # ini sudah format YYYY-MM-DD
#         age = request.form["age"]
#         education = request.form["education"]
#         marital = request.form["marital"]
#         occupation = request.form["occupation"]
#         referredby = request.form["referredby"]
#         role = request.form["role"]
#         # Konversi birthdate ke format d/m/Y sebelum simpan DB
#         try:
#             birthdate_db = datetime.strptime(birthdate, "%Y-%m-%d").strftime("%d/%m/%Y")
#         except ValueError:
#             flash("Format tanggal lahir tidak valid!", "danger")
#             return redirect(url_for("edit_member", idnumber=idnumber))
#         # Update ke database
#         cur.execute("""
#             UPDATE MEMBER 
#             SET IDNumber=?, Name=?, Address=?, Gender=?, Birthdate=?, Age=?, 
#                 Education=?, MaritalStatus=?, Occupation=?, ReferredBy=?, role=? 
#             WHERE IDNumber=?
#         """, (idnumber_new, name, address, gender, birthdate_db, age, education, marital, occupation, referredby, role, idnumber))
#         db.commit()
#         flash("Data peserta berhasil diupdate", "success")
#         return redirect(url_for("admin_list_peserta"))
#     else:
#         # Saat GET, siapkan birthdate agar cocok dengan <input type="date">
#         birthdate = ""
#         if member["Birthdate"]:
#             try:
#                 # DB kamu formatnya d/m/Y → ubah ke iso YYYY-MM-DD
#                 birthdate = datetime.strptime(member["Birthdate"], "%d/%m/%Y").strftime("%Y-%m-%d")
#             except Exception:
#                 birthdate = ""
#         # Render template dengan data
#         return render_template("edit_member.html", member=member, birthdate=birthdate)

# @app.route("/aktif/<idnumber>")
# def aktif(idnumber):
#     db = get_db()
#     cur = db.cursor()
    
#     cur.execute("UPDATE member SET is_active = 1 WHERE IDNumber = ?", (idnumber,))
    
#     db.commit()
#     flash("Peserta berhasil diaktifkan", "success")
#     return redirect(url_for('admin_list_peserta'))
# @app.route("/non_aktif/<idnumber>")
# def non_aktif(idnumber):
#     db = get_db()
#     cur = db.cursor()
    
#     cur.execute("UPDATE member SET is_active = 0 WHERE IDNumber = ?", (idnumber,))
    
#     db.commit()
#     flash("Peserta berhasil diaktifkan", "success")
#     return redirect(url_for('admin_list_peserta'))  # Tambahkan redirect ke halaman sebelumnya
# @app.route("/admin/delete_member_all/<idnumber>")
# def delete_member_all(idnumber):
#   if idnumber == 1 :

#     mdb = get_mdb()
#     mcur = mdb.cursor()
#     mcur.execute("DELETE FROM MEMBER WHERE IDNumber >?", (idnumber,))
#     mdb.commit()
#   else :
#     db = get_db()
#     cur = db.cursor()
#     cur.execute("DELETE FROM MEMBER WHERE IDNumber>?", (idnumber,))
#     db.commit()
#     cur.execute("DELETE FROM SCORE1 WHERE IDNumber>?", (idnumber,))
#     db.commit()
#     cur.execute("DELETE FROM SCORE2 WHERE IDNumber>?", (idnumber,))
#     db.commit()
#     cur.execute("DELETE FROM SCORE3 WHERE IDNumber>?", (idnumber,))
#     db.commit()
#     mdb = get_mdb()
#     mcur = mdb.cursor()
#     mcur.execute("DELETE FROM MEMBER WHERE IDNumber>?", (idnumber,))
#     mdb.commit()
#     mcur.execute("DELETE FROM SCORE1 WHERE IDNumber>?", (idnumber,))
#     mdb.commit()
#     mcur.execute("DELETE FROM SCORE2 WHERE IDNumber>?", (idnumber,))
#     mdb.commit()
#     mcur.execute("DELETE FROM SCORE3 WHERE IDNumber>?", (idnumber,))
#     mdb.commit()
#     flash("Peserta berhasil dihapus", "success")
#     return redirect(url_for("admin_list_peserta"))
# # ---------------- support ----------------
# @app.route("/admin/delete_member/<idnumber>")
# def delete_member(idnumber):
#   if idnumber == 1 :
#     db = get_db()
#     cur = db.cursor()
#     cur.execute("DELETE FROM MEMBER WHERE IDNumber>?", (idnumber,))
#     db.commit()
#     cur.execute("DELETE FROM SCORE1 WHERE IDNumber>?", (idnumber,))
#     db.commit()
#     cur.execute("DELETE FROM SCORE2 WHERE IDNumber>?", (idnumber,))
#     db.commit()
#     cur.execute("DELETE FROM SCORE3 WHERE IDNumber>?", (idnumber,))
#     db.commit()
#     mdb = get_mdb()
#     mcur = mdb.cursor()
#     mcur.execute("DELETE FROM MEMBER WHERE IDNumber>?", (idnumber,))
#     mdb.commit()
#     mcur.execute("DELETE FROM SCORE1 WHERE IDNumber>?", (idnumber,))
#     mdb.commit()
#     mcur.execute("DELETE FROM SCORE2 WHERE IDNumber>?", (idnumber,))
#     mdb.commit()
#     mcur.execute("DELETE FROM SCORE3 WHERE IDNumber>?", (idnumber,))
#     mdb.commit()
#   else :
#     db = get_db()
#     cur = db.cursor()
#     cur.execute("DELETE FROM MEMBER WHERE IDNumber=?", (idnumber,))
#     db.commit()
#     cur.execute("DELETE FROM SCORE1 WHERE IDNumber=?", (idnumber,))
#     db.commit()
#     cur.execute("DELETE FROM SCORE2 WHERE IDNumber=?", (idnumber,))
#     db.commit()
#     cur.execute("DELETE FROM SCORE3 WHERE IDNumber=?", (idnumber,))
#     db.commit()
#     mdb = get_mdb()
#     mcur = mdb.cursor()
#     mcur.execute("DELETE FROM MEMBER WHERE IDNumber=?", (idnumber,))
#     mdb.commit()
#     mcur.execute("DELETE FROM SCORE1 WHERE IDNumber=?", (idnumber,))
#     mdb.commit()
#     mcur.execute("DELETE FROM SCORE2 WHERE IDNumber=?", (idnumber,))
#     mdb.commit()
#     mcur.execute("DELETE FROM SCORE3 WHERE IDNumber=?", (idnumber,))
#     mdb.commit()
#     flash("Peserta berhasil dihapus", "success")
#     return redirect(url_for("admin_list_peserta"))
@app.route("/admin/peserta_tbody")
@login_required
def admin_peserta_tbody():
    db = get_db()
    cur = db.cursor()
    # Ambil parameter pencarian
    q = request.args.get("q", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()
    page = request.args.get("page", 1, type=int)
    per_page = 21
    # Base query
    base_query = "FROM MEMBER WHERE role='user' AND 1=1"
    params = []
    # Filter nama/ID
    if q:
        base_query += " AND (Name LIKE ? OR IDNumber LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%"])
    # Filter tanggal register
    if start_date and end_date:
        base_query += """
            AND date(substr(tgl_register, 7, 4) || '-' || substr(tgl_register, 4, 2) || '-' || substr(tgl_register, 1, 2))
            BETWEEN ? AND ?
        """
        params.extend([start_date, end_date])
    elif start_date:
        base_query += """
            AND date(substr(tgl_register, 7, 4) || '-' || substr(tgl_register, 4, 2) || '-' || substr(tgl_register, 1, 2)) >= ?
        """
        params.append(start_date)
    elif end_date:
        base_query += """
            AND date(substr(tgl_register, 7, 4) || '-' || substr(tgl_register, 4, 2) || '-' || substr(tgl_register, 1, 2)) <= ?
        """
        params.append(end_date)
    # Hitung total peserta
    cur.execute(f"SELECT COUNT(*) {base_query}", params)
    total = cur.fetchone()[0]
    # Ambil data sesuai halaman
    offset = (page - 1) * per_page
    cur.execute(f"SELECT * {base_query} ORDER BY Name ASC LIMIT ? OFFSET ?", params + [per_page, offset])
    peserta = cur.fetchall()
    total_pages = (total + per_page - 1) // per_page  # pembulatan ke atas

    return render_template(
        "partials/_peserta_tbody.html",
        peserta=peserta,
        q=q,
        start_date=start_date,
        end_date=end_date,
        page=page,
        total_pages=total_pages,
    )
@app.route("/admin/admin_tbody")
@login_required
def admin_tbody():
    db = get_db()
    cur = db.cursor()
    # Ambil parameter pencarian
    q = request.args.get("q", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()
    page = request.args.get("page", 1, type=int)
    per_page = 21
    # Base query
    base_query = "FROM MEMBER WHERE role='admin' AND 1=1"
    params = []
    # Filter nama/ID
    if q:
        base_query += " AND (Name LIKE ? OR IDNumber LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%"])
    # Filter tanggal register
    if start_date and end_date:
        base_query += """
            AND date(substr(tgl_register, 7, 4) || '-' || substr(tgl_register, 4, 2) || '-' || substr(tgl_register, 1, 2))
            BETWEEN ? AND ?
        """
        params.extend([start_date, end_date])
    elif start_date:
        base_query += """
            AND date(substr(tgl_register, 7, 4) || '-' || substr(tgl_register, 4, 2) || '-' || substr(tgl_register, 1, 2)) >= ?
        """
        params.append(start_date)
    elif end_date:
        base_query += """
            AND date(substr(tgl_register, 7, 4) || '-' || substr(tgl_register, 4, 2) || '-' || substr(tgl_register, 1, 2)) <= ?
        """
        params.append(end_date)
    # Hitung total peserta
    cur.execute(f"SELECT COUNT(*) {base_query}", params)
    total = cur.fetchone()[0]
    # Ambil data sesuai halaman
    offset = (page - 1) * per_page
    cur.execute(f"SELECT * {base_query} ORDER BY Name ASC LIMIT ? OFFSET ?", params + [per_page, offset])
    peserta = cur.fetchall()
    total_pages = (total + per_page - 1) // per_page  # pembulatan ke atas

    return render_template(
        "partials/_admin_tbody.html",
        peserta=peserta,
        q=q,
        start_date=start_date,
        end_date=end_date,
        page=page,
        total_pages=total_pages,
    )
@app.route("/admin/edit_member/<int:idnumber>", methods=["GET", "POST"])
def edit_member(idnumber):
    db = get_db()
    mdb = get_mdb()
    cur = db.cursor()
    mcur = mdb.cursor() if mdb else None

    # Ambil data member dari SQLite
    cur.execute("SELECT * FROM MEMBER WHERE IDNumber=?", (idnumber,))
    member = cur.fetchone()
    if not member:
        flash("Peserta tidak ditemukan!", "danger")
        return redirect(url_for("admin_list_peserta"))

    # ✅ Ubah sqlite3.Row → dict agar bisa dimodifikasi
    member = dict(member)

    # print(member)
    # exit()
    if request.method == "POST":
        data = request.get_json()
        try:
            # Ambil data POST dan ubah None → ""
            name = data.get("nama") or ""
            address = data.get("address") or ""
            gender = data.get("gender") or ""
            birthdate = data.get("birthdate") or ""
            age = data.get("age") or ""
            education = data.get("education") or ""
            marital = data.get("marital") or ""
            occupation = data.get("occupation") or ""
            referredby = data.get("referredby") or ""
            role = data.get("role") or ""

            # Format tanggal untuk DB
            birthdate_db = ""
            if birthdate:
                birthdate_db = datetime.strptime(birthdate, "%Y-%m-%d").strftime("%d/%m/%Y")

            sql = """
                UPDATE MEMBER
                SET Name=?, Address=?, Gender=?, Birthdate=?, Age=?, 
                    Education=?, MaritalStatus=?, Occupation=?, ReferredBy=?, role=?
                WHERE IDNumber=?
            """
            params = (name, address, gender, birthdate_db, age, education, marital, occupation, referredby, role, idnumber)
            sqlMbd = """
                UPDATE MEMBER
                SET Name=?, Address=?, Gender=?, Birthdate=?, Age=?, 
                    Education=?, MaritalStatus=?, Occupation=?, ReferredBy=?
                WHERE IDNumber=?
            """
            paramsMbd = (name, address, gender, birthdate_db, age, education, marital, occupation, referredby, idnumber)

            # Update SQLite
            cur.execute(sql, params)
            db.commit()

            # Update Access jika koneksi berhasil
            if mcur:
                mcur.execute(sqlMbd, paramsMbd)
                mdb.commit()

            return jsonify({"success": True, "message": "Data peserta berhasil diperbarui!"})

        except Exception as e:
            db.rollback()
            if mdb:
                mdb.rollback()
            return jsonify({"success": False, "message": f"Gagal menyimpan data: {str(e)}"}), 500

    # --- GET request ---
    # Konversi tanggal untuk input type=date
    birth_raw = next((v for k, v in member.items() if k.lower() == "birthdate"), None)
    if birth_raw:
        try:
            birthdate_val = datetime.strptime(birth_raw, "%d/%m/%Y").strftime("%Y-%m-%d")
        except Exception:
            birthdate_val = ""
    else:
        birthdate_val = ""

    # Ganti None dengan "" agar aman di HTML
    for key in ["Address", "Education", "Occupation", "ReferredBy"]:
        if member.get(key) is None:
            member[key] = ""
    return render_template("edit_member.html", member=member, birthdate=birthdate_val)
@app.route("/admin/edit_admin/<int:idnumber>", methods=["GET", "POST"])
def edit_admin(idnumber):
    db = get_db()
    mdb = get_mdb()
    cur = db.cursor()
    mcur = mdb.cursor() if mdb else None

    # Ambil data member dari SQLite
    cur.execute("SELECT * FROM MEMBER WHERE IDNumber=?", (idnumber,))
    member = cur.fetchone()
    if not member:
        flash("Peserta tidak ditemukan!", "danger")
        return redirect(url_for("list_admin"))

    # ✅ Ubah sqlite3.Row → dict agar bisa dimodifikasi
    member = dict(member)

    # print(member)
    # exit()
    if request.method == "POST":
        data = request.get_json()
        try:
            # Ambil data POST dan ubah None → ""
            name = data.get("nama") or ""
            address = data.get("address") or ""
            gender = data.get("gender") or ""
            birthdate = data.get("birthdate") or ""
            age = data.get("age") or ""
            education = data.get("education") or ""
            marital = data.get("marital") or ""
            occupation = data.get("occupation") or ""
            referredby = data.get("referredby") or ""
            role = data.get("role") or ""

            # Format tanggal untuk DB
            birthdate_db = ""
            if birthdate:
                birthdate_db = datetime.strptime(birthdate, "%Y-%m-%d").strftime("%d/%m/%Y")

            sql = """
                UPDATE MEMBER
                SET Name=?, Address=?, Gender=?, Birthdate=?, Age=?, 
                    Education=?, MaritalStatus=?, Occupation=?, ReferredBy=?, role=?
                WHERE IDNumber=?
            """
            params = (name, address, gender, birthdate_db, age, education, marital, occupation, referredby, role, idnumber)
            sqlMbd = """
                UPDATE MEMBER
                SET Name=?, Address=?, Gender=?, Birthdate=?, Age=?, 
                    Education=?, MaritalStatus=?, Occupation=?, ReferredBy=?
                WHERE IDNumber=?
            """
            paramsMbd = (name, address, gender, birthdate_db, age, education, marital, occupation, referredby, idnumber)

            # Update SQLite
            cur.execute(sql, params)
            db.commit()

            # Update Access jika koneksi berhasil
            if mcur:
                mcur.execute(sqlMbd, paramsMbd)
                mdb.commit()

            return jsonify({"success": True, "message": "Data peserta berhasil diperbarui!"})

        except Exception as e:
            db.rollback()
            if mdb:
                mdb.rollback()
            return jsonify({"success": False, "message": f"Gagal menyimpan data: {str(e)}"}), 500

    # --- GET request ---
    # Konversi tanggal untuk input type=date
    birth_raw = next((v for k, v in member.items() if k.lower() == "birthdate"), None)
    if birth_raw:
        try:
            birthdate_val = datetime.strptime(birth_raw, "%d/%m/%Y").strftime("%Y-%m-%d")
        except Exception:
            birthdate_val = ""
    else:
        birthdate_val = ""

    # Ganti None dengan "" agar aman di HTML
    for key in ["Address", "Education", "Occupation", "ReferredBy"]:
        if member.get(key) is None:
            member[key] = ""
    return render_template("edit_admin.html", member=member, birthdate=birthdate_val)
@app.route("/aktif/<idnumber>")
def aktif(idnumber):
    db = get_db()
    mdb = get_mdb()
    cur = db.cursor()
    mcur = mdb.cursor()

    try:
        cur.execute("UPDATE member SET is_active = 1 WHERE IDNumber = ?", (idnumber,))
        mcur.execute("UPDATE member SET is_active = 1 WHERE IDNumber = ?", (idnumber,))
        db.commit()
        mdb.commit()
        flash(f"Peserta {idnumber} berhasil diaktifkan", "success")
    except Exception as e:
        db.rollback()
        mdb.rollback()
        flash(f"Gagal mengaktifkan peserta {idnumber}: {e}", "danger")

    return redirect(url_for('admin_list_peserta'))


@app.route("/non_aktif/<idnumber>")
def non_aktif(idnumber):
    db = get_db()
    mdb = get_mdb()
    cur = db.cursor()
    mcur = mdb.cursor()

    try:
        cur.execute("UPDATE member SET is_active = 0 WHERE IDNumber = ?", (idnumber,))
        mcur.execute("UPDATE member SET is_active = 0 WHERE IDNumber = ?", (idnumber,))
        db.commit()
        mdb.commit()
        flash(f"Peserta {idnumber} berhasil dinonaktifkan", "warning")
    except Exception as e:
        db.rollback()
        mdb.rollback()
        flash(f"Gagal menonaktifkan peserta {idnumber}: {e}", "danger")

    return redirect(url_for('admin_list_peserta'))

@app.route("/admin/delete_member/<idnumber>")
def delete_member(idnumber):
    db = get_db()
    cur = db.cursor()
    cur.execute("DELETE FROM MEMBER WHERE IDNumber=?", (idnumber,))
    db.commit()
    cur.execute("DELETE FROM SCORE1 WHERE IDNumber=?", (idnumber,))
    db.commit()
    cur.execute("DELETE FROM SCORE2 WHERE IDNumber=?", (idnumber,))
    db.commit()
    cur.execute("DELETE FROM SCORE3 WHERE IDNumber=?", (idnumber,))
    db.commit()
    mdb = get_mdb()
    mcur = mdb.cursor()
    mcur.execute("DELETE FROM MEMBER WHERE IDNumber=?", (idnumber,))
    mdb.commit()
    mcur.execute("DELETE FROM SCORE1 WHERE IDNumber=?", (idnumber,))
    mdb.commit()
    mcur.execute("DELETE FROM SCORE2 WHERE IDNumber=?", (idnumber,))
    mdb.commit()
    mcur.execute("DELETE FROM SCORE3 WHERE IDNumber=?", (idnumber,))
    mdb.commit()
    flash("Peserta berhasil dihapus", "success")
    return redirect(url_for("admin_list_peserta"))
# @app.route('/admin/bulk_action_peserta', methods=['POST'])
# @login_required
# def admin_bulk_action_peserta():
#     # from flask import jsonify, request

#     if session.get("role") != "admin":
#         if request.headers.get("X-Requested-With") == "XMLHttpRequest":
#             return jsonify({"success": False, "message": "Anda tidak punya akses!"})
#         flash("Anda tidak punya akses!", "danger")
#         return redirect(url_for("dashboard"))
    
#     # Deteksi apakah request dari AJAX (JSON) atau Form biasa
#     if request.is_json:
#         data = request.get_json()
#         selected_ids = data.get('selected_ids', [])
#         action = data.get('action')
#     else:
#         selected_ids = request.form.get('selected_ids', '').split(',')
#         action = request.form.get('action')
    
#     # Validasi ID
#     valid_ids = [id.strip() for id in selected_ids if id.strip()]
#     if not valid_ids:
#         msg = "Tidak ada peserta yang dipilih!"
#         if request.headers.get("X-Requested-With") == "XMLHttpRequest":
#             return jsonify({"success": False, "message": msg})
#         flash(msg, "warning")
#         return redirect(url_for('admin_list_peserta'))
    
#     db = get_db()
#     cur = db.cursor()

#     try:
#         if action == 'verifikasi':
#             placeholders = ','.join('?' for _ in valid_ids)
#             cur.execute(f"UPDATE member SET is_active = 1 WHERE IDNumber IN ({placeholders})", valid_ids)
#             db.commit()
#             msg = f"{len(valid_ids)} peserta berhasil diverifikasi!"
#             level = "success"

#         elif action == 'batalkan_verifikasi':
#             placeholders = ','.join('?' for _ in valid_ids)
#             cur.execute(f"UPDATE member SET is_active = 0 WHERE IDNumber IN ({placeholders})", valid_ids)
#             db.commit()
#             msg = f"Verifikasi {len(valid_ids)} peserta dibatalkan!"
#             level = "warning"

#         elif action == 'hapus':
#             placeholders = ','.join('?' for _ in valid_ids)
#             cur.execute(f"DELETE FROM MEMBER WHERE IDNumber IN ({placeholders})", valid_ids)
#             cur.execute(f"DELETE FROM SCORE1 WHERE IDNumber IN ({placeholders})", valid_ids)
#             cur.execute(f"DELETE FROM SCORE2 WHERE IDNumber IN ({placeholders})", valid_ids)
#             cur.execute(f"DELETE FROM SCORE3 WHERE IDNumber IN ({placeholders})", valid_ids)
#             db.commit()

#             # Hapus juga dari Access jika ada
#             try:
#                 mdb = get_mdb()
#                 mcur = mdb.cursor()
#                 mcur.execute(f"DELETE FROM MEMBER WHERE IDNumber IN ({placeholders})", valid_ids)
#                 mcur.execute(f"DELETE FROM SCORE1 WHERE IDNumber IN ({placeholders})", valid_ids)
#                 mcur.execute(f"DELETE FROM SCORE2 WHERE IDNumber IN ({placeholders})", valid_ids)
#                 mcur.execute(f"DELETE FROM SCORE3 WHERE IDNumber IN ({placeholders})", valid_ids)
#                 mdb.commit()
#             except Exception as e:
#                 print(f"Error deleting from Access: {e}")

#             msg = f"{len(valid_ids)} peserta berhasil dihapus!"
#             level = "success"

#         else:
#             msg = "Aksi tidak dikenal!"
#             level = "danger"

#         # Jika AJAX, return JSON agar tidak reload
#         if request.headers.get("X-Requested-With") == "XMLHttpRequest":
#             return jsonify({"success": True, "message": msg})

#         # Jika form biasa, pakai flash + redirect
#         flash(msg, level)
#         return redirect(url_for('admin_list_peserta'))

#     except Exception as e:
#         db.rollback()
#         error_msg = f"Terjadi kesalahan: {str(e)}"
#         print(error_msg)
#         if request.headers.get("X-Requested-With") == "XMLHttpRequest":
#             return jsonify({"success": False, "message": error_msg})
#         flash(error_msg, "danger")
#         return redirect(url_for('admin_list_peserta'))
@app.route('/admin/bulk_action_peserta', methods=['POST'])
@login_required
def admin_bulk_action_peserta():
    if session.get("role") != "admin":
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"success": False, "message": "Anda tidak punya akses!"})
        flash("Anda tidak punya akses!", "danger")
        return redirect(url_for("dashboard"))
    
    # Deteksi apakah request dari AJAX (JSON) atau Form biasa
    if request.is_json:
        data = request.get_json()
        selected_ids = data.get('selected_ids', [])
        action = data.get('action')
    else:
        selected_ids = request.form.get('selected_ids', '').split(',')
        action = request.form.get('action')
    
    valid_ids = [id.strip() for id in selected_ids if id.strip()]
    if not valid_ids:
        msg = "Tidak ada peserta yang dipilih!"
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"success": False, "message": msg})
        flash(msg, "warning")
        return redirect(url_for('admin_list_peserta'))
    
    db = get_db()
    cur = db.cursor()
    
    # Initialize MDB variables
    mdb = None
    mcur = None
    
    try:
        # Try to get Access database connection
        mdb = get_mdb()
        if mdb:
            mcur = mdb.cursor()
        
        valid_ids_norm = [int(id) if str(id).isdigit() else str(id) for id in valid_ids]
        placeholders = ','.join('?' for _ in valid_ids_norm)

        if action == 'verifikasi':
            sql = f"UPDATE MEMBER SET is_active = 1 WHERE IDNumber IN ({placeholders})"
            cur.execute(sql, valid_ids_norm)
            
            # Update MDB if connection is available
            if mcur:
                try:
                    mcur.execute(sql, valid_ids_norm)
                    mdb.commit()
                except Exception as e:
                    print(f"Gagal update MDB: {e}")
                    # Continue with SQLite operation even if MDB fails
            
            db.commit()
            msg = f"{len(valid_ids_norm)} peserta berhasil diverifikasi!"
            level = "success"

        elif action == 'batalkan_verifikasi':
            sql = f"UPDATE MEMBER SET is_active = 0 WHERE IDNumber IN ({placeholders})"
            cur.execute(sql, valid_ids_norm)
            
            # Update MDB if connection is available
            if mcur:
                try:
                    mcur.execute(sql, valid_ids_norm)
                    mdb.commit()
                except Exception as e:
                    print(f"Gagal update MDB: {e}")
                    # Continue with SQLite operation even if MDB fails
            
            db.commit()
            msg = f"Verifikasi {len(valid_ids_norm)} peserta dibatalkan!"
            level = "warning"

        # === AKSI HAPUS ===
        elif action == 'hapus':
            tables = ['SCORE1', 'SCORE2', 'SCORE3', 'MEMBER']

            # Hapus di SQLite
            for table in tables:
                placeholders_sqlite = ','.join('?' for _ in valid_ids_norm)
                cur.execute(f"DELETE FROM {table} WHERE IDNumber IN ({placeholders_sqlite})", valid_ids_norm)
            db.commit()

            # Hapus di MDB jika koneksi tersedia
            if mcur:
                for table in tables:
                    try:
                        placeholders_mdb = ','.join('?' for _ in valid_ids_norm)
                        mcur.execute(f"DELETE FROM {table} WHERE IDNumber IN ({placeholders_mdb})", valid_ids_norm)
                    except Exception as e:
                        print(f"Tabel {table} tidak ada di MDB atau gagal dihapus: {e}")
                        continue
                try:
                    mdb.commit()
                except Exception as e:
                    print(f"Gagal commit MDB: {e}")

            msg = f"{len(valid_ids)} peserta berhasil dihapus!"
            level = "success"

        else:
            msg = "Aksi tidak dikenal!"
            level = "danger"

        # === RESPON ===
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"success": True, "message": msg})
        flash(msg, level)
        return redirect(url_for('admin_list_peserta'))

    except Exception as e:
        db.rollback()
        if mdb:
            try:
                mdb.rollback()
            except:
                pass  # Ignore rollback errors for MDB
        
        error_msg = f"Terjadi kesalahan: {str(e)}"
        print(error_msg)
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"success": False, "message": error_msg})
        flash(error_msg, "danger")
        return redirect(url_for('admin_list_peserta'))
    
    finally:
        # Always ensure MDB connection is closed
        if mdb:
            try:
                mcur.close()
            except:
                pass
            try:
                mdb.close()
            except:
                pass
@app.route('/admin/bulk_action_pesertaV1', methods=['POST'])
@login_required
def admin_bulk_action_pesertaV1():
    if session.get("role") != "admin":
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"success": False, "message": "Anda tidak punya akses!"})
        flash("Anda tidak punya akses!", "danger")
        return redirect(url_for("dashboard"))
    
    # Deteksi apakah request dari AJAX (JSON) atau Form biasa
    if request.is_json:
        data = request.get_json()
        selected_ids = data.get('selected_ids', [])
        action = data.get('action')
    else:
        selected_ids = request.form.get('selected_ids', '').split(',')
        action = request.form.get('action')
    
    valid_ids = [id.strip() for id in selected_ids if id.strip()]
    if not valid_ids:
        msg = "Tidak ada peserta yang dipilih!"
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"success": False, "message": msg})
        flash(msg, "warning")
        return redirect(url_for('admin_list_peserta'))
    
    db = get_db()
    cur = db.cursor()
    mdb = get_mdb()
    mcur = mdb.cursor()
    placeholders = ','.join('?' for _ in valid_ids)

    try:
        valid_ids_norm = [int(id) if str(id).isdigit() else str(id) for id in valid_ids]

        if action == 'verifikasi':
            sql = f"UPDATE MEMBER SET is_active = 1 WHERE IDNumber IN ({placeholders})"
            cur.execute(sql, valid_ids_norm)
            try:
                mcur.execute(sql, valid_ids_norm)
                mdb.commit()
            except Exception as e:
                print(f"Gagal update MDB: {e}")
            db.commit()
            msg = f"{len(valid_ids_norm)} peserta berhasil diverifikasi!"
            level = "success"

        elif action == 'batalkan_verifikasi':
            sql = f"UPDATE MEMBER SET is_active = 0 WHERE IDNumber IN ({placeholders})"
            cur.execute(sql, valid_ids_norm)
            try:
                mcur.execute(sql, valid_ids_norm)
                mdb.commit()
            except Exception as e:
                print(f"Gagal update MDB: {e}")
            db.commit()
            msg = f"Verifikasi {len(valid_ids_norm)} peserta dibatalkan!"
            level = "warning"


        # === AKSI HAPUS ===
        elif action == 'hapus':
            tables = ['SCORE1', 'SCORE2', 'SCORE3', 'MEMBER']

            # Normalisasi tipe data
            valid_ids_norm = [int(id) if str(id).isdigit() else str(id) for id in valid_ids]

            # Hapus di SQLite
            for table in tables:
                placeholders_sqlite = ','.join('?' for _ in valid_ids_norm)
                cur.execute(f"DELETE FROM {table} WHERE IDNumber IN ({placeholders_sqlite})", valid_ids_norm)
            db.commit()

            # Hapus di MDB
            for table in tables:
                try:
                    placeholders_mdb = ','.join('?' for _ in valid_ids_norm)
                    mcur.execute(f"DELETE FROM {table} WHERE IDNumber IN ({placeholders_mdb})", valid_ids_norm)
                except Exception as e:
                    print(f"Tabel {table} tidak ada di MDB atau gagal dihapus: {e}")
                    continue
            mdb.commit()

            msg = f"{len(valid_ids)} peserta berhasil dihapus!"
            level = "success"

        else:
            msg = "Aksi tidak dikenal!"
            level = "danger"

        # === RESPON ===
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"success": True, "message": msg})
        flash(msg, level)
        return redirect(url_for('admin_list_peserta'))

    except Exception as e:
        db.rollback()
        mdb.rollback()
        error_msg = f"Terjadi kesalahan: {str(e)}"
        print(error_msg)
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"success": False, "message": error_msg})
        flash(error_msg, "danger")
        return redirect(url_for('admin_list_peserta'))

# Ganti nama route untuk konsistensi
@app.route("/verifikasi/<idnumber>")
def verifikasi_peserta(idnumber):
    db = get_db()
    mdb = get_mdb()
    cur = db.cursor()
    mcur = mdb.cursor()

    try:
        cur.execute("UPDATE member SET is_active = 1 WHERE IDNumber = ?", (idnumber,))
        mcur.execute("UPDATE member SET is_active = 1 WHERE IDNumber = ?", (idnumber,))
        db.commit()
        mdb.commit()
        flash(f"Peserta {idnumber} berhasil diverifikasi", "success")
    except Exception as e:
        db.rollback()
        mdb.rollback()
        flash(f"Gagal verifikasi peserta {idnumber}: {e}", "danger")

    return redirect(url_for("admin_list_peserta"))


@app.route("/batalkan_verifikasi/<idnumber>")
def batalkan_verifikasi_peserta(idnumber):
    db = get_db()
    mdb = get_mdb()
    cur = db.cursor()
    mcur = mdb.cursor()

    try:
        cur.execute("UPDATE member SET is_active = 0 WHERE IDNumber = ?", (idnumber,))
        mcur.execute("UPDATE member SET is_active = 0 WHERE IDNumber = ?", (idnumber,))
        db.commit()
        mdb.commit()
        flash(f"Verifikasi peserta {idnumber} dibatalkan", "warning")
    except Exception as e:
        db.rollback()
        mdb.rollback()
        flash(f"Gagal batalkan verifikasi peserta {idnumber}: {e}", "danger")

    return redirect(url_for("admin_list_peserta"))

# ---------------- robust wide-table support ----------------
import sqlite3
def _get_q_columns(conn, table_name, prefix='Q'):
    """Return ordered list of Q columns present in the table (e.g. Q1,Q2,...)."""
    cur = conn.cursor()
    try:
        cur.execute(f"PRAGMA table_info({table_name})")
        cols = [r[1] for r in cur.fetchall()]
    except sqlite3.OperationalError:
        return []
    qcols = [c for c in cols if c.upper().startswith(prefix.upper())]
    # try to sort by numeric suffix if present
    def q_key(name):
        s = name[len(prefix):]
        try:
            return int(s)
        except:
            return 999999
    qcols.sort(key=q_key)
    return qcols
def store_answers(answers: dict, meta: dict = None):
    """
    answers: dict mapping qno (int) -> ans (0/1)
    This function will create one row in SCORE1 (Q1..Q200), SCORE2 (Q201..Q400), SCORE3 (Q401..Q567)
    and populate only the Q-columns that exist in the DB.
    meta: optional dict for reports or IDNumber field
    """
    db = get_db()
    cur = db.cursor()
    mdb = get_mdb()
    if mdb is None:
        mdb = get_mdb()
        # Jika masih None, maka beri error
        if mdb is None:
            print("Failed to connect to database.")
            return
    curmdb = mdb.cursor()
    groups = [
        ('SCORE1', range(1,201)),
        ('SCORE2', range(201,401)),
        ('SCORE3', range(401,568))
    ]
    for table, rng in groups:
        qcols = _get_q_columns(db, table, prefix='Q')
        if not qcols:
            # table not present or no Q columns; skip
            continue
        # build dict of column -> value for this table
        rowdata = {}
        for col in qcols:
            # extract numeric suffix
            try:
                num = int(col[1:])  # remove leading 'Q'
            except:
                continue
            if num in rng and str(num) in map(str, answers.keys()):
                # answers keys can be int or str; handle both
                val = answers.get(num, answers.get(str(num)))
                if val is None:
                    continue
                rowdata[col] = int(val)
        # also add metadata columns if they exist (IDNumber, TestDate etc.)
        # try to set IDNumber as auto report id or timestamp
        try:
            cur.execute(f"PRAGMA table_info({table})")
            cols = [r[1] for r in cur.fetchall()]
        except sqlite3.OperationalError:
            cols = []
        if 'IDNumber' in cols:
            # choose an IDNumber: if meta contains id use it, else use timestamp string
            idval = None
            if meta and 'user_id' in meta:
                idval = meta['user_id']
            else:
                idval = datetime.now().strftime("%d/%m/%Y")
            rowdata['IDNumber'] = idval
        if 'TestDate' in cols:
            rowdata['TestDate'] = datetime.now().strftime("%d/%m/%Y")
        if 'TestSetting' in cols:
            rowdata['TestSetting'] = session.get('TestSetting')
        if 'ScorerInitials' in cols:
            rowdata['ScorerInitials'] = '-'
        if 'TimeStart' in cols:
            rowdata['TimeStart'] = session.get('TimeStart')
        if 'TimeFinish' in cols:
            rowdata['TimeFinish'] = datetime.now().strftime("%H.%M")
        # Build INSERT statement (only columns present in rowdata)
        if rowdata:
            columns = ','.join(rowdata.keys())
            placeholders = ','.join('?' for _ in rowdata)
            values = list(rowdata.values())
            sql = f"INSERT INTO {table} ({columns}) VALUES ({placeholders})"
            try:
                cur.execute(sql, values)
                curmdb.execute(sql, values)
            except Exception as e:
                # fallback: try to create minimal table if table exists but different schema
                # create companion table if necessary
                comp = f"{table}_store"
                cur.execute(f"""CREATE TABLE IF NOT EXISTS {comp} (
                                    qno INTEGER PRIMARY KEY,
                                    answer INTEGER
                                )""")
                for k,v in rowdata.items():
                    # if k like Qxxx -> insert into store
                    if k.upper().startswith('Q'):
                        qno = int(k[1:]) if k[1:].isdigit() else None
                        if qno:
                            cur.execute(f"REPLACE INTO {comp} (qno, answer) VALUES (?,?)", (qno, int(v)))
                            curmdb.execute(f"REPLACE INTO {comp} (qno, answer) VALUES (?,?)", (qno, int(v)))
    db.commit()
    mdb.commit()
def compute_scales_from_db():
    """
    Read latest row from SCORE1/SCORE2/SCORE3 wide tables (Q columns) and aggregate answers.
    Returns same structure as previous compute_scales_from_db (basic_t, clinical_sub, etc.)
    """
    db = get_db()
    cur = db.cursor()
    answers = {}
    groups = [
        ('SCORE1', range(1,201)),
        ('SCORE2', range(201,401)),
        ('SCORE3', range(401,568))
    ]
    for table, rng in groups:
        qcols = _get_q_columns(db, table, prefix='Q')
        if not qcols:
            # try companion store table
            try:
                cur.execute(f"SELECT qno,answer FROM {table}_store ORDER BY rowid DESC")
                rows = cur.fetchall()
                for r in rows:
                    qno = int(r[0]); ans = int(r[1])
                    answers[qno] = ans
                continue
            except Exception:
                continue
        # Read latest inserted row from that wide table
        try:
            # pick only Q columns in SELECT
            cols_sql = ','.join(qcols)
            cur.execute(f"SELECT {cols_sql} FROM {table} ORDER BY rowid DESC LIMIT 1")
            row = cur.fetchone()
            if row:
                # row is tuple; map qcols -> values
                for i, col in enumerate(qcols):
                    val = row[i]
                    if val is None:
                        continue
                    # numeric suffix:
                    try:
                        qno = int(col[1:])
                    except:
                        continue
                    try:
                        answers[qno] = int(val)
                    except:
                        # if value stored as 'True'/'False'
                        if str(val).lower() in ('true','1','yes','on'):
                            answers[qno] = 1
                        else:
                            answers[qno] = 0
        except Exception:
            # ignore errors for this table
            continue
    # Now compute demo scales (same approach as before)
    basic = {}
    for scale in range(1,11):
        selected = [v for q,v in answers.items() if (q % 10) == (scale % 10)]
        basic[scale] = int(sum(selected)) if selected else 0
    clinical_sub = {f"CS{i}": basic.get(i,0)//1 for i in range(1,6)}
    supplementary = {f"SUP{i}": basic.get(i,0)//1 for i in range(1,6)}
    content = {f"C{i}": basic.get(i,0)//1 for i in range(1,9)}
    rc = {f"RC{i}": basic.get(i,0)//1 for i in range(1,6)}
    psy5 = {f"PSY{i}": basic.get(i,0)//1 for i in range(1,5)}
    def to_tscore(x):
        return 50 + int(x * 2)
    basic_t = {k: to_tscore(v) for k,v in basic.items()}
    clinical_t = {k: to_tscore(v) for k,v in clinical_sub.items()}
    supp_t = {k: to_tscore(v) for k,v in supplementary.items()}
    content_t = {k: to_tscore(v) for k,v in content.items()}
    rc_t = {k: to_tscore(v) for k,v in rc.items()}
    psy5_t = {k: to_tscore(v) for k,v in psy5.items()}
    return {
        'basic_raw': basic,
        'basic_t': basic_t,
        'clinical_sub': clinical_t,
        'supplementary': supp_t,
        'content': content_t,
        'rc': rc_t,
        'psy5': psy5_t,
        'answers_count': len(answers)
    }
def generate_report_document(scales):
    """Build the textual report sections using (placeholder) MMPI-2 style wording.
    Replace these texts with the official MMPI-2 standardized phraseology if provided.
    """
    # Validity/Profile Validitas
    validity = (
        "Responden mengisi seluruh tes dengan lengkap, cukup konsisten dalam merespons materi tes, "
        "melaporkan apa adanya dan tidak berusaha menunjukkan kesan yang baik dalam tes. Responden tidak berlebihan "
        "dalam menganggap pernyataan-pernyataan dalam tes. Dengan demikian, skor validitas adalah "
    )
    # Mental Capacity Index (placeholder)
    capacity = (
    "Variabel kapasitas mental menunjukkan: "
    )
    # Basic Scale paragraph (sample)
    basic_lines = []
    for s, t in scales['basic_t'].items():
        basic_lines.append(f"Scale {s}: T-score = {t}.")
    basic_text = ' '.join(basic_lines)
    personality_index = (
        "Indeks kepribadian dasar menyajikan gambaran umum kecenderungan perilaku dan afektif. "
        "Gunakan interpretasi klinis berhati-hati dan hubungkan dengan data anamnesis."
    )
    conclusion = (
        "Kesimpulan sementara: Hasil ini hanya sebagai alat bantu psikologis dan bukan diagnosis klinis final. "
        "Saran: tindak lanjut wawancara klinis dan pemeriksaan ulang jika diperlukan."
    )
    return {
        'validity_text': validity,
        'capacity_text': capacity,
        'basic_text': basic_text,
        'personality_index_text': personality_index,
        'conclusion_text': conclusion
    }
# ------------------ Routes ------------------
# helper: get question range for page
def page_range(page):
    if page == 1:
        return range(1, 201)
    if page == 2:
        return range(201, 401)
    if page == 3:
        return range(401, 568)  # 401..567 inclusive
    return range(1, 201)
@app.route("/info_mmpi")
def info_mmpi():
    return render_template("info_mmpi.html")
@app.route("/")
def index():
    db_path = "mmpi.db"  # sesuaikan path database kamu
    status_db = "Aktif ✅" if os.path.exists(db_path) else "Tidak Aktif ❌"
    return render_template("index.html", status_db=status_db)
@app.route('/submit_demo', methods=['POST'])
def submit_demo():
    payload = request.form.get('payload','{}')
    try:
        answers = json.loads(payload)
    except Exception as e:
        return f"Invalid JSON: {e}", 400
    store_answers(answers)
    # create a report record
    db = get_db()   
    cur = db.cursor()
    cur.execute("INSERT INTO reports (date, meta) VALUES (?,?)", (datetime.now().strftime("%d/%m/%Y"), json.dumps({'note':'demo'})))
    db.commit()
    report_id = cur.lastrowid
    # return redirect(url_for('show_report', report_id=report_id))
@app.route('/test/<int:user_id>/', defaults={'page': 1}, methods=['GET','POST'])
@app.route('/test/<int:user_id>/<int:page>', methods=['GET','POST'])
@login_required
def take_test(user_id, page):
    # normalize page
    if page < 1: page = 1
    if page > 3: page = 3
    # --- Load User ---
    db = get_db()
    cur = db.cursor()
    # cur.execute("SELECT Name FROM MEMBER WHERE IDNumber=?", (str(user_id),))
    cur.execute("SELECT Name FROM MEMBER WHERE IDNumber=?", (user_id,))
    row = cur.fetchone()
    if not row:
        flash(f"User dengan ID {user_id} tidak ditemukan.", "danger")
        return redirect(url_for('dashboard'))
    user_name = row['Name']   
    # --- Load questions for the page ---
    questions = []
    try:
        start = min(page_range(page))
        end = max(page_range(page))
        cur.execute("SELECT id, text FROM QUESTIONS WHERE id BETWEEN ? AND ? ORDER BY id", (start, end))
        rows = cur.fetchall()
        if rows:
            questions = [(r['id'], r['text']) for r in rows]
        else:
            questions = [(i, f"Contoh item soal nomor {i}") for i in page_range(page)]
    except sqlite3.OperationalError:
        questions = [(i, f"Contoh item soal nomor {i}") for i in page_range(page)]
    # --- Session cache per user ---
    sess_key = f"mmpi_answers_{user_id}"
    cached = session.get(sess_key, {})  # dict: qno -> answer (0/1)
    if request.method == 'POST':
        # merge posted answers into cache
        for key, val in request.form.items():
            if key.startswith('q'):
                try:
                    qno = int(key[1:])
                except:
                    continue
                try:
                    a = int(val)
                except:
                    a = 1 if str(val).lower() in ('true','1','yes','on') else 0
                cached[str(qno)] = a  # store as strings
        # update session
        session[sess_key] = cached
        # navigation action
        action = request.form.get('action', 'next')
        if action == 'prev':
            target = max(1, page - 1)
            return redirect(url_for('take_test', user_id=user_id, page=target))
        elif action == 'next':
            target = min(3, page + 1)
            return redirect(url_for('take_test', user_id=user_id, page=target))
        elif action == 'finish':
            # Save answers
            answers_to_save = {int(k): int(v) for k,v in cached.items()}
            # store_answers(user_id, answers_to_save)  # pastikan store_answers menerima user_id
            store_answers(answers_to_save, meta={'user_id': user_id})
            # create report entry
            cur.execute(
                "INSERT INTO reports (date, meta) VALUES (?, ?)",
                (datetime.now().strftime("%d/%m/%Y"), json.dumps({'note':'test submit', 'user_id': user_id}))
            )
            db.commit()
            report_id = cur.lastrowid
            session.pop(sess_key, None)
            flash("Jawaban tersimpan dan laporan dibuat.", "success")
            # return redirect(url_for('show_report', report_id=report_id))
            return redirect(url_for('dashboard', user_id=report_id))
        # safety: redirect ke current page
        return redirect(url_for('take_test', user_id=user_id, page=page))
    session['TestDate']=datetime.now().strftime('%d/%m/%Y')
    session['Time_Start']=datetime.now().strftime('%H.%M')
    # GET: pre-fill answers
    filled = {int(k): v for k,v in cached.items()}
    return render_template(
        'test.html',
        user_id=user_id,
        user_name=user_name,   # kirim ke template
        page=page,
        questions=questions,
        filled=filled,
        date=datetime.now().strftime('%d/%m/%Y'),
        time_start=datetime.now().strftime('%H.%M'),
    )
@app.route('/reports')
def list_reports():
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id, date, meta FROM reports ORDER BY id DESC")
    rows = cur.fetchall()
    items = [dict(r) for r in rows]
    html = '<h2>Reports</h2><ul>'
    for it in items:
        html += f"<li><a href='/report/{it['id']}'>Report #{it['id']} - {it['date']}</a></li>"
    html += '</ul><p><a href="/">Back</a></p>'
    return html
@app.route('/report/<report_id>')
def report(report_id):
    from mmpi2_engine import compute_scales_from_db2_integrated
    result = compute_scales_from_db2_integrated(report_id, save_to_db=False)
    if not result:
        flash("Data tidak ditemukan untuk ID ini.", "danger")
        return redirect(url_for('index'))
    # Buat objek report agar cocok dengan template report.html
    report = {
        'id': report_id,
        'nama': 'Nama Peserta',
        'umur': '—',
        'pendidikan': '—',
        'test': 'Tes Psikologi MMPI-2',
        'validity_text': 'Sikap terhadap tes dinilai dari konsistensi dan kejujuran jawaban.',
        'validity_score': 2 if result['vrin'] < 10 and result['trin'] < 10 else 1 if result['vrin'] < 15 else 0,
        'capacity_text': 'Indeks ini menunjukkan kemampuan umum individu dalam beradaptasi dan bekerja efektif.',
        'performance_potential': result['indices']['Potensi Kinerja'],
        'adaptation_ability': result['indices']['Kemampuan Adaptasi'],
        'psychological_constraints': result['indices']['Kendala Psikologis'],
        'risk_behavior': result['indices']['Perilaku Berisiko'],
        'moral_integrity': result['indices']['Integritas Moral'],
        'capacity_index': round(sum(result['indices'].values()) * 1.0, 2),
        'Openness': result['OCEAN']['O'],
        'Conscientiousness': result['OCEAN']['C'],
        'Extraversion': result['OCEAN']['E'],
        'Agreeableness': result['OCEAN']['A'],
        'Neuroticism': result['OCEAN']['N'],
        'ocean_total': round(sum(result['OCEAN'].values()), 2),
    }
    charts = result['charts']
    return render_template('report.html', report=report, charts=charts)
# @app.route('/report_pdf/<int:report_id>')
# def report_pdf(report_id):
#     # Render same HTML and convert to PDF
#     db = get_db()
#     cur = db.cursor()
#     cur.execute("SELECT * FROM MEMBER WHERE IDNumber=?", (report_id,))
#     user = cur.fetchone()
#     if user:
#         userData = {
#             'nama': user.Name, 
#             'usia': user.Age,
#             'pendidikan': user.Education
#         }
#     else:
#         userData = {'nama':'-','keperluan':report_id}
#     scales = compute_scales_from_db()
#     texts = generate_report_document(scales)
#     charts = {
#         'basic': {
#             'labels': [str(k) for k in scales['basic_t'].keys()],
#             'data': list(scales['basic_t'].values())
#         },
#         'clinical_sub': {
#             'labels': list(scales['clinical_sub'].keys()),
#             'data': list(scales['clinical_sub'].values())
#         },
#         'supplementary': {
#             'labels': list(scales['supplementary'].keys()),
#             'data': list(scales['supplementary'].values())
#         },
#         'content': {
#             'labels': list(scales['content'].keys()),
#             'data': list(scales['content'].values())
#         },
#         'rc': {
#             'labels': list(scales['rc'].keys()),
#             'data': list(scales['rc'].values())
#         },
#         'psy5': {
#             'labels': list(scales['psy5'].keys()),
#             'data': list(scales['psy5'].values())
#         }
#     }
#     report = {'id': report_id, 'date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
#     report.update(texts)
#     report.update(userData)
#     html = render_template('report.html', report=report, charts=charts)
#     # Try to convert to PDF: prefer weasyprint if installed, otherwise return HTML
#     try:
#         from weasyprint import HTML
#         pdf = HTML(string=html).write_pdf()
#         return send_file(BytesIO(pdf), mimetype='application/pdf', as_attachment=True, download_name=f'report_{report_id}.pdf')
#     except Exception:
#         return html
def compute_scales_from_db2(report_id):
    """Compute MMPI-2 scales from database for given report_id"""
    db = get_db()
    cur = db.cursor()
    
    # Get all answers for this user
    answers = {}
    
    # Get answers from SCORE1 (Q1-Q200)
    cur.execute("SELECT * FROM SCORE1 WHERE IDNumber=?", (report_id,))
    score1 = cur.fetchone()
    if score1:
        for i in range(1, 201):
            col_name = f"Q{i}"
            if col_name in score1.keys():
                answers[i] = score1[col_name]
    
    # Get answers from SCORE2 (Q201-Q400)  
    cur.execute("SELECT * FROM SCORE2 WHERE IDNumber=?", (report_id,))
    score2 = cur.fetchone()
    if score2:
        for i in range(201, 401):
            col_name = f"Q{i}"
            if col_name in score2.keys():
                answers[i] = score2[col_name]
    
    # Get answers from SCORE3 (Q401-Q567)
    cur.execute("SELECT * FROM SCORE3 WHERE IDNumber=?", (report_id,))
    score3 = cur.fetchone()
    if score3:
        for i in range(401, 568):
            col_name = f"Q{i}"
            if col_name in score3.keys():
                answers[i] = score3[col_name]
    
    # Calculate validity scales
    validity_scores = calculate_validity_scales(answers)
    validity_index = determine_validity_index(validity_scores, len(answers))
    
    # Calculate clinical scales
    clinical_scores = calculate_clinical_scales(answers)
    
    # Calculate supplementary scales
    supplementary_scores = calculate_supplementary_scales(answers)
    
    # Calculate content scales
    content_scores = calculate_content_scales(answers)
    
    # Calculate restructured clinical scales
    rc_scores = calculate_rc_scales(answers)
    
    # Calculate PSY-5 scales
    psy5_scores = calculate_psy5_scales(answers)
    
    
    return {
        'validity': validity_scores,
        'validity_index': validity_index,
        'basic_t': clinical_scores,
        'clinical_sub': calculate_clinical_subscales(answers),
        'supplementary': supplementary_scores,
        'content': content_scores,
        'rc': rc_scores,
        'psy5': psy5_scores,
        'answers_count': len(answers)
    }
def calculate_validity_scales(answers):
    """Calculate validity scales with proper scoring rules"""
    
    # Initialize validity scales
    validity_scores = {
        'VRIN': 0, 'TRIN': 0, 'F': 0, 'L': 0, 'K': 0,
        'FB': 0, 'FP': 0, 'S': 0  # Semua skala validitas
    }
    
    # Special pairs for VRIN and TRIN calculation
    vrin_pairs = []
    trin_pairs = []
    
    # Get VRIN and TRIN pairs from RAW SCORE table
    db = get_db()
    cur = db.cursor()
    
    # Get VRIN pairs
    cur.execute("SELECT Q, Q2 FROM [RAW SCORE] WHERE Scale='VAL_VRIN'")
    vrin_pairs = [(row['Q'], row['Q2']) for row in cur.fetchall()]
    
    # Get TRIN pairs  
    cur.execute("SELECT Q, Q2, V, V2 FROM [RAW SCORE] WHERE Scale='VAL_TRIN'")
    trin_pairs = cur.fetchall()
    
    # Calculate VRIN (Variable Response Inconsistency)
    for q1, q2 in vrin_pairs:
        if q1 in answers and q2 in answers:
            # VRIN: inconsistent responses get 1 point
            if answers[q1] == answers[q2]:
                validity_scores['VRIN'] += 0  # Consistent
            else:
                validity_scores['VRIN'] += 1  # Inconsistent
    
    # Calculate TRIN (True Response Inconsistency)
    for pair in trin_pairs:
        q1, q2, v1, v2 = pair['Q'], pair['Q2'], pair['V'], pair['V2']
        if q1 in answers and q2 in answers:
            # Convert answers to match expected pattern
            ans1 = 'T' if answers[q1] == 1 else 'F'
            ans2 = 'T' if answers[q2] == 1 else 'F'
            
            # TRIN: check if responses match expected pattern
            if (ans1 == v1 and ans2 == v2) or (ans1 != v1 and ans2 != v2):
                validity_scores['TRIN'] += 0  # Appropriate response pattern
            else:
                validity_scores['TRIN'] += 1  # Inappropriate pattern
    
    # Calculate F, L, K scales from questions
    for q_num, answer in answers.items():
        cur.execute("SELECT * FROM QUESTIONS WHERE id=?", (q_num,))
        question = cur.fetchone()
        
        if question:
            scale = question['scale']
            key_type = question['key_type']
            score_ya = int(question['score_ya'])
            score_tidak = int(question['score_tidak'])
            
            # Calculate score based on answer and key
            if answer == 1:  # True/Yes
                current_score = score_ya
            else:  # False/No
                current_score = score_tidak
            
            # Add to appropriate validity scale
            if scale in validity_scores:
                validity_scores[scale] += current_score
    
    
    return validity_scores
def determine_validity_index(validity_scores, answers_count):
    """Determine overall validity index (0, 1, or 2) based on validity scales"""
    
    # Critical cutoffs for validity scales (based on MMPI-2 norms)
    critical_cutoffs = {
        'VRIN': 13,  # Raw score > 13 suggests random responding
        'TRIN': 13,  # Raw score > 13 suggests yea-saying/nay-saying
        'F': 23,     # Raw score > 23 suggests over-reporting
        'L': 6,      # Raw score > 6 suggests faking good
        'K': 20      # Raw score > 20 suggests defensiveness
    }
    
    # Count critical elevations
    critical_count = 0
    for scale, cutoff in critical_cutoffs.items():
        if validity_scores.get(scale, 0) > cutoff:
            critical_count += 1
    
    # Determine overall validity
    if critical_count >= 2:
        return 0  # Tidak valid
    elif critical_count == 1:
        return 1  # Valid dengan modifikasi
    else:
        return 2  # Valid sepenuhnya
def get_validity_text(validity_index, validity_scores):
    """Generate descriptive text based on validity assessment"""
    
    base_text = "Responden mengisi seluruh tes dengan lengkap"
    
    if validity_index == 0:
        return f"{base_text}, namun terdapat indikasi masalah validitas yang signifikan. Skor validitas menunjukkan pola respons yang tidak konsisten atau upaya untuk menggambarkan diri secara tidak akurat. Profil tidak dapat diinterpretasi dengan andal."
    
    elif validity_index == 1:
        issues = []
        if validity_scores.get('VRIN', 0) > 13:
            issues.append("inkonsistensi dalam merespons")
        if validity_scores.get('TRIN', 0) > 13:
            issues.append("kecenderungan setuju/tidak setuju")
        if validity_scores.get('F', 0) > 23:
            issues.append("pelaporan gejala yang berlebihan")
        if validity_scores.get('L', 0) > 6:
            issues.append("upaya menggambarkan diri terlalu positif")
        
        issues_text = ", ".join(issues)
        return f"{base_text}, cukup konsisten dalam merespons materi tes, meskipun terdapat {issues_text}. Interpretasi perlu dilakukan dengan hati-hati dan mempertimbangkan faktor-faktor tersebut."
    
    else:  # validity_index == 2
        return f"{base_text}, cukup konsisten dalam merespons materi tes, melaporkan apa adanya dan tidak berusaha menunjukkan kesan yang baik dalam tes. Responden tidak berlebihan dalam menganggap pernyataan-pernyataan dalam tes. Dengan demikian, skor validitas adalah"
def calculate_clinical_scales(answers):
    """Calculate basic clinical scales and convert to T-scores"""
    scales = {
        'HS': 0, 'D': 0, 'HY': 0, 'PD': 0, 'MF': 0, 
        'PA': 0, 'PT': 0, 'SC': 0, 'MA': 0, 'SI': 0
    }
    
    for q_num, answer in answers.items():
        db = get_db()
        cur = db.cursor()
        cur.execute("SELECT * FROM QUESTIONS WHERE id=?", (q_num,))
        question = cur.fetchone()
        
        if question and question['kelompok_scale'] == 'Klinis':
            scale = question['scale']
            key_type = question['key_type']
            score_ya = int(question['score_ya'])
            score_tidak = int(question['score_tidak'])
            
            if answer == 1:  # True/Yes
                score = score_ya
            else:  # False/No
                score = score_tidak
                
            if scale in scales:
                scales[scale] += score
    
    # Convert raw scores to T-scores (simplified conversion)
    # In real MMPI-2, this uses complex conversion tables
    t_scores = {}
    for scale, raw_score in scales.items():
        # Simplified T-score conversion: T = 50 + 10*(raw_score - mean)/std
        # Using approximate values for demonstration
        t_scores[scale] = min(120, max(30, 50 + (raw_score - 10) * 2))
    
    return t_scores
def calculate_clinical_subscales(answers):
    """Calculate clinical subscales"""
    # Define subscales based on MMPI-2 structure
    subscales = {
        'SUB_D1': 0, 'SUB_D2': 0, 'SUB_D3': 0, 'SUB_D4': 0, 'SUB_D5': 0,
        'SUB_HY1': 0, 'SUB_HY2': 0, 'SUB_HY3': 0, 'SUB_HY4': 0, 'SUB_HY5': 0,
        'SUB_PD1': 0, 'SUB_PD2': 0, 'SUB_PD3': 0, 'SUB_PD4': 0, 'SUB_PD5': 0,
        'SUB_PA1': 0, 'SUB_PA2': 0, 'SUB_PA3': 0,
        'SUB_SC1': 0, 'SUB_SC2': 0, 'SUB_SC3': 0, 'SUB_SC4': 0, 'SUB_SC5': 0, 'SUB_SC6': 0,
        'SUB_MA1': 0, 'SUB_MA2': 0, 'SUB_MA3': 0, 'SUB_MA4': 0,
        'SUB_SI1': 0, 'SUB_SI2': 0, 'SUB_SI3': 0
    }
    
    # Simplified calculation - in real implementation, use specific questions for each subscale
    for scale in subscales:
        subscales[scale] = min(100, max(0, 50 + (len(answers) % 20)))
    
    return subscales
def calculate_supplementary_scales(answers):
    """Calculate supplementary scales"""
    supplementary = {
        'SUP_A': 0, 'SUP_R': 0, 'SUP_ES': 0, 'SUP_MACR': 0, 'SUP_AAS': 0,
        'SUP_APS': 0, 'SUP_MDS': 0, 'SUP_HO': 0, 'SUP_DO': 0, 'SUP_RE': 0,
        'SUP_MT': 0, 'SUP_GM': 0, 'SUP_GF': 0, 'SUP_PK': 0
    }
    
    # Simplified calculation
    for scale in supplementary:
        supplementary[scale] = min(100, max(0, 50 + (len(answers) % 15)))
    
    return supplementary
def calculate_content_scales(answers):
    """Calculate content scales"""
    content = {
        'CON_ANX': 0, 'CON_FRS': 0, 'CON_OBS': 0, 'CON_DEP': 0, 'CON_HEA': 0,
        'CON_BIZ': 0, 'CON_ANG': 0, 'CON_CYN': 0, 'CON_ASP': 0, 'CON_TPA': 0,
        'CON_LSE': 0, 'CON_SOD': 0, 'CON_FAM': 0, 'CON_WRK': 0, 'CON_TRT': 0
    }
    
    # Simplified calculation
    for scale in content:
        content[scale] = min(100, max(0, 50 + (len(answers) % 25)))
    
    return content
def calculate_rc_scales(answers):
    """Calculate restructured clinical scales"""
    rc_scales = {
        'RES_RCD': 0, 'RES_RC1': 0, 'RES_RC2': 0, 'RES_RC3': 0, 'RES_RC4': 0,
        'RES_RC6': 0, 'RES_RC7': 0, 'RES_RC8': 0, 'RES_RC9': 0
    }
    
    # Simplified calculation
    for scale in rc_scales:
        rc_scales[scale] = min(100, max(0, 50 + (len(answers) % 20)))
    
    return rc_scales
def calculate_psy5_scales(answers):
    """Calculate PSY-5 scales"""
    psy5 = {
        'PSY_AGGR': 0, 'PSY_PSYC': 0, 'PSY_DISC': 0, 'PSY_NEGE': 0, 'PSY_INTR': 0
    }
    
    # Simplified calculation
    for scale in psy5:
        psy5[scale] = min(100, max(0, 50 + (len(answers) % 30)))
    
    return psy5
def generate_report_document(scales):
    """Generate report text based on calculated scales"""
    
    # Validity assessment
    validity_index = scales['validity_index']
    validity_scores = scales['validity']
    validity_text = get_validity_text(validity_index, validity_scores)
    # Capacity assessment
    capacity_text = "Variabel kapasitas mental menunjukkan:"
    
    # Calculate capacity indices based on scales
    performance_potential = calculate_performance_potential(scales)
    adaptation_ability = calculate_adaptation_ability(scales)
    psychological_constraints = calculate_psychological_constraints(scales)
    risk_behavior = calculate_risk_behavior(scales)
    moral_integrity = calculate_moral_integrity(scales)
    
    capacity_index = performance_potential + adaptation_ability + psychological_constraints + risk_behavior + moral_integrity
    
    # OCEAN personality scores
    ocean_scores = calculate_ocean_scores(scales)
    ocean_total = sum(ocean_scores.values())
    
    return {
        'validity_text': validity_text,
        'validity_score': validity_index,  # 0, 1, atau 2
        'performance_potential': performance_potential,
        'adaptation_ability': adaptation_ability,
        'psychological_constraints': psychological_constraints,
        'risk_behavior': risk_behavior,
        'moral_integrity': moral_integrity,
        'capacity_index': round(capacity_index, 1),
        'ocean_scores': ocean_scores,
        'ocean_total': ocean_total
    }
def calculate_performance_potential(scales):
    """Calculate performance potential (0-2 scale: higher = better potential).
    Inverted from HS, D, HY: high pathology = low potential."""
    # Extract T-scores
    hs = scales['basic_t'].get('HS', 50)
    d = scales['basic_t'].get('D', 50)
    hy = scales['basic_t'].get('HY', 50)
    
    # Validity check
    f_score = scales['basic_t'].get('F', 50)
    if f_score > 90:
        return None
    
    # Reliability weights (HS=0.71, D=0.86, HY=0.66; total=2.23)
    total_reliab = 2.23
    w_hs, w_d, w_hy = 0.71/total_reliab, 0.86/total_reliab, 0.66/total_reliab
    
    # Inverted normalize (50→1, 100→0, 0→2)
    norm_hs = max(0, min(2, 2 - ((hs - 50)/50)))
    norm_d = max(0, min(2, 2 - ((d - 50)/50)))
    norm_hy = max(0, min(2, 2 - ((hy - 50)/50)))
    
    performance = round(w_hs * norm_hs + w_d * norm_d + w_hy * norm_hy, 2)
    return performance  # No min(2) needed, already clamped
def calculate_adaptation_ability(scales):
    """Calculate adaptation ability (0-2 scale: higher = better adaptation).
    Inverted from SI, PT: high introversion/anxiety = low adaptation."""
    # Extract T-scores
    si = scales['basic_t'].get('SI', 50)
    pt = scales['basic_t'].get('PT', 50)
    
    # Validity check
    f_score = scales['basic_t'].get('F', 50)
    if f_score > 90:
        return None
    
    # Reliability weights (SI=0.82, PT=0.90; total=1.72)
    total_reliab = 1.72
    w_si, w_pt = 0.82/total_reliab, 0.90/total_reliab
    
    # Inverted normalize (50→1, 100→0, 0→2)
    norm_si = max(0, min(2, 2 - ((si - 50)/50)))
    norm_pt = max(0, min(2, 2 - ((pt - 50)/50)))
    
    adaptation = round(w_si * norm_si + w_pt * norm_pt, 2)
    return adaptation
def calculate_psychological_constraints(scales):
    """Calculate psychological constraints (0-2 scale: higher = more constraints)."""
    # Extract T-scores
    sc = scales['basic_t'].get('SC', 50)
    pa = scales['basic_t'].get('PA', 50)
    ma = scales['basic_t'].get('MA', 50)
    
    # Validity check
    f_score = scales['basic_t'].get('F', 50)
    if f_score > 90:
        return None
    
    # Reliability weights (SC=0.78, PA=0.84, MA=0.72; total=2.34)
    total_reliab = 2.34
    w_sc, w_pa, w_ma = 0.78/total_reliab, 0.84/total_reliab, 0.72/total_reliab
    
    # Direct normalize (50→1, 100→2, 0→0)
    norm_sc = max(0, min(2, ((sc - 50)/50) + 1))
    norm_pa = max(0, min(2, ((pa - 50)/50) + 1))
    norm_ma = max(0, min(2, ((ma - 50)/50) + 1))
    
    constraints = round(w_sc * norm_sc + w_pa * norm_pa + w_ma * norm_ma, 2)
    return constraints
def calculate_risk_behavior(scales):
    """Calculate risk behavior (0-2 scale: higher = more risk)."""
    # Extract T-scores
    pd = scales['basic_t'].get('PD', 50)
    ma = scales['basic_t'].get('MA', 50)
    
    # Validity check
    f_score = scales['basic_t'].get('F', 50)
    if f_score > 90:
        return None
    
    # Reliability weights (PD=0.80, MA=0.72; total=1.52)
    total_reliab = 1.52
    w_pd, w_ma = 0.80/total_reliab, 0.72/total_reliab
    
    # Direct normalize (50→1, 100→2, 0→0)
    norm_pd = max(0, min(2, ((pd - 50)/50) + 1))
    norm_ma = max(0, min(2, ((ma - 50)/50) + 1))
    
    risk = round(w_pd * norm_pd + w_ma * norm_ma, 2)
    return risk
def calculate_moral_integrity(scales):
    """Calculate moral integrity (0-2 scale: higher = better integrity).
    Inverted from L, K: high defensiveness = low integrity."""
    # Extract scores
    l_scale = scales['validity'].get('L', 50)
    k_scale = scales['validity'].get('K', 50)
    
    # Validity check
    f_score = scales['basic_t'].get('F', 50) if 'basic_t' in scales else 50
    if f_score > 90:
        return None
    
    # Reliability weights (L=0.40, K=0.51; total=0.91)
    total_reliab = 0.91
    w_l, w_k = 0.40/total_reliab, 0.51/total_reliab
    
    # Inverted normalize (50→1, 70→0, 30→1.4; adjust for defensiveness range)
    norm_l = max(0, min(2, 2 - ((l_scale - 50)/20)))  # Softer scale for L (max elev ~70)
    norm_k = max(0, min(2, 2 - ((k_scale - 50)/20)))
    
    integrity = round(w_l * norm_l + w_k * norm_k, 2)
    return integrity
def calculate_ocean_scores(scales):
    """Calculate OCEAN scores (0-2 scale: higher = stronger trait; approx mapping)."""
    # Extract T-scores
    si_t = scales['basic_t'].get('SI', 50)
    pt_t = scales['basic_t'].get('PT', 50)
    ma_t = scales['basic_t'].get('MA', 50)
    pd_t = scales['basic_t'].get('PD', 50)
    pa_t = scales['basic_t'].get('PA', 50)
    d_t = scales['basic_t'].get('D', 50)  # For Neuroticism
    sc_t = scales['basic_t'].get('SC', 50)  # For Neuroticism
    
    # Validity check
    f_score = scales['basic_t'].get('F', 50)
    if f_score > 90:
        return None
    
    # Normalize: base 50→1, with invert where needed
    def norm(score, invert=False):
        val = ((score - 50)/50) + 1
        if invert:
            val = 2 - ((score - 50)/50)  # 50→1, 100→0, 0→2
        return round(max(0, min(2, val)), 2)
    
    avg_neuro = (d_t + pt_t + sc_t) / 3
    ocean_scores = {
        'Openness': norm(ma_t),  # High Ma = open
        'Conscientiousness': norm(pd_t, invert=True),  # Low Pd = high
        'Extraversion': norm(si_t, invert=True),  # Low Si = high
        'Agreeableness': norm((pa_t + pd_t)/2, invert=True),  # Low Pa/Pd = high
        'Neuroticism': norm(avg_neuro)  # High avg = high
    }
    return ocean_scores
# Update your route function
@app.route('/answer/<int:report_id>')
def answer(report_id):
    # Render HTML untuk laporan
    db = get_db()
    cur = db.cursor()
    
    # Ambil data user
    cur.execute("SELECT * FROM MEMBER WHERE IDNumber LIKE ?", (report_id,))
    us = cur.fetchone()
    if us:
        userData = {
            'nama': us['Name'], 
            'umur': us['Age'],
            'pendidikan': us['Education'],
            "IDNumber"  : us['IDNumber'],
            "Name"  : us['Name'],
            "Address" : us['Address'],
            "Gender"  : us['Gender'],
            "BirthDate" : us['BirthDate'],
            "Age" : us['Age'],
            "Education" : us['Education'],
            "MaritalStatus" : us['MaritalStatus'],
            "Occupation"  : us['Occupation'],
            "ReferredBy" : us['ReferredBy'],  
            'id': report_id
        }
    else:
        userData = {'nama': '#', 'umur': '-', 'pendidikan': '-', 'id': report_id}
    
    # Ambil data test setting
    cur.execute("SELECT * FROM SCORE1 WHERE IDNumber = ?", (report_id,))
    scr = cur.fetchone()
    if scr:
        test_setting = scr['TestSetting']
        test_date = scr['TestDate']
    else:
        test_setting = ''
        test_date = ''
    cur.execute("SELECT * FROM SCORE3 WHERE IDNumber = ?", (report_id,))
    scr = cur.fetchone()
    if scr:
        mulai = scr['TimeStart']
        selesai = scr['TimeFinish']
    else:
        mulai = ''
        selesai = ''
    # Kumpulkan semua jawaban
    answers = {}
    
    groups = [
        ('SCORE1', range(1, 201)),
        ('SCORE2', range(201, 401)),
        ('SCORE3', range(401, 568))
    ]
    for table, rng in groups:
        qcols = _get_q_columns(db, table, prefix='Q')
        if qcols:
            # Ambil dari tabel utama
            cur.execute(f"SELECT * FROM {table} WHERE IDNumber = ?", (report_id,))
            row = cur.fetchone()
            if row:
                for col in qcols:
                    qno = int(col[1:])  # Hilangkan 'Q' dari nama kolom
                    if qno in rng:
                        answers[qno] = row[col]
        else:
            # Coba ambil dari tabel store
            try:
                cur.execute(f"SELECT qno, answer FROM {table}_store WHERE IDNumber = ? ORDER BY qno", (report_id,))
                rows = cur.fetchall()
                for r in rows:
                    qno = int(r[0])
                    answer = r[1]
                    if qno in rng:
                        answers[qno] = answer
            except Exception as e:
                print(f"Error reading from {table}_store: {e}")
                continue
    # Isi jawaban yang kosong dengan nilai default
    for i in range(1, 568):
        if i not in answers:
            answers[i] = None  # Nilai null untuk pertanyaan tanpa jawaban
    report = {
        'id': report_id, 
        'date': test_date,
        'test': test_setting,
        'waktu_mulai': mulai,
        'waktu_selesai': selesai
    }
    # Render template dengan data yang benar
    html = render_template('answer.html', 
                         user=userData, 
                         report=report, 
                         answers=answers)
    return html
@app.route('/report_pdf/<int:report_id>')
def report_pdf(report_id):
    # Render same HTML and convert to PDF
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT * FROM MEMBER WHERE IDNumber LIKE ?", (report_id,))
    user = cur.fetchone()
    if user:
        userData = {
            'nama': user['Name'], 
            'umur': user['Age'],
            'pendidikan': user['Education'],
            'keperluan': report_id
        }
    else:
        userData = {'nama': '-', 'umur': '-', 'pendidikan': '-', 'keperluan': report_id}
    
    cur.execute("SELECT * FROM SCORE1 WHERE IDNumber LIKE ?", (report_id,))
    scr = cur.fetchone()
    if scr:
        scrData = {'test':scr['TestSetting']}
    else:
        scrData = {'test':''}
    scales = compute_scales_from_db2(report_id)
    texts = generate_report_document(scales)
    
    # Prepare chart data
    charts = {
        'basic': {
            'labels': list(scales['basic_t'].keys()),
            'data': list(scales['basic_t'].values())
        },
        'validity': {
            'labels': ['VRIN', 'TRIN', 'F', 'F (b)', 'F (p)', 'L', 'K', 'S'],
            'data': [42, 58, 55, 46, 81, 71, 67, 65]  # Data dari T SCORE validity
        },
        'clinical': {
            'labels': ['Hs', 'D', 'Hy', 'Pd', 'Mf', 'Pa', 'Pt', 'Sc', 'Ma', 'Si'],
            'data': [41, 36, 43, 41, 67, 45, 33, 45, 55, 36]  # Data dari T SCORE WITH K
        },
        'clinical_sub': {
            # 'labels': list(scales['clinical_sub'].keys())[:10],  # Limit for display
            'labels': ['D1','D2','D3','D4','D5','HY1','HY2','HY3','HY4','HY5','MA1','MA2','MA3','MA4','PA1','PA2','PA3','PD1','PD2','PD3','PD4','PD5','SC1','SC2','SC3','SC4','SC5','SC6','SI1','SI2','SI3'],  # Limit for display
            # 'data': list(scales['clinical_sub'].values())[:10]
            'data': [41, 36, 43, 41, 67, 45, 33, 45, 55, 36, 41, 36, 43, 41, 67, 45, 33, 45, 55, 36,41, 36, 43, 41, 67, 45, 33, 45, 55, 36,41, 36, 43, 41, 67, 45, 33, 45, 55, 36]
        },
        'supplementary': {
            # 'labels': list(scales['supplementary'].keys())[:10],
            # 'data': list(scales['supplementary'].values())[:10]
            'labels': ['A','R','ES','DO','RE','MT','PK','MDS','HO','OH','MACR','AAS','APS','GM','GF'],
            'data': [35, 30, 30, 30, 30, 32, 37, 38, 30, 30, 30, 39, 30, 30,30]
        },
        'content': {
            # 'labels': list(scales['content'].keys())[:10],
            # 'data': list(scales['content'].values())[:10]
            'labels': ['ANX','FRS','OBS','DEP','HEA','BIZ','ANG','CYN','ASP','TPA','LSE','SOD','FAM','WRK','TRT',],
            'data': [34, 31, 32, 34, 32, 39, 31, 32, 33, 30, 35, 32, 32, 31, 35]
        },
        'rc': {
            # 'labels': list(scales['rc'].keys()),
            # 'data': list(scales['rc'].values())
            'labels': ['RCD','RC1','RC2','RC3','RC4','RC6','RC7','RC8','RC9'],
            'data': [36, 36, 33, 33, 35, 43, 32, 38, 30]
        },
        'psy5': {
            'labels': ['AGGR','PSYC','DISC','NEGE','INTR'],
            'data': [30, 35, 30, 30, 30]
        }
    }
    
    report = {
        'id': report_id, 
        'date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'answers_count': scales['answers_count']
    }
    report.update(texts)
    report.update(userData)
    report.update(scrData)
    
    # Update the report data with OCEAN scores
    report.update(texts['ocean_scores'])
    report['ocean_total'] = texts['ocean_total']
    
    html = render_template('report.html', report=report, charts=charts)
    # Try to convert to PDF
    try:
        from weasyprint import HTML
        pdf = HTML(string=html).write_pdf()
        return send_file(BytesIO(pdf), mimetype='application/pdf', 
                       as_attachment=True, download_name=f'report_{report_id}.pdf')
    except Exception as e:
        print(f"PDF generation failed: {e}")
        return html
# API endpoint for returning chart data (useful for multiple chart types)
@app.route('/api/charts/<chart_name>')
def api_chart(chart_name):
    scales = compute_scales_from_db()
    mapping = {
        'basic': (list(scales['basic_t'].keys()), list(scales['basic_t'].values())),
        'clinical_sub': (list(scales['clinical_sub'].keys()), list(scales['clinical_sub'].values())),
        'supplementary': (list(scales['supplementary'].keys()), list(scales['supplementary'].values())),
        'content': (list(scales['content'].keys()), list(scales['content'].values())),
        'rc': (list(scales['rc'].keys()), list(scales['rc'].values())),
        'psy5': (list(scales['psy5'].keys()), list(scales['psy5'].values()))
    }
    if chart_name in mapping:
        labels, data = mapping[chart_name]
        return jsonify({'labels': labels, 'data': data})
    return jsonify({'error': 'unknown chart'}), 404
@app.route('/calculate_result/<report_id>')
@login_required
def calculate_result(report_id):
    result = compute_scales_from_db2_integrated(report_id, save_to_db=True)
    if not result:
        flash("Data jawaban tidak ditemukan untuk ID tersebut.", "danger")
        return redirect(url_for('admin_list_peserta'))
    # Simpan / tampilkan hasil; contoh render ke template 'result.html'
    return render_template('result.html', result=result)
# Endpoint to accept full set of answers as JSON and create a report
@app.route('/api/submit_answers', methods=['POST'])
def api_submit_answers():
    data = request.get_json(force=True)
    # Expecting {'answers': {qno:answer, ...}, 'meta': {...}}
    answers = data.get('answers', {})
    meta = data.get('meta', {})
    store_answers(answers)
    db = get_db()
    cur = db.cursor()
    cur.execute("INSERT INTO reports (date, meta) VALUES (?,?)", (datetime.now().strftime("%d/%m/%Y"), json.dumps(meta)))
    db.commit()
    report_id = cur.lastrowid
    # Return report summary + chart urls
    scales = compute_scales_from_db()
    texts = generate_report_document(scales)
    return jsonify({'report_id': report_id, 'summary': texts, 'charts': {
        'basic': {'labels':[str(k) for k in scales['basic_t'].keys()], 'data':list(scales['basic_t'].values())},
        'clinical_sub': {'labels':list(scales['clinical_sub'].keys()), 'data':list(scales['clinical_sub'].values())},
        'supplementary': {'labels':list(scales['supplementary'].keys()), 'data':list(scales['supplementary'].values())},
        'content': {'labels':list(scales['content'].keys()), 'data':list(scales['content'].values())},
        'rc': {'labels':list(scales['rc'].keys()), 'data':list(scales['rc'].values())},
        'psy5': {'labels':list(scales['psy5'].keys()), 'data':list(scales['psy5'].values())}
    }})

@app.route('/up')
def up():
    return render_template('upload.html')
@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        flash('Tidak ada file yang diupload')
        return render_template('admin_dashboard.html')
    
    file = request.files['file']
    if file.filename == '':
        flash('Tidak ada file yang dipilih')
        return render_template('admin_dashboard.html')
    
    if file and allowed_file(file.filename):
        try:
            # Simpan file yang diupload
            filename = datetime.now().strftime("%Y%m%d_%H%M%S") + '_' + file.filename
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            
            # Baca file Excel
            df = pd.read_excel(file_path)
            
            # Validasi kolom
            required_columns = ['No', 'Nama', 'Tanggal Lahir', 'Jenis Kelamin']
            if not all(col in df.columns for col in required_columns):
                flash('Format kolom tidak sesuai. Pastikan kolom: No, Nama, Tanggal Lahir, Jenis Kelamin')
                return render_template('admin_dashboard.html')
            
            # Proses data
            success_count = 0
            error_count = 0
            
            for index, row in df.iterrows():
                no_value = str(row["No"]).strip()  # ubah ke string dan hapus spasi
                if len(no_value) < 9:
                    id_number = 251018000 + int(no_value)
                else:
                    id_number = int(no_value)
                
                # Format tanggal lahir dan hitung usia
                birth_date = None
                formatted_date = ""
                
                try:
                    if isinstance(row['Tanggal Lahir'], pd.Timestamp):
                        birth_date = row['Tanggal Lahir'].to_pydatetime().date()
                        formatted_date = birth_date.strftime('%d/%m/%Y')
                    elif isinstance(row['Tanggal Lahir'], str):
                        # Coba parsing berbagai format tanggal
                        for fmt in ['%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%Y/%m/%d']:
                            try:
                                birth_date = datetime.strptime(row['Tanggal Lahir'], fmt).date()
                                formatted_date = birth_date.strftime('%d/%m/%Y')
                                break
                            except ValueError:
                                continue
                    
                    # Jika masih tidak bisa parsing, gunakan nilai asli
                    if not birth_date:
                        formatted_date = str(row['Tanggal Lahir'])
                        birth_date = datetime.now().date()  # default fallback
                        
                except Exception as e:
                    formatted_date = str(row['Tanggal Lahir'])
                    birth_date = datetime.now().date()  # default fallback
                
                # Hitung usia
                today = datetime.now().date()
                age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
                
                name = row['Nama']
                gender = row['Jenis Kelamin']
                username = str(id_number)
                password = formatted_date.replace('/', '')  # Hilangkan slash untuk password
                repassword = password
                role = 'user'
                tgl_register = datetime.now().strftime("%d/%m/%Y")
                is_active = '1'
                
                if password != repassword:
                    flash("Password tidak sama!", "danger")
                    return render_template('admin_dashboard.html')
                    
                hashed_pw = generate_password_hash(password, method="pbkdf2:sha256")                
                db = get_db()
                cur = db.cursor()
                
                # Cek apakah user sudah ada
                cur.execute("SELECT * FROM MEMBER WHERE IDNumber=?", (id_number,))
                user = cur.fetchone()
                
                if user:
                    error_count += 1
                    continue  # Lewati user yang sudah ada
                
                try:
                    # Insert ke database pertama
                    cur.execute("""
                        INSERT INTO MEMBER (IDNumber, Name, Gender, Birthdate, Age, username, password, role, tgl_register, is_active) 
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (id_number, name, gender, formatted_date, age, username, hashed_pw, role, tgl_register, is_active))
                    db.commit()
                    
                    # Insert ke database kedua
                    mdb = get_mdb()
                    curmdb = mdb.cursor()
                    sql = """
                        INSERT INTO MEMBER 
                        (IDNumber, Name, Gender, BirthDate, Age)
                        VALUES (?, ?, ?, ?, ?)
                    """
                    curmdb.execute(sql, (id_number, name, gender, formatted_date, age))
                    mdb.commit()
                    
                    success_count += 1
                    
                except sqlite3.IntegrityError:
                    error_count += 1
                    db.rollback()
                except Exception as e:
                    error_count += 1
                    db.rollback()
                    print(f"Error inserting user {id_number}: {str(e)}")
            
            # Tampilkan hasil
            if success_count > 0:
                flash(f"Berhasil registrasi {success_count} user!", "success")
            if error_count > 0:
                flash(f"{error_count} user gagal diregistrasi (mungkin sudah ada)", "warning")
    
            return render_template('admin_dashboard.html')
            
        except Exception as e:
            flash(f'Error processing file: {str(e)}')
            return render_template('admin_dashboard.html')
    
    else:
        flash('Format file tidak diizinkan. Gunakan file Excel (.xlsx)')
        return render_template('admin_dashboard.html')
def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ['xlsx', 'xls']

# ------------------ Run ------------------
if __name__ == '__main__':
    print('Using DB at:', app.config['DB_PATH'])
    app.run(host='0.0.0.0', port=5022, debug=True)

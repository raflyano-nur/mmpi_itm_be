from flask import (
    Flask, g, render_template, request, redirect, url_for,
    jsonify, send_file, session, flash
)
import sqlite3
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
# @app.route("/data", methods=["GET"])
# def select_members():
#     db = get_db()
#     cur = db.cursor()
#     cur.execute("SELECT * FROM MEMBER WHERE IDNumber = '984574346'")
#     row = cur.fetchone()

#     # Jika data ditemukan, ubah ke dict
#     if row:
#         data = dict(row)
#     else:
#         data = None

#     return jsonify({"status": "success", "data": data})

# @app.route("/update_role", methods=["GET"])
# def update_role():
#     db = get_db()
#     cur = db.cursor()
#     cur.execute("UPDATE MEMBER SET username = ? WHERE IDNumber = ?", ('admin', '984574346'))
#     db.commit()
#     return jsonify({"status": "success", "message": "Role updated to admin"})
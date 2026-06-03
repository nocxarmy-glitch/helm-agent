import time
import bcrypt
import json
import secrets
from functools import wraps
from flask import session, request, redirect, url_for, abort

from pathlib import Path
root_dir = Path(__file__).resolve().parent.parent
CONFIG_PATH = root_dir / "config" / "settings.json"

LOGIN_ATTEMPTS = {}
MAX_ATTEMPTS = 5
LOCKOUT_TIME = 900 # 15 minutes

def get_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def save_config(config):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=4)

def check_rate_limit(ip):
    now = time.time()
    record = LOGIN_ATTEMPTS.get(ip, {"attempts": 0, "locked_until": 0})
    if now < record["locked_until"]:
        return False, record["locked_until"] - now
    return True, 0

def record_failed_attempt(ip):
    now = time.time()
    record = LOGIN_ATTEMPTS.get(ip, {"attempts": 0, "locked_until": 0})
    if now > record["locked_until"]:
        record["attempts"] += 1
        if record["attempts"] >= MAX_ATTEMPTS:
            record["locked_until"] = now + LOCKOUT_TIME
            record["attempts"] = 0
    LOGIN_ATTEMPTS[ip] = record

def record_successful_login(ip):
    if ip in LOGIN_ATTEMPTS:
        del LOGIN_ATTEMPTS[ip]

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('authenticated'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def csrf_protect():
    if request.method == "POST":
        token = session.get('csrf_token')
        if not token or token != request.form.get('csrf_token'):
            abort(403, description="CSRF token validation failed")

def generate_csrf_token():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_hex(32)
    return session['csrf_token']

def is_password_set():
    config = get_config()
    return bool(config.get('dashboard_password'))

def setup_password(raw_password):
    config = get_config()
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(raw_password.encode('utf-8'), salt)
    config['dashboard_password'] = hashed.decode('utf-8')
    save_config(config)

def check_password(raw_password):
    config = get_config()
    hashed = config.get('dashboard_password')
    if not hashed:
        return False
    return bcrypt.checkpw(raw_password.encode('utf-8'), hashed.encode('utf-8'))

import sys
import os
import re
import secrets
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, flash

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.append(str(root_dir))

from dashboard.auth import (
    login_required, csrf_protect, generate_csrf_token, is_password_set,
    setup_password, check_password, check_rate_limit, record_failed_attempt,
    record_successful_login, get_config, save_config
)
from skills import skill_manager
from agent.memory import memory

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)

@app.before_request
def before_request():
    if request.endpoint and request.endpoint != 'static':
        csrf_protect()

@app.context_processor
def inject_csrf():
    return dict(csrf_token=generate_csrf_token)

def mask_secrets(text: str) -> str:
    if not text:
        return text
    # Mask OpenRouter API Keys (sk-or-v1-...)
    text = re.sub(r'(sk-or-v1-[a-zA-Z0-9]+)', lambda m: '••••••••' + m.group(1)[-4:], text)
    # Mask Telegram Bot Tokens (e.g., 123456789:ABCdefGhI...)
    text = re.sub(r'(\d{8,10}:[a-zA-Z0-9_-]{35})', lambda m: '••••••••' + m.group(1)[-4:], text)
    return text

def mask_value(val: str) -> str:
    if not val: return val
    if len(val) > 8:
        return '••••••••' + val[-4:]
    return '••••••••'

@app.route('/login', methods=['GET', 'POST'])
def login():
    ip = request.remote_addr
    allowed, wait_time = check_rate_limit(ip)
    if not allowed:
        return f"Too many attempts. Try again in {int(wait_time)} seconds.", 429
        
    is_setup = not is_password_set()
    
    if request.method == 'POST':
        password = request.form.get('password')
        if not password:
            flash("Password is required.", "error")
            return render_template('login.html', is_setup=is_setup)
            
        if is_setup:
            setup_password(password)
            flash("Password set successfully. Please log in.", "success")
            return redirect(url_for('login'))
        else:
            if check_password(password):
                record_successful_login(ip)
                from flask import session
                session['authenticated'] = True
                return redirect(url_for('index'))
            else:
                record_failed_attempt(ip)
                flash("Invalid password.", "error")
                
    return render_template('login.html', is_setup=is_setup)

@app.route('/logout')
def logout():
    from flask import session
    session.pop('authenticated', None)
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    # Basic stats
    config = get_config()
    stats = {
        "telegram_mode": config.get("telegram_mode", False),
        "total_skills": len(skill_manager.list_skills()),
        "enabled_skills": sum(1 for s in skill_manager.list_skills() if s.get("enabled")),
    }
    return render_template('dashboard.html', stats=stats)

@app.route('/telegram', methods=['GET', 'POST'])
@login_required
def telegram():
    config = get_config()
    if request.method == 'POST':
        # Just an example of setup. Since it's encrypted in backend, 
        # dashboard can either not show it or only accept new ones.
        new_token = request.form.get('bot_token')
        if new_token:
            from agent.runtime import encrypt_key
            config['telegram_bot_token'] = encrypt_key(new_token)
            save_config(config)
            flash("Telegram bot token updated securely.", "success")
        return redirect(url_for('telegram'))
        
    has_token = bool(config.get('telegram_bot_token'))
    return render_template('telegram.html', has_token=has_token)

@app.route('/skills', methods=['GET', 'POST'])
@login_required
def skills():
    if request.method == 'POST':
        action = request.form.get('action')
        skill_name = request.form.get('skill_name')
        
        if action == 'enable':
            skill_manager.enable(skill_name)
            flash(f"Skill '{skill_name}' enabled.", "success")
        elif action == 'disable':
            skill_manager.disable(skill_name)
            flash(f"Skill '{skill_name}' disabled.", "success")
        return redirect(url_for('skills'))
        
    skills_list = skill_manager.list_skills()
    return render_template('skills.html', skills=skills_list)

@app.route('/memory', methods=['GET', 'POST'])
@login_required
def memory_viewer():
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'delete':
            category = request.form.get('category')
            key = request.form.get('key')
            memory.delete(category, key)
            flash(f"Deleted memory: [{category}] {key}", "success")
        return redirect(url_for('memory_viewer'))
        
    query = request.args.get('q', '')
    if query:
        mem_items = memory.search(query)
    else:
        # Just list all or recent. Let's just list tasks and notes by default
        mem_items = memory.search("")
        
    return render_template('memory.html', memories=mem_items, query=query)

@app.route('/whitelist', methods=['GET', 'POST'])
@login_required
def whitelist():
    config = get_config()
    if request.method == 'POST':
        action = request.form.get('action')
        entry = request.form.get('entry')
        if entry.isdigit():
            entry = int(entry)
            
        wl = config.get("whitelist", [])
        if action == 'add' and entry not in wl:
            wl.append(entry)
        elif action == 'remove' and entry in wl:
            wl.remove(entry)
            
        config["whitelist"] = wl
        save_config(config)
        return redirect(url_for('whitelist'))
        
    return render_template('whitelist.html', whitelist=config.get("whitelist", []))

@app.route('/blacklist', methods=['GET', 'POST'])
@login_required
def blacklist():
    config = get_config()
    if request.method == 'POST':
        action = request.form.get('action')
        entry = request.form.get('entry')
        if entry.isdigit():
            entry = int(entry)
            
        bl = config.get("blacklist", [])
        if action == 'add' and entry not in bl:
            bl.append(entry)
        elif action == 'remove' and entry in bl:
            bl.remove(entry)
            
        config["blacklist"] = bl
        save_config(config)
        return redirect(url_for('blacklist'))
        
    return render_template('blacklist.html', blacklist=config.get("blacklist", []))

@app.route('/logs')
@login_required
def logs():
    level_filter = request.args.get('level', '')
    logs_path = root_dir / "storage" / "logs.db"
    entries = []
    
    if logs_path.exists():
        try:
            with open(logs_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
                # Get last 500
                lines = lines[-500:]
                for line in lines:
                    line = mask_secrets(line.strip())
                    if level_filter:
                        if f"[{level_filter.upper()}]" in line.upper():
                            entries.append(line)
                    else:
                        entries.append(line)
        except Exception:
            pass
            
    return render_template('logs.html', logs=entries, current_filter=level_filter)

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=7860, debug=False)

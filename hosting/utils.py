import dns.resolver
import os
import subprocess
import shutil
import socket
import re
from datetime import datetime # Added for logging timestamp

SCRIPTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts")

def log_project_event(user_email, project_name, project_dir, event_type, message):
    """
    Logs project events (success or error) to a text file within the project's root folder.
    """
    log_dir = os.path.join(project_dir, "logs")
    os.makedirs(log_dir, exist_ok=True)
    report_file_path = os.path.join(log_dir, "project_report.txt")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_entry = f"[{timestamp}] User: {user_email}, Project: {project_name}, Type: {event_type}, Message: {message}\n"
    
    with open(report_file_path, "a") as f:
        f.write(log_entry)


def check_domain_ip(domain, expected_ip):
    """
    ডোমেইনের A রেকর্ডে expected_ip আছে কিনা চেক করে।
    """
    try:
        answers = dns.resolver.resolve(domain, 'A')
        for rdata in answers:
            if rdata.address == expected_ip:
                return True
        return False
    except Exception:
        return False


def add_systemd_config(name, project_dir, venv_path, port, entrypoint, cpu_limit=None, ram_limit=None):
    """
    প্রজেক্ট টাইপ অনুযায়ী systemd config তৈরি করবে।
    Django ASGI হলে uvicorn,
    Django WSGI হলে gunicorn,
    Flask/FastAPI হলে gunicorn,
    Raw Python হলে সরাসরি python main.py চালাবে।
    """
    gunicorn_path = os.path.join(venv_path, "bin", "gunicorn")
    python_path = os.path.join(venv_path, "bin", "python")

    # ✅ module_name detect করার সঠিক উপায়
    if ":" in entrypoint:
        module_part = entrypoint.split(":")[0]  # myproject.asgi
    else:
        module_part = entrypoint
    module_name = module_part.split(".")[0]  # myproject

    # ✅ কোন command দিয়ে সার্ভার চালু হবে তা ঠিক করা
    if entrypoint == "main.py":
        # Raw Python script
        command = f"{python_path} main.py"
        env_extra = ""

    elif entrypoint.endswith("asgi:application"):
        # Django ASGI -> uvicorn
        command = f"{python_path} -m uvicorn {entrypoint} --host 127.0.0.1 --port {port}"
        env_extra = f'DJANGO_SETTINGS_MODULE="{module_name}.settings"\nEnvironment="PYTHONPATH={project_dir}"'

    elif entrypoint.endswith("wsgi:application"):
        # Django WSGI -> gunicorn
        command = f"{gunicorn_path} {entrypoint} --bind 127.0.0.1:{port} --timeout 120"
        env_extra = f'DJANGO_SETTINGS_MODULE="{module_name}.settings"\nEnvironment="PYTHONPATH={project_dir}"'

    elif entrypoint == "main:app":
        # FastAPI -> gunicorn + uvicorn worker
        command = f"{gunicorn_path} main:app -k uvicorn.workers.UvicornWorker --bind 127.0.0.1:{port} --timeout 120"
        env_extra = ""

    elif entrypoint == "app:app":
        # Flask -> gunicorn
        command = f"{gunicorn_path} app:app --bind 127.0.0.1:{port} --timeout 120"
        env_extra = ""

    else:
        # Default fallback
        command = f"{python_path} main.py"
        env_extra = ""

    # ✅ Systemd config তৈরি
    cpu_line = f"CPUQuota={cpu_limit}%" if cpu_limit else ""
    ram_line = f"MemoryMax={ram_limit}M" if ram_limit else ""
    config = f"""[Unit]
Description={name} Project Service
After=network.target

[Service]
User=mdakash
WorkingDirectory={project_dir}
Environment="PATH={venv_path}/bin"
Environment="VIRTUAL_ENV={venv_path}"
{env_extra}
{cpu_line}
{ram_line}
ExecStart={command}
Restart=always
# StandardOutput=append:/var/log/systemd/{name}_out.log
# StandardError=append:/var/log/systemd/{name}_err.log

[Install]
WantedBy=multi-user.target
"""

    service_path = f"/etc/systemd/system/{name}.service"

    # টেম্প ফাইল তৈরি করে কপি করা
    with open(f"/tmp/{name}_systemd.service", "w") as f:
        f.write(config)

    script_cp = os.path.join(SCRIPTS_DIR, "systemd_add_config.sh")
    subprocess.run([script_cp, f"/tmp/{name}_systemd.service", service_path], check=True)

    script_reload = os.path.join(SCRIPTS_DIR, "systemd_reload.sh")
    subprocess.run([script_reload, name], check=True)


def add_nginx_config(server_name, project_dir, port, static_path):
    parent_domain = ".".join(server_name.split(".")[-2:])

    ssl_cert = f"/etc/letsencrypt/live/{parent_domain}/fullchain.pem"
    ssl_key = f"/etc/letsencrypt/live/{parent_domain}/privkey.pem"

    ssl_block = ""
    redirect_block = ""
    # SSL ফাইল আছে কি না চেক করো
    if os.path.exists(ssl_cert) and os.path.exists(ssl_key):
        redirect_block = f"""
server {{
    listen 80;
    server_name {server_name};
    return 301 https://$host$request_uri;
}}
"""
        ssl_block = f"""
server {{
    listen 443 ssl;
    server_name {server_name};

    ssl_certificate {ssl_cert};
    ssl_certificate_key {ssl_key};

    root {project_dir};
    index index.html index.htm;

    location /static/ {{
        alias {static_path}/;
    }}

    location / {{
        proxy_pass http://127.0.0.1:{port};
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        try_files $uri $uri/ @app;
    }}

    location @app {{
        proxy_pass http://127.0.0.1:{port};
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }}
}}
"""
        config = redirect_block + ssl_block
    else:
        # SSL নেই, শুধু HTTP
        config = f"""
server {{
    listen 80;
    server_name {server_name};

    root {project_dir};
    index index.html index.htm;

    location /static/ {{
        alias {static_path}/;
    }}

    location / {{
        proxy_pass http://127.0.0.1:{port};
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        try_files $uri $uri/ @app;
    }}

    location @app {{
        proxy_pass http://127.0.0.1:{port};
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }}
}}
"""

    config_path = f"/etc/nginx/sites-available/{server_name}"
    with open(f"/tmp/{server_name}_nginx.conf", "w") as f:
        f.write(config)
    subprocess.run(["sudo", "cp", f"/tmp/{server_name}_nginx.conf", config_path], check=True)
    subprocess.run(["sudo", "ln", "-sf", config_path, f"/etc/nginx/sites-enabled/{server_name}"], check=True)
    subprocess.run(["sudo", "nginx", "-s", "reload"], check=True)


def detect_django_project_name(project_dir):
    for fname in os.listdir(project_dir):
        if os.path.isdir(os.path.join(project_dir, fname)):
            if os.path.exists(os.path.join(project_dir, fname, "asgi.py")) or os.path.exists(os.path.join(project_dir, fname, "wsgi.py")):
                return fname
    return None


def get_entrypoint(project_dir, project_type):
    if project_type == "django":
        for fname in os.listdir(project_dir):
            if os.path.isdir(os.path.join(project_dir, fname)):
                if os.path.exists(os.path.join(project_dir, fname, "asgi.py")):
                    return f"{fname}.asgi:application"
                if os.path.exists(os.path.join(project_dir, fname, "wsgi.py")):
                    return f"{fname}.wsgi:application"
        return None
    elif project_type == "flask":
        if os.path.exists(os.path.join(project_dir, "app.py")):
            return "app:app"
        return None
    elif project_type == "fastapi":
        if os.path.exists(os.path.join(project_dir, "main.py")):
            return "main:app"
        return None
    elif project_type == "python":
        # For Python projects, default to main.py.
        # The service will attempt to run this, and if the file is missing,
        # the systemd logs will reflect that the script was not found.
        return "main.py"
    return None


def get_free_port():
    s = socket.socket()
    s.bind(('', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def install_base_packages(venv_path, project_dir, project_type):
    pip_path = os.path.join(venv_path, "bin", "pip")
    
    # Basic packages for all project types
    subprocess.run([pip_path, "install", "--upgrade", "pip"], check=True)
    
    # প্রজেক্ট টাইপ অনুযায়ী প্যাকেজ ইন্সটল
    if project_type == "django":
        packages = [
            "django",
            "django-environ",
            "whitenoise",
            "python-dotenv",
            "gunicorn",
            "uvicorn",
            "psycopg2-binary",
            "django-crispy-forms",
            "pillow",
            "django-cors-headers"
        ]
    elif project_type == "flask":
        packages = [
            "flask",
            "flask-sqlalchemy",
            "flask-migrate",
            "flask-cors",
            "python-dotenv",
            "gunicorn",
            "psycopg2-binary",
            "flask-marshmallow",
            "marshmallow-sqlalchemy"
        ]
    elif project_type == "fastapi":
        packages = [
            "fastapi",
            "sqlalchemy",
            "python-dotenv",
            "pydantic",
            "uvicorn",
            "psycopg2-binary",
            "python-jose[cryptography]",
            "passlib[bcrypt]",
            "python-multipart",
            "fastapi-sqlalchemy"
        ]
    elif project_type == "python":
        packages = [
            "python-dotenv",
            "requests",
            "psycopg2-binary",
            "sqlalchemy",
            "pyyaml",
            "schedule"
        ]
    else:
        packages = ["python-dotenv"]
    
    try:
        # একসাথে সব প্যাকেজ ইন্সটল করা
        if packages:
            subprocess.run([pip_path, "install"] + packages, check=True)
            
        # requirements.txt ফাইল থাকলে সেটাও ইন্সটল করা
        req_path = os.path.join(project_dir, "requirements.txt")
        if os.path.exists(req_path):
            subprocess.run([pip_path, "install", "-r", req_path], check=True)
            
    except subprocess.CalledProcessError as e:
        print(f"Error installing packages: {e}")
        raise

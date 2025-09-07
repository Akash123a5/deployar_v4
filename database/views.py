import pymysql
from django.shortcuts import render, get_object_or_404, redirect, reverse
from django.contrib import messages
from .models import Project, ProjectDatabase
from django.contrib.auth.decorators import login_required
import subprocess
import os
from django.http import JsonResponse
from django.conf import settings
from django.http import FileResponse, Http404



@login_required
def create_db(request, project_id):
    project = get_object_or_404(Project, id=project_id, user=request.user)
    if ProjectDatabase.objects.filter(project=project).exists():
        messages.error(request, "A database has already been created for this project.")
        return redirect('manage_project', project_id=project.id)
    if request.method == "POST":
        db_name_input = request.POST.get("db_name")
        db_user_input = request.POST.get("db_user")
        db_pass = request.POST.get("db_pass")

        email_prefix = request.user.email.split('@')[0]
        db_name = f"{email_prefix}_{db_name_input}"
        db_user = f"{email_prefix}_{db_user_input}"

        try:
            connection = pymysql.connect(
                host='localhost',
                user='root',
                password='P73Efbs6xu@#$'
            )
            with connection.cursor() as cursor:
                cursor.execute(f"CREATE DATABASE `{db_name}`;")
                cursor.execute("CREATE USER %s@'localhost' IDENTIFIED BY %s;", (db_user, db_pass))
                cursor.execute(f"GRANT ALL PRIVILEGES ON `{db_name}`.* TO %s@'localhost';", (db_user,))
                cursor.execute("FLUSH PRIVILEGES;")
            connection.close()
            ProjectDatabase.objects.create(
                project=project,
                db_name=db_name,
                db_user=db_user,
                db_pass=db_pass
            )
            messages.success(request, "Database created successfully!")
        except Exception as e:
            messages.error(request, f"Database creation failed: {e}")
        return redirect('manage_project', project_id=project.id)
    return redirect('manage_project', project_id=project.id)


@login_required
def project_migration(request, project_id):
    project = get_object_or_404(Project, id=project_id, user=request.user)
    dbinfo = ProjectDatabase.objects.filter(project=project).first()
    db_output = ""
    error = ""
    import_done = False
    export_file = None
    download_url = None

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "db_import":
            db_file = request.FILES.get("db_file")
            if db_file and dbinfo:
                db_path = f"/tmp/{db_file.name}"
                with open(db_path, "wb") as f:
                    for chunk in db_file.chunks():
                        f.write(chunk)
                try:
                    result = subprocess.run(
                        [
                            "mysql",
                            "-u", dbinfo.db_user,
                            f"-p{dbinfo.db_pass}",
                            dbinfo.db_name,
                            "-h", "localhost",
                            "-P", "3306"
                        ],
                        stdin=open(db_path, "rb"),
                        capture_output=True,
                        text=True,
                        timeout=60
                    )
                    db_output = result.stdout + result.stderr
                    import_done = True
                except Exception as e:
                    error = str(e)
            else:
                error = "ফাইল সিলেক্ট করুন বা ডাটাবেজ ইনফো পাওয়া যায়নি!"
        elif action == "db_export":
            if dbinfo:
                export_name = f"{dbinfo.db_name}_export.sql"
                export_path = os.path.join(project.project_root, export_name)
                try:
                    result = subprocess.run(
                        [
                            "mysqldump",
                            "-u", dbinfo.db_user,
                            f"-p{dbinfo.db_pass}",
                            dbinfo.db_name,
                            "-h", "localhost",
                            "-P", "3306"
                        ],
                        capture_output=True,
                        text=True,
                        timeout=60
                    )
                    with open(export_path, "w") as f:
                        f.write(result.stdout)
                    export_file = export_name
                except Exception as e:
                    error = str(e)
            else:
                error = "ডাটাবেজ ইনফো পাওয়া যায়নি!"

    if export_file:
        download_url = reverse('download_export', args=[project.id, export_file])

    return render(request, "project_migration.html", {
        "project": project,
        "db_output": db_output,
        "error": error,
        "import_done": import_done,
        "export_file": export_file,
        "download_url": download_url
    })


@login_required
def project_migration(request, project_id):
    project = get_object_or_404(Project, id=project_id, user=request.user)
    dbinfo = ProjectDatabase.objects.filter(project=project).first()
    db_output = ""
    error = ""
    import_done = False
    export_file = None
    download_url = None

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "db_import":
            db_file = request.FILES.get("db_file")
            if db_file and dbinfo:
                db_path = f"/tmp/{db_file.name}"
                with open(db_path, "wb") as f:
                    for chunk in db_file.chunks():
                        f.write(chunk)
                try:
                    result = subprocess.run(
                        [
                            "mysql",
                            "-u", dbinfo.db_user,
                            f"-p{dbinfo.db_pass}",
                            dbinfo.db_name,
                            "-h", "localhost",
                            "-P", "3306"
                        ],
                        stdin=open(db_path, "rb"),
                        capture_output=True,
                        text=True,
                        timeout=60
                    )
                    db_output = result.stdout + result.stderr
                    import_done = True
                except Exception as e:
                    error = str(e)
            else:
                error = "ফাইল সিলেক্ট করুন বা ডাটাবেজ ইনফো পাওয়া যায়নি!"
        elif action == "db_export":
            if dbinfo:
                export_name = f"{dbinfo.db_name}_export.sql"
                export_path = os.path.join(project.project_root, export_name)
                try:
                    result = subprocess.run(
                        [
                            "mysqldump",
                            "-u", dbinfo.db_user,
                            f"-p{dbinfo.db_pass}",
                            dbinfo.db_name,
                            "-h", "localhost",
                            "-P", "3306"
                        ],
                        capture_output=True,
                        text=True,
                        timeout=60
                    )
                    with open(export_path, "w") as f:
                        f.write(result.stdout)
                    export_file = export_name
                except Exception as e:
                    error = str(e)
            else:
                error = "ডাটাবেজ ইনফো পাওয়া যায়নি!"

    if export_file:
        download_url = reverse('download_export', args=[project.id, export_file])

    return render(request, "project_migration.html", {
        "project": project,
        "db_output": db_output,
        "error": error,
        "import_done": import_done,
        "export_file": export_file,
        "download_url": download_url
    })
# ডাউনলোড view:
@login_required
def download_export(request, project_id, filename):
    project = get_object_or_404(Project, id=project_id, user=request.user)
    file_path = os.path.join(project.project_root, filename)
    if os.path.exists(file_path):
        return FileResponse(open(file_path, "rb"), as_attachment=True)
    else:
        raise Http404("File not found")
    

@login_required
def show_tables(request, project_id):
    project = get_object_or_404(Project, id=project_id, user=request.user)
    dbinfo = ProjectDatabase.objects.filter(project=project).first()
    if not dbinfo:
        return JsonResponse({"success": False, "error": "No database info found."})
    try:
        result = subprocess.run(
            [
                "mysql",
                "-u", dbinfo.db_user,
                f"-p{dbinfo.db_pass}",
                dbinfo.db_name,
                "-h", "localhost",
                "-P", "3306",
                "-e", "SHOW TABLES;"
            ],
            capture_output=True,
            text=True,
            timeout=30
        )
        tables = [line.strip() for line in result.stdout.splitlines()[1:] if line.strip()]
        return JsonResponse({"success": True, "tables": tables})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})
    

@login_required
def delete_db(request, project_id, db_id):
    project = get_object_or_404(Project, id=project_id, user=request.user)
    db = get_object_or_404(ProjectDatabase, id=db_id, project=project)
    try:
        # MySQL থেকে ডাটাবেজ ও ইউজার ডিলিট করো
        connection = pymysql.connect(
            host='localhost',
            user='root',
            password='P73Efbs6xu@#$'
        )
        with connection.cursor() as cursor:
            cursor.execute(f"DROP DATABASE IF EXISTS `{db.db_name}`;")
            cursor.execute(f"DROP USER IF EXISTS '{db.db_user}'@'localhost';")
            cursor.execute("FLUSH PRIVILEGES;")
        connection.close()
        # Django DB থেকে ডিলিট করো
        db.delete()
        messages.success(request, "Database deleted successfully!")
    except Exception as e:
        messages.error(request, f"Database deletion failed: {e}")
    return redirect('manage_project', project_id=project.id)




from django.shortcuts import render,redirect, get_object_or_404
import shutil
import zipfile
from django.http import HttpResponse
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from .models import Project, Domain, CustomDomain, Deployment
from .utils import (
    check_domain_ip, add_systemd_config, add_nginx_config, 
    get_entrypoint, install_base_packages, get_free_port,
    log_project_event # Modified log_project_event
)
import subprocess
import re
from datetime import datetime, timedelta
from billing.models import UserPlan
import subprocess
import os
from django.utils import timezone
from database.models import ProjectDatabase
import venv
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from core.models import SiteSetting
from .cloudflare_utils import add_a_record
import tempfile # Added for temporary file operations

from django.contrib.auth import get_user_model
User = get_user_model()




@login_required
def projects(request):
    user = request.user
    projects = Project.objects.filter(user=user)
    user_plans = UserPlan.get_active_plans(user) # Get all active plans

    total_project_limit = 0
    for user_plan in user_plans:
        total_project_limit += user_plan.plan.project_limit

    plan_name = ", ".join(list(user_plans.values_list('plan__name', flat=True))) if user_plans.exists() else "No Active Plan"
    plan_limit = total_project_limit
    used_projects = projects.count()
    env = getattr(settings, "ENV", "local")
    if env == "local":
        domains = [
            {"id": "local-1", "domain": "localhost"},
            {"id": "local-2", "domain": "127.0.0.1.nip.io"},
        ]
        is_local = True
    else:
        domains = list(Domain.objects.all().values("id", "domain"))
        is_local = False
    return render(request, 'projects.html', {
        'projects': projects,
        'domains': domains,
        'plan_name': plan_name,
        'plan_limit': plan_limit,
        'used_projects': used_projects,
        'is_local': is_local,
    })



@login_required
def create_project(request):
    if request.method == "POST" and (
        request.headers.get('x-requested-with') == 'XMLHttpRequest' or
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    ):
        user = request.user
        name = request.POST.get("name")
        domain_id = request.POST.get("domain")
        subdomain = request.POST.get("subdomain")
        project_type = request.POST.get("project_type")
        env = getattr(settings, "ENV", "production")

        is_local_domain = str(domain_id).startswith("local-")

        user_plans = UserPlan.get_active_plans(user) # Get all active plans
        total_project_limit = 0
        for user_plan in user_plans:
            total_project_limit += user_plan.plan.project_limit

        if not user_plans.exists(): # Check if there are any active plans
            return JsonResponse({"success": False, "error": "No active plan."})
        
        project_limit = total_project_limit # Use aggregated limit
        current_count = Project.objects.filter(user=user).count()
        if current_count >= project_limit:
            return JsonResponse({"success": False, "error": "Project limit reached."})

        if not is_local_domain and Project.objects.filter(domain_id=domain_id, subdomain=subdomain).exists():
            return JsonResponse({"success": False, "error": "Subdomain already taken."})

        email_prefix = user.email.split('@')[0]
        base_dir = os.path.expanduser("~/Desktop/projects")
        user_dir = os.path.join(base_dir, email_prefix)
        project_dir = os.path.join(user_dir, name)
        os.makedirs(project_dir, exist_ok=True)

        static_path = os.path.join(project_dir, "static")
        os.makedirs(static_path, exist_ok=True)

        venv_path = os.path.join(project_dir, "venv")
        python_version_map = {
            "3.12": "python3.12",
            "3.11": "python3.11",
            "3.10": "python3.10",
        }
        python_version_key = request.POST.get("python_version", "3.11")
        python_executable = python_version_map.get(python_version_key, "python3")
        try:
            import sys
            import subprocess
            subprocess.run([python_executable, "-m", "virtualenv", venv_path], check=True)
        except Exception as e:
            return JsonResponse({"success": False, "error": f"Virtualenv create error: {e}"})

        try:
            install_base_packages(venv_path, project_dir, project_type)
        except Exception as e:
            return JsonResponse({"success": False, "error": f"Virtualenv package install error: {e}"})

        port = get_free_port()

        site_setting = SiteSetting.objects.first()
        if not site_setting or not site_setting.ip_address:
            return JsonResponse({"success": False, "error": "No server IP found in site setting."})
        server_ip = site_setting.ip_address

        if is_local_domain:
            domain = None
            domain_name = "127.0.0.1.nip.io" if domain_id == "local-2" else "localhost"
        else:
            domain = Domain.objects.get(id=domain_id)
            domain_name = domain.domain

        server_name = f"{subdomain}.{domain_name}"
        if not is_local_domain:
            try:
                add_a_record(domain, subdomain, server_ip)
            except Exception as e:
                return JsonResponse({"success": False, "error": f"Cloudflare error: {e}"})

        # ইউজারের প্ল্যান থেকে লিমিট
        cpu_limit = user_plan.plan.cpu_limit if user_plan and hasattr(user_plan.plan, 'cpu_limit') else None
        ram_limit = user_plan.plan.ram_limit if user_plan and hasattr(user_plan.plan, 'ram_limit') else None

        project = Project.objects.create(
            user=user,
            name=name,
            domain=domain,
            subdomain=subdomain,
            site_setting=site_setting,
            port=port,
            venv_path=venv_path,
            static_path=static_path,
            project_root=project_dir,
            project_type=project_type,
            status="inactive"
        )

        # Entry-point detect না করে, ডিফল্ট বসাও (ইউজার পরে ফাইল আপলোড করবে)
        if project_type == "django":
            entrypoint = f"{name}.asgi:application"
        elif project_type == "flask":
            entrypoint = "app:app"
        elif project_type == "fastapi":
            entrypoint = "main:app"
        elif project_type == "python":
            entrypoint = "main.py"
        else:
            entrypoint = None
        
        # try:
        #     add_systemd_config(name, project_dir, venv_path, port, entrypoint, cpu_limit=cpu_limit, ram_limit=ram_limit)
        # except Exception as e:
        #     return JsonResponse({"success": False, "error": f"Systemd config error: {e}"})

        try:
            add_nginx_config(server_name, project_dir, port, static_path)
            success = issue_ssl(server_name)
        except Exception as e:
            return JsonResponse({"success": False, "error": f"NGINX config error: {e}"})
        if not success:
           print(f"[Warning] SSL issuance failed or delayed for domain: {server_name}. Ignoring for user.")

        return JsonResponse({"success": True, "message": "Project created and domain configured!"})
    return JsonResponse({"success": False, "error": "Invalid request."})




@login_required
@csrf_exempt
def start_project(request, project_id):
    # 1. Project ও user info নাও
    user = request.user
    project = get_object_or_404(Project, id=project_id, user=user)
    
    # 2. Project directory ও paths detect করা
    email_prefix = user.email.split('@')[0]
    base_dir = os.path.expanduser("~/Desktop/projects")
    user_dir = os.path.join(base_dir, email_prefix)
    project_dir = os.path.join(user_dir, project.name)
    
    print(f"[DEBUG] user: {user.email}")
    print(f"[DEBUG] base_dir: {base_dir}")
    print(f"[DEBUG] user_dir: {user_dir}")
    print(f"[DEBUG] project_dir: {project_dir}")
    print(f"[DEBUG] project_type: {project.project_type}")
    
    # 3. Entrypoint detect করা
    entrypoint = get_entrypoint(project_dir, project.project_type)
    print(f"[DEBUG] entrypoint: {entrypoint}")
    
    if not entrypoint:
        Deployment.objects.create(
            project=project,
            version="Start",
            status="Failed"
        )
        log_project_event(user.email, project.name, project_dir, "Error", f"Entrypoint detection failed for project_dir: {project_dir}, project_type: {project.project_type}")
        print(f"[ERROR] Entrypoint detect failed for project_dir: {project_dir}, project_type: {project.project_type}")
        return JsonResponse({
            "success": False, 
            "error": "Could not detect entrypoint. For Django, make sure asgi.py/wsgi.py exists. For Flask, make sure app.py exists. For FastAPI, main.py with app object. For Raw Python, main.py file."
        })
    
    try: # Corrected indentation
        # ইউজারের প্ল্যান থেকে লিমিট নাও
        user_plans = UserPlan.get_active_plans(user) # Get all active plans
        
        total_cpu_limit = 0
        total_ram_limit = 0
        for user_plan in user_plans:
            if hasattr(user_plan.plan, 'cpu_limit'):
                total_cpu_limit += user_plan.plan.cpu_limit
            if hasattr(user_plan.plan, 'ram_limit'):
                total_ram_limit += user_plan.plan.ram_limit

        cpu_limit = total_cpu_limit if user_plans.exists() else None
        ram_limit = total_ram_limit if user_plans.exists() else None
        
        # প্রজেক্টের সিস্টেম কনফিগারেশন তৈরি করা
        add_systemd_config(
            project.name, 
            project_dir, 
            os.path.join(project_dir, "venv"), 
            project.port, 
            entrypoint,
            cpu_limit=cpu_limit,
            ram_limit=ram_limit
        )
        
        # সার্ভিস স্টার্ট করা
        subprocess.run(["sudo", "systemctl", "start", project.name], check=True)
        
        project.status = "active"
        project.save(update_fields=["status"])
        
        Deployment.objects.create(
            project=project,
            version="Start",
            status="Success"
        )
        log_project_event(user.email, project.name, project_dir, "Success", "Project started successfully.")
        return JsonResponse({"success": True, "message": "Project started successfully!"})
        
    except subprocess.CalledProcessError as e:
        Deployment.objects.create(
            project=project,
            version="Start",
            status="Failed"
        )
        log_project_event(user.email, project.name, project_dir, "Error", f"Systemd error during project start: {e}")
        return JsonResponse({"success": False, "error": f"Systemd error: {e}"})

@login_required
@csrf_exempt
def stop_project(request, project_id):
    user = request.user
    project = get_object_or_404(Project, id=project_id, user=user)
    try:
        subprocess.run(["sudo", "systemctl", "stop", project.name], check=True)
        project.status = "inactive"
        project.save(update_fields=["status"])
        return JsonResponse({"success": True})
    except subprocess.CalledProcessError as e:
        return JsonResponse({"success": False, "error": f"Systemd error: {e}"})


@login_required
@csrf_exempt
def install_requirements(request, project_id):
    user = request.user
    project = get_object_or_404(Project, id=project_id, user=user)
    if request.method == "POST":
        filename = request.POST.get("filename", "requirements.txt")
        req_path = os.path.join(project.project_root, filename)
        pip_path = os.path.join(project.venv_path, "bin", "pip")
        if not os.path.exists(req_path):
            return JsonResponse({"success": False, "error": f"{filename} File not found.!"})
        try:
            result = subprocess.run([pip_path, "install", "-r", req_path], capture_output=True, text=True, check=True)
            return JsonResponse({"success": True, "message": "Packages installed successfully!", "output": result.stdout})
        except subprocess.CalledProcessError as e:
            return JsonResponse({"success": False, "error": f"Installation problems: {e.stderr}"})
    # GET হলে টেমপ্লেট রেন্ডার করো
    return render(request, "manage/install_requirements.html", {"project": project,'section': 'install_requirements',})






@login_required
def check_subdomain(request):
    subdomain = request.GET.get("subdomain")
    domain_id = request.GET.get("domain_id")
    if str(domain_id).startswith("local-"):
        exists = Project.objects.filter(subdomain=subdomain, domain__isnull=True).exists()
    else:
        exists = Project.objects.filter(domain_id=domain_id, subdomain=subdomain).exists()
    return JsonResponse({"available": not exists})







@login_required
def file_manager(request, project_id):
    user = request.user
    project = get_object_or_404(Project, id=project_id, user=user)
    # ইউজারের প্রজেক্ট ফোল্ডার
    email_prefix = user.email.split('@')[0]
    base_dir = os.path.expanduser("~/Desktop/projects")
    user_dir = os.path.join(base_dir, email_prefix)
    project_dir = os.path.join(user_dir, project.name)
    # সিকিউরিটি: path traversal আটকাও
    root_path = os.path.abspath(project_dir)
    current_path = request.GET.get("path", "").strip("/")
    abs_path = os.path.abspath(os.path.join(root_path, current_path))
    if not abs_path.startswith(root_path):
        return HttpResponse("Permission denied.", status=403)

    error = None

    # প্ল্যান অনুযায়ী ডিস্ক কোটা বের করো
    user_plans = UserPlan.get_active_plans(user) # Get all active plans
    total_disk_quota = 0
    for user_plan in user_plans:
        if hasattr(user_plan.plan, 'disk_quota'):
            total_disk_quota += user_plan.plan.disk_quota

    storage_limit = total_disk_quota * 1024 * 1024 if user_plans.exists() else 0  # MB to bytes
    
    
    
    # --- ফাইল/ফোল্ডার রিনেম ---
    if request.method == "POST" and "rename_item" in request.POST and "new_name" in request.POST:
        old_name = request.POST["rename_item"]
        new_name = request.POST["new_name"]
        old_path = os.path.join(abs_path, old_name)
        new_path = os.path.join(abs_path, new_name)
        try:
            if not os.path.exists(old_path):
                error = "Item not found."
            elif os.path.exists(new_path):
                error = "A file/folder with this name already exists."
            else:
                os.rename(old_path, new_path)
                return redirect(request.path + f"?path={current_path}")
        except Exception as e:
            error = f"Rename failed: {e}"

    # --- ব্যাকআপ (zip) ডাউনলোড ---
    if request.method == "POST" and "backup_all" in request.POST:
        # zip file create
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
            zip_path = tmp.name
        try:
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for foldername, subfolders, filenames in os.walk(abs_path):
                    for filename in filenames:
                        file_path = os.path.join(foldername, filename)
                        arcname = os.path.relpath(file_path, abs_path)
                        zipf.write(file_path, arcname)
            zip_filename = os.path.basename(abs_path.rstrip("/")) or "backup"
            response = FileResponse(open(zip_path, 'rb'), as_attachment=True, filename=f"{zip_filename}.zip")
            # temp file delete after response close
            response['X-Accel-Buffering'] = 'no'
            return response
        except Exception as e:
            error = f"Backup failed: {e}"    

    # ফোল্ডারের মোট সাইজ বের করার হেল্পার
    def get_folder_size(path):
        total = 0
        for dirpath, dirnames, filenames in os.walk(path):
            for f in filenames:
                fp = os.path.join(dirpath, f)
                if os.path.isfile(fp):
                    total += os.path.getsize(fp)
        return total

    # ফাইল/ফোল্ডার ডিলিট
    if request.method == "POST" and "delete_item" in request.POST:
        item = request.POST["delete_item"]
        item_path = os.path.join(abs_path, item)
        try:
            if os.path.isdir(item_path):
                shutil.rmtree(item_path)
            else:
                os.remove(item_path)
            return redirect(request.path + f"?path={current_path}&deleted=1")
        except Exception as e:
            error = f"Delete failed: {e}"

    # ফোল্ডার তৈরি
    if request.method == "POST" and "new_folder" in request.POST and request.POST["new_folder"]:
        folder_name = request.POST["new_folder"]
        folder_path = os.path.join(abs_path, folder_name)
        try:
            os.makedirs(folder_path, exist_ok=True)
            os.chmod(folder_path, 0o755)
            return redirect(request.path + f"?path={current_path}")
        except Exception as e:
            error = f"Folder create failed: {e}"

    # ফাইল তৈরি
    if request.method == "POST" and "new_file" in request.POST and request.POST["new_file"]:
        file_name = request.POST["new_file"]
        file_path = os.path.join(abs_path, file_name)
        try:
            with open(file_path, "w") as f:
                f.write("")
            os.chmod(file_path, 0o644)
            return redirect(request.path + f"?path={current_path}")
        except Exception as e:
            error = f"File create failed: {e}"

    # ফাইল আপলোড (ডিস্ক কোটা চেকসহ)
    if request.method == "POST" and request.FILES.getlist("upload_file"):
        current_usage = get_folder_size(abs_path)
        total_upload_size = sum(f.size for f in request.FILES.getlist("upload_file"))
        if storage_limit and (current_usage + total_upload_size > storage_limit):
            error = "Your limit has been reached, you can no longer upload files."
        else:
            for f in request.FILES.getlist("upload_file"):
                dest = os.path.join(abs_path, f.name)
                with open(dest, "wb") as out:
                    for chunk in f.chunks():
                        out.write(chunk)
                os.chmod(dest, 0o644)
            return redirect(request.path + f"?path={current_path}")

    # আনজিপ
    if request.method == "POST" and "unzip_file" in request.POST:
        zip_name = request.POST["unzip_file"]
        zip_path = os.path.join(abs_path, zip_name)
        try:
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(abs_path)
            return redirect(request.path + f"?path={current_path}")
        except Exception as e:
            error = f"Unzip failed: {e}"

    # chmod
    if request.method == "POST" and "chmod_item" in request.POST and "chmod_value" in request.POST:
        item = request.POST["chmod_item"]
        value = request.POST["chmod_value"]
        item_path = os.path.join(abs_path, item)
        try:
            os.chmod(item_path, int(value, 8))
            return redirect(request.path + f"?path={current_path}")
        except Exception as e:
            error = f"Chmod failed: {e}"

    # ফাইল/ফোল্ডার লিস্ট
    items = []
    try:
        for name in os.listdir(abs_path):
            full_path = os.path.join(abs_path, name)
            stat = os.stat(full_path)
            items.append({
                "name": name,
                "is_dir": os.path.isdir(full_path),
                "is_zip": name.lower().endswith(".zip"),
                "size": stat.st_size if os.path.isfile(full_path) else None,
                "type": "Folder" if os.path.isdir(full_path) else ("Zip" if name.lower().endswith(".zip") else "File"),
                "permission": oct(stat.st_mode)[-3:],
                "modified": "",
            })
    except Exception as e:
        error = f"List failed: {e}"

    # parent path
    parent_path = "/".join(current_path.split("/")[:-1]) if current_path else ""

    return render(request, "manage/file_manager.html", {
        "project": project,
        "items": items,
        "current_path": current_path,
        "parent_path": parent_path,
        "error": error,
        "section": "file_manager", 
    })

@login_required
def file_edit(request, project_id):
    user = request.user
    project = get_object_or_404(Project, id=project_id, user=user)
    email_prefix = user.email.split('@')[0]
    # base_dir = "/var/www/projects"
    base_dir = os.path.expanduser("~/Desktop/projects")
    user_dir = os.path.join(base_dir, email_prefix)
    project_dir = os.path.join(user_dir, project.name)
    root_path = os.path.abspath(project_dir)
    file_path = request.GET.get("file", "").strip("/")
    abs_path = os.path.abspath(os.path.join(root_path, file_path))
    if not abs_path.startswith(root_path):
        return JsonResponse({"success": False, "error": "Permission denied."})
    if request.method == "GET":
        try:
            with open(abs_path, "r") as f:
                content = f.read()
            filename = os.path.basename(abs_path)
            return render(request, "manage/editor.html", {
                "file_content": content,
                "filename": filename,
                "file_path": file_path,
                "project": project,
            })
        except Exception as e:
            return HttpResponse(f"Error opening file: {e}", status=500)
    elif request.method == "POST":
        content = request.POST.get("content", "")
        try:
            with open(abs_path, "w") as f:
                f.write(content)
            os.chmod(abs_path, 0o644)
            return JsonResponse({"success": True})
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)})
        


@login_required
def manage_project(request, project_id):
    user = request.user
    project = get_object_or_404(Project, id=project_id, user=user)
    section = request.GET.get("section", "overview")
    custom_domains = CustomDomain.objects.filter(project=project)
    latest_projects = Project.objects.filter(user=user).order_by('-created_at')[:5]
    databases = project.databases.all()  # related_name='databases'
    settings_tab = request.GET.get('settings_tab', 'general')
    user_plans = UserPlan.get_active_plans(request.user) # Get all active plans
    
    total_storage_limit = 0
    total_ram_limit = 0
    total_cpu_limit = 0

    for user_plan in user_plans:
        if hasattr(user_plan.plan, 'disk_quota'):
            total_storage_limit += user_plan.plan.disk_quota
        if hasattr(user_plan.plan, 'ram_limit'):
            total_ram_limit += user_plan.plan.ram_limit
        if hasattr(user_plan.plan, 'cpu_limit'):
            total_cpu_limit += user_plan.plan.cpu_limit

    plan_limits = {
        "storage_limit": total_storage_limit if user_plans.exists() else 0,
        "ram_limit": total_ram_limit if user_plans.exists() else 0,
        "cpu_limit": total_cpu_limit if user_plans.exists() else 0,
    }
    deployment_count = Deployment.objects.filter(project=project).count()
    recent_deployments = Deployment.objects.filter(project=project).order_by('-created_at')[:10]
    # চাইলে এখানে প্রজেক্টের স্ট্যাটাস, ডোমেইন, সাবডোমেইন, path, etc পাঠাতে পারো
    return render(request, "manage_project.html", {
        "project": project,
        "section": section,  # active tab highlight করার জন্য
        'settings_tab': settings_tab,
        "latest_projects": latest_projects,
        "databases": databases,
        "custom_domains": custom_domains,
        "user_plan": user_plan,
        "now": timezone.now(),
        "recent_deployments": recent_deployments,
        "plan_limits": plan_limits,
        "deployment_count": deployment_count,
    })


@login_required
def add_custom_domain(request, project_id):
    user = request.user
    project = get_object_or_404(Project, id=project_id, user=user)
    user_plans = UserPlan.get_active_plans(user) # Changed to get_active_plans
    user_plan = user_plans.first() # Take the first one for compatibility with existing logic
    # ফ্রি প্যাকেজ হলে ব্লক করো
    if not user_plan or user_plan.plan.name.lower() == "free":
        return JsonResponse({"success": False, "error": "You are using the free package. To use a custom domain, you will need to update your plan."})
    if request.method == "POST":
        domain = request.POST.get("domain", "").strip().lower()
        if not domain:
            return JsonResponse({"success": False, "error": "Enter domain!"})
        # এই প্রজেক্টে আগের কাস্টম ডোমেইন থাকলে ডিলিট করো
        CustomDomain.objects.filter(project=project).delete()
        # ডুপ্লিকেট চেক (অন্য প্রজেক্টে একই ডোমেইন না থাকে)
        if CustomDomain.objects.filter(domain=domain).exists():
            return JsonResponse({"success": False, "error": "This domain is already associated with another project!"})
        # এ রেকর্ড চেক
        site_setting = SiteSetting.objects.first()
        expected_ip = site_setting.ip_address if site_setting else None
        is_connected = check_domain_ip(domain, expected_ip)
        # CustomDomain এড করো
        cd = CustomDomain.objects.create(
            user=user,
            project=project,
            domain=domain,
            is_connected=is_connected
        )
        # সাবডোমেইন config থেকে সরিয়ে নতুন ডোমেইন সেট করো
        project.subdomain = ""
        project.save(update_fields=["subdomain"])
        # nginx config আপডেট + SSL ইস্যু
        try:
            server_name = domain
            add_nginx_config(
                server_name,
                project.project_root,
                project.port,
                project.static_path
            )
            # ---- SSL ইস্যু ----
            ssl_ok = issue_ssl(domain)
            if not ssl_ok:
                return JsonResponse({"success": False, "error": "SSL issue failed. Please check domain DNS and try again."})
        except Exception as e:
            return JsonResponse({"success": False, "error": f"Nginx/SSL config error: {e}"})
        return JsonResponse({
            "success": True,
            "domain": domain,
            "is_connected": is_connected,
            "message": "Your domain has been successfully added with SSL!"
        })
    return JsonResponse({"success": False, "error": "Invalid request."})

@login_required
def refresh_custom_domain(request, project_id, domain_id):
    if request.method != "POST":
        return JsonResponse({"success": False, "error": "Invalid request."})
    user = request.user
    project = get_object_or_404(Project, id=project_id, user=user)
    cd = get_object_or_404(CustomDomain, id=domain_id, project=project)
    site_setting = SiteSetting.objects.first()
    expected_ip = site_setting.ip_address if site_setting else None
    is_connected = check_domain_ip(cd.domain, expected_ip)
    cd.is_connected = is_connected
    cd.save(update_fields=["is_connected"])
    return JsonResponse({"success": True, "is_connected": is_connected})

@login_required
def connect_info(request, project_id, domain_id):
    user = request.user
    project = get_object_or_404(Project, id=project_id, user=user)
    cd = get_object_or_404(CustomDomain, id=domain_id, project=project)
    site_setting = SiteSetting.objects.first()
    expected_ip = site_setting.ip_address if site_setting else ""
    return JsonResponse({
        "domain": cd.domain,
        "a_record": expected_ip
    })


@login_required
def edit_custom_domain(request, project_id, domain_id):
    user = request.user
    project = get_object_or_404(Project, id=project_id, user=user)
    cd = get_object_or_404(CustomDomain, id=domain_id, project=project)
    if request.method == "POST":
        new_domain = request.POST.get("domain", "").strip().lower()
        if not new_domain:
            return JsonResponse({"success": False, "error": "Enter new domain!"})
        # ডুপ্লিকেট চেক (অন্য প্রজেক্টে একই ডোমেইন না থাকে)
        if CustomDomain.objects.filter(domain=new_domain).exclude(id=cd.id).exists():
            return JsonResponse({"success": False, "error": "This domain is already linked to another project!"})
        # এ রেকর্ড চেক
        site_setting = SiteSetting.objects.first()
        expected_ip = site_setting.ip_address if site_setting else None
        is_connected = check_domain_ip(new_domain, expected_ip)
        # ডোমেইন আপডেট
        cd.domain = new_domain
        cd.is_connected = is_connected
        cd.save(update_fields=["domain", "is_connected"])
        # nginx config আপডেট
        try:
            server_name = new_domain
            add_nginx_config(
                server_name,
                project.project_root,
                project.port,
                project.static_path
            )
        except Exception as e:
            return JsonResponse({"success": False, "error": f"Nginx config error: {e}"})
        return JsonResponse({
            "success": True,
            "domain": new_domain,
            "is_connected": is_connected,
            "message": "Domain updated successfully."
        })
    return JsonResponse({"success": False, "error": "Invalid request."})


import subprocess

#def issue_ssl(domain):
#    """
#   Let's Encrypt (certbot) দিয়ে অটো SSL ইস্যু করে।
#    """
#   try:
#        subprocess.run([
#            "sudo", "certbot", "--nginx",
#            "-d", domain,
#            "--non-interactive", "--agree-tos",
#            "-m", "admin@yourdomain.com",  # এখানে তোমার ইমেইল দাও
#            "--redirect"
#        ], check=True)
#        return True
#    except subprocess.CalledProcessError as e:
#        print(f"SSL Error: {e}")
#        return False


def issue_ssl(domain):
    """
    Let's Encrypt (certbot) দিয়ে অটো SSL ইস্যু করে।
    """
    try:
        subprocess.run([
            "sudo", "certbot", "--nginx",
            "-d", domain,
            "--rsa-key-size", "2048",
            "--non-interactive", "--agree-tos",
            "-m", "admin@yourdomain.com",
            "--redirect"
        ], check=True)
        return True
    except subprocess.CalledProcessError as e:
        print(f"SSL Error: {e}")
        return False




@login_required
def project_terminal(request, project_id):
    user = request.user
    project = get_object_or_404(Project, id=project_id, user=user)
    return render(request, "manage/terminal.html", {
        "project": project,
        "section": "terminal",  # active tab highlight করার জন্য
        "user": user,           # user context পাঠাও
    })



import tempfile
from django.http import FileResponse
@login_required
def download_files(request, project_id):
    user = request.user
    project = get_object_or_404(Project, id=project_id, user=user)
    email_prefix = user.email.split('@')[0]
    base_dir = os.path.expanduser("~/Desktop/projects")
    user_dir = os.path.join(base_dir, email_prefix)
    project_dir = os.path.join(user_dir, project.name)
    root_path = os.path.abspath(project_dir)
    current_path = request.GET.get("path", "").strip("/")
    abs_path = os.path.abspath(os.path.join(root_path, current_path))
    if not abs_path.startswith(root_path):
        return HttpResponse("Permission denied.", status=403)
    items = request.POST.getlist("download_item")
    if not items:
        return HttpResponse("No files selected.", status=400)
    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
        zip_path = tmp.name
    import zipfile
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for item in items:
            item_path = os.path.join(abs_path, item)
            if os.path.isfile(item_path):
                zipf.write(item_path, item)
            elif os.path.isdir(item_path):
                for foldername, subfolders, filenames in os.walk(item_path):
                    for filename in filenames:
                        file_path = os.path.join(foldername, filename)
                        arcname = os.path.relpath(file_path, abs_path)
                        zipf.write(file_path, arcname)
    zip_filename = "download.zip"
    response = FileResponse(open(zip_path, 'rb'), as_attachment=True, filename=zip_filename)
    response['X-Accel-Buffering'] = 'no'
    return response
@login_required
def compress_files(request, project_id):
    user = request.user
    project = get_object_or_404(Project, id=project_id, user=user)
    email_prefix = user.email.split('@')[0]
    base_dir = os.path.expanduser("~/Desktop/projects")
    user_dir = os.path.join(base_dir, email_prefix)
    project_dir = os.path.join(user_dir, project.name)
    root_path = os.path.abspath(project_dir)
    current_path = request.GET.get("path", "").strip("/")
    abs_path = os.path.abspath(os.path.join(root_path, current_path))
    if not abs_path.startswith(root_path):
        return HttpResponse("Permission denied.", status=403)
    items = request.POST.getlist("compress_item")
    if not items:
        return HttpResponse("No files selected.", status=400)
    zip_name = request.POST.get("zip_name", "archive.zip")
    zip_path = os.path.join(abs_path, zip_name)
    import zipfile
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for item in items:
            item_path = os.path.join(abs_path, item)
            if os.path.isfile(item_path):
                zipf.write(item_path, item)
            elif os.path.isdir(item_path):
                for foldername, subfolders, filenames in os.walk(item_path):
                    for filename in filenames:
                        file_path = os.path.join(foldername, filename)
                        arcname = os.path.relpath(file_path, abs_path)
                        zipf.write(file_path, arcname)
    return JsonResponse({"success": True, "message": f"Compressed to {zip_name}"})

import os
import json
import asyncio
from channels.generic.websocket import AsyncWebsocketConsumer
from asgiref.sync import sync_to_async
from django.utils.timezone import now

DANGEROUS_COMMANDS = [
    "sudo", "rm ", "apt ", "apt-get", "dnf", "yum", "apk", "snap", "pacman",
    "shutdown", "reboot", "kill", "pkill", "curl", "wget", "scp", "ftp", "ssh",
    "python -m venv", "virtualenv"
]

class TerminalConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.user = self.scope["user"]
        if not self.user.is_authenticated:
            await self.close()
            return

        self.project_id = self.scope["url_route"]["kwargs"]["project_id"]
        try:
            from .models import Project
            self.project = await sync_to_async(Project.objects.get)(id=self.project_id, user=self.user)
        except Project.DoesNotExist:
            await self.close()
            return

        email_prefix = self.user.email.split('@')[0]
        # base_dir = "/var/www/projects"
        base_dir = os.path.expanduser("~/Desktop/projects")
        user_dir = os.path.join(base_dir, email_prefix)
        self.root_path = os.path.abspath(os.path.join(user_dir, self.project.name))
        self.venv_path = os.path.join(self.root_path, "venv")
        self.venv_active = False

        self.process = await asyncio.create_subprocess_exec(
            "bash",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            cwd=self.root_path,
        )

        await self.accept()
        self.process.stdin.write(b"clear\n")
        await self.process.stdin.drain()
        # Send initial prompt after clear, handled by read_output
        self.process.stdin.write(b"echo __END_OF_COMMAND_OUTPUT__\n")
        await self.process.stdin.drain()
        self.reader_task = asyncio.create_task(self.read_output())

    async def disconnect(self, close_code):
        if hasattr(self, "process"):
            self.process.terminate()
            await self.process.wait()
        if hasattr(self, "reader_task"):
            self.reader_task.cancel()

    def is_command_blocked(self, cmd: str) -> str | None:
        lower = cmd.lower().strip()
        for dangerous in DANGEROUS_COMMANDS:
            if lower.startswith(dangerous) or f" {dangerous}" in lower:
                return f"⛔ Blocked unsafe command: `{dangerous}`"
        if any(symbol in lower for symbol in [";", "&&", "||", "|", "`"]):
            return "⛔ Command chaining or injection not allowed."
        return None

    async def receive(self, text_data):
        data = json.loads(text_data)
        if data.get("action") == "input":
            cmd = data.get("input", "").strip()
            if not cmd:
                return

            # Custom command: stopallpython
            if cmd == "stopallpython":
                venv_bin = os.path.join(self.venv_path, "bin")
                kill_cmd = f"ps aux | grep '{venv_bin}/python' | grep -v grep | awk '{{print $2}}' | xargs -r kill -9"
                proc = await asyncio.create_subprocess_shell(
                    kill_cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, stderr = await proc.communicate()
                await self.send(json.dumps({"output": "✅ All Python processes stopped!\n"}))
                # No direct send_prompt here, it will be handled by read_output after the marker
                
            # Require virtualenv activation first
            elif not self.venv_active:
                if cmd in ["source venv/bin/activate", f"source {self.venv_path}/bin/activate"]:
                    self.venv_active = True
                    await self.send(json.dumps({"output": "✅ Virtual environment successfully activated!\n"}))
                    self.process.stdin.write((cmd + "\n").encode())
                    await self.process.stdin.drain()
                    # No direct send_prompt here
                else:
                    await self.send(json.dumps({
                        "output": "❌ Your virtual environment is not active.\nPlease activate it using:\nsource venv/bin/activate\n"
                    }))
                    # No direct send_prompt here
                
            # Block dangerous commands
            elif self.is_command_blocked(cmd):
                block_reason = self.is_command_blocked(cmd)
                await self.send(json.dumps({"output": f"{block_reason}\n"}))
                # No direct send_prompt here
                
            # Handle cd
            elif cmd.startswith("cd"):
                # Send cd command to the shell
                self.process.stdin.write((cmd + "\n").encode())
                await self.process.stdin.drain()
                # No direct send_prompt here
            else:
                full_cmd = cmd
                await self.log_command(cmd)
                if not full_cmd.endswith("\n"):
                    full_cmd += "\n"
                self.process.stdin.write(full_cmd.encode())
                await self.process.stdin.drain()
            
            # Always inject a marker to signal end of command output
            self.process.stdin.write(b"echo __END_OF_COMMAND_OUTPUT__\n")
            await self.process.stdin.drain()

    async def read_output(self):
        while True:
            line = await self.process.stdout.readline()
            if not line:
                break
            decoded_line = line.decode(errors="replace")
            
            if "__END_OF_COMMAND_OUTPUT__" in decoded_line:
                # The marker itself should not be displayed.
                # Now, get the current working directory and send the prompt.
                self.process.stdin.write(b"pwd\n")
                await self.process.stdin.drain()
                
                pwd_line = ""
                # Read lines until we get the actual PWD output, ignoring any other markers
                while True:
                    line = await self.process.stdout.readline()
                    decoded_pwd_line = line.decode(errors="replace").strip()
                    if decoded_pwd_line and "__END_OF_COMMAND_OUTPUT__" not in decoded_pwd_line:
                        pwd_line = decoded_pwd_line
                        break
                
                # Construct the prompt
                prompt = f"{self.user.username}@devops:{pwd_line.replace(self.root_path, '~')}$"
                await self.send(json.dumps({"prompt": prompt}))
            else:
                await self.send(json.dumps({"output": decoded_line}))

    @sync_to_async
    def log_command(self, command):
        log_path = os.path.join(self.root_path, "command.log")
        with open(log_path, "a") as f:
            f.write(f"[{now().isoformat()}] {command}\n")

import os
import json
import shutil
import sys
from copy import deepcopy

p1 = r"C:\Users\asus\AppData\Roaming\Claude\claude_desktop_config.json"
p2 = r"C:\Users\asus\AppData\Local\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\Claude\claude_desktop_config.json"

print(f"Checking APPDATA: {p1} exists? {os.path.exists(p1)}")
print(f"Checking LOCALAPPDATA: {p2} exists? {os.path.exists(p2)}")
print("The live one is LOCALAPPDATA, because it contains actual Claude app preferences and state, indicating MS Store installation.\n")

target = p2 if os.path.exists(p2) else p1
if not os.path.exists(target):
    print("Live config not found!")
    sys.exit(1)

print(f"Using config: {target}\n")

with open(target, "r", encoding="utf-8") as f:
    config = json.load(f)

# Redact secrets
redacted_config = deepcopy(config.get("mcpServers", {}))
for server, server_config in redacted_config.items():
    if "env" in server_config:
        for k in server_config["env"]:
            if any(secret in k.lower() for secret in ["key", "token", "password", "secret"]):
                server_config["env"][k] = "***REDACTED***"

print("--- Current mcpServers (redacted) ---")
print(json.dumps(redacted_config, indent=2))
print("-------------------------------------\n")

# Backup
backup_path = target + ".bak"
shutil.copy2(target, backup_path)
print(f"Backed up live config to: {backup_path}")

# Add devmind
if "mcpServers" not in config:
    config["mcpServers"] = {}
    
config["mcpServers"]["devmind"] = {
    "command": r"C:\Users\asus\AppData\Local\Programs\Python\Python310\python.exe",
    "args": [r"D:\Projects\Projects\DevMind\scripts\mcp_server.py"],
    "env": {
        "HF_HUB_OFFLINE": "1",
        "PYTHONUNBUFFERED": "1",
        "PYTHONIOENCODING": "utf-8"
    }
}

with open(target, "w", encoding="utf-8") as f:
    json.dump(config, f, indent=2)

print("\nUpdated config successfully.")

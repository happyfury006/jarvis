"""Diagnostic du PC : charge, mémoire, GPU, disques, processus gourmands, batterie, réseau."""
import shutil
import subprocess
import time

import psutil

from jarvis_core.plugins import tool

# processus qu'on ne propose jamais de fermer
PROTEGES = {"system", "system idle process", "registry", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe",
            "services.exe", "lsass.exe", "svchost.exe", "dwm.exe", "explorer.exe", "memcompression", "fontdrvhost.exe",
            "python.exe", "pythonw.exe", "ollama.exe", "ollama app.exe", "tailscaled.exe", "tailscale-ipn.exe"}


def _gpu() -> str:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return "GPU : pas de carte NVIDIA détectée."
    try:
        out = subprocess.run([exe, "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
        name, util, used, total, temp = [x.strip() for x in out.split(",")]
        return f"GPU : {name} · {util}% · VRAM {float(used) / 1024:.1f}/{float(total) / 1024:.1f} Go · {float(temp):.0f}°C"
    except Exception:
        return "GPU : lecture impossible."


@tool(
    "Diagnostic complet du PC de Julen : processeur, mémoire, GPU, disques, batterie, durée d'allumage, "
    "et les programmes qui consomment le plus. À utiliser quand le PC rame, chauffe ou manque de place.",
    main=True,
)
def pc_status() -> str:
    psutil.cpu_percent(None)
    procs = list(psutil.process_iter(["name"]))
    for p in procs:
        try:
            p.cpu_percent(None)
        except psutil.Error:
            pass
    time.sleep(1.0)
    cpu = psutil.cpu_percent(None)
    mem = psutil.virtual_memory()
    agg: dict[str, list[float]] = {}
    ncpu = psutil.cpu_count() or 1
    for p in procs:
        try:
            n = p.info["name"] or "?"
            if n.lower() == "system idle process":
                continue
            a = agg.setdefault(n, [0.0, 0.0, 0])
            a[0] += p.cpu_percent(None) / ncpu
            a[1] += p.memory_info().rss / 2**30
            a[2] += 1
        except psutil.Error:
            continue
    top_cpu = sorted(agg.items(), key=lambda x: -x[1][0])[:5]
    top_mem = sorted(agg.items(), key=lambda x: -x[1][1])[:6]
    lines = [f"CPU : {cpu:.0f}% sur {ncpu} cœurs" + (f" · {psutil.cpu_freq().current / 1000:.1f} GHz" if psutil.cpu_freq() else ""),
             f"RAM : {mem.used / 2**30:.1f}/{mem.total / 2**30:.1f} Go ({mem.percent:.0f}%)",
             _gpu()]
    for part in psutil.disk_partitions(all=False):
        try:
            u = psutil.disk_usage(part.mountpoint)
            if u.total < 2**30:  # lecteur vide (carte SD, DVD…)
                continue
            lines.append(f"Disque {part.mountpoint} : {u.free / 2**30:.0f} Go libres sur {u.total / 2**30:.0f} ({u.percent:.0f}% utilisé)")
        except (PermissionError, OSError):
            continue
    bat = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    if bat:
        lines.append(f"Batterie : {bat.percent:.0f}%" + (" (sur secteur)" if bat.power_plugged else ""))
    lines.append(f"Allumé depuis {(time.time() - psutil.boot_time()) / 3600:.1f} h")
    lines.append("Plus gros consommateurs de CPU : " + ", ".join(f"{n} {v[0]:.0f}%" for n, v in top_cpu))
    lines.append("Plus gros consommateurs de RAM : " + ", ".join(f"{n} {v[1]:.1f} Go" + (f" ({v[2]} proc.)" if v[2] > 1 else "")
                                                               for n, v in top_mem))
    return "\n".join(lines)


_PS = {
    "reseau": "Get-NetAdapter | ? Status -eq 'Up' | ft Name,InterfaceDescription,LinkSpeed -Auto | Out-String -Width 200;"
              "Test-NetConnection 1.1.1.1 -InformationLevel Detailed | Select PingSucceeded,PingReplyDetails | fl | Out-String;"
              "Resolve-DnsName google.com -Type A -ErrorAction SilentlyContinue | select -First 2 Name,IPAddress | ft -Auto | Out-String",
    "demarrage": "Get-CimInstance Win32_StartupCommand | Select Name,Location | ft -Auto | Out-String -Width 200",
    "gros_dossiers": "$h=$env:USERPROFILE; Get-ChildItem $h -Directory -Force -ErrorAction SilentlyContinue | % { "
                     "$s=(Get-ChildItem $_.FullName -Recurse -File -Force -ErrorAction SilentlyContinue | Measure Length -Sum).Sum;"
                     "[pscustomobject]@{Dossier=$_.Name; Go=[math]::Round($s/1GB,2)} } | sort Go -Desc | select -First 12 | ft -Auto | Out-String",
    "pilotes_gpu": "Get-CimInstance Win32_VideoController | Select Name,DriverVersion,DriverDate | fl | Out-String",
    "mises_a_jour": "Get-HotFix | sort InstalledOn -Desc -ErrorAction SilentlyContinue | select -First 6 HotFixID,Description,InstalledOn | ft -Auto | Out-String",
    "erreurs_systeme": "Get-WinEvent -FilterHashtable @{LogName='System';Level=1,2;StartTime=(Get-Date).AddDays(-2)} -MaxEvents 15 "
                       "-ErrorAction SilentlyContinue | select TimeCreated,ProviderName,Id,@{n='Message';e={$_.Message.Split([char]10)[0]}} | fl | Out-String -Width 220",
    "tailscale": "if (Get-Command tailscale -ErrorAction SilentlyContinue) { tailscale status } else { 'Tailscale CLI introuvable' }",
    "temperature_gpu": "nvidia-smi",
}


@tool(
    "Vérification système en lecture seule sur le PC : réseau (connexion, DNS), programmes au démarrage, "
    "dossiers les plus lourds du profil, pilote GPU, dernières mises à jour Windows, erreurs système "
    "des 2 derniers jours, état de Tailscale, détail nvidia-smi.",
    {"type": "object", "properties": {"verification": {"type": "string", "enum": list(_PS)}}, "required": ["verification"]},
    main=False,
)
def pc_check(verification: str) -> str:
    cmd = _PS.get(verification)
    if not cmd:
        return "Vérification inconnue. Possibles : " + ", ".join(_PS)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + cmd],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        return "Vérification trop longue (plus de 3 minutes)."
    out = (r.stdout or r.stderr or "").strip()
    return out[:8000] or "(aucun résultat)"


@tool(
    "Ferme un programme (tous ses processus) par son nom d'exécutable, ex. « chrome.exe ». "
    "Les processus système et ceux de Jarvis sont protégés.",
    {"type": "object", "properties": {"nom": {"type": "string"}}, "required": ["nom"]},
    confirm=True,
    main=False,
)
def process_close(nom: str) -> str:
    target = nom.strip().lower()
    if not target.endswith(".exe"):
        target += ".exe"
    if target in PROTEGES:
        return f"{nom} est protégé : je ne le ferme pas."
    n = 0
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info["name"] or "").lower() == target:
                p.terminate()
                n += 1
        except psutil.Error:
            continue
    return f"{n} processus « {target} » fermé(s)." if n else f"Aucun processus « {target} » en cours."

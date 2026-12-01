#!/usr/bin/env python3
"""VSYNC VM — painel do desktop Linux (XFCE) no Termux, com licenca e instalador verificado."""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

# ─── IDENTIDADE ────────────────────────────────────────────────────────────
APP_NAME = "VSYNC VM"
AUTHOR = "Raro Code$"
VERSION = "1.0"

HOME = os.path.expanduser("~")
DISPLAY_NUM = ":1"
X11_ACTIVITY = "com.termux.x11/.MainActivity"
MIN_FREE_BYTES = 2 * 1024 ** 3

# ─── LICENCA ───────────────────────────────────────────────────────────────
# coloque aqui as keys validas, uma por linha
VALID_KEYS = [
    "RARO-2026",
    "PC-DEMO-0001",
]

# alternativa: distribua o .py sem as keys em texto puro, so com os hashes
# gere cada hash com: python pcpanel.py --hash-key SUA-KEY
VALID_KEY_HASHES = []

ASK_KEY_EVERY_RUN = False   # True -> pede a key em toda execucao
BIND_TO_DEVICE = True       # True -> key so vale no aparelho onde foi ativada

# ─── PACOTES ───────────────────────────────────────────────────────────────
REQUIRED_PKGS = [
    "termux-x11-nightly",
    "dbus",
    "xfce4",
    "thunar",
    "mousepad",
    "xfce4-screenshooter",
    "htop",
]
OPTIONAL_PKGS = ["firefox"]

DEMO = False

# ─── ANSI / HELPERS ────────────────────────────────────────────────────────
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[91m"
LIGHT_RED = "\033[31m"
WHITE = "\033[97m"
GRAY = "\033[90m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
ANSI_RE = re.compile(r"\033\[[0-9;]*m")


def terminal_width():
    return max(40, min(140, shutil.get_terminal_size((72, 24)).columns))


def visible_len(text):
    return len(ANSI_RE.sub("", text))


def center(text):
    return " " * max(0, (terminal_width() - visible_len(text)) // 2) + text


def clear():
    if os.name == "nt":
        os.system("cls")
    else:
        sys.stdout.write("\033[2J\033[H")
        sys.stdout.flush()


def draw_line(content):
    extra = max(0, terminal_width() - 1 - visible_len(content))
    sys.stdout.write("\r" + content + " " * extra)
    sys.stdout.flush()


def fit(text, limit):
    text = str(text)
    return text if len(text) <= limit else text[: max(0, limit - 3)] + "..."


def banner_art():
    return [
        "██╗   ██╗███████╗██╗   ██╗███╗   ██╗ ██████╗ ",
        "██║   ██║██╔════╝╚██╗ ██╔╝████╗  ██║██╔════╝ ",
        "██║   ██║███████╗ ╚████╔╝ ██╔██╗ ██║██║      ",
        "╚██╗ ██╔╝╚════██║  ╚██╔╝  ██║╚██╗██║██║      ",
        " ╚████╔╝ ███████║   ██║   ██║ ╚████║╚██████╗ ",
        "  ╚═══╝  ╚══════╝   ╚═╝   ╚═╝  ╚═══╝ ╚═════╝ ",
    ]


def rule(width=60, char="─"):
    return f" {RED}{char * width}{RESET}"


# ─── ANIMAÇÕES ─────────────────────────────────────────────────────────────
def startup_animation():
    clear()
    frames = [".", "+", "x", "+"]
    art = banner_art()
    for step in range(12):
        clear()
        shade = RED if step % 2 == 0 else LIGHT_RED
        print("\n" * 2)
        for row in art:
            print(center(f"{shade}{BOLD}{row}{RESET}"))
        print(center(f"{shade}V  M{RESET}"))
        print(center(f"{GRAY}{AUTHOR}  {frames[step % len(frames)]}  inicializando{RESET}"))
        time.sleep(0.05)
    time.sleep(0.15)


def loading_transition(label):
    clear()
    frames = ["|", "/", "-", "\\"]
    steps = ["Preparando", "Carregando", "Pronto"]
    for index, step in enumerate(steps):
        for tick in range(5):
            pct = int(((index * 5 + tick + 1) / (len(steps) * 5)) * 100)
            bar_w = max(8, min(28, terminal_width() - 34))
            fill = int(pct / 100 * bar_w)
            bar = f"{RED}{'#' * fill}{GRAY}{'.' * (bar_w - fill)}{RESET}"
            line = (f"{RED}{frames[(index * 5 + tick) % len(frames)]}{RESET} "
                    f"{step}: {label} {bar} {pct:3d}%")
            rendered = center(line)
            sys.stdout.write("\r" + rendered + " " * max(0, terminal_width() - 1 - visible_len(rendered)))
            sys.stdout.flush()
            time.sleep(0.04)
    print("\n")
    time.sleep(0.1)


# ─── CAMADA DE SHELL ───────────────────────────────────────────────────────
ENV = dict(
    os.environ,
    DEBIAN_FRONTEND="noninteractive",
    APT_LISTCHANGES_FRONTEND="none",
    LANG="C.UTF-8",
)


def is_termux():
    if os.path.isdir("/data/data/com.termux"):
        return True
    return "com.termux" in os.environ.get("PREFIX", "")


def sh(cmd, timeout=15):
    """Executa e devolve stdout (string vazia em qualquer falha)."""
    if DEMO:
        return ""
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout, env=ENV)
        return (proc.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def run(cmd, timeout=600):
    """Executa sem capturar saida; devolve o codigo de retorno."""
    if DEMO:
        time.sleep(0.05)
        return 0
    try:
        return subprocess.run(cmd, env=ENV, timeout=timeout).returncode
    except (OSError, subprocess.SubprocessError):
        return 1


def pkg_installed(package):
    if DEMO:
        return True
    status = sh(["dpkg-query", "-W", "-f=${Status}", package])
    if "install ok installed" in status:
        return True
    return shutil.which(package) is not None


def pkg_missing(packages):
    return [p for p in packages if not pkg_installed(p)]


# ─── CAMINHOS / PERSISTENCIA ───────────────────────────────────────────────
BASE_DIR = os.path.join(HOME, ".vsync-vm")
LICENSE_PATH = os.path.join(BASE_DIR, "license.json")
STATE_PATH = os.path.join(BASE_DIR, "state.json")
LOG_PATH = os.path.join(BASE_DIR, "install.log")
X11_LOG = os.path.join(BASE_DIR, "x11.log")
BOOT_SCRIPT = os.path.join(HOME, "bin", "pc")
BASHRC = os.path.join(HOME, ".bashrc")


def init_paths():
    global BASE_DIR, LICENSE_PATH, STATE_PATH, LOG_PATH, X11_LOG, BOOT_SCRIPT, BASHRC
    BASE_DIR = os.path.join(HOME, ".vsync-vm-demo" if DEMO else ".vsync-vm")
    LICENSE_PATH = os.path.join(BASE_DIR, "license.json")
    STATE_PATH = os.path.join(BASE_DIR, "state.json")
    LOG_PATH = os.path.join(BASE_DIR, "install.log")
    X11_LOG = os.path.join(BASE_DIR, "x11.log")
    if DEMO:
        BOOT_SCRIPT = os.path.join(BASE_DIR, "pc")
        BASHRC = os.path.join(BASE_DIR, "bashrc")
    os.makedirs(BASE_DIR, exist_ok=True)


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else default
    except (OSError, json.JSONDecodeError):
        return default


def save_json(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
    except OSError:
        pass


def hash_key(key):
    return hashlib.sha256(key.strip().upper().encode("utf-8")).hexdigest()


KEY_HASHES = ({hash_key(k) for k in VALID_KEYS}
              | {h.strip().lower() for h in VALID_KEY_HASHES if h.strip()})


def mask_key(key):
    key = key.strip().upper()
    return "•" * max(0, len(key) - 4) + key[-4:] if len(key) > 4 else key


def device_id():
    if DEMO:
        return "demo-device"
    for cmd in (["termux-telephony-deviceid"], ["settings", "get", "secure", "android_id"]):
        value = sh(cmd, timeout=5)
        if value and len(value) > 3 and value != "null":
            return value
    return f"{platform.node()}-{platform.machine()}"


# ─── CAIXAS / CHECKLIST ────────────────────────────────────────────────────
def box(title, lines, width=None, accent=RED):
    """Desenha caixa com borda; `lines` ja devem caber na largura interna."""
    inner = width or min(58, terminal_width() - 4)
    print(f" {accent}╭{'─' * inner}╮{RESET}")
    if title:
        label = f" {title} "
        pad = max(0, inner - len(label))
        print(f" {accent}│{RESET}{WHITE}{BOLD}{label}{RESET}{' ' * pad}{accent}│{RESET}")
        print(f" {accent}├{'─' * inner}┤{RESET}")
    for line in lines:
        pad = max(0, inner - 1 - visible_len(line))
        print(f" {accent}│{RESET} {line}{' ' * pad}{accent}│{RESET}")
    print(f" {accent}╰{'─' * inner}╯{RESET}")


def leader_cell(label, value, width):
    label = fit(label, 14)
    value = fit(value, max(4, width - len(label) - 5))
    dots = "." * max(2, width - len(label) - len(value) - 3)
    plain_len = len(label) + 1 + len(dots) + 1 + len(value)
    pad = " " * max(0, width - plain_len)
    return f"{GRAY}{label}{RESET} {GRAY}{dots}{RESET} {WHITE}{value}{RESET}{pad}"


def check_line(ok, label, detail="", width=None):
    if ok is None:
        tag = f"{YELLOW}[~]{RESET}"
    elif ok:
        tag = f"{GREEN}[+]{RESET}"
    else:
        tag = f"{RED}[!]{RESET}"
    width = width or max(28, min(56, terminal_width() - 6))
    text = f"{tag} {WHITE}{label}{RESET}"
    room = max(6, width - 4 - len(label))
    detail = fit(detail, room - 1) if detail else ""
    pad = " " * max(1, width - 4 - len(label) - len(detail))
    tail = f"{GRAY}{detail}{RESET}" if detail else ""
    return f"{text}{pad}{tail}"


# ─── LICENCA ───────────────────────────────────────────────────────────────
def license_gate(force_ask=False):
    license_data = load_json(LICENSE_PATH, {})
    current_device = device_id()

    stored_ok = (
        license_data.get("activated") is True
        and license_data.get("key_hash") in KEY_HASHES
        and (not BIND_TO_DEVICE or license_data.get("device") == current_device)
    )
    if stored_ok and not force_ask and not ASK_KEY_EVERY_RUN:
        return True

    clear()
    print()
    for row in banner_art():
        print(f" {RED}{BOLD}{row}{RESET}")
    print()
    box("ACESSO RESTRITO", [
        f"{GRAY}informe a key recebida do revendedor{RESET}",
        f"{GRAY}3 tentativas antes do bloqueio{RESET}",
    ])
    print()

    attempts = 3
    while attempts > 0:
        try:
            key = input(f" {RED}KEY{RESET} {GRAY}>{RESET} ").strip()
        except (KeyboardInterrupt, EOFError):
            print(f"\n{RED}encerrado{RESET}")
            return False
        if not key:
            continue
        if hash_key(key) in KEY_HASHES:
            save_json(LICENSE_PATH, {
                "activated": True,
                "key_hash": hash_key(key),
                "key_mask": mask_key(key),
                "device": current_device,
                "when": time.strftime("%Y-%m-%d %H:%M:%S"),
                "version": VERSION,
            })
            print(f"\n {GREEN}[+]{RESET} {WHITE}key valida — acesso liberado{RESET}")
            print(f" {GRAY}    licenca {mask_key(key)} ativada neste aparelho{RESET}")
            time.sleep(0.9)
            return True

        attempts -= 1
        print(f" {RED}[!]{RESET} {GRAY}key invalida — "
              f"{attempts} tentativa(s) restante(s){RESET}")
        time.sleep(0.6)

    print(f"\n {RED}[!]{RESET} {WHITE}acesso negado{RESET}")
    time.sleep(1.2)
    return False


# ─── INSTALADOR ────────────────────────────────────────────────────────────
class Step:
    def __init__(self, label, cmd=None, action=None, verify=None, optional=False):
        self.label = label
        self.cmd = cmd
        self.action = action
        self.verify = verify or []
        self.optional = optional


def write_boot_script():
    shebang = ("#!/data/data/com.termux/files/usr/bin/bash" if is_termux()
               else "#!/usr/bin/env bash")
    content = (
        f"{shebang}\n"
        "termux-wake-lock\n"
        f'termux-x11 {DISPLAY_NUM} -xstartup '
        '"dbus-launch --exit-with-session xfce4-session"\n'
    )
    try:
        os.makedirs(os.path.dirname(BOOT_SCRIPT), exist_ok=True)
        with open(BOOT_SCRIPT, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.chmod(BOOT_SCRIPT, 0o755)
        return True, BOOT_SCRIPT
    except OSError as exc:
        return False, str(exc)


def write_bashrc():
    line = 'export PATH="$HOME/bin:$PATH"'
    try:
        existing = ""
        if os.path.exists(BASHRC):
            with open(BASHRC, "r", encoding="utf-8", errors="replace") as handle:
                existing = handle.read()
        if line in existing:
            return True, "ja configurado"
        with open(BASHRC, "a", encoding="utf-8") as handle:
            if existing and not existing.endswith("\n"):
                handle.write("\n")
            handle.write(line + "\n")
        return True, "adicionado"
    except OSError as exc:
        return False, str(exc)


def build_steps():
    steps = [
        Step("repositorio base", cmd=["pkg", "update", "-y"]),
        Step("atualizacao", cmd=["pkg", "upgrade", "-y"]),
        Step("repo x11", cmd=["pkg", "install", "x11-repo", "-y"]),
        Step("sincronizando", cmd=["pkg", "update", "-y"]),
        Step("servidor x11",
             cmd=["pkg", "install", "termux-x11-nightly", "dbus", "-y"],
             verify=["termux-x11-nightly", "dbus"]),
        Step("desktop xfce", cmd=["pkg", "install", "xfce4", "-y"], verify=["xfce4"]),
        Step("apps do desktop",
             cmd=["pkg", "install", "thunar", "mousepad",
                  "xfce4-screenshooter", "htop", "-y"],
             verify=["thunar", "mousepad", "xfce4-screenshooter", "htop"]),
        Step("script de boot", action=write_boot_script),
        Step("path no bashrc", action=write_bashrc),
    ]
    steps.append(Step("termux-api (opcional)",
                      cmd=["pkg", "install", "termux-api", "-y"], optional=True))
    steps.append(Step("firefox (opcional)",
                      cmd=["pkg", "install", "tur-repo", "-y"], optional=True))
    steps.append(Step("firefox (opcional)",
                      cmd=["pkg", "install", "firefox", "-y"], optional=True))
    return steps


def check_internet():
    if DEMO:
        return True, "demo"
    for url in ("https://packages.termux.dev", "https://github.com"):
        try:
            request = urllib.request.Request(url, method="HEAD",
                                             headers={"User-Agent": f"{APP_NAME}/{VERSION}"})
            with urllib.request.urlopen(request, timeout=8):
                return True, url
        except (urllib.error.URLError, OSError):
            continue
    return False, "sem resposta"


def x11_apk_status():
    """APK Termux:X11 nao e instalavel via pkg; devolve None quando nao da para saber."""
    if DEMO:
        return True, "demo"

    listing = (sh(["pm", "list", "packages"], timeout=25)
               or sh(["pm", "list", "packages", "com.termux.x11"], timeout=25))
    if "termux.x11" in listing:
        return True, "instalado"
    if "package:" in listing:
        # a listagem funcionou e o app nao esta nela
        return False, "instale o APK Termux:X11"

    resolved = sh(["cmd", "package", "resolve-activity", "--brief", "com.termux.x11"],
                  timeout=15)
    if "termux.x11" in resolved:
        return True, "instalado"
    return None, "nao verificado"


def required_free_bytes():
    """Quanto de espaco faz falta de verdade, olhando o que ja esta instalado."""
    missing = pkg_missing(REQUIRED_PKGS)
    if not missing:
        return 300 * 1024 ** 2
    if len(missing) < len(REQUIRED_PKGS):
        return 1024 ** 3
    return MIN_FREE_BYTES


def preflight():
    checks = []

    ok, detail = check_internet()
    checks.append(("internet", ok, detail, True))

    free = shutil.disk_usage(HOME).free if not DEMO else 8 * 1024 ** 3
    needed = required_free_bytes()
    checks.append(("espaco livre", free >= needed,
                   f"{free / 1024 ** 3:.1f} GB livres (min {needed / 1024 ** 3:.1f} GB)",
                   True))

    pkg_ok = DEMO or shutil.which("pkg") is not None
    checks.append(("gerenciador pkg", pkg_ok,
                   "encontrado" if pkg_ok else "ausente", True))

    termux_ok = DEMO or is_termux()
    checks.append(("ambiente termux", termux_ok,
                   "ok" if termux_ok else "fora do termux", True))

    apk_ok, apk_detail = x11_apk_status()
    checks.append(("app termux:x11", apk_ok, apk_detail, False))

    clear()
    print()
    print(f" {RED}{BOLD}VERIFICACAO PREVIA{RESET}")
    print(rule())
    for label, ok, detail, _critical in checks:
        print(" " + check_line(ok, label, detail))
    print(rule())
    print()

    blocking = [label for label, ok, _detail, critical in checks
                if critical and ok is False]
    if not blocking:
        return True
    print(f" {YELLOW}[!]{RESET} {WHITE}falhou: {', '.join(blocking)}{RESET}")
    answer = input(f" {RED}[C] continuar mesmo assim  |  ENTER para sair{RESET} ").strip().upper()
    return answer == "C"


def run_streaming(cmd, label, index, total, log_handle):
    if DEMO:
        for tick in range(6):
            pct = int((tick + 1) / 6 * 100)
            bar_w = 18
            fill = int(bar_w * pct / 100)
            bar = f"{RED}{'#' * fill}{GRAY}{'.' * (bar_w - fill)}{RESET}"
            draw_line(f" {YELLOW}[{index}/{total}]{RESET} {WHITE}{label:<18}{RESET} "
                      f"{bar} {pct:3d}% {GRAY}baixando{RESET}")
            time.sleep(0.05)
        return 0

    started = time.monotonic()
    log_handle.write(f"\n$ {' '.join(cmd)}\n")
    log_handle.flush()
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, bufsize=1, env=ENV)
    except OSError as exc:
        log_handle.write(f"falha ao executar: {exc}\n")
        return 1

    last = ""
    for line in proc.stdout:
        line = line.strip()
        if not line:
            continue
        last = line
        log_handle.write(line + "\n")
        log_handle.flush()
        elapsed = time.monotonic() - started
        draw_line(f" {YELLOW}[{index}/{total}]{RESET} {WHITE}{label:<18}{RESET} "
                  f"{GRAY}{fit(last, max(10, terminal_width() - 44))}{RESET} "
                  f"{GRAY}{elapsed:5.1f}s{RESET}")
    code = proc.wait()
    log_handle.write(f"[exit {code}]\n")
    return code


def run_installer():
    if not preflight():
        print(f" {RED}[!]{RESET} {WHITE}pre-requisitos nao atendidos{RESET}")
        print(f" {GRAY}nada foi baixado; resolva os itens acima e rode de novo{RESET}")
        print()
        input(f" {RED}ENTER para sair{RESET}")
        return False

    clear()
    print()
    print(f" {RED}{BOLD}INSTALACAO DO VSYNC VM{RESET}")
    print(rule())
    print(f" {GRAY}pacotes: {', '.join(REQUIRED_PKGS)}{RESET}")
    print(f" {GRAY}log: {LOG_PATH}{RESET}")
    print(rule())
    print()

    steps = build_steps()
    total = len(steps)
    results = []

    try:
        log_handle = open(LOG_PATH, "a", encoding="utf-8", errors="replace")
    except OSError:
        log_handle = open(os.devnull, "w", encoding="utf-8")

    with log_handle:
        log_handle.write(f"\n=== instalacao {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
        for index, step in enumerate(steps, 1):
            ok = False
            detail = ""
            for attempt in (1, 2):
                if step.action:
                    ok, detail = step.action()
                else:
                    code = run_streaming(step.cmd, step.label, index, total, log_handle)
                    ok = code == 0
                    detail = f"codigo {code}"
                    if ok and step.verify:
                        missing = pkg_missing(step.verify)
                        if missing:
                            ok = False
                            detail = "faltando: " + ", ".join(missing)
                    if ok:
                        detail = "ok"
                if ok:
                    break
                if attempt == 1:
                    sys.stdout.write("\n")
                    print(f" {YELLOW}[~]{RESET} {GRAY}{step.label}: "
                          f"falhou ({fit(detail, 30)}) — tentando de novo{RESET}")
            results.append((step, ok, detail))
            sys.stdout.write("\r" + " " * (terminal_width() - 1) + "\r")
            if ok:
                print(f" {GREEN}[+]{RESET} {WHITE}{step.label:<20}{RESET} {GRAY}{detail}{RESET}")
            elif step.optional:
                print(f" {YELLOW}[~]{RESET} {WHITE}{step.label:<20}{RESET} "
                      f"{GRAY}ignorado ({fit(detail, 26)}){RESET}")
            else:
                print(f" {RED}[!]{RESET} {WHITE}{step.label:<20}{RESET} "
                      f"{GRAY}{fit(detail, 30)}{RESET}")

    fatal = [r for r in results if not r[1] and not r[0].optional]
    checklist = verify_all()
    render_verification(checklist, title="VERIFICACAO POS-INSTALACAO")

    if fatal or not all(ok for _, ok, _ in checklist):
        print(f" {RED}[!]{RESET} {WHITE}instalacao incompleta{RESET}")
        print(f" {GRAY}veja o log: {LOG_PATH}{RESET}")
        print()
        retry = input(f" {RED}[R] tentar de novo  |  ENTER para sair{RESET} ").strip().upper()
        if retry == "R":
            return run_installer()
        return False

    save_json(STATE_PATH, {
        "installed": True,
        "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "version": VERSION,
        "packages": REQUIRED_PKGS,
    })
    print(f" {GREEN}[+]{RESET} {WHITE}VSYNC VM instalado e verificado{RESET}")
    print()
    input(f" {RED}ENTER para abrir o painel{RESET}")
    return True


def verify_all():
    checks = []
    for package in REQUIRED_PKGS:
        checks.append((package, pkg_installed(package), "dpkg"))

    checks.append(("binario termux-x11", DEMO or shutil.which("termux-x11") is not None, ""))
    checks.append(("xfce4-session", DEMO or shutil.which("xfce4-session") is not None, ""))
    checks.append(("dbus-launch", DEMO or shutil.which("dbus-launch") is not None, ""))
    checks.append(("script ~/bin/pc", DEMO or os.access(BOOT_SCRIPT, os.X_OK),
                   BOOT_SCRIPT if not DEMO else ""))

    path_ok = False
    if DEMO:
        path_ok = True
    elif os.path.exists(BASHRC):
        try:
            with open(BASHRC, "r", encoding="utf-8", errors="replace") as handle:
                path_ok = "$HOME/bin" in handle.read()
        except OSError:
            path_ok = False
    checks.append(("PATH no .bashrc", path_ok, ""))
    return checks


def render_verification(checks, title="DIAGNOSTICO"):
    clear()
    print()
    print(f" {RED}{BOLD}{title}{RESET}")
    print(rule())
    for label, ok, detail in checks:
        print(" " + check_line(ok, label, detail))
    print(rule())
    print()


# ─── INFORMACOES DO DISPOSITIVO ────────────────────────────────────────────
def read_meminfo():
    total = available = 0
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    total = int(line.split()[1]) * 1024
                elif line.startswith("MemAvailable:"):
                    available = int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return total, available


def read_uptime():
    try:
        with open("/proc/uptime", "r", encoding="utf-8") as handle:
            seconds = int(float(handle.read().split()[0]))
    except (OSError, ValueError, IndexError):
        return "desconhecido"
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    if days:
        return f"{days}d {hours}h {minutes}m"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def local_ip():
    if DEMO:
        return "192.168.0.42"
    info = sh(["termux-wifi-connectioninfo"], timeout=5)
    if info:
        try:
            ip = json.loads(info).get("ip")
            if ip:
                return ip
        except (json.JSONDecodeError, AttributeError):
            pass
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.settimeout(1.5)
        probe.connect(("8.8.8.8", 80))
        ip = probe.getsockname()[0]
        probe.close()
        return ip
    except OSError:
        return "offline"


def battery_info():
    if DEMO:
        return "87% carregando"
    raw = sh(["termux-battery-status"], timeout=5)
    if not raw:
        return "sem termux-api"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return "indisponivel"
    percentage = data.get("percentage")
    status = str(data.get("status", "")).lower()
    temperature = data.get("temperature")
    label = f"{percentage}%"
    if status in ("charging", "full"):
        label += " carregando"
    if temperature:
        label += f" {temperature:.0f}C"
    return label


def device_info():
    if DEMO:
        return {
            "model": "Pixel 7 (demo)",
            "brand": "Google",
            "android": "14",
            "abi": "aarch64",
            "kernel": "5.15.104-android14",
            "cores": "8",
            "ram": "3.1 / 7.6 GB",
            "disk": "42.7 GB livres",
            "battery": "87% carregando",
            "ip": "192.168.0.42",
            "uptime": "2h 14m",
            "termux": "0.118.0",
        }

    total, available = read_meminfo()
    gib = 1024 ** 3
    try:
        disk = shutil.disk_usage(HOME).free / gib
    except OSError:
        disk = 0.0

    return {
        "model": sh(["getprop", "ro.product.model"]) or "desconhecido",
        "brand": sh(["getprop", "ro.product.brand"]) or "desconhecido",
        "android": sh(["getprop", "ro.build.version.release"]) or "desconhecido",
        "abi": sh(["getprop", "ro.product.cpu.abi"]) or platform.machine(),
        "kernel": platform.release(),
        "cores": str(os.cpu_count() or "?"),
        "ram": f"{available / gib:.1f} / {total / gib:.1f} GB" if total else "indisponivel",
        "disk": f"{disk:.1f} GB livres",
        "battery": battery_info(),
        "ip": local_ip(),
        "uptime": read_uptime(),
        "termux": os.environ.get("TERMUX_VERSION", "0.118+"),
    }


# ─── LIGAR / DESLIGAR ──────────────────────────────────────────────────────
DEMO_STATE = {"running": False}


def pc_running():
    if DEMO:
        return DEMO_STATE["running"]
    if sh(["pgrep", "-f", "[t]ermux-x11"]):
        return True
    if os.path.exists("/tmp/.X11-unix/X1"):
        return True
    return "termux-x11" in sh(["ps", "-A"])


def pids_matching(pattern):
    pids = []
    own = str(os.getpid())
    for line in sh(["ps", "-A", "-o", "pid,args"]).splitlines()[1:]:
        parts = line.split(None, 1)
        if len(parts) == 2 and pattern in parts[1] and parts[0] != own:
            pids.append(parts[0])
    return pids


def start_pc():
    if pc_running():
        return True
    loading_transition(f"subindo xfce no display {DISPLAY_NUM}")
    if DEMO:
        DEMO_STATE["running"] = True
        return True

    run(["termux-wake-lock"])
    try:
        with open(X11_LOG, "a", encoding="utf-8") as log:
            log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} start ===\n")
            log.flush()
            subprocess.Popen(
                ["termux-x11", DISPLAY_NUM, "-xstartup",
                 "dbus-launch --exit-with-session xfce4-session"],
                stdout=log, stderr=subprocess.STDOUT, start_new_session=True, env=ENV,
            )
    except OSError:
        return False

    run(["am", "start", "--user", "0", "-n", X11_ACTIVITY], timeout=20)
    for _ in range(60):
        if pc_running():
            return True
        time.sleep(0.25)
    return pc_running()


def stop_pc():
    if DEMO:
        DEMO_STATE["running"] = False
        return True
    run(["pkill", "-f", "xfce4-session"], timeout=15)
    run(["pkill", "-f", "termux-x11"], timeout=15)
    for _ in range(20):
        if not pc_running():
            break
        time.sleep(0.25)
    if pc_running():
        for pid in pids_matching("termux-x11") + pids_matching("xfce4-session"):
            run(["kill", "-9", pid], timeout=10)
        time.sleep(0.5)
    run(["termux-wake-unlock"], timeout=15)
    return not pc_running()


# ─── PAINEL ────────────────────────────────────────────────────────────────
def render_panel(info, running):
    clear()
    print()
    print(f" {GRAY}{APP_NAME}{RESET}   {RED}|{RESET}   {WHITE}{AUTHOR}{RESET}   "
          f"{GRAY}v{VERSION}{RESET}")
    print()
    for row in banner_art():
        print(f" {RED}{BOLD}{row}{RESET}")

    status = (f"{GREEN}● PC LIGADO{RESET}" if running
              else f"{RED}● PC DESLIGADO{RESET}")
    print(f" {status}    {GRAY}display {DISPLAY_NUM}   "
          f"uptime {info['uptime']}{RESET}")
    print()

    width = min(58, terminal_width() - 4)
    column = (width - 4) // 2
    rows = [
        ("modelo", info["model"], "android", info["android"]),
        ("marca", info["brand"], "arch", info["abi"]),
        ("nucleos", info["cores"], "memoria", info["ram"]),
        ("disco", info["disk"], "bateria", info["battery"]),
        ("ip", info["ip"], "termux", info["termux"]),
        ("kernel", info["kernel"], "x11", "ligado" if running else "desligado"),
    ]
    if terminal_width() >= 70:
        lines = [
            f"{leader_cell(left, left_value, column)} {RED}│{RESET} "
            f"{leader_cell(right, right_value, column)}"
            for left, left_value, right, right_value in rows
        ]
    else:
        lines = [
            leader_cell(label, value, width - 2)
            for left, left_value, right, right_value in rows
            for label, value in ((left, left_value), (right, right_value))
        ]
    box("DISPOSITIVO", lines, width=width)
    print()

    if running:
        print(f"  {RED}[{WHITE} 1{RED}]{RESET} {WHITE}{'DESLIGAR PC':<12}{RESET}"
              f"{GRAY}encerra xfce, x11 e fecha o painel{RESET}")
    else:
        print(f"  {RED}[{WHITE} 1{RED}]{RESET} {WHITE}{'INICIAR PC':<12}{RESET}"
              f"{GRAY}sobe o desktop xfce no display {DISPLAY_NUM}{RESET}")
    print(f"  {RED}[{WHITE} 2{RED}]{RESET} {WHITE}{'DIAGNOSTICO':<12}{RESET}"
          f"{GRAY}revalidar pacotes e scripts{RESET}")
    print(f"  {RED}[{WHITE} 3{RED}]{RESET} {WHITE}{'LOG':<12}{RESET}"
          f"{GRAY}ultimas linhas da instalacao{RESET}")
    print(f"  {RED}[{WHITE} 4{RED}]{RESET} {WHITE}{'SOBRE':<12}{RESET}"
          f"{GRAY}creditos e licenca{RESET}")
    print(f"  {RED}[{WHITE}00{RED}]{RESET} {WHITE}{'SAIR':<12}{RESET}"
          f"{GRAY}fecha o painel (pc continua ligado){RESET}")
    print()


def logs_screen():
    clear()
    print()
    print(f" {RED}{BOLD}LOG DE INSTALACAO{RESET}")
    print(rule())
    try:
        with open(LOG_PATH, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.readlines()[-24:]
        for line in lines:
            print(f" {GRAY}{line.rstrip()[:terminal_width() - 3]}{RESET}")
    except OSError:
        print(f" {GRAY}sem log registrado{RESET}")
    print(rule())
    print()
    input(f" {RED}ENTER para voltar{RESET}")


def about_screen():
    license_data = load_json(LICENSE_PATH, {})
    clear()
    print()
    for row in banner_art():
        print(center(f"{RED}{row}{RESET}"))
    print()
    print(center(f"{WHITE}{BOLD}{APP_NAME}{RESET}"))
    print(center(f"{GRAY}desktop linux (xfce) dentro do termux{RESET}"))
    print()
    print(center(f"{WHITE}creditos:{RESET} {RED}{AUTHOR}{RESET}"))
    print(center(f"{GRAY}interface, licenciamento e instalador verificado{RESET}"))
    print()
    print(center(f"{GRAY}licenca: {license_data.get('key_mask', 'nao ativada')}  |  "
                 f"aparelho: {fit(license_data.get('device', '-'), 12)}{RESET}"))
    print(center(f"{GRAY}ativada em: {license_data.get('when', '-')}{RESET}"))
    print()
    print(center(f"{GRAY}apps: xfce4, thunar, mousepad, htop, screenshooter{RESET}"))
    print(center(f"{GRAY}desligar: pkill xfce4-session + termux-wake-unlock{RESET}"))
    print()
    input(center(f"{RED}ENTER para voltar{RESET}"))


def main_panel():
    while True:
        info = device_info()
        running = pc_running()
        render_panel(info, running)
        choice = input(f" {RED}>{RESET} ").strip().upper()

        if choice in ("00", "0", "Q", "SAIR"):
            print(center(f"\n{RED}painel encerrado — {AUTHOR}{RESET}"))
            if running:
                print(center(f"{GRAY}o pc continua ligado no display {DISPLAY_NUM}{RESET}\n"))
            return
        if choice == "1":
            if running:
                confirm = input(f" {YELLOW}desligar o pc? [S/n]{RESET} ").strip().lower()
                if confirm in ("", "s", "sim", "y", "yes"):
                    clear()
                    print()
                    print(center(f"{YELLOW}{BOLD}DESLIGANDO{RESET}"))
                    ok = stop_pc()
                    print()
                    if ok:
                        print(center(f"{GREEN}● PC DESLIGADO{RESET}"))
                        print(center(f"{GRAY}sessao xfce encerrada, "
                                     f"wake-lock liberado{RESET}"))
                    else:
                        print(center(f"{RED}● nao foi possivel encerrar tudo{RESET}"))
                    print()
                    print(center(f"{RED}painel encerrado — {AUTHOR}{RESET}"))
                    print()
                    return
            else:
                clear()
                print()
                print(center(f"{YELLOW}{BOLD}INICIANDO{RESET}"))
                ok = start_pc()
                print()
                if ok:
                    print(center(f"{GREEN}● PC LIGADO no display {DISPLAY_NUM}{RESET}"))
                    print(center(f"{GRAY}abra o app Termux:X11 para ver o desktop{RESET}"))
                else:
                    print(center(f"{RED}● falha ao subir o servidor x11{RESET}"))
                    print(center(f"{GRAY}log: {X11_LOG}{RESET}"))
                print()
                time.sleep(1.4)
        elif choice == "2":
            render_verification(verify_all())
            input(f" {RED}ENTER para voltar{RESET}")
        elif choice == "3":
            logs_screen()
        elif choice == "4":
            about_screen()
        else:
            print(f"\n  {RED}[!] opcao invalida{RESET}")
            time.sleep(0.6)


# ─── MAIN ──────────────────────────────────────────────────────────────────
def build_parser():
    parser = argparse.ArgumentParser(
        description=f"{APP_NAME} — desktop linux no termux | {AUTHOR}"
    )
    parser.add_argument("--key", help="valida a key informada e sai")
    parser.add_argument("--hash-key", metavar="KEY",
                        help="imprime o hash sha256 de uma key (para VALID_KEY_HASHES)")
    parser.add_argument("--demo", action="store_true",
                        help="modo demonstracao (nao executa comandos reais)")
    parser.add_argument("--reinstall", action="store_true", help="forcar reinstalacao")
    parser.add_argument("--verify", action="store_true", help="so rodar o diagnostico")
    parser.add_argument("--reset-license", action="store_true", help="apagar licenca local")
    parser.add_argument("--sem-animacao", "--no-anim", dest="no_anim",
                        action="store_true", help="pular animacao inicial")
    return parser


def main():
    global DEMO
    args = build_parser().parse_args()
    DEMO = args.demo

    if args.hash_key:
        print(hash_key(args.hash_key))
        return

    if not DEMO and not is_termux():
        clear()
        print()
        print(f" {RED}[!]{RESET} {WHITE}este painel roda dentro do Termux (Android){RESET}")
        print(f" {GRAY}instale o Termux e execute: pkg install python{RESET}")
        print(f" {GRAY}para ver a interface sem termux use --demo{RESET}")
        print()
        return

    init_paths()

    if args.reset_license:
        for path in (LICENSE_PATH, STATE_PATH):
            try:
                os.remove(path)
            except OSError:
                pass
        print(f" {GREEN}[+]{RESET} {WHITE}licenca local removida{RESET}")
        return

    if not DEMO and not is_termux():
        clear()
        print()
        print(f" {RED}[!]{RESET} {WHITE}este painel roda dentro do Termux (Android){RESET}")
        print(f" {GRAY}instale o Termux e execute: pkg install python{RESET}")
        print(f" {GRAY}para ver a interface sem termux use --demo{RESET}")
        print()
        return

    if args.key:
        if hash_key(args.key) in KEY_HASHES:
            print(f" {GREEN}[+]{RESET} key valida")
        else:
            print(f" {RED}[!]{RESET} key invalida")
            sys.exit(1)
        return

    if args.verify:
        render_verification(verify_all())
        return

    if not args.no_anim:
        startup_animation()

    if not license_gate():
        return

    state = load_json(STATE_PATH, {})
    installed = state.get("installed") is True
    if not installed and not DEMO and not args.reinstall:
        # maquina ja tem tudo instalado, so faltava o registro local
        if all(ok for _label, ok, _detail in verify_all()):
            save_json(STATE_PATH, {
                "installed": True,
                "when": time.strftime("%Y-%m-%d %H:%M:%S"),
                "version": VERSION,
                "packages": REQUIRED_PKGS,
            })
            installed = True
    if not installed or args.reinstall:
        clear()
        print()
        print(f" {RED}{BOLD}PRIMEIRA EXECUCAO{RESET}")
        print(rule())
        box("O QUE VAI ACONTECER", [
            f"{GRAY}1. verificacao de rede e espaco{RESET}",
            f"{GRAY}2. download e instalacao dos pacotes{RESET}",
            f"{GRAY}3. conferencia item por item{RESET}",
            f"{GRAY}4. criacao do script de boot ~/bin/pc{RESET}",
        ])
        print(f" {GRAY}tempo estimado: 5 a 20 min dependendo da rede{RESET}")
        print()
        go = input(f" {RED}ENTER para instalar  |  [N] cancelar{RESET} ").strip().upper()
        if go == "N":
            return
        if not run_installer():
            return

    main_panel()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print(f"\n{RED}encerrado pelo usuario{RESET}")

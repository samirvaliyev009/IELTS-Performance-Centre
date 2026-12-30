"""Starts, stops, backs up and restores the application. Used by the .bat files; needs only the Python standard library.

    python scripts/manage.py start|stop|restart|status|backup|restore [file]|reset-password|install-transcription
"""
from __future__ import annotations

import ctypes
import hashlib
import http.client
import json
import os
import re
import secrets
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
import webbrowser
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
EXE = ".exe" if WINDOWS else ""
HOST = "127.0.0.1"
APP_NAME = "IELTS Performance Centre"
PG_MINIMUM = 14
PG_VERSION = "17.12"
PG_URL = f"https://get.enterprisedb.com/postgresql/postgresql-{PG_VERSION}-1-windows-x64-binaries.zip"
PG_SHA256 = "a2cd8a774389347b70be7748ac4a37ef43cb6ee539c5fc3e85ae264b15e4a04c"
VC_RUNTIME = "https://aka.ms/vs/17/release/vc_redist.x64.exe"
MISSING_DLL = (3221225781, -1073741515)  # STATUS_DLL_NOT_FOUND
HIDDEN = {"creationflags": 0x08000000} if WINDOWS else {}  # CREATE_NO_WINDOW


class Problem(Exception):
    """A situation the user can solve; shown without a traceback."""


def read_env_file() -> None:
    path = ROOT / ".env"
    if path.exists():
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"'))


read_env_file()
PORT = int(os.environ.get("IELTS_PORT", "9000"))
DATA = Path(os.environ.get("IELTS_DATA_DIR", ROOT / "data")).resolve()
VENV = ROOT / ".venv"
PGDATA, RUN, LOGS = DATA / "pgdata", DATA / "run", DATA / "logs"
URL_FILE, PID_FILE, TOKEN_FILE = DATA / "database.url", RUN / "server.pid", RUN / "stop.token"
ADDRESS = f"http://{HOST}:{PORT}"


def say(text: str = "") -> None:
    print(text, flush=True)


def ask(question: str) -> str:
    try:
        return input(question).strip()
    except EOFError:
        return ""


def tail(path: Path, lines: int = 15) -> str:
    try:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    except OSError:
        return ""


def lock():
    """Only one start/stop/backup command at a time. The operating system releases the lock when the program ends."""
    RUN.mkdir(parents=True, exist_ok=True)
    handle = (RUN / "manage.lock").open("a+")
    try:
        if WINDOWS:
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise Problem("Another start, stop, backup or restore is still running. Please wait until it has finished.") from None
    return handle


# ------------------------------------------------------------- Python side
def python() -> Path:
    return VENV / ("Scripts/python.exe" if WINDOWS else "bin/python")


def works(executable: Path) -> bool:
    if not executable.exists():
        return False
    try:
        return subprocess.run([str(executable), "-c", "import sys; sys.exit(sys.version_info < (3, 11))"], capture_output=True, timeout=60, **HIDDEN).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def ensure_environment() -> None:
    requirements = ROOT / "backend" / "requirements.txt"
    stamp, wanted = VENV / "installed.txt", hashlib.sha256(requirements.read_bytes()).hexdigest()
    usable = works(python())
    if usable and stamp.exists() and stamp.read_text().strip() == wanted:
        return
    if not usable:
        if struct.calcsize("P") * 8 != 64:
            raise Problem("A 64-bit Python is needed. Please install the 64-bit version of Python 3.13 from https://www.python.org/downloads/windows/")
        say("Preparing the Python environment (first start only) ...")
        if subprocess.run([sys.executable, "-m", "venv", "--clear", str(VENV)]).returncode:
            raise Problem("The Python environment could not be created. Please reinstall Python 3.13 from python.org.")
    say("Installing the required Python packages. This needs an internet connection and takes a few minutes ...")
    command = [str(python()), "-m", "pip", "install", "--disable-pip-version-check", "--quiet", "--only-binary", ":all:", "-r", str(requirements)]
    if subprocess.run(command).returncode:
        raise Problem("The packages could not be installed. Check your internet connection and run start.bat again.\nIf you use a very new Python version, install Python 3.13 and delete the .venv folder.")
    stamp.write_text(wanted)


def app_env() -> dict[str, str]:
    env = {**os.environ, "PYTHONUTF8": "1", "IELTS_DATA_DIR": str(DATA), "IELTS_PORT": str(PORT)}
    if not external_database():
        env["PG_BIN"] = str(pg_bin())
    return env


def app(*arguments: str) -> int:
    return subprocess.run([str(python()), "-m", "app.cli", *arguments], cwd=ROOT / "backend", env=app_env()).returncode


# --------------------------------------------------------- PostgreSQL side
def external_database() -> bool:
    return bool(os.environ.get("DATABASE_URL"))


def pg_major(folder: Path) -> int:
    command = [str(folder / f"postgres{EXE}"), "--version"]
    try:
        out = subprocess.run(command, capture_output=True, text=True, timeout=60, **HIDDEN)
        if WINDOWS and out.returncode in MISSING_DLL:
            install_vc_runtime()
            out = subprocess.run(command, capture_output=True, text=True, timeout=60, **HIDDEN)
    except (OSError, subprocess.TimeoutExpired):
        return 0
    if WINDOWS and out.returncode in MISSING_DLL:
        raise Problem(f"PostgreSQL needs the Microsoft Visual C++ runtime. Install it from\n{VC_RUNTIME}\nand run start.bat again.")
    found = re.search(r"\) (\d+)", out.stdout)
    return int(found[1]) if found else 0


def install_vc_runtime() -> None:
    say("\nPostgreSQL needs the Microsoft Visual C++ runtime, which is missing on this computer.")
    if shutil.which("winget") and ask("Install it now with the Windows package manager? Windows will ask for permission. [Y/n] ").lower() in ("", "y", "yes"):
        subprocess.run(["winget", "install", "--exact", "--id", "Microsoft.VCRedist.2015+.x64", "--accept-package-agreements", "--accept-source-agreements"])


def pg_folders() -> list[Path]:
    folders = [Path(p) for p in (os.environ.get("PG_BIN"), ROOT / "runtime" / "pgsql" / "bin") if p]
    if WINDOWS:
        folders += (Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "PostgreSQL").glob("*/bin")
    else:
        folders += Path("/usr/lib/postgresql").glob("*/bin")
    on_path = shutil.which("pg_ctl")
    if on_path:
        folders.append(Path(on_path).resolve().parent)
    needed = ("postgres", "initdb", "pg_ctl", "psql", "pg_dump", "pg_restore")
    return [f for f in dict.fromkeys(folders) if all((f / (tool + EXE)).exists() for tool in needed)]


_pg_bin: Path | None = None


def pg_bin() -> Path:
    """The PostgreSQL programs to use. An existing database needs the same major version that created it."""
    global _pg_bin
    if _pg_bin:
        return _pg_bin
    existing = int((PGDATA / "PG_VERSION").read_text().strip()) if (PGDATA / "PG_VERSION").exists() else None
    versions = {folder: pg_major(folder) for folder in pg_folders()}
    if existing:
        usable = [f for f, v in versions.items() if v == existing]
        if not usable and existing != int(PG_VERSION.split(".")[0]):
            raise Problem(f"Your data was created with PostgreSQL {existing}, which was not found. Please install PostgreSQL {existing} again.")
    else:
        usable = sorted((f for f, v in versions.items() if v >= PG_MINIMUM), key=lambda f: versions[f], reverse=True)
    _pg_bin = usable[0] if usable else download_postgres()
    return _pg_bin


def download_postgres() -> Path:
    if not WINDOWS:
        raise Problem("PostgreSQL 14 or newer was not found. Install it, or set PG_BIN to the folder that contains pg_ctl.")
    say("\nPostgreSQL, the database of this application, was not found on this computer.")
    say(f"It can be downloaded now from EnterpriseDB (about 390 MB) into this folder:\n  {ROOT / 'runtime'}\nNothing is installed in Windows itself.")
    if ask("Download PostgreSQL now? [Y/n] ").lower() not in ("", "y", "yes"):
        raise Problem("PostgreSQL is needed. You can also install it yourself from https://www.postgresql.org/download/windows/ and run start.bat again.")
    runtime = ROOT / "runtime"
    runtime.mkdir(exist_ok=True)
    archive = runtime / "postgresql.zip.part"
    digest, done = hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(PG_URL, timeout=60) as response, archive.open("wb") as out:
            total = int(response.headers.get("content-length", 0))
            while block := response.read(1024 * 1024):
                out.write(block)
                digest.update(block)
                done += len(block)
                print(f"\r  {done / 1e6:.0f} MB of {total / 1e6:.0f} MB", end="", flush=True)
    except OSError as exc:
        archive.unlink(missing_ok=True)
        raise Problem(f"The download failed ({exc}). Check your internet connection and run start.bat again.") from None
    say()
    if digest.hexdigest() != PG_SHA256:
        archive.unlink()
        raise Problem("The downloaded file is not the expected one, so it was deleted. Please try again.")
    say("Unpacking ...")
    unpacked = runtime / "unpacking"
    shutil.rmtree(unpacked, ignore_errors=True)
    with zipfile.ZipFile(archive) as source:
        for name in source.namelist():
            if name.startswith(("pgsql/bin/", "pgsql/lib/", "pgsql/share/")):  # without documentation and pgAdmin
                source.extract(name, unpacked)
    shutil.rmtree(runtime / "pgsql", ignore_errors=True)
    (unpacked / "pgsql").rename(runtime / "pgsql")
    shutil.rmtree(unpacked, ignore_errors=True)
    archive.unlink()
    folder = runtime / "pgsql" / "bin"
    if not pg_major(folder):
        raise Problem("PostgreSQL was downloaded but does not start on this computer. Please install it from https://www.postgresql.org/download/windows/")
    return folder


def pg(tool: str, *arguments: str, **options) -> subprocess.CompletedProcess:
    return subprocess.run([str(pg_bin() / (tool + EXE)), *arguments], **{"capture_output": True, "text": True, "errors": "replace", **HIDDEN, **options})


def free_port(first: int) -> int:
    for port in range(first, first + 200):
        with socket.socket() as probe:
            try:
                probe.bind((HOST, port))
                return port
            except OSError:
                continue
    raise Problem("No free network port was found for the database.")


def write_private(path: Path, text: str) -> None:
    temporary = path.with_suffix(path.suffix + ".new")
    temporary.write_text(text, encoding="utf-8")
    if not WINDOWS:
        temporary.chmod(0o600)
    os.replace(temporary, path)


def database_parts() -> tuple[str, int]:
    found = re.match(r"postgresql://ielts:([^@]+)@[^:]+:(\d+)/ielts$", URL_FILE.read_text(encoding="utf-8").strip()) if URL_FILE.exists() else None
    if not found:
        raise Problem(f"The file {URL_FILE} is missing or damaged. Restore it from a copy of your data folder.")
    return found[1], int(found[2])


def configure(port: int) -> None:
    (PGDATA / "ielts.conf").write_text(f"# written by scripts/manage.py\nlisten_addresses = '{HOST}'\nport = {port}\nunix_socket_directories = ''\nmax_connections = 40\n", encoding="ascii")


def create_cluster() -> None:
    say("Creating the local database (first start only) ...")
    password = secrets.token_urlsafe(24)
    fresh = DATA / "pgdata.new"
    shutil.rmtree(fresh, ignore_errors=True)  # left by an interrupted first start; never contains user data
    with tempfile.TemporaryDirectory(dir=RUN) as folder:
        secret = Path(folder) / "password"
        secret.write_text(password)
        result = pg("initdb", "-D", str(fresh), "-U", "ielts", "--encoding=UTF8", "--locale=C", "--auth=scram-sha-256", f"--pwfile={secret}")
    if result.returncode:
        hint = "\nThe folder path contains special letters. Move the application to a simple folder such as C:\\IELTS and try again." if not str(DATA).isascii() else ""
        raise Problem(f"The database could not be created:\n{(result.stderr or result.stdout).strip()[-800:]}{hint}")
    with (fresh / "postgresql.conf").open("a", encoding="utf-8") as config:
        config.write("\ninclude 'ielts.conf'\n")
    port = free_port(54329)
    write_private(URL_FILE, f"postgresql://ielts:{password}@{HOST}:{port}/ielts\n")
    fresh.rename(PGDATA)
    configure(port)


def database_running() -> bool:
    return (PGDATA / "PG_VERSION").exists() and pg("pg_ctl", "status", "-D", str(PGDATA)).returncode == 0


def launch_database(password: str, port: int) -> int:
    chosen = free_port(port)  # another program may have taken the port since the last start
    if chosen != port:
        write_private(URL_FILE, f"postgresql://ielts:{password}@{HOST}:{chosen}/ielts\n")
    configure(chosen)
    log = LOGS / "postgres.log"
    if log.exists() and log.stat().st_size > 5_000_000:
        os.replace(log, log.with_suffix(".old.log"))
    # the output must not be captured: the database process would keep the pipe open and this program would wait forever
    quiet = {"capture_output": False, "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if pg("pg_ctl", "start", "-D", str(PGDATA), "-l", str(log), "-w", "-t", "120", **quiet).returncode:
        raise Problem(f"The database did not start. The last lines of {log}:\n{tail(log)}")
    return chosen


def start_database() -> bool:
    """Returns True if the database was started here, False if it was already running or is managed elsewhere."""
    if external_database():
        return False
    if not (PGDATA / "PG_VERSION").exists():
        if PGDATA.exists() and any(PGDATA.iterdir()):
            raise Problem(f"The database folder {PGDATA} is incomplete. Restore your data folder from a copy, or rename this folder and use restore.bat.")
        if PGDATA.exists():
            PGDATA.rmdir()
        create_cluster()
    password, port = database_parts()
    env, fresh = {**os.environ, "PGPASSWORD": password}, False
    limit = time.monotonic() + 40
    while True:  # after a crash the database can look alive for a moment, or need time for its own recovery
        if not database_running():
            port = launch_database(password, port)
            fresh = True
        connection = ("-h", HOST, "-p", str(port), "-U", "ielts", "-d", "postgres", "-X", "-At")
        found = pg("psql", *connection, "-c", "SELECT 1 FROM pg_database WHERE datname = 'ielts'", env=env)
        if found.returncode == 0:
            break
        if time.monotonic() > limit:
            raise Problem(f"The database does not answer. Restart the computer and try again.\n{found.stderr.strip()[-500:]}")
        time.sleep(1)
    if found.stdout.strip() != "1":
        made = pg("psql", *connection, "-c", "CREATE DATABASE ielts", env=env)
        if made.returncode:
            raise Problem(f"The database could not be created:\n{made.stderr.strip()[-500:]}")
    return fresh


def stop_database() -> None:
    if external_database() or not (PGDATA / "PG_VERSION").exists() or not database_running():
        return
    if pg("pg_ctl", "stop", "-D", str(PGDATA), "-m", "fast", "-w", "-t", "60").returncode:
        raise Problem(f"The database did not stop. See {LOGS / 'postgres.log'}.")


# ------------------------------------------------------------- the server
def request(method: str, path: str, headers: dict[str, str] | None = None, timeout: float = 5) -> dict | None:
    """Direct local request that ignores proxy settings. None if nothing (or something else) answers."""
    connection = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    try:
        connection.request(method, path, headers=headers or {})
        response = connection.getresponse()
        data = json.loads(response.read())
        return data if isinstance(data, dict) and response.status == 200 else None
    except (OSError, http.client.HTTPException, ValueError):
        return None
    finally:
        connection.close()


def health() -> dict | None:
    data = request("GET", "/api/health")
    return data if data and data.get("application") == APP_NAME else None


def port_in_use() -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex((HOST, PORT)) == 0


def server_pid() -> int | None:
    """The process id written at the last start, if that process still exists and is Python."""
    try:
        pid = int(PID_FILE.read_text())
    except (OSError, ValueError):
        return None
    if WINDOWS:
        listing = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace", **HIDDEN).stdout
        return pid if '"python' in listing.lower() else None
    try:
        if os.waitpid(pid, os.WNOHANG)[0] == pid:
            return None
    except (ChildProcessError, OSError):
        pass
    try:
        return pid if "app.server" in Path(f"/proc/{pid}/cmdline").read_text() else None
    except OSError:
        return None


def start(browser: bool = True) -> None:
    running = health()
    if running:
        say(f"{APP_NAME} {running['version']} is already running at {ADDRESS}")
        if browser:
            webbrowser.open(ADDRESS)
        return
    if port_in_use():
        raise Problem(f"Port {PORT} is already used by another program, so the application cannot start there.\nClose that program, or find it with:  netstat -ano | findstr :{PORT}")
    for folder in (DATA, RUN, LOGS):
        folder.mkdir(parents=True, exist_ok=True)
    if WINDOWS and "onedrive" in str(DATA).lower():
        say("NOTE: This folder is inside OneDrive. OneDrive can lock database files.\n      A folder outside OneDrive, such as C:\\IELTS, is safer.\n")
    if not (ROOT / "frontend" / "dist" / "index.html").exists():
        raise Problem("The folder frontend\\dist is missing. Please unpack the complete ZIP file again.")
    ensure_environment()
    say("Starting the database ...")
    start_database()
    if app("before-start"):
        raise Problem("The automatic backup before the start failed, so the application was not started. Your data was not changed.")
    say("Starting the application ...")
    TOKEN_FILE.unlink(missing_ok=True)
    output = (LOGS / "server-start.log").open("w", encoding="utf-8")
    detached = {"creationflags": 0x08000000 | 0x00000200} if WINDOWS else {"start_new_session": True}  # no window, own process group
    process = subprocess.Popen([str(python()), "-m", "app.server"], cwd=ROOT / "backend", env=app_env(), stdin=subprocess.DEVNULL, stdout=output, stderr=output, close_fds=True, **detached)
    PID_FILE.write_text(str(process.pid))
    limit = time.monotonic() + 120
    while not (running := health()):
        if process.poll() is not None or time.monotonic() > limit:
            output.close()
            raise Problem(f"The application did not start. The last lines of {LOGS / 'server-start.log'}:\n{tail(LOGS / 'server-start.log')}")
        time.sleep(0.4)
    output.close()
    app("started")
    say(f"\n{APP_NAME} {running['version']} is running at {ADDRESS}")
    say("You can close this window. Use stop.bat to stop the application.")
    if browser:
        webbrowser.open(ADDRESS)


def stop_server() -> bool:
    if not health() and not server_pid():
        PID_FILE.unlink(missing_ok=True)
        return False
    token = TOKEN_FILE.read_text(encoding="utf-8").strip() if TOKEN_FILE.exists() else ""
    asked = request("POST", "/api/internal/stop", {"X-Stop-Token": token, "Content-Length": "0"})
    limit = time.monotonic() + (25 if asked else 3)
    while time.monotonic() < limit and (server_pid() or port_in_use()):
        time.sleep(0.3)
    pid = server_pid()
    if pid:  # it does not react any more; saved data is safe because every change is a database transaction
        if WINDOWS:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, **HIDDEN)
        else:
            os.kill(pid, signal.SIGKILL)
        time.sleep(1)
    if health():
        raise Problem("The application could not be stopped. It may have been started from another folder.")
    PID_FILE.unlink(missing_ok=True)
    return True


def stop() -> None:
    stopped = stop_server()
    stop_database()
    say(f"{APP_NAME} was stopped. All your data is saved." if stopped else f"{APP_NAME} is not running.")


def status() -> None:
    running = health()
    say(f"Application: {'running at ' + ADDRESS + ', version ' + running['version'] if running else 'stopped'}")
    say(f"Database:    {'managed outside this folder' if external_database() else 'running' if database_running() else 'stopped'}")
    say(f"Data folder: {DATA}")


class database_for_a_moment:
    """Runs the database for one command and stops it afterwards if it was not running before."""

    def __enter__(self) -> None:
        for folder in (DATA, RUN, LOGS):
            folder.mkdir(parents=True, exist_ok=True)
        ensure_environment()
        self.started = start_database()

    def __exit__(self, *_: object) -> None:
        if self.started:
            stop_database()


def backup() -> None:
    if not external_database() and not (PGDATA / "PG_VERSION").exists():
        raise Problem("There is no data to back up yet. Start the application first.")
    with database_for_a_moment():
        if app("backup"):
            raise Problem("The backup was not created.")


def choose_backup() -> str:
    listed = subprocess.run([str(python()), "-m", "app.cli", "list-backups"], cwd=ROOT / "backend", env=app_env(), capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.splitlines()
    if not listed:
        raise Problem(f"No backups were found in {DATA / 'backups'}.\nYou can also drag a backup file onto restore.bat.")
    say("Available backups, newest first:\n")
    for number, line in enumerate(listed, 1):
        name, _, details = line.partition("|")
        say(f"  {number:>2}  {name}  ({details})")
    choice = ask("\nNumber of the backup to restore (Enter to cancel): ")
    if not choice.isdigit() or not 1 <= int(choice) <= len(listed):
        raise Problem("Nothing was changed.")
    return listed[int(choice) - 1].partition("|")[0]


def restore(source: str | None) -> None:
    if source and not Path(source).is_file() and not (DATA / "backups" / source).is_file():
        raise Problem(f"The file {source} was not found.")
    with database_for_a_moment():
        chosen = str(Path(source).resolve()) if source and Path(source).is_file() else source or choose_backup()
        say(f"\nAll current data will be replaced by: {Path(chosen).name}\nA safety backup of the current data is made first.")
        if ask("Type RESTORE to continue: ") != "RESTORE":
            raise Problem("Nothing was changed.")
        was_running = stop_server()
        if app("restore", chosen):
            if was_running:
                start(browser=False)
            raise Problem("The backup was not restored. Your current data was not changed.")
        if was_running:
            self_managed = start_database()  # already running; kept for the application
            assert not self_managed
            start(browser=False)


def reset_password() -> None:
    with database_for_a_moment():
        if app("reset-password"):
            raise Problem("The password was not changed.")


def install_transcription() -> None:
    ensure_environment()
    say("Installing offline speech recognition (faster-whisper, about 300 MB) ...")
    if subprocess.run([str(python()), "-m", "pip", "install", "--disable-pip-version-check", "--only-binary", ":all:", "-r", str(ROOT / "backend" / "requirements-transcription.txt")]).returncode:
        raise Problem("Offline speech recognition could not be installed.")
    say("\nDone. Run restart.bat, then choose “On this computer (Whisper)” under Settings > Audio and transcription. The speech model (about 480 MB) is downloaded at the first use.")


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")  # type: ignore[union-attr]
    command, *rest = sys.argv[1:] or ["status"]
    options = [r for r in rest if r.startswith("--")]
    files = [r for r in rest if not r.startswith("--")]
    actions = {"start": lambda: start("--no-browser" not in options), "stop": stop, "restart": lambda: (stop_server(), start("--no-browser" not in options)), "status": status, "backup": backup,
               "restore": lambda: restore(files[0] if files else None), "reset-password": reset_password, "install-transcription": install_transcription}
    if command not in actions:
        raise Problem(f"Unknown command. Use one of: {', '.join(actions)}")
    if WINDOWS:
        ctypes.windll.kernel32.SetConsoleTitleW(APP_NAME)
    held = lock() if command != "status" else None
    try:
        actions[command]()
    finally:
        if held:
            held.close()


if __name__ == "__main__":
    try:
        main()
    except Problem as problem:
        print(f"\nERROR: {problem}" if str(problem) != "Nothing was changed." else "\nNothing was changed.", flush=True)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nCancelled.")
        sys.exit(1)

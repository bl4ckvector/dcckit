"""
Juicer Standalone Background Worker
Executes queued Nuke renders continuously.
Designed to be completely decoupled from Nuke UI so it survives lock screens.
"""
import os
import sys
import time
import subprocess
import sqlite3
import threading
import configparser
import logging

# Ensure logging doesn't block
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger("JuicerWorker")

CACHE_DIR = os.path.join(os.path.expanduser("~"), ".nuke")
DB_PATH = os.path.join(CACHE_DIR, "juicer_jobs.db")
SETTINGS_PATH = os.path.join(CACHE_DIR, "juicer_settings.ini")
LOCK_FILE = os.path.join(CACHE_DIR, "juicer_worker.lock")

# Windows single-instance lock
try:
    import ctypes
except ImportError:
    msvcrt = None


class SingleInstance:
    """Ensures only one instance of the worker runs using a Windows Mutex."""
    def __init__(self, lock_path):
        name = lock_path.replace('\\', '_').replace('/', '_').replace(':', '_')
        self.mutex_name = f"Global\\{name}"
        self.mutex = None

    def acquire(self):
        if sys.platform != 'win32':
            return True
            
        try:
            kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
            self.mutex = kernel32.CreateMutexW(None, False, self.mutex_name)
            err = ctypes.get_last_error()
            
            if not self.mutex:
                return False
                
            if err == 183: # ERROR_ALREADY_EXISTS
                kernel32.CloseHandle(self.mutex)
                self.mutex = None
                return False
                
            return True
        except Exception:
            return False

    def release(self):
        if self.lock_file and msvcrt:
            try:
                msvcrt.locking(self.lock_file.fileno(), msvcrt.LK_UNLCK, 1)
                self.lock_file.close()
            except Exception:
                pass


def get_max_concurrent():
    """Read max concurrent processes from Juicer settings."""
    try:
        config = configparser.ConfigParser()
        config.read(SETTINGS_PATH)
        if 'General' in config and 'max_concurrent_processes' in config['General']:
            return int(config['General']['max_concurrent_processes'])
        # QSettings default might not be in [General], try root or default
        for section in config.sections():
            if 'max_concurrent_processes' in config[section]:
                return int(config[section]['max_concurrent_processes'])
        
        # Fallback manual read
        with open(SETTINGS_PATH, 'r') as f:
            for line in f:
                if 'max_concurrent_processes' in line:
                    return int(line.split('=')[1].strip())
    except Exception:
        pass
    return 4


class WorkerApp:
    def __init__(self):
        self.active_processes = {}  # node_name -> {process, thread, data}
        self.running = True
        self.conn = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.row_factory = sqlite3.Row

    def update_job(self, node_name, **kwargs):
        if not kwargs:
            return
        fields = ", ".join([f"{k} = ?" for k in kwargs.keys()])
        values = list(kwargs.values()) + [time.time(), node_name]
        try:
            with self.conn:
                self.conn.execute(
                    f"UPDATE jobs SET {fields}, last_heartbeat = ? WHERE node_name = ?", 
                    values
                )
        except Exception as e:
            logger.error(f"DB Update error: {e}")

    def append_log(self, node_name, log_text):
        try:
            with self.conn:
                self.conn.execute('''
                    INSERT INTO job_logs (node_name, log_text)
                    VALUES (?, ?)
                    ON CONFLICT(node_name) DO UPDATE SET
                    log_text = log_text || ?
                ''', (node_name, log_text, log_text))
        except Exception:
            pass

    def run_process_thread(self, node_name, cmd, env, first, last, total):
        logger.info(f"Starting subprocess for {node_name}")
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                shell=False,
                env=env,
                text=True,
                encoding='utf-8',
                errors='replace',
                bufsize=1
            )
            
            self.update_job(node_name, pid=proc.pid, status="Running")
            start_time = time.time()
            log_batch = []
            last_log_time = time.time()
            
            for line in iter(proc.stdout.readline, ''):
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                
                log_batch.append(line)
                now = time.time()
                if now - last_log_time > 0.5 or len(log_batch) >= 10:
                    self.append_log(node_name, "\n".join(log_batch) + "\n")
                    log_batch = []
                    last_log_time = now
                
                # Parse progress
                if line.startswith("Frame"):
                    try:
                        v = int(line.split(" ")[1])
                        perc = int(((v - first) + 1) / total * 100)
                        elapsed = time.time() - start_time
                        rem = (100 * elapsed / perc) - elapsed if perc > 0 else 0
                        rem_str = f"{int(rem//60)}m {int(rem%60)}s"
                        
                        self.update_job(node_name, progress=perc, frame_now=str(v), remaining_time=rem_str)
                    except Exception:
                        pass
                        
            proc.wait()
            
            if log_batch:
                self.append_log(node_name, "\n".join(log_batch) + "\n")
                
            is_success = (proc.returncode in [0, 3221226356, -1073740940])
            if is_success:
                self.update_job(node_name, status="Done", progress=100)
            else:
                self.update_job(node_name, status="Failed")
                
        except Exception as e:
            logger.error(f"Process thread error for {node_name}: {e}")
            self.update_job(node_name, status="Failed")
        finally:
            if node_name in self.active_processes:
                del self.active_processes[node_name]

    def main_loop(self):
        idle_start = time.time()
        
        while self.running:
            try:
                max_concurrent = get_max_concurrent()
                
                # Check current DB queue
                cur = self.conn.cursor()
                cur.execute("SELECT * FROM jobs WHERE status = 'Queued' AND parent_name IS NOT NULL ORDER BY created_at ASC")
                queued_jobs = [dict(r) for r in cur.fetchall()]
                
                # Cleanup DB states for jobs that we are no longer running but claim to be running
                # (e.g. from a previous crashed worker)
                cur.execute("SELECT * FROM jobs WHERE (status = 'Running' OR status LIKE 'Retrying%') AND parent_name IS NOT NULL")
                db_running = [dict(r) for r in cur.fetchall()]
                for j in db_running:
                    if j['node_name'] not in self.active_processes:
                        self.update_job(j['node_name'], status="Queued") # Put back to queue
                        
                # Launch new jobs if we have capacity
                for job in queued_jobs:
                    if len(self.active_processes) >= max_concurrent:
                        break
                        
                    name = job['node_name']
                    if name in self.active_processes:
                        continue
                        
                    # Prepare command
                    exec_node = job['nuke_node']
                    f_range = job['frame_range']
                    nuke_exe = sys.argv[-1] if len(sys.argv) > 1 and sys.argv[-1].lower().endswith('.exe') else sys.executable
                    cmd = [nuke_exe, "-t", "-i", "-X", exec_node]
                    if bool(job.get('continue_on_error', 1)):
                        cmd.append("--cont")
                    cmd.extend([job['script_path'], f_range])
                    
                    try:
                        f_start, f_end = map(int, f_range.split("-"))
                    except Exception:
                        f_start = f_end = int(f_range)
                    total = max(1, (f_end - f_start) + 1)
                    
                    self.active_processes[name] = True # Mark active to prevent re-launch
                    
                    t = threading.Thread(target=self.run_process_thread, args=(name, cmd, os.environ.copy(), f_start, f_end, total))
                    t.daemon = True
                    t.start()
                    
                # Auto-shutdown logic
                if not queued_jobs and not self.active_processes:
                    if time.time() - idle_start > 5: # Exit if idle for 5 seconds
                        logger.info("Queue is empty and no active processes. Worker exiting gracefully.")
                        break
                else:
                    idle_start = time.time()
                    
            except Exception as e:
                logger.error(f"Main loop error: {e}")
                
            time.sleep(2)


if __name__ == "__main__":
    lock = SingleInstance(LOCK_FILE)
    if not lock.acquire():
        logger.info("Another instance of Juicer Worker is already running. Exiting.")
        sys.exit(0)
        
    try:
        app = WorkerApp()
        app.main_loop()
    finally:
        lock.release()

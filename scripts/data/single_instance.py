"""单实例锁工具：防止脚本被重复启动（exec 双实例问题）"""
import os
import sys
import time
from pathlib import Path


def acquire(lock_name: str) -> bool:
    """尝试获取单实例锁。返回 True=获取成功；False=已有实例在跑"""
    lock_dir = Path(os.environ.get("TEMP", "/tmp")) / "cooking_agent_locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock_file = lock_dir / f"{lock_name}.lock"
    pid = os.getpid()
    try:
        if lock_file.exists():
            old_pid = int(lock_file.read_text().strip() or "0")
            # 检查旧进程是否存活
            if old_pid > 0 and _pid_alive(old_pid):
                print(f"[lock] 已有实例运行 (pid={old_pid})，本实例退出")
                return False
            lock_file.unlink(missing_ok=True)
        lock_file.write_text(str(pid))
        return True
    except Exception as e:
        print(f"[lock] 锁异常: {e}")
        return True  # 锁失败不阻塞，宁可双跑


def release(lock_name: str) -> None:
    lock_dir = Path(os.environ.get("TEMP", "/tmp")) / "cooking_agent_locks"
    lock_file = lock_dir / f"{lock_name}.lock"
    try:
        if lock_file.exists() and lock_file.read_text().strip() == str(os.getpid()):
            lock_file.unlink(missing_ok=True)
    except Exception:
        pass


def _pid_alive(pid: int) -> bool:
    try:
        if sys.platform == "win32":
            import ctypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid)
            if not h:
                return False
            ctypes.windll.kernel32.CloseHandle(h)
            return True
        os.kill(pid, 0)
        return True
    except Exception:
        return False

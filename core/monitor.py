try:
    import psutil
except ImportError:
    psutil = None


def computer_activity():
    if psutil is None:
        return {"cpu": "n/a", "memory": "n/a"}
    return {
        "cpu": f"{psutil.cpu_percent(interval=None):.0f}%",
        "memory": f"{psutil.virtual_memory().percent:.0f}%",
    }

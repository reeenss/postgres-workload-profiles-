import subprocess
import re
import pandas as pd
from pathlib import Path

# ==== НАСТРОЙКИ =============================================================

# путь к pgbench
PGBENCH_BIN = "/opt/homebrew/opt/postgresql@15/bin/pgbench"
DB_NAME = "testdb"

# путь к скрипту переключения профилей
PROJECT_DIR = Path(__file__).resolve().parent
SWITCH_SCRIPT = PROJECT_DIR / "scripts" / "switch_profile.sh"

RESULTS_CSV = PROJECT_DIR / "results.csv"

# ОПИСАНИЕ ТЕСТОВ (можешь добавлять/менять)
TESTS = [
    {
        "profile": "oltp",
        "test_type": "OLTP short tx",
        "cmd": [PGBENCH_BIN, "-c", "50", "-j", "10", "-T", "30", DB_NAME],
        "clients": 50,
        "threads": 10,
        "duration_s": 30,
    },
    {
        "profile": "read_optimized",
        "test_type": "Read-only SELECT (-S)",
        "cmd": [PGBENCH_BIN, "-S", "-c", "50", "-j", "10", "-T", "30", DB_NAME],
        "clients": 50,
        "threads": 10,
        "duration_s": 30,
    },
    {
        "profile": "write_heavy",
        "test_type": "Write-heavy (-N)",
        "cmd": [PGBENCH_BIN, "-N", "-c", "50", "-j", "10", "-T", "60", DB_NAME],
        "clients": 50,
        "threads": 10,
        "duration_s": 60,
    },
    {
        "profile": "high_contention",
        "test_type": "High contention (many clients)",
        "cmd": [PGBENCH_BIN, "-c", "100", "-j", "10", "-T", "60", DB_NAME],
        "clients": 100,
        "threads": 10,
        "duration_s": 60,
    },
]

# ==== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ==============================================

# регэкспы для парсинга вывода pgbench
TPS_RE = re.compile(r"tps\s*=\s*([\d\.]+)")
LAT_AVG_RE = re.compile(r"latency average =\s*([\d\.]+)\s*ms")
LAT_STD_RE = re.compile(r"latency stddev =\s*([\d\.]+)\s*ms")


def run_cmd(cmd: list[str]) -> str:
    """
    Запустить внешнюю команду и вернуть stdout.
    Если команда упала - печатаем вывод и кидаем понятную ошибку.
    """
    print(f"\n[RUN] {' '.join(cmd)}")
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    if proc.returncode != 0:
        print("\n[ERROR OUTPUT]")
        print(proc.stdout)
        raise RuntimeError(
            f"Команда завершилась с кодом {proc.returncode}: {' '.join(cmd)}"
        )

    return proc.stdout


def switch_profile(profile: str) -> None:
    """Переключаем профиль и мягко перезагружаем конфиг PostgreSQL."""
    print(f"\n=== Переключаем профиль: {profile} ===")
    # копируем конфиг
    run_cmd(["bash", str(SWITCH_SCRIPT), profile])

    # мягкая перезагрузка конфига
    print("[INFO] Перезагружаем конфиг PostgreSQL (pg_reload_conf())")
    run_cmd([
        "/opt/homebrew/opt/postgresql@15/bin/psql",
        "-d", "postgres",
        "-c", "SELECT pg_reload_conf();"
    ])


def parse_pgbench_output(output: str) -> dict:
    """Достать tps, avg latency и stddev из текста pgbench."""
    tps_match = TPS_RE.search(output)
    lat_avg_match = LAT_AVG_RE.search(output)
    lat_std_match = LAT_STD_RE.search(output)

    return {
        "tps": float(tps_match.group(1)) if tps_match else None,
        "latency_avg_ms": float(lat_avg_match.group(1)) if lat_avg_match else None,
        "latency_stddev_ms": float(lat_std_match.group(1)) if lat_std_match else None,
    }


# ==== ОСНОВНАЯ ЛОГИКА =======================================================


def main():
    rows = []

    for test in TESTS:
        profile = test["profile"]

        # 1. включаем нужный профиль
        switch_profile(profile)

        # 2. запускаем pgbench
        print(f"Запускаем pgbench для профиля {profile}:")
        output = run_cmd(test["cmd"])
        print(output)

        # 3. парсим метрики
        metrics = parse_pgbench_output(output)

        # 4. формируем строку датафрейма
        row = {
            "profile": profile,
            "test": " ".join(test["cmd"]),
            "какой это тест": test["test_type"],
            "TPS": metrics["tps"],
            "LA_ms": metrics["latency_avg_ms"],
            "S_ms": metrics["latency_stddev_ms"],
            # "активность" – можно трактовать как описание нагрузки
            "активность": f"c={test['clients']}, j={test['threads']}, T={test['duration_s']}",
            "clients": test["clients"],
            "threads": test["threads"],
            "duration_s": test["duration_s"],
        }
        rows.append(row)

    # 5. собираем датафрейм
    df = pd.DataFrame(rows)

    print("\n=== Итоговый DataFrame ===")
    print(df)

    # 6. сохраняем в CSV (откроется в Excel/Numbers/Google Sheets)
    df.to_csv(RESULTS_CSV, index=False, encoding="utf-8")
    print(f"\nРезультаты сохранены в {RESULTS_CSV}")


if __name__ == "__main__":
    main()
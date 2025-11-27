
import subprocess
import re
import time  # >>> NEW
import pandas as pd
from pathlib import Path

# ==== НАСТРОЙКИ =============================================================

PGBENCH_BIN = "/opt/homebrew/opt/postgresql@15/bin/pgbench"
PSQL_BIN = "/opt/homebrew/opt/postgresql@15/bin/psql"

DB_NAME = "testdb"  # проверь, чтобы тут было реальное имя БД

PROJECT_DIR = Path(__file__).resolve().parent
SWITCH_SCRIPT = PROJECT_DIR / "scripts" / "switch_profile.sh"

RESULTS_CSV = PROJECT_DIR / "results.csv"

# ОПИСАНИЕ ТЕСТОВ
TESTS = [
    # 1. Базовый OLTP-профиль
    {
        "profile": "oltp",
        "test_type": "OLTP short tx (mixed read/write)",
        "cmd": [PGBENCH_BIN, "-c", "50", "-j", "8", "-T", "300", DB_NAME],
        "clients": 400,
        "threads": 16,
        "duration_s": 120,
    },

    # 2. Read-optimized — чистое чтение
    {
        "profile": "read_optimized",
        "test_type": "Read-only SELECT (-S)",
        "cmd": [PGBENCH_BIN, "-S", "-c", "50", "-j", "8", "-T", "300", DB_NAME],
        "clients": 400,
        "threads": 16,
        "duration_s": 120,
    },

    # 3. Write-heavy — упор на записи
    {
        "profile": "write_heavy",
        "test_type": "Write-heavy (-N)",
        "cmd": [PGBENCH_BIN, "-N", "-c", "50", "-j", "8", "-T", "300", DB_NAME],
        "clients": 400,
        "threads": 16,
        "duration_s": 120,
    },

    # 4. Batch / ETL — тоже записьно-ориентированный сценарий
    {
        "profile": "batch_etl",
        "test_type": "Batch / ETL write (-N, same load)",
        "cmd": [PGBENCH_BIN, "-N", "-c", "50", "-j", "8", "-T", "300", DB_NAME],
        "clients": 400,
        "threads": 16,
        "duration_s": 120,
    },

    # 5. High-concurrency OLTP — тот же сценарий, но другой конфиг PostgreSQL
    {
        "profile": "high-concurrency(oltp)",
        "test_type": "High-concurrency OLTP (same load, другой конфиг)",
        "cmd": [PGBENCH_BIN, "-c", "50", "-j", "8", "-T", "300", DB_NAME],
        "clients": 400,
        "threads": 16,
        "duration_s": 120,
    },

    # 6. Hybrid — смешанный профиль, тот же pgbench-сценарий
    {
        "profile": "hybrid",
        "test_type": "Hybrid OLTP/OLAP (mixed, same load)",
        "cmd": [PGBENCH_BIN, "-c", "50", "-j", "8", "-T", "300", DB_NAME],
        "clients": 400,
        "threads": 16,
        "duration_s": 120,
    },

    # 7. OLAP — те же c/j/T, но read-only, чтобы подчеркнуть аналитический профиль
    {
        "profile": "olap",
        "test_type": "OLAP style, read-only (-S, same load)",
        "cmd": [PGBENCH_BIN, "-S", "-c", "50", "-j", "8", "-T", "300", DB_NAME],
        "clients": 400,
        "threads": 16,
        "duration_s": 120,
    },

    # 8. IoT — поток телеметрии с перевесом в записи
    {
        "profile": "iot",
        "test_type": "IoT workload (write-oriented, -N)",
        "cmd": [PGBENCH_BIN, "-N", "-c", "50", "-j", "8", "-T", "300", DB_NAME],
        "clients": 400,
        "threads": 16,
        "duration_s": 120,
    },
]

# ==== РЕГЭКСПЫ ДЛЯ pgbench ==================================================

TPS_RE = re.compile(r"tps\s*=\s*([\d\.]+)")
LAT_AVG_RE = re.compile(r"latency average =\s*([\d\.]+)\s*ms")
# stddev нам уже не критичен, можно оставить на будущее или удалить
LAT_STD_RE = re.compile(r"latency stddev =\s*([\d\.]+)\s*ms")

# ==== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ==============================================

def run_cmd(cmd: list[str]) -> str:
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
    print(f"\n=== Переключаем профиль: {profile} ===")
    run_cmd(["bash", str(SWITCH_SCRIPT), profile])
    print("[INFO] Перезагружаем конфиг PostgreSQL (pg_reload_conf())")
    run_cmd([
        PSQL_BIN,
        "-d", "postgres",
        "-c", "SELECT pg_reload_conf();"
    ])


def parse_pgbench_output(output: str) -> dict:
    tps_match = TPS_RE.search(output)
    lat_avg_match = LAT_AVG_RE.search(output)
    lat_std_match = LAT_STD_RE.search(output)

    return {
        "tps": float(tps_match.group(1)) if tps_match else None,
        "latency_avg_ms": float(lat_avg_match.group(1)) if lat_avg_match else None,
        "latency_stddev_ms": float(lat_std_match.group(1)) if lat_std_match else None,
    }

# ==== НОВЫЕ ФУНКЦИИ ДЛЯ THROUGHPUT ==========================================
# Мы будем мерить throughput через pg_stat_database: blks_read + blks_hit

def get_db_stats(db_name: str) -> dict:
    """
    Считать базовую статистику по БД из pg_stat_database:
    blks_read, blks_hit, xact_commit, xact_rollback.
    """
    sql = (
        "SELECT blks_read, blks_hit, xact_commit, xact_rollback "
        "FROM pg_stat_database WHERE datname = %s;"
    )
    # используем -tAX для "голого" вывода без заголовков/форматирования
    output = run_cmd([
        PSQL_BIN,
        "-d", "postgres",
        "-tAX",
        "-c", sql % f"'{db_name}'",
    ])

    # ожидаем одну строку вида: blks_read|blks_hit|xact_commit|xact_rollback
    line = output.strip().splitlines()[0]
    parts = line.split('|')
    blks_read = int(parts[0])
    blks_hit = int(parts[1])
    xact_commit = int(parts[2])
    xact_rollback = int(parts[3])

    return {
        "blks_read": blks_read,
        "blks_hit": blks_hit,
        "xact_commit": xact_commit,
        "xact_rollback": xact_rollback,
    }


def get_block_size() -> int:
    """Узнать размер блока PostgreSQL (обычно 8192 байта)."""
    output = run_cmd([
        PSQL_BIN,
        "-d", "postgres",
        "-tAX",
        "-c", "SHOW block_size;"
    ])
    return int(output.strip())


# ==== ОСНОВНАЯ ЛОГИКА =======================================================

def main():
    rows = []

    block_size = get_block_size()
    print(f"[INFO] block_size = {block_size} bytes")

    for test in TESTS:
        profile = test["profile"]

        # 1. включаем нужный профиль
        switch_profile(profile)

        # 2. снимаем статистику ДО теста
        stats_before = get_db_stats(DB_NAME)

        # 3. запускаем pgbench и измеряем реальное время
        print(f"Запускаем pgbench для профиля {profile}:")
        start_ts = time.time()
        output = run_cmd(test["cmd"])
        end_ts = time.time()
        elapsed = end_ts - start_ts

        print(output)
        print(f"[INFO] Фактическая длительность теста: {elapsed:.2f} s")

        # 4. статистика ПОСЛЕ теста
        stats_after = get_db_stats(DB_NAME)

        # 5. парсим метрики pgbench (TPS + avg latency)
        metrics = parse_pgbench_output(output)

        # 6. считаем throughput
        delta_blks_read = stats_after["blks_read"] - stats_before["blks_read"]
        delta_blks_hit = stats_after["blks_hit"] - stats_before["blks_hit"]
        delta_xact = (
            stats_after["xact_commit"] + stats_after["xact_rollback"]
            - stats_before["xact_commit"] - stats_before["xact_rollback"]
        )

        total_blocks = delta_blks_read + delta_blks_hit
        throughput_blocks_per_sec = total_blocks / elapsed if elapsed > 0 else None
        throughput_mb_per_sec = (
            throughput_blocks_per_sec * block_size / (1024 * 1024)
            if throughput_blocks_per_sec is not None else None
        )

        # 7. формируем строку датафрейма
        row = {
            "profile": profile,
            "test": " ".join(test["cmd"]),
            "какой это тест": test["test_type"],

            # основные три метрики:
            "TPS": metrics["tps"],
            "LA_ms": metrics["latency_avg_ms"],
            "throughput_mb_s": throughput_mb_per_sec,

            # дополнительные (можешь тоже сохранить):
            "S_ms": metrics["latency_stddev_ms"],      # почти всегда None, ок
            "throughput_blocks_s": throughput_blocks_per_sec,
            "xact_delta": delta_xact,

            "активность": f"c={test['clients']}, j={test['threads']}, T={test['duration_s']}",
            "clients": test["clients"],
            "threads": test["threads"],
            "duration_s": test["duration_s"],
            "elapsed_s": elapsed,
        }
        rows.append(row)

    # 8. собираем датафрейм
    df = pd.DataFrame(rows)

    print("\n=== Итоговый DataFrame ===")
    print(df)

    # 9. сохраняем в CSV
    df.to_csv(RESULTS_CSV, index=False, encoding="utf-8")
    print(f"\nРезультаты сохранены в {RESULTS_CSV}")


if __name__ == "__main__":
    main()
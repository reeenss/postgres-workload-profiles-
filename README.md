# PostgreSQL workload profiles (OLTP / OLAP / Hybrid / Batch / etc.)

Проект показывает, как разные наборы настроек PostgreSQL  
(OLTP, OLAP, Write-heavy, High-contention и т.д.) влияют на поведение базы под нагрузкой.

Все профили настроек хранятся в проекте (в git), а при переключении
нужный профиль копируется в data-директорию PostgreSQL и подхватывается через `include`.

---

## Структура проекта

```text
PythonProject/
├─ pg_profiles/          # исходные конфиги профилей (лежат в репозитории)
│  ├─ oltp.conf
│  ├─ olap.conf
│  ├─ write_heavy.conf
│  ├─ high_contention.conf
│  ├─ hybrid.conf
│  ├─ batch_etl.conf
│  ├─ read_optimized.conf
│  ├─ mixed_api.conf
│  └─ active_profile.conf  # вспомогательный, PostgreSQL его не читает
├─ scripts/
│  └─ switch_profile.sh    # скрипт переключения профилей
├─ main.py                 # (опционально) код приложения / тесты
└─ README.md
```

Как переключить профль

```text
cd ~/PycharmProjects/PythonProject

# Включить OLTP-профиль
./scripts/switch_profile.sh oltp

# Включить OLAP-профиль
./scripts/switch_profile.sh olap

# Включить профиль "Read-Optimized"
./scripts/switch_profile.sh read_optimized

# Другие варианты:
# ./scripts/switch_profile.sh write_heavy
# ./scripts/switch_profile.sh high_contention
# ./scripts/switch_profile.sh hybrid
# ./scripts/switch_profile.sh batch_etl
# ./scripts/switch_profile.sh mixed_api
```

После каждой команды:
	•	выбранный профиль копируется в
/opt/homebrew/var/postgresql@15/profiles/active_profile.conf;
	•	service postgresql@15 перезапускается через Homebrew;
	•	PostgreSQL начинает работать с новым набором настроек.



"""
跨科室重复用药风险检测 - 数据库模型
定义处方表、ATC映射表、检测结果表的SQLite schema
"""

import sqlite3
from pathlib import Path
from typing import Optional
from config import DB_PATH, DATABASE_TIMEOUT


def get_connection() -> sqlite3.Connection:
    """获取数据库连接"""
    db_path = Path(DB_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=DATABASE_TIMEOUT)
    conn.row_factory = sqlite3.Row
    # 启用外键约束
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_database() -> None:
    """
    初始化数据库schema

    表结构：
    - schema_version: 数据库版本表
    - prescriptions: 处方表
    - atc_mapping: ATC编码映射表
    - detection_results: 检测结果表
    """
    conn = get_connection()
    cursor = conn.cursor()

    # ========== 数据库版本表 ==========
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS schema_version (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            version INTEGER NOT NULL,
            applied_at TEXT DEFAULT (datetime('now', 'localtime')),
            description TEXT
        )
    """)

    # 检查并应用版本迁移
    _apply_migrations(conn, cursor)

    # ========== 处方表 ==========
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS prescriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id TEXT NOT NULL,
            department TEXT NOT NULL,
            doctor TEXT,
            drug_name TEXT NOT NULL,
            drug_code TEXT,
            atc_code TEXT,
            quantity REAL,
            unit TEXT,
            usage TEXT,
            start_date TEXT NOT NULL,
            end_date TEXT,
            prescription_type TEXT,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            UNIQUE(patient_id, department, drug_name, start_date, prescription_type)
        )
    """)

    # 创建索引加速查询
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_prescriptions_patient_id
        ON prescriptions(patient_id)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_prescriptions_atc_code
        ON prescriptions(atc_code)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_prescriptions_start_date
        ON prescriptions(start_date)
    """)

    # ========== ATC映射表 ==========
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS atc_mapping (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            drug_code TEXT UNIQUE,
            drug_name TEXT NOT NULL,
            atc_code TEXT NOT NULL,
            atc_name TEXT,
            category TEXT,
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)

    # 创建索引
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_atc_mapping_atc_code
        ON atc_mapping(atc_code)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_atc_mapping_drug_name
        ON atc_mapping(drug_name)
    """)

    # ========== 检测结果表 ==========
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS detection_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id TEXT NOT NULL,
            drug_name TEXT NOT NULL,
            atc_code TEXT NOT NULL,
            departments TEXT NOT NULL,
            doctor_count INTEGER DEFAULT 0,
            prescription_count INTEGER DEFAULT 0,
            overlap_days INTEGER DEFAULT 0,
            risk_level TEXT NOT NULL,
            detected_at TEXT DEFAULT (datetime('now', 'localtime')),
            notes TEXT
        )
    """)

    # 创建索引
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_detection_results_patient_id
        ON detection_results(patient_id)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_detection_results_risk_level
        ON detection_results(risk_level)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_detection_results_detected_at
        ON detection_results(detected_at)
    """)

    conn.commit()
    conn.close()


def _apply_migrations(conn: sqlite3.Connection, cursor: sqlite3.Cursor) -> None:
    """
    应用数据库版本迁移

    迁移历史：
    - v1: 初始版本（基础表结构）
    """
    # 获取当前版本
    cursor.execute("SELECT MAX(version) FROM schema_version")
    row = cursor.fetchone()
    current_version = row[0] if row and row[0] else 0

    # 定义迁移
    migrations = [
        (1, "初始版本"),
    ]

    # 应用未执行的迁移
    for target_version, description in migrations:
        if current_version < target_version:
            # 执行迁移（目前为初始版本，无需额外操作）
            cursor.execute("""
                INSERT INTO schema_version (version, description)
                VALUES (?, ?)
            """, (target_version, description))
            current_version = target_version
            print(f"数据库迁移到版本 {target_version}: {description}")


def reset_database() -> None:
    """重置数据库（删除所有表并重新创建）"""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("DROP TABLE IF EXISTS detection_results")
    cursor.execute("DROP TABLE IF EXISTS prescriptions")
    cursor.execute("DROP TABLE IF EXISTS atc_mapping")
    cursor.execute("DROP TABLE IF EXISTS schema_version")

    conn.commit()
    conn.close()

    init_database()


def get_table_info(table_name: str) -> list:
    """获取表结构信息"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(f"PRAGMA table_info({table_name})")
    info = cursor.fetchall()
    conn.close()
    return info


def get_row_count(table_name: str) -> int:
    """获取表的行数"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
    count = cursor.fetchone()[0]
    conn.close()
    return count


if __name__ == "__main__":
    print("初始化数据库...")
    init_database()
    print("数据库初始化完成！")

    # 显示各表信息
    for table in ["prescriptions", "atc_mapping", "detection_results"]:
        info = get_table_info(table)
        count = get_row_count(table)
        print(f"\n{table} 表: {len(info)} 列, {count} 行")

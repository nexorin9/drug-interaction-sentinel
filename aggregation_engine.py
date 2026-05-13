"""
跨科室重复用药风险检测 - 时间窗口处方聚合引擎
按患者ID聚合时间窗口内所有处方，按ATC编码分组
"""

import sqlite3
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from collections import defaultdict
from config import DB_PATH, WINDOW_DAYS, ATC_MATCH_LEN, DATABASE_TIMEOUT


def get_connection():
    """获取数据库连接"""
    import sqlite3
    from pathlib import Path
    db_path = Path(DB_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=DATABASE_TIMEOUT)
    conn.row_factory = sqlite3.Row
    return conn


def get_patients_with_prescriptions() -> List[str]:
    """获取所有有处方的患者ID列表"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT patient_id FROM prescriptions")
    patients = [row[0] for row in cursor.fetchall()]
    conn.close()
    return patients


def get_prescriptions_by_patient(
    patient_id: str,
    days: int = None
) -> List[sqlite3.Row]:
    """
    获取指定患者在时间窗口内的所有处方

    Args:
        patient_id: 患者ID
        days: 时间窗口天数，默认使用WINDOW_DAYS配置

    Returns:
        处方记录列表
    """
    if days is None:
        days = WINDOW_DAYS

    conn = get_connection()
    cursor = conn.cursor()

    # 计算时间窗口起始日期
    cursor.execute("SELECT MAX(start_date) FROM prescriptions WHERE patient_id = ?", (patient_id,))
    max_date_str = cursor.fetchone()[0]
    if not max_date_str:
        conn.close()
        return []

    try:
        max_date = datetime.strptime(max_date_str, "%Y-%m-%d")
    except ValueError:
        max_date = datetime.strptime(max_date_str.split()[0], "%Y-%m-%d")

    start_date = max_date - timedelta(days=days)
    start_date_str = start_date.strftime("%Y-%m-%d")

    # 查询时间窗口内的所有处方
    cursor.execute("""
        SELECT
            id, patient_id, department, doctor, drug_name, drug_code,
            atc_code, quantity, unit, usage, start_date, end_date,
            prescription_type, created_at
        FROM prescriptions
        WHERE patient_id = ? AND start_date >= ?
        ORDER BY start_date
    """, (patient_id, start_date_str))

    prescriptions = cursor.fetchall()
    conn.close()
    return prescriptions


def aggregate_by_atc(prescriptions: List[sqlite3.Row]) -> Dict[str, List[sqlite3.Row]]:
    """
    按ATC编码分组聚合处方

    Args:
        prescriptions: 处方列表

    Returns:
        {atc_code: [prescription_list]} 结构
    """
    result = defaultdict(list)

    for rx in prescriptions:
        atc_code = rx["atc_code"]
        if atc_code:
            # 按配置的匹配位数截取ATC编码
            atc_prefix = atc_code[:ATC_MATCH_LEN]
        else:
            # 如果没有ATC编码，使用药品名作为fallback
            atc_prefix = f"UNK:{rx['drug_name']}"

        result[atc_prefix].append(rx)

    return dict(result)


def aggregate_by_patient_timewindow(
    patient_id: str,
    days: int = None
) -> Dict[str, List[sqlite3.Row]]:
    """
    按患者ID聚合时间窗口内的处方，按ATC编码分组

    Args:
        patient_id: 患者ID
        days: 时间窗口天数，默认使用WINDOW_DAYS配置

    Returns:
        {atc_code: [prescription_list]} 结构
    """
    prescriptions = get_prescriptions_by_patient(patient_id, days)
    return aggregate_by_atc(prescriptions)


def get_cross_department_duplicates(
    patient_id: str,
    days: int = None
) -> List[Dict]:
    """
    检测跨科室重复用药（ATC编码相同但涉及≥2个不同科室）

    Args:
        patient_id: 患者ID
        days: 时间窗口天数

    Returns:
        跨科室重复记录列表，每条包含atc_code、departments、prescriptions
    """
    atc_groups = aggregate_by_patient_timewindow(patient_id, days)
    duplicates = []

    for atc_code, rx_list in atc_groups.items():
        departments = set(rx["department"] for rx in rx_list)

        if len(departments) >= 2:
            duplicates.append({
                "atc_code": atc_code,
                "departments": list(departments),
                "prescriptions": [dict(rx) for rx in rx_list]
            })

    return duplicates


def calculate_overlap_days(prescriptions: List[Dict]) -> int:
    """
    计算处方重叠天数

    Args:
        prescriptions: 处方列表

    Returns:
        重叠天数
    """
    if len(prescriptions) < 2:
        return 0

    # 提取所有日期范围
    date_ranges = []
    for rx in prescriptions:
        try:
            start = datetime.strptime(rx["start_date"].split()[0], "%Y-%m-%d")
            end_str = rx.get("end_date")
            if end_str:
                end = datetime.strptime(end_str.split()[0], "%Y-%m-%d")
            else:
                end = start
            date_ranges.append((start, end))
        except ValueError:
            continue

    if not date_ranges:
        return 0

    # 计算重叠天数（简化算法：取最大起始日期到最小结束日期）
    max_start = max(r[0] for r in date_ranges)
    min_end = min(r[1] for r in date_ranges)

    if min_end >= max_start:
        overlap = (min_end - max_start).days + 1
        return max(0, overlap)

    return 0


def get_patient_timeline_summary(patient_id: str, days: int = None) -> Dict:
    """
    获取患者处方时间线摘要

    Args:
        patient_id: 患者ID
        days: 时间窗口天数

    Returns:
        摘要字典
    """
    prescriptions = get_prescriptions_by_patient(patient_id, days)
    atc_groups = aggregate_by_atc(prescriptions)

    summary = {
        "patient_id": patient_id,
        "total_prescriptions": len(prescriptions),
        "total_atc_codes": len(atc_groups),
        "cross_department_count": 0,
        "atc_groups": {}
    }

    for atc_code, rx_list in atc_groups.items():
        departments = set(rx["department"] for rx in rx_list)
        if len(departments) >= 2:
            summary["cross_department_count"] += 1

        summary["atc_groups"][atc_code] = {
            "department_count": len(departments),
            "prescription_count": len(rx_list),
            "departments": list(departments),
            "drug_names": list(set(rx["drug_name"] for rx in rx_list))
        }

    return summary


if __name__ == "__main__":
    print("测试时间窗口聚合引擎...")
    print(f"时间窗口: {WINDOW_DAYS} 天")
    print(f"ATC匹配位数: {ATC_MATCH_LEN}")

    patients = get_patients_with_prescriptions()
    print(f"数据库中共有 {len(patients)} 个患者")

    if patients:
        # 测试第一个患者
        test_patient = patients[0]
        print(f"\n测试患者: {test_patient}")

        summary = get_patient_timeline_summary(test_patient)
        print(f"总处方数: {summary['total_prescriptions']}")
        print(f"ATC分组数: {summary['total_atc_codes']}")
        print(f"跨科室重复数: {summary['cross_department_count']}")

        duplicates = get_cross_department_duplicates(test_patient)
        print(f"\n跨科室重复用药组数: {len(duplicates)}")
        for dup in duplicates[:3]:
            print(f"  ATC: {dup['atc_code']}, 科室: {dup['departments']}, 处方数: {len(dup['prescriptions'])}")
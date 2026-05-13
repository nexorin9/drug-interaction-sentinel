"""
跨科室重复用药风险检测 - 重复用药检测规则引擎
遍历所有患者的时间窗口聚合结果，检测ATC编码相同但涉及>=2个不同科室的组合
标记为风险处方，计算风险等级，写入detection_results表
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional

from config import (
    DB_PATH, WINDOW_DAYS, ATC_MATCH_LEN,
    RISK_OVERLAP_MILD, RISK_OVERLAP_MODERATE, RISK_OVERLAP_SEVERE,
    DEPARTMENT_COUNT_THRESHOLD, DATA_DIR, LOGS_DIR
)
from db_models import get_connection
from aggregation_engine import (
    get_patients_with_prescriptions,
    get_cross_department_duplicates,
    calculate_overlap_days
)

# 配置日志
LOGS_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(LOGS_DIR / "detection.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def calculate_risk_level(
    overlap_days: int,
    department_count: int,
    prescription_count: int
) -> str:
    """
    计算风险等级

    规则（可配置）：
    - 重度：重叠天数 > 7天 且 涉及科室数 >= 2
    - 中度：重叠天数 > 5天 且 涉及科室数 >= 2
    - 轻度：重叠天数 > 3天 且 涉及科室数 >= 2

    Args:
        overlap_days: 重叠天数
        department_count: 涉及科室数
        prescription_count: 处方总数

    Returns:
        风险等级: "severe", "moderate", "mild"
    """
    if department_count < DEPARTMENT_COUNT_THRESHOLD:
        return "none"

    if overlap_days > RISK_OVERLAP_SEVERE:
        return "severe"
    elif overlap_days > RISK_OVERLAP_MODERATE:
        return "moderate"
    elif overlap_days > RISK_OVERLAP_MILD:
        return "mild"
    else:
        return "none"


def detect_cross_department_duplicates_for_patient(
    patient_id: str,
    days: int = None
) -> List[Dict]:
    """
    检测单个患者的跨科室重复用药

    Args:
        patient_id: 患者ID
        days: 时间窗口天数，默认使用WINDOW_DAYS配置

    Returns:
        检测结果列表
    """
    if days is None:
        days = WINDOW_DAYS

    results = []
    duplicates = get_cross_department_duplicates(patient_id, days)

    for dup in duplicates:
        atc_code = dup["atc_code"]
        prescriptions = dup["prescriptions"]
        departments = dup["departments"]

        # 计算重叠天数
        overlap_days = calculate_overlap_days(prescriptions)

        # 计算风险等级
        risk_level = calculate_risk_level(
            overlap_days=overlap_days,
            department_count=len(departments),
            prescription_count=len(prescriptions)
        )

        # 获取涉及的医生数
        doctors = set(rx.get("doctor", "") for rx in prescriptions if rx.get("doctor"))
        doctor_count = len(doctors)

        # 获取药品名（取第一个处方的药品名）
        drug_name = prescriptions[0].get("drug_name", "unknown") if prescriptions else "unknown"

        # 跳过无风险记录
        if risk_level == "none":
            continue

        results.append({
            "patient_id": patient_id,
            "drug_name": drug_name,
            "atc_code": atc_code,
            "departments": departments,
            "doctor_count": doctor_count,
            "prescription_count": len(prescriptions),
            "overlap_days": overlap_days,
            "risk_level": risk_level,
        })

    return results


def save_detection_results(results: List[Dict]) -> int:
    """
    将检测结果写入数据库

    Args:
        results: 检测结果列表

    Returns:
        写入的记录数
    """
    if not results:
        return 0

    conn = get_connection()
    cursor = conn.cursor()
    saved_count = 0

    try:
        for result in results:
            # 检查是否已存在相同记录（同一患者+同一ATC+同一天）
            cursor.execute("""
                SELECT id FROM detection_results
                WHERE patient_id = ?
                  AND atc_code = ?
                  AND DATE(detected_at) = DATE('now', 'localtime')
            """, (result["patient_id"], result["atc_code"]))

            existing = cursor.fetchone()
            if existing:
                # 更新已有记录
                cursor.execute("""
                    UPDATE detection_results
                    SET departments = ?,
                        doctor_count = ?,
                        prescription_count = ?,
                        overlap_days = ?,
                        risk_level = ?,
                        notes = ?
                    WHERE id = ?
                """, (
                    ",".join(result["departments"]),
                    result["doctor_count"],
                    result["prescription_count"],
                    result["overlap_days"],
                    result["risk_level"],
                    f"自动更新于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                    existing[0]
                ))
            else:
                # 插入新记录
                cursor.execute("""
                    INSERT INTO detection_results
                    (patient_id, drug_name, atc_code, departments,
                     doctor_count, prescription_count, overlap_days, risk_level)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    result["patient_id"],
                    result["drug_name"],
                    result["atc_code"],
                    ",".join(result["departments"]),
                    result["doctor_count"],
                    result["prescription_count"],
                    result["overlap_days"],
                    result["risk_level"]
                ))
            saved_count += 1

        conn.commit()
        logger.info(f"保存了 {saved_count} 条检测结果")

    except Exception as e:
        logger.error(f"保存检测结果失败: {e}")
        conn.rollback()
        raise
    finally:
        conn.close()

    return saved_count


def detect_all(dry_run: bool = False) -> Dict:
    """
    检测所有患者的跨科室重复用药

    Args:
        dry_run: 是否只统计不写入

    Returns:
        检测统计结果
    """
    logger.info("开始跨科室重复用药检测...")
    start_time = datetime.now()

    stats = {
        "total_patients": 0,
        "patients_with_risks": 0,
        "total_risks": 0,
        "by_level": {"severe": 0, "moderate": 0, "mild": 0},
        "by_department_count": {},
        "duration_seconds": 0,
        "dry_run": dry_run
    }

    all_results = []
    patients = get_patients_with_prescriptions()
    stats["total_patients"] = len(patients)

    logger.info(f"共有 {len(patients)} 个患者需要检测")

    for patient_id in patients:
        try:
            results = detect_cross_department_duplicates_for_patient(patient_id)

            if results:
                stats["patients_with_risks"] += 1
                all_results.extend(results)

                for result in results:
                    level = result["risk_level"]
                    if level in stats["by_level"]:
                        stats["by_level"][level] += 1

                    dept_count = len(result["departments"])
                    stats["by_department_count"][dept_count] = \
                        stats["by_department_count"].get(dept_count, 0) + 1

        except Exception as e:
            logger.error(f"检测患者 {patient_id} 时出错: {e}")
            continue

    stats["total_risks"] = len(all_results)

    if not dry_run and all_results:
        saved = save_detection_results(all_results)
        logger.info(f"实际保存了 {saved} 条记录")
    else:
        logger.info("dry_run模式，只统计不保存")

    end_time = datetime.now()
    stats["duration_seconds"] = (end_time - start_time).total_seconds()

    logger.info(f"检测完成！耗时 {stats['duration_seconds']:.2f} 秒")
    logger.info(f"统计: {stats}")

    return stats


def get_detection_results(
    risk_level: Optional[str] = None,
    patient_id: Optional[str] = None,
    limit: int = 100
) -> List[Dict]:
    """
    获取检测结果

    Args:
        risk_level: 按风险等级筛选
        patient_id: 按患者ID筛选
        limit: 返回条数限制

    Returns:
        检测结果列表
    """
    conn = get_connection()
    cursor = conn.cursor()

    query = "SELECT * FROM detection_results WHERE 1=1"
    params = []

    if risk_level:
        query += " AND risk_level = ?"
        params.append(risk_level)

    if patient_id:
        query += " AND patient_id = ?"
        params.append(patient_id)

    query += " ORDER BY detected_at DESC LIMIT ?"
    params.append(limit)

    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()

    results = []
    for row in rows:
        results.append({
            "id": row["id"],
            "patient_id": row["patient_id"],
            "drug_name": row["drug_name"],
            "atc_code": row["atc_code"],
            "departments": row["departments"].split(",") if row["departments"] else [],
            "doctor_count": row["doctor_count"],
            "prescription_count": row["prescription_count"],
            "overlap_days": row["overlap_days"],
            "risk_level": row["risk_level"],
            "detected_at": row["detected_at"],
            "notes": row["notes"]
        })

    return results


def clear_detection_results() -> int:
    """清空检测结果表"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM detection_results")
    count = cursor.rowcount
    conn.commit()
    conn.close()
    logger.info(f"清空了 {count} 条检测结果")
    return count


if __name__ == "__main__":
    print("跨科室重复用药检测引擎测试")
    print(f"时间窗口: {WINDOW_DAYS} 天")
    print(f"ATC匹配位数: {ATC_MATCH_LEN}")
    print(f"风险阈值: 轻度>{RISK_OVERLAP_MILD}天, 中度>{RISK_OVERLAP_MODERATE}天, 重度>{RISK_OVERLAP_SEVERE}天")

    stats = detect_all(dry_run=False)
    print(f"\n检测结果统计:")
    print(f"  总患者数: {stats['total_patients']}")
    print(f"  有风险患者数: {stats['patients_with_risks']}")
    print(f"  总风险数: {stats['total_risks']}")
    print(f"  按等级: {stats['by_level']}")
    print(f"  耗时: {stats['duration_seconds']:.2f}秒")

    # 显示最新的检测结果
    results = get_detection_results(limit=10)
    print(f"\n最新检测结果 ({len(results)} 条):")
    for r in results:
        print(f"  [{r['risk_level']}] {r['patient_id']} - {r['drug_name']} ({r['atc_code']})")
        print(f"      科室: {r['departments']}, 重叠: {r['overlap_days']}天")
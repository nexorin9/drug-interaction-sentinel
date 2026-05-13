"""
跨科室重复用药风险检测 - 数据统计分析模块
提供高风险患者TOP10、科室分布、药品频次、月度趋势等统计功能
"""

import sqlite3
from typing import List, Dict, Any
from collections import defaultdict
from config import DB_PATH, DATABASE_TIMEOUT


def get_connection() -> sqlite3.Connection:
    """获取数据库连接"""
    conn = sqlite3.connect(DB_PATH, timeout=DATABASE_TIMEOUT)
    conn.row_factory = sqlite3.Row
    return conn


# 风险等级中英文映射
RISK_LEVEL_CN = {
    "severe": "重度",
    "moderate": "中度",
    "mild": "轻度"
}


def get_top_risk_patients(limit: int = 10) -> List[Dict[str, Any]]:
    """
    获取高风险患者TOP10

    返回：[{patient_id, risk_count, severity_breakdown, top_drugs}]
    severity_breakdown: {"重度": count, "中度": count, "轻度": count}
    """
    conn = get_connection()
    cursor = conn.cursor()

    # 获取各风险等级数量
    cursor.execute("""
        SELECT
            patient_id,
            COUNT(*) as risk_count,
            SUM(CASE WHEN risk_level = 'severe' THEN 1 ELSE 0 END) as severe_count,
            SUM(CASE WHEN risk_level = 'moderate' THEN 1 ELSE 0 END) as moderate_count,
            SUM(CASE WHEN risk_level = 'mild' THEN 1 ELSE 0 END) as mild_count
        FROM detection_results
        GROUP BY patient_id
        ORDER BY severe_count DESC, moderate_count DESC, risk_count DESC
        LIMIT ?
    """, (limit,))

    rows = cursor.fetchall()
    conn.close()

    results = []
    for row in rows:
        # 获取该患者涉及的主要药品
        conn2 = get_connection()
        cursor2 = conn2.cursor()
        cursor2.execute("""
            SELECT drug_name, atc_code, risk_level
            FROM detection_results
            WHERE patient_id = ?
            ORDER BY
                CASE risk_level WHEN 'severe' THEN 1 WHEN 'moderate' THEN 2 ELSE 3 END,
                detected_at DESC
            LIMIT 5
        """, (row["patient_id"],))
        drugs = [{"drug_name": r["drug_name"], "atc_code": r["atc_code"], "risk_level": r["risk_level"]} for r in cursor2.fetchall()]
        conn2.close()

        results.append({
            "patient_id": row["patient_id"],
            "risk_count": row["risk_count"],
            "severity_breakdown": {
                "重度": row["severe_count"],
                "中度": row["moderate_count"],
                "轻度": row["mild_count"]
            },
            "top_drugs": drugs
        })

    return results


def get_department_distribution() -> Dict[str, int]:
    """
    获取涉及科室数分布

    返回：{科室名: 出现次数}
    按出现次数降序排列
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT departments
        FROM detection_results
    """)

    dept_counts: Dict[str, int] = defaultdict(int)
    for row in cursor.fetchall():
        # departments 字段格式：科室1,科室2,科室3（逗号分隔）
        depts = row["departments"].split(",")
        for dept in depts:
            dept = dept.strip()
            if dept:
                dept_counts[dept] += 1

    conn.close()

    # 按出现次数降序排列
    sorted_depts = dict(sorted(dept_counts.items(), key=lambda x: x[1], reverse=True))
    return sorted_depts


def get_drug_frequency(limit: int = 20) -> List[Dict[str, Any]]:
    """
    获取重复药品频次TOP20

    返回：[{atc_code, drug_name, count, avg_overlap_days}]
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            atc_code,
            drug_name,
            COUNT(*) as count,
            AVG(overlap_days) as avg_overlap_days,
            SUM(CASE WHEN risk_level = 'severe' THEN 1 ELSE 0 END) as severe_count,
            SUM(CASE WHEN risk_level = 'moderate' THEN 1 ELSE 0 END) as moderate_count,
            SUM(CASE WHEN risk_level = 'mild' THEN 1 ELSE 0 END) as mild_count
        FROM detection_results
        GROUP BY atc_code
        ORDER BY count DESC, severe_count DESC
        LIMIT ?
    """, (limit,))

    rows = cursor.fetchall()
    conn.close()

    return [
        {
            "atc_code": row["atc_code"],
            "drug_name": row["drug_name"],
            "count": row["count"],
            "avg_overlap_days": round(row["avg_overlap_days"] or 0, 1),
            "risk_breakdown": {
                "重度": row["severe_count"],
                "中度": row["moderate_count"],
                "轻度": row["mild_count"]
            }
        }
        for row in rows
    ]


def get_monthly_trend(months: int = 6) -> List[Dict[str, Any]]:
    """
    获取检测结果按月统计趋势

    返回：[{month, total_count, severe_count, moderate_count, mild_count}]
    按月份升序排列
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            strftime('%Y-%m', detected_at) as month,
            COUNT(*) as total_count,
            SUM(CASE WHEN risk_level = 'severe' THEN 1 ELSE 0 END) as severe_count,
            SUM(CASE WHEN risk_level = 'moderate' THEN 1 ELSE 0 END) as moderate_count,
            SUM(CASE WHEN risk_level = 'mild' THEN 1 ELSE 0 END) as mild_count
        FROM detection_results
        GROUP BY strftime('%Y-%m', detected_at)
        ORDER BY month ASC
    """)

    rows = cursor.fetchall()
    conn.close()

    return [
        {
            "month": row["month"],
            "total_count": row["total_count"],
            "severe_count": row["severe_count"],
            "moderate_count": row["moderate_count"],
            "mild_count": row["mild_count"]
        }
        for row in rows
    ]


def get_summary_stats() -> Dict[str, Any]:
    """
    获取总体统计摘要

    返回：{total_detections, patient_count, drug_count, dept_count, avg_overlap_days, risk_distribution}
    """
    conn = get_connection()
    cursor = conn.cursor()

    # 总检测数
    cursor.execute("SELECT COUNT(*) as cnt FROM detection_results")
    total_detections = cursor.fetchone()["cnt"]

    if total_detections == 0:
        conn.close()
        return {
            "total_detections": 0,
            "patient_count": 0,
            "drug_count": 0,
            "dept_count": 0,
            "avg_overlap_days": 0.0,
            "risk_distribution": {"重度": 0, "中度": 0, "轻度": 0}
        }

    # 涉及患者数
    cursor.execute("SELECT COUNT(DISTINCT patient_id) as cnt FROM detection_results")
    patient_count = cursor.fetchone()["cnt"]

    # 涉及药品数
    cursor.execute("SELECT COUNT(DISTINCT atc_code) as cnt FROM detection_results")
    drug_count = cursor.fetchone()["cnt"]

    # 涉及科室数（需要解析departments字段）
    cursor.execute("SELECT departments FROM detection_results")
    all_depts = set()
    for row in cursor.fetchall():
        for dept in row["departments"].split(","):
            dept = dept.strip()
            if dept:
                all_depts.add(dept)
    dept_count = len(all_depts)

    # 平均重叠天数
    cursor.execute("SELECT AVG(overlap_days) as avg_days FROM detection_results")
    avg_overlap_days = round(cursor.fetchone()["avg_days"] or 0, 1)

    # 风险等级分布
    cursor.execute("""
        SELECT
            SUM(CASE WHEN risk_level = 'severe' THEN 1 ELSE 0 END) as severe,
            SUM(CASE WHEN risk_level = 'moderate' THEN 1 ELSE 0 END) as moderate,
            SUM(CASE WHEN risk_level = 'mild' THEN 1 ELSE 0 END) as mild
        FROM detection_results
    """)
    row = cursor.fetchone()
    risk_distribution = {
        "重度": row["severe"],
        "中度": row["moderate"],
        "轻度": row["mild"]
    }

    conn.close()

    return {
        "total_detections": total_detections,
        "patient_count": patient_count,
        "drug_count": drug_count,
        "dept_count": dept_count,
        "avg_overlap_days": avg_overlap_days,
        "risk_distribution": risk_distribution
    }


if __name__ == "__main__":
    # 测试统计功能
    print("=== 总体统计摘要 ===")
    stats = get_summary_stats()
    for k, v in stats.items():
        print(f"  {k}: {v}")

    print("\n=== 高风险患者TOP5 ===")
    patients = get_top_risk_patients(5)
    for p in patients:
        print(f"  {p['patient_id']}: {p['risk_count']}条 ({p['severity_breakdown']})")

    print("\n=== 科室分布 ===")
    depts = get_department_distribution()
    for dept, count in list(depts.items())[:5]:
        print(f"  {dept}: {count}")

    print("\n=== 药品频次TOP5 ===")
    drugs = get_drug_frequency(5)
    for d in drugs:
        print(f"  {d['drug_name']} ({d['atc_code']}): {d['count']}次")

    print("\n=== 月度趋势 ===")
    trend = get_monthly_trend()
    for t in trend:
        print(f"  {t['month']}: 共{t['total_count']}条 (重{t['severe_count']}/中{t['moderate_count']}/轻{t['mild_count']})")

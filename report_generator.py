"""
跨科室重复用药风险检测 - HTML报告生成器
使用Jinja2模板生成可视化HTML报告
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape

from config import (
    BASE_DIR, DATA_DIR, REPORTS_DIR,
    WINDOW_DAYS, ATC_MATCH_LEN,
    REPORT_TITLE, REPORT_TIMESTAMP_FORMAT
)
from detection_engine import get_detection_results


def get_detection_stats() -> Dict:
    """
    获取检测统计数据（从数据库实时查询）

    Returns:
        统计字典
    """
    conn = None
    try:
        from db_models import get_connection
        conn = get_connection()
        cursor = conn.cursor()

        # 总风险数
        cursor.execute("SELECT COUNT(*) FROM detection_results")
        total_risks = cursor.fetchone()[0]

        # 各等级数量
        cursor.execute("""
            SELECT risk_level, COUNT(*) as cnt
            FROM detection_results
            GROUP BY risk_level
        """)
        by_level = {"severe": 0, "moderate": 0, "mild": 0}
        for row in cursor.fetchall():
            level = row["risk_level"]
            if level in by_level:
                by_level[level] = row["cnt"]

        # 涉及患者数
        cursor.execute("SELECT COUNT(DISTINCT patient_id) FROM detection_results")
        patients_with_risks = cursor.fetchone()[0]

        # 总患者数（从prescriptions表）
        cursor.execute("SELECT COUNT(DISTINCT patient_id) FROM prescriptions")
        total_patients = cursor.fetchone()[0]

        # 科室数分布
        cursor.execute("""
            SELECT departments FROM detection_results
        """)
        dept_count_dist = {}
        for row in cursor.fetchall():
            depts = row["departments"].split(",") if row["departments"] else []
            cnt = len(depts)
            dept_count_dist[cnt] = dept_count_dist.get(cnt, 0) + 1

        return {
            "total_risks": total_risks,
            "by_level": by_level,
            "patients_with_risks": patients_with_risks,
            "total_patients": total_patients,
            "dept_distribution": dept_count_dist
        }
    finally:
        if conn:
            conn.close()


def enrich_results_with_prescriptions(results: List[Dict]) -> List[Dict]:
    """
    为检测结果补充原始处方详情

    Args:
        results: 检测结果列表

    Returns:
        包含处方详情的检测结果列表
    """
    if not results:
        return []

    from db_models import get_connection

    enriched = []
    for result in results:
        conn = get_connection()
        cursor = conn.cursor()

        # 查询该患者该ATC的所有处方
        cursor.execute("""
            SELECT * FROM prescriptions
            WHERE patient_id = ? AND atc_code = ?
            ORDER BY start_date
        """, (result["patient_id"], result["atc_code"]))

        prescriptions = []
        for row in cursor.fetchall():
            prescriptions.append({
                "patient_id": row["patient_id"],
                "department": row["department"],
                "doctor": row["doctor"],
                "drug_name": row["drug_name"],
                "drug_code": row["drug_code"],
                "atc_code": row["atc_code"],
                "quantity": row["quantity"],
                "unit": row["unit"],
                "usage": row["usage"],
                "start_date": row["start_date"],
                "end_date": row["end_date"],
                "prescription_type": row["prescription_type"]
            })

        conn.close()

        enriched_result = result.copy()
        enriched_result["prescriptions"] = prescriptions
        enriched.append(enriched_result)

    return enriched


def generate_html_report(
    output_path: Optional[str] = None,
    include_details: bool = True
) -> str:
    """
    生成HTML可视化报告

    Args:
        output_path: 输出文件路径，默认生成到 data/reports/
        include_details: 是否包含处方详情

    Returns:
        生成的报告文件路径
    """
    # 确保目录存在
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    # 生成文件名
    if output_path is None:
        timestamp = datetime.now().strftime(REPORT_TIMESTAMP_FORMAT)
        output_path = REPORTS_DIR / f"risk_report_{timestamp}.html"

    # 获取检测结果和统计
    results = get_detection_results(limit=1000)
    stats = get_detection_stats()

    # 补充处方详情
    if include_details and results:
        results = enrich_results_with_prescriptions(results)

    # 准备模板数据
    template_data = {
        "title": REPORT_TITLE,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "window_days": WINDOW_DAYS,
        "atc_match_len": ATC_MATCH_LEN,
        "stats": stats,
        "results": results
    }

    # 渲染模板
    env = Environment(
        loader=FileSystemLoader(str(BASE_DIR / "templates")),
        autoescape=select_autoescape(['html', 'xml'])
    )

    template = env.get_template("report_template.html")
    html_content = template.render(**template_data)

    # 写入文件
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    print(f"报告已生成: {output_path}")
    return str(output_path)


def generate_and_print_stats() -> Dict:
    """
    生成统计信息（不生成报告文件）

    Returns:
        统计字典
    """
    return get_detection_stats()


if __name__ == "__main__":
    print("生成跨科室重复用药风险检测报告...")
    report_path = generate_html_report()
    print(f"\n报告文件: {report_path}")
    print("\n统计概览:")
    stats = get_detection_stats()
    print(f"  总风险数: {stats['total_risks']}")
    print(f"  重度: {stats['by_level']['severe']}")
    print(f"  中度: {stats['by_level']['moderate']}")
    print(f"  轻度: {stats['by_level']['mild']}")
    print(f"  涉及患者数: {stats['patients_with_risks']}")
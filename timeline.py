"""
跨科室重复用药风险检测 - 患者处方时间线可视化
生成ASCII格式的患者处方时间线，横轴为日期，每个ATC药品一行，标注跨科室重叠区域
"""

from typing import Dict, List, Tuple, Optional
from datetime import datetime, timedelta
from config import WINDOW_DAYS, ATC_MATCH_LEN


def get_patient_timeline(patient_id: str, prescriptions: List[Dict]) -> List[Dict]:
    """
    获取患者的时间线视图

    Args:
        patient_id: 患者ID
        prescriptions: 处方列表

    Returns:
        时间线视图列表，每个元素包含日期和当日处方
    """
    if not prescriptions:
        return []

    # 按日期分组
    date_groups = {}
    for p in prescriptions:
        date = p.get("start_date", "")
        if date not in date_groups:
            date_groups[date] = []
        date_groups[date].append(p)

    # 按日期排序
    sorted_dates = sorted(date_groups.keys())

    timeline = []
    for date in sorted_dates:
        timeline.append({
            "date": date,
            "prescriptions": date_groups[date]
        })

    return timeline


def render_timeline_ascii(patient_id: str, prescriptions: List[Dict], target_atc: str = None) -> str:
    """
    渲染患者处方时间线为ASCII格式

    Args:
        patient_id: 患者ID
        prescriptions: 处方列表
        target_atc: 目标ATC编码（用于高亮显示）

    Returns:
        ASCII格式的时间线字符串
    """
    if not prescriptions:
        return f"患者 {patient_id} 无处方记录"

    timeline = get_patient_timeline(patient_id, prescriptions)
    sorted_dates = [item["date"] for item in timeline]

    # 计算日期范围
    if len(sorted_dates) > 1:
        start_date = datetime.strptime(sorted_dates[0], "%Y-%m-%d")
        end_date = datetime.strptime(sorted_dates[-1], "%Y-%m-%d")
        date_range = (end_date - start_date).days + 1
    else:
        date_range = 1

    # 输出头部
    lines = []
    lines.append(f"\n{'='*60}")
    lines.append(f"患者ID: {patient_id}")
    lines.append(f"日期范围: {sorted_dates[0]} ~ {sorted_dates[-1]} ({date_range}天)")
    lines.append(f"处方数量: {len(prescriptions)}")
    if target_atc:
        lines.append(f"关联ATC: {target_atc[:5]}* (用于风险检测)")
    lines.append(f"{'='*60}")

    # 收集所有涉及的ATC和日期
    all_atcs = {}
    for p in prescriptions:
        atc = p.get("atc_code", "")
        if atc:
            atc_prefix = atc[:ATC_MATCH_LEN]
            if atc_prefix not in all_atcs:
                all_atcs[atc_prefix] = atc

    # 按ATC分组显示
    for atc_prefix, full_atc in sorted(all_atcs.items()):
        lines.append(f"\n[ATC: {full_atc}]")

        # 找出属于这个ATC的处方
        atc_prescriptions = [p for p in prescriptions if p.get("atc_code", "").startswith(atc_prefix)]

        # 找出涉及的科室
        departments = set(p.get("department", "") for p in atc_prescriptions)

        # 按日期排序显示
        date_prescriptions = {}
        for p in atc_prescriptions:
            date = p.get("start_date", "")
            if date not in date_prescriptions:
                date_prescriptions[date] = []
            date_prescriptions[date].append(p)

        for date in sorted_dates:
            if date in date_prescriptions:
                day_items = date_prescriptions[date]
                dept_str = ",".join(set(p.get("department", "") for p in day_items))
                drug_names = ",".join(p.get("drug_name", "")[:8] for p in day_items)
                marker = " ***" if len(departments) > 1 else ""
                lines.append(f"  {date} | {dept_str:<10} | {drug_names}{marker}")

    lines.append(f"\n{'='*60}")
    if target_atc:
        lines.append("[***] 标注表示跨多科室使用的药品")

    return "\n".join(lines)


def get_cross_department_prescriptions(prescriptions: List[Dict], atc_prefix: str) -> List[Dict]:
    """
    获取属于同一ATC且涉及多个科室的处方

    Args:
        prescriptions: 处方列表
        atc_prefix: ATC前缀

    Returns:
        跨科室处方列表
    """
    atc_prescriptions = []
    for p in prescriptions:
        atc = p.get("atc_code", "")
        if atc and atc.startswith(atc_prefix):
            atc_prescriptions.append(p)

    if not atc_prescriptions:
        return []

    # 检查是否涉及多个科室
    departments = set(p.get("department", "") for p in atc_prescriptions)
    if len(departments) < 2:
        return []

    return atc_prescriptions


def summarize_timeline(patient_id: str, prescriptions: List[Dict]) -> Dict:
    """
    生成时间线摘要

    Args:
        patient_id: 患者ID
        prescriptions: 处方列表

    Returns:
        摘要字典
    """
    if not prescriptions:
        return {
            "patient_id": patient_id,
            "total_prescriptions": 0,
            "date_range": None,
            "departments": [],
            "atc_codes": [],
            "potential_risks": []
        }

    departments = set()
    atc_codes = set()
    dates = set()

    for p in prescriptions:
        if p.get("department"):
            departments.add(p["department"])
        if p.get("atc_code"):
            atc_codes.add(p["atc_code"][:ATC_MATCH_LEN])
        if p.get("start_date"):
            dates.add(p["start_date"])

    # 找出潜在的跨科室重复用药
    atc_departments = {}
    for p in prescriptions:
        atc = p.get("atc_code", "")
        if atc:
            atc_prefix = atc[:ATC_MATCH_LEN]
            if atc_prefix not in atc_departments:
                atc_departments[atc_prefix] = set()
            if p.get("department"):
                atc_departments[atc_prefix].add(p["department"])

    potential_risks = []
    for atc_prefix, depts in atc_departments.items():
        if len(depts) >= 2:
            potential_risks.append({
                "atc_prefix": atc_prefix,
                "departments": list(depts),
                "department_count": len(depts)
            })

    sorted_dates = sorted(dates)
    if len(sorted_dates) >= 2:
        start_date = sorted_dates[0]
        end_date = sorted_dates[-1]
    else:
        start_date = end_date = sorted_dates[0] if sorted_dates else None

    return {
        "patient_id": patient_id,
        "total_prescriptions": len(prescriptions),
        "date_range": f"{start_date} ~ {end_date}" if start_date else None,
        "department_count": len(departments),
        "departments": list(departments),
        "atc_count": len(atc_codes),
        "atc_codes": list(atc_codes),
        "potential_risks": potential_risks
    }


if __name__ == "__main__":
    # 测试代码
    test_prescriptions = [
        {"start_date": "2026-04-19", "department": "心内科", "drug_name": "氨氯地平", "atc_code": "C08CA01", "quantity": 30},
        {"start_date": "2026-04-19", "department": "神经内科", "drug_name": "加巴喷丁", "atc_code": "N02AX06", "quantity": 30},
        {"start_date": "2026-04-21", "department": "神经内科", "drug_name": "氨氯地平", "atc_code": "C08CA01", "quantity": 30},
        {"start_date": "2026-04-24", "department": "肾内科", "drug_name": "加巴喷丁", "atc_code": "N02AX06", "quantity": 30},
    ]

    print(render_timeline_ascii("P001", test_prescriptions, "C08CA"))

    print("\n" + "=" * 60)
    summary = summarize_timeline("P001", test_prescriptions)
    print(f"摘要: {summary}")
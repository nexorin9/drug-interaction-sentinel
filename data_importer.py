"""
跨科室重复用药风险检测 - CSV数据导入模块
支持中英文表头自动识别，处理日期格式和缺失值
"""

import csv
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from db_models import get_connection
from config import DATA_DIR

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(DATA_DIR / "logs" / "import.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# 中英文表头映射
HEADER_MAPPING = {
    # patient_id 变体
    "patient_id": "patient_id",
    "患者ID": "patient_id",
    "patientid": "patient_id",
    "病历号": "patient_id",
    # department 变体
    "department": "department",
    "科室": "department",
    "开方科室": "department",
    "科室名称": "department",
    # doctor 变体
    "doctor": "doctor",
    "医生": "doctor",
    "开方医生": "doctor",
    # drug_name 变体
    "drug_name": "drug_name",
    "药品名称": "drug_name",
    "药品名": "drug_name",
    "药物名称": "drug_name",
    "药名": "drug_name",
    # drug_code 变体
    "drug_code": "drug_code",
    "药品编码": "drug_code",
    "药品代码": "drug_code",
    "药 品 ID": "drug_code",
    # atc_code 变体
    "atc_code": "atc_code",
    "ATC编码": "atc_code",
    "ATC": "atc_code",
    # quantity 变体
    "quantity": "quantity",
    "数量": "quantity",
    "剂量": "quantity",
    "处方数量": "quantity",
    # unit 变体
    "unit": "unit",
    "单位": "unit",
    # usage 变体
    "usage": "usage",
    "用法": "usage",
    "用药方式": "usage",
    "服用方法": "usage",
    # start_date 变体
    "start_date": "start_date",
    "开始日期": "start_date",
    "开方日期": "start_date",
    "处方日期": "start_date",
    "日期": "start_date",
    # end_date 变体
    "end_date": "end_date",
    "结束日期": "end_date",
    "结束时间": "end_date",
    # prescription_type 变体
    "prescription_type": "prescription_type",
    "处方类型": "prescription_type",
    "类型": "prescription_type",
}

# 日期格式列表（按优先级）
DATE_FORMATS = [
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y%m%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y/%m/%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y年%m月%d日",
]


def detect_csv_encoding(file_path: str) -> str:
    """检测CSV文件编码"""
    encodings = ["utf-8", "utf-8-sig", "gbk", "gb2312", "gb18030"]
    for encoding in encodings:
        try:
            with open(file_path, "r", encoding=encoding) as f:
                f.read(1024)
            return encoding
        except (UnicodeDecodeError, UnicodeError):
            continue
    return "utf-8-sig"  # 默认


def detect_delimiter(file_path: str, encoding: str) -> str:
    """检测CSV分隔符"""
    with open(file_path, "r", encoding=encoding) as f:
        sample = f.read(4096)
    delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t")
    return delimiter.delimiter


def parse_date(date_str: str) -> Optional[str]:
    """解析日期字符串"""
    if not date_str or date_str.strip() == "":
        return None

    date_str = date_str.strip()

    # 尝试各种日期格式
    for fmt in DATE_FORMATS:
        try:
            dt = datetime.strptime(date_str, fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue

    # 尝试去除年月日等中文
    patterns = [
        r"(\d{4})-(\d{1,2})-(\d{1,2})",
        r"(\d{4})/(\d{1,2})/(\d{1,2})",
        r"(\d{4})(\d{2})(\d{2})",
    ]
    for pattern in patterns:
        match = re.match(pattern, date_str)
        if match:
            try:
                dt = datetime(int(match.group(1)), int(match.group(2)), int(match.group(3)))
                return dt.strftime("%Y-%m-%d")
            except ValueError:
                continue

    logger.warning(f"无法解析日期: {date_str}")
    return None


def map_headers(headers: List[str]) -> Dict[str, int]:
    """
    将CSV表头映射到标准字段
    返回: {标准字段名: 列索引}
    """
    field_map = {}
    for idx, header in enumerate(headers):
        header_clean = header.strip()
        if header_clean in HEADER_MAPPING:
            field_map[HEADER_MAPPING[header_clean]] = idx
        elif header_clean.lower() in HEADER_MAPPING:
            field_map[HEADER_MAPPING[header_clean.lower()]] = idx

    return field_map


def validate_row(row: Dict[str, any], required_fields: List[str] = None) -> Tuple[bool, str]:
    """
    验证单行数据
    返回: (是否有效, 错误信息)
    """
    if required_fields is None:
        required_fields = ["patient_id", "department", "drug_name", "start_date"]

    for field in required_fields:
        if field not in row or not row[field]:
            return False, f"缺少必需字段: {field}"

    # 检查日期不能在未来
    if "start_date" in row and row["start_date"]:
        try:
            start_dt = datetime.strptime(row["start_date"], "%Y-%m-%d")
            if start_dt > datetime.now():
                return False, f"处方日期在未来: {row['start_date']}"
        except ValueError:
            return False, f"日期格式错误: {row['start_date']}"

    return True, ""


def import_prescriptions_csv(csv_path: str, skip_errors: bool = True) -> Dict[str, int]:
    """
    从CSV文件导入处方数据

    参数:
        csv_path: CSV文件路径
        skip_errors: 是否跳过错误行继续导入

    返回:
        导入统计 {"total": 总行数, "imported": 导入成功数, "skipped": 跳过数, "errors": 错误数}
    """
    csv_path = Path(csv_path)
    if not csv_path.exists():
        logger.error(f"CSV文件不存在: {csv_path}")
        raise FileNotFoundError(f"CSV文件不存在: {csv_path}")

    logger.info(f"开始导入CSV: {csv_path}")

    # 检测编码
    encoding = detect_csv_encoding(str(csv_path))
    logger.info(f"检测到编码: {encoding}")

    # 检测分隔符
    delimiter = detect_delimiter(str(csv_path), encoding)
    logger.info(f"检测到分隔符: {repr(delimiter)}")

    stats = {"total": 0, "imported": 0, "skipped": 0, "errors": 0}
    errors = []

    conn = get_connection()
    cursor = conn.cursor()

    try:
        with open(csv_path, "r", encoding=encoding, newline="") as f:
            reader = csv.reader(f, delimiter=delimiter)

            # 读取表头
            headers = next(reader)
            field_map = map_headers(headers)
            logger.info(f"字段映射: {field_map}")

            required = ["patient_id", "department", "drug_name", "start_date"]
            missing_fields = [f for f in required if f not in field_map]
            if missing_fields:
                raise ValueError(f"缺少必需字段: {missing_fields}, 表头: {headers}")

            # 批量插入
            batch = []
            batch_size = 500

            for row_idx, row in enumerate(reader, start=2):
                stats["total"] += 1

                try:
                    # 提取字段
                    data = {}
                    for field, idx in field_map.items():
                        if idx < len(row):
                            data[field] = row[idx].strip()
                        else:
                            data[field] = ""

                    # 处理日期
                    if "start_date" in data and data["start_date"]:
                        data["start_date"] = parse_date(data["start_date"]) or data["start_date"]
                    if "end_date" in data and data["end_date"]:
                        data["end_date"] = parse_date(data["end_date"]) or data["end_date"]

                    # 验证
                    is_valid, error_msg = validate_row(data)
                    if not is_valid:
                        if skip_errors:
                            logger.warning(f"行 {row_idx}: {error_msg}")
                            stats["skipped"] += 1
                            continue
                        else:
                            raise ValueError(f"行 {row_idx}: {error_msg}")

                    # 构造成员
                    batch.append((
                        data.get("patient_id", ""),
                        data.get("department", ""),
                        data.get("doctor", ""),
                        data.get("drug_name", ""),
                        data.get("drug_code", ""),
                        data.get("atc_code", ""),
                        data.get("quantity", ""),
                        data.get("unit", ""),
                        data.get("usage", ""),
                        data.get("start_date", ""),
                        data.get("end_date", ""),
                        data.get("prescription_type", ""),
                    ))

                    # 批量插入
                    if len(batch) >= batch_size:
                        cursor.executemany("""
                            INSERT OR IGNORE INTO prescriptions
                            (patient_id, department, doctor, drug_name, drug_code,
                             atc_code, quantity, unit, usage, start_date, end_date, prescription_type)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, batch)
                        conn.commit()
                        stats["imported"] += len(batch)
                        logger.info(f"已导入 {stats['imported']} 条记录")
                        batch = []

                except Exception as e:
                    error_msg = str(e)
                    if skip_errors:
                        logger.warning(f"行 {row_idx} 错误: {error_msg}")
                        errors.append(f"行{row_idx}: {error_msg}")
                        stats["errors"] += 1
                        continue
                    else:
                        raise

            # 插入剩余批次
            if batch:
                cursor.executemany("""
                    INSERT OR IGNORE INTO prescriptions
                    (patient_id, department, doctor, drug_name, drug_code,
                     atc_code, quantity, unit, usage, start_date, end_date, prescription_type)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, batch)
                conn.commit()
                stats["imported"] += len(batch)

        logger.info(f"导入完成: {stats}")

    finally:
        conn.close()

    if errors:
        logger.warning(f"共有 {len(errors)} 条错误")

    return stats


def get_import_summary() -> Dict[str, any]:
    """获取导入摘要"""
    from db_models import get_row_count

    # 总记录数
    total = get_row_count("prescriptions")

    conn = get_connection()
    cursor = conn.cursor()

    # 按科室统计
    cursor.execute("""
        SELECT department, COUNT(*) as cnt
        FROM prescriptions
        GROUP BY department
        ORDER BY cnt DESC
    """)
    dept_stats = cursor.fetchall()

    # 按患者统计
    cursor.execute("""
        SELECT patient_id, COUNT(*) as cnt
        FROM prescriptions
        GROUP BY patient_id
        ORDER BY cnt DESC
        LIMIT 10
    """)
    patient_stats = cursor.fetchall()

    # 日期范围
    cursor.execute("""
        SELECT MIN(start_date), MAX(start_date)
        FROM prescriptions
        WHERE start_date IS NOT NULL AND start_date != ''
    """)
    date_range = cursor.fetchone()

    # 患者数（独立查询）
    cursor.execute("SELECT COUNT(DISTINCT patient_id) FROM prescriptions")
    patient_count = cursor.fetchone()[0]

    conn.close()

    return {
        "total": total,
        "departments": len(dept_stats),
        "patients": patient_count,
        "date_range": date_range,
        "dept_stats": dept_stats[:10],
        "patient_stats": patient_stats,
    }


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        csv_file = sys.argv[1]
        if Path(csv_file).exists():
            result = import_prescriptions_csv(csv_file)
            print(f"导入结果: {result}")
        else:
            print(f"文件不存在: {csv_file}")
    else:
        print("用法: python data_importer.py <csv_file>")
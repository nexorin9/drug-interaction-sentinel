"""
跨科室重复用药风险检测 - 配置文件
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# 加载 .env 环境变量
load_dotenv()

# ========== 路径配置 ==========
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = os.getenv("DB_PATH", str(DATA_DIR / "prescriptions.db"))
LOGS_DIR = DATA_DIR / "logs"
REPORTS_DIR = DATA_DIR / "reports"

# ========== 检测规则配置 ==========
# 时间窗口天数（聚合处方的时间范围）
WINDOW_DAYS = int(os.getenv("WINDOW_DAYS", "7"))

# ATC编码匹配位数（前N位匹配视为同类药品）
ATC_MATCH_LEN = int(os.getenv("ATC_MATCH_LEN", "5"))

# ========== 风险等级阈值配置 ==========
# 重叠天数阈值
RISK_OVERLAP_MILD = int(os.getenv("RISK_OVERLAP_MILD", "3"))     # 轻度风险: >3天
RISK_OVERLAP_MODERATE = int(os.getenv("RISK_OVERLAP_MODERATE", "5"))  # 中度风险: >5天
RISK_OVERLAP_SEVERE = int(os.getenv("RISK_OVERLAP_SEVERE", "7"))   # 重度风险: >7天

# 涉及科室数阈值（触发检测的最少不同科室数）
DEPARTMENT_COUNT_THRESHOLD = int(os.getenv("DEPARTMENT_COUNT_THRESHOLD", "2"))

# ========== 数据库配置 ==========
DATABASE_TIMEOUT = 30  # SQLite 超时秒数

# ========== 报告配置 ==========
REPORT_TITLE = "跨科室重复用药风险检测报告"
REPORT_TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"

# ========== 日志配置 ==========
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FORMAT = "%(asctime)s - %(levelname)s - %(message)s"

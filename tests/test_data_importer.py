"""
测试数据导入模块
"""

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from data_importer import (
    detect_csv_encoding,
    map_headers,
    validate_row,
    parse_date,
    import_prescriptions_csv
)
from db_models import init_database, get_row_count, reset_database


class TestDetectEncoding:
    def test_utf8_detection(self):
        # 测试UTF-8编码检测
        encoding = detect_csv_encoding(str(Path(__file__).parent.parent / "data" / "sample_prescriptions.csv"))
        assert encoding in ["utf-8", "utf-8-sig"]


class TestHeaderMapping:
    def test_map_english_headers(self):
        headers = ["patient_id", "department", "drug_name", "start_date"]
        mapped = map_headers(headers)
        assert "patient_id" in mapped
        assert "department" in mapped
        assert "drug_name" in mapped
        assert "start_date" in mapped

    def test_map_chinese_headers(self):
        headers = ["患者ID", "科室", "药品名称", "开始日期"]
        mapped = map_headers(headers)
        assert mapped.get("patient_id") is not None
        assert mapped.get("department") is not None


class TestValidateRow:
    def test_valid_row(self):
        row = {
            "patient_id": "P001",
            "department": "心内科",
            "drug_name": "氨氯地平",
            "start_date": "2026-01-01"
        }
        is_valid, error = validate_row(row)
        assert is_valid is True
        assert error == ""

    def test_missing_required_field(self):
        row = {
            "patient_id": "P001",
            "department": "心内科"
            # 缺少 drug_name 和 start_date
        }
        is_valid, error = validate_row(row)
        assert is_valid is False
        assert "缺少必需字段" in error

    def test_future_date_rejected(self):
        row = {
            "patient_id": "P001",
            "department": "心内科",
            "drug_name": "氨氯地平",
            "start_date": "2099-01-01"  # 未来日期
        }
        is_valid, error = validate_row(row)
        assert is_valid is False
        assert "在未来" in error


class TestParseDate:
    def test_parse_standard_format(self):
        result = parse_date("2026-04-15")
        assert result == "2026-04-15"

    def test_parse_chinese_format(self):
        result = parse_date("2026年04月15日")
        assert result == "2026-04-15"

    def test_parse_invalid_returns_none(self):
        result = parse_date("invalid-date")
        assert result is None


class TestImportPrescriptions:
    def setup_method(self):
        """每个测试前重置数据库"""
        reset_database()
        init_database()

    def test_import_sample_data(self):
        csv_path = str(Path(__file__).parent.parent / "data" / "sample_prescriptions.csv")
        stats = import_prescriptions_csv(csv_path, skip_errors=True)

        assert stats["total"] > 0
        assert stats["imported"] > 0

    def test_import_count(self):
        csv_path = str(Path(__file__).parent.parent / "data" / "sample_prescriptions.csv")
        import_prescriptions_csv(csv_path, skip_errors=True)

        count = get_row_count("prescriptions")
        assert count > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
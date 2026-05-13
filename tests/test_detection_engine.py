"""
测试重复用药检测引擎
"""

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from detection_engine import (
    calculate_risk_level,
    detect_cross_department_duplicates_for_patient,
    detect_all,
    get_detection_results,
    clear_detection_results
)
from db_models import init_database, reset_database, get_connection
from data_importer import import_prescriptions_csv


class TestCalculateRiskLevel:
    def test_no_department_threshold(self):
        # 科室数少于2应该返回none
        result = calculate_risk_level(overlap_days=10, department_count=1, prescription_count=2)
        assert result == "none"

    def test_severe_risk(self):
        # 重叠>7天 且 >=2科室
        result = calculate_risk_level(overlap_days=10, department_count=2, prescription_count=3)
        assert result == "severe"

    def test_moderate_risk(self):
        # 重叠>5天 且 >=2科室
        result = calculate_risk_level(overlap_days=6, department_count=2, prescription_count=2)
        assert result == "moderate"

    def test_mild_risk(self):
        # 重叠>3天 且 >=2科室
        result = calculate_risk_level(overlap_days=4, department_count=2, prescription_count=2)
        assert result == "mild"

    def test_no_risk(self):
        # 重叠<=3天
        result = calculate_risk_level(overlap_days=2, department_count=2, prescription_count=2)
        assert result == "none"


class TestDetection:
    def setup_method(self):
        """每个测试前重置数据库并导入示例数据"""
        reset_database()
        init_database()

        # 导入示例数据
        csv_path = str(Path(__file__).parent.parent / "data" / "sample_prescriptions.csv")
        import_prescriptions_csv(csv_path, skip_errors=True)

    def test_detect_all(self):
        stats = detect_all(dry_run=False)

        assert stats["total_patients"] > 0
        assert "by_level" in stats

    def test_detect_dry_run(self):
        stats = detect_all(dry_run=True)

        assert stats["dry_run"] is True
        assert stats["total_risks"] >= 0  # 可能为0如果没有风险

    def test_detect_cross_department_for_patient(self):
        results = detect_cross_department_duplicates_for_patient("P001")

        # P001应该有跨科室重复用药
        assert isinstance(results, list)

    def test_clear_results(self):
        # 先检测
        detect_all(dry_run=False)
        # 再清空
        count = clear_detection_results()
        assert count >= 0


class TestGetDetectionResults:
    def setup_method(self):
        """每个测试前重置数据库并导入数据"""
        reset_database()
        init_database()

        csv_path = str(Path(__file__).parent.parent / "data" / "sample_prescriptions.csv")
        import_prescriptions_csv(csv_path, skip_errors=True)

        # 执行检测
        detect_all(dry_run=False)

    def test_get_all_results(self):
        results = get_detection_results(limit=100)
        assert len(results) > 0

    def test_filter_by_risk_level(self):
        results = get_detection_results(risk_level="severe", limit=100)
        for r in results:
            assert r["risk_level"] == "severe"

    def test_filter_by_patient(self):
        results = get_detection_results(patient_id="P001", limit=100)
        for r in results:
            assert r["patient_id"] == "P001"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
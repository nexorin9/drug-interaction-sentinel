"""
测试CLI工具
"""

import pytest
import sys
import os
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from cli import cmd_import, cmd_detect, cmd_list, cmd_stats, cmd_clear, cmd_export, cmd_atc_list
from db_models import init_database, reset_database


class TestCLICommands:
    def setup_method(self):
        """每个测试前重置数据库"""
        reset_database()
        init_database()

    def test_import_command(self):
        # 创建临时CSV
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("patient_id,department,drug_name,start_date\n")
            f.write("P001,心内科,氨氯地平,2026-04-15\n")
            f.write("P002,神经内科,加巴喷丁,2026-04-16\n")
            csv_path = f.name

        try:
            # 模拟args
            class Args:
                csv_file = csv_path

            result = cmd_import(Args())
            assert result == 0
        finally:
            os.unlink(csv_path)

    def test_detect_command(self):
        # 先导入数据
        csv_path = str(Path(__file__).parent.parent / "data" / "sample_prescriptions.csv")

        class ImportArgs:
            csv_file = csv_path

        cmd_import(ImportArgs())

        # 执行检测
        class DetectArgs:
            dry_run = False

        result = cmd_detect(DetectArgs())
        assert result == 0

    def test_stats_command(self):
        class Args:
            pass

        # 无数据时应该正常返回
        result = cmd_stats(Args())
        assert result == 0

    def test_list_command_empty(self):
        class Args:
            risk_level = "all"
            patient_id = None
            limit = 100

        result = cmd_list(Args())
        assert result == 0

    def test_atc_list_command(self):
        class Args:
            limit = 50

        result = cmd_atc_list(Args())
        assert result == 0


class TestCLIIntegration:
    def setup_method(self):
        """每个测试前重置数据库"""
        reset_database()
        init_database()

    def test_full_workflow(self):
        # 1. 导入数据
        csv_path = str(Path(__file__).parent.parent / "data" / "sample_prescriptions.csv")

        class ImportArgs:
            csv_file = csv_path

        assert cmd_import(ImportArgs()) == 0

        # 2. 执行检测
        class DetectArgs:
            dry_run = False

        assert cmd_detect(DetectArgs()) == 0

        # 3. 查看结果
        class ListArgs:
            risk_level = "all"
            patient_id = None
            limit = 100

        assert cmd_list(ListArgs()) == 0

        # 4. 查看统计
        class StatsArgs:
            pass

        assert cmd_stats(StatsArgs()) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
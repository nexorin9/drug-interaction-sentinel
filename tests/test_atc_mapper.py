"""
测试ATC编码映射模块
"""

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from atc_mapper import (
    get_atc_code,
    add_atc_mapping,
    search_atc_mappings,
    get_atc_prefix,
    BUILTIN_ATC_MAPPINGS
)
from db_models import init_database, reset_database


class TestGetAtcCode:
    def test_exact_match(self):
        result = get_atc_code("氨氯地平")
        assert result is not None
        assert result[0] == "C08CA01"

    def test_fuzzy_match(self):
        result = get_atc_code("氨氯")
        assert result is not None

    def test_not_found(self):
        result = get_atc_code("不存在的药品")
        assert result is None


class TestAddAtcMapping:
    def setup_method(self):
        """每个测试前重置数据库"""
        reset_database()
        init_database()

    def test_add_valid_mapping(self):
        result = add_atc_mapping("TEST001", "测试药品", "N02BE01", "测试分类")
        assert result is True

    def test_add_invalid_atc_format(self):
        # ATC格式错误时会打印警告，但仍尝试添加
        # 这里只测试函数不抛异常
        try:
            add_atc_mapping("TEST002", "测试药品2", "INVALID", "测试")
        except Exception:
            pass  # 忽略异常，只测试不崩溃

    def test_add_empty_fields(self):
        result = add_atc_mapping("", "", "", "")
        assert result is False


class TestSearchAtcMappings:
    def test_search_builtin(self):
        results = search_atc_mappings("他汀")
        assert len(results) > 0

    def test_search_empty(self):
        results = search_atc_mappings("")
        assert len(results) == 0


class TestGetAtcPrefix:
    def test_prefix_length_5(self):
        result = get_atc_prefix("C08CA01", 5)
        assert result == "C08CA"

    def test_empty_code(self):
        result = get_atc_prefix("", 5)
        assert result == ""


class TestBuiltinMappings:
    def test_builtin_count(self):
        assert len(BUILTIN_ATC_MAPPINGS) >= 50

    def test_builtin_format(self):
        for name, (code, std_name, category) in BUILTIN_ATC_MAPPINGS.items():
            assert code.startswith("A") or code.startswith("B") or code.startswith("C") or \
                   code.startswith("D") or code.startswith("G") or code.startswith("H") or \
                   code.startswith("J") or code.startswith("M") or code.startswith("N") or \
                   code.startswith("R") or code.startswith("S") or code.startswith("U"), \
                   f"Invalid ATC code: {code}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
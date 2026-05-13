#!/bin/bash
# 跨科室重复用药风险检测 - 一键演示脚本
# Windows用户可通过 Git Bash 或 WSL 运行

set -e

echo "============================================"
echo "跨科室重复用药风险检测 - 一键演示"
echo "============================================"

# 检查Python环境
if ! command -v python &> /dev/null; then
    echo "错误: 未找到 Python，请先安装 Python 3"
    exit 1
fi

echo ""
echo "[1/6] 初始化数据库..."
python cli.py

echo ""
echo "[2/6] 导入示例处方数据..."
python cli.py import data/sample_prescriptions.csv

echo ""
echo "[3/6] 执行跨科室重复用药检测..."
python cli.py detect

echo ""
echo "[4/6] 查看检测结果..."
python cli.py list

echo ""
echo "[5/6] 显示统计摘要..."
python cli.py stats

echo ""
echo "[6/6] 导出HTML可视化报告..."
python cli.py export

echo ""
echo "============================================"
echo "演示完成!"
echo ""
echo "报告文件保存在: data/reports/"
echo "检测日志保存在: data/logs/detection.log"
echo ""
echo "可用命令:"
echo "  python cli.py list              查看检测结果"
echo "  python cli.py stats             显示统计摘要"
echo "  python cli.py query patient P001  查询患者处方"
echo "  python cli.py atc search 他汀    搜索ATC映射"
echo "============================================"
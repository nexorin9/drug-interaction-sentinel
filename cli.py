#!/usr/bin/env python3
"""
跨科室重复用药风险检测 - CLI工具主入口
使用rich库实现交互式命令行界面
"""

import sys
import argparse
import csv
from pathlib import Path
from datetime import datetime
from typing import Optional

# 确保项目根目录在路径中
sys.path.insert(0, str(Path(__file__).parent))

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.text import Text
from rich import box

from config import (
    WINDOW_DAYS, ATC_MATCH_LEN,
    RISK_OVERLAP_MILD, RISK_OVERLAP_MODERATE, RISK_OVERLAP_SEVERE,
    DEPARTMENT_COUNT_THRESHOLD, DATA_DIR, REPORTS_DIR
)
from db_models import init_database, get_row_count
from data_importer import import_prescriptions_csv, get_import_summary
from detection_engine import detect_all, get_detection_results, clear_detection_results
from report_generator import generate_html_report, get_detection_stats
from aggregation_engine import get_patients_with_prescriptions
from atc_mapper import list_atc_mappings, search_atc_mappings, add_atc_mapping
from db_models import get_connection

console = Console()


def print_banner():
    """打印横幅"""
    banner = Text()
    banner.append("跨科室重复用药风险检测系统\n", style="bold cyan")
    banner.append(f"时间窗口: {WINDOW_DAYS}天 | ATC匹配: 前{ATC_MATCH_LEN}位 | ", style="dim")
    banner.append(f"风险阈值: 轻>{RISK_OVERLAP_MILD}天 中>{RISK_OVERLAP_MODERATE}天 重>{RISK_OVERLAP_SEVERE}天\n", style="dim")
    console.print(Panel(banner, title="[bold]系统配置[/bold]", box=box.ROUNDED))


def cmd_import(args):
    """导入CSV数据"""
    csv_path = Path(args.csv_file)
    if not csv_path.exists():
        console.print(f"[red]错误: 文件不存在: {csv_path}[/red]")
        return 1

    console.print(f"[cyan]开始导入: {csv_path}[/cyan]")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console
    ) as progress:
        task = progress.add_task("[cyan]导入中...", total=None)

        try:
            stats = import_prescriptions_csv(str(csv_path), skip_errors=True)
            progress.update(task, completed=100)

            console.print("\n[green]导入完成![/green]")
            console.print(f"  总行数: {stats['total']}")
            console.print(f"  成功: [green]{stats['imported']}[/green]")
            console.print(f"  跳过: [yellow]{stats['skipped']}[/yellow]")
            console.print(f"  错误: [red]{stats['errors']}[/red]")

            # 显示摘要
            summary = get_import_summary()
            if summary['total'] > 0:
                console.print(f"\n[cyan]数据摘要:[/cyan]")
                console.print(f"  处方总数: {summary['total']}")
                console.print(f"  涉及科室: {summary['departments']}")
                console.print(f"  涉及患者: {summary['patients']}")
                if summary['date_range'] and summary['date_range'][0]:
                    console.print(f"  日期范围: {summary['date_range'][0]} ~ {summary['date_range'][1]}")

        except Exception as e:
            console.print(f"\n[red]导入失败: {e}[/red]")
            return 1

    return 0


def cmd_detect(args):
    """执行重复用药检测"""
    console.print("[cyan]开始跨科室重复用药检测...[/cyan]")

    # 显示统计信息
    patient_count = len(get_patients_with_prescriptions())
    if patient_count == 0:
        console.print("[yellow]数据库中暂无处方数据，请先导入。[/yellow]")
        return 1

    console.print(f"待检测患者数: [cyan]{patient_count}[/cyan]")
    if args.dry_run:
        console.print("[yellow]dry-run 模式：不写入检测结果[/yellow]")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console
    ) as progress:
        task = progress.add_task("[cyan]检测中...", total=None)

        try:
            stats = detect_all(dry_run=args.dry_run)
            progress.update(task, completed=100)

            console.print("\n[green]检测完成![/green]")

            # 风险等级颜色映射
            level_colors = {
                "severe": "red",
                "moderate": "yellow",
                "mild": "cyan"
            }

            table = Table(title="检测结果统计", box=box.ROUNDED)
            table.add_column("指标", style="cyan")
            table.add_column("数值", style="white")

            table.add_row("总患者数", str(stats['total_patients']))
            table.add_row("有风险患者数", str(stats['patients_with_risks']))
            table.add_row("总风险数", str(stats['total_risks']))

            for level in ["severe", "moderate", "mild"]:
                count = stats['by_level'].get(level, 0)
                color = level_colors[level]
                label = {"severe": "重度", "moderate": "中度", "mild": "轻度"}[level]
                table.add_row(f"{label}风险", f"[{color}]{count}[/{color}]")

            table.add_row("耗时(秒)", f"{stats['duration_seconds']:.2f}")
            console.print(table)

            if args.dry_run:
                console.print("\n[yellow]dry-run 模式，未保存结果[/yellow]")

        except Exception as e:
            console.print(f"\n[red]检测失败: {e}[/red]")
            return 1

    return 0


def cmd_list(args):
    """列出检测结果"""
    risk_level = args.risk_level if args.risk_level != "all" else None
    patient_id = args.patient_id
    limit = args.limit

    try:
        results = get_detection_results(
            risk_level=risk_level,
            patient_id=patient_id,
            limit=limit
        )
    except Exception as e:
        console.print(f"[red]查询失败: {e}[/red]")
        return 1

    if not results:
        console.print("[yellow]未找到检测结果[/yellow]")
        return 0

    # 创建表格
    level_style = {
        "severe": "red",
        "moderate": "yellow",
        "mild": "cyan"
    }

    table = Table(title=f"检测结果 (共 {len(results)} 条)", box=box.ROUNDED)
    table.add_column("ID", style="dim", width=4)
    table.add_column("患者ID", style="cyan")
    table.add_column("药品", style="white")
    table.add_column("ATC", style="dim")
    table.add_column("涉及科室", style="magenta")
    table.add_column("处方数", style="white", justify="center")
    table.add_column("重叠天数", style="white", justify="center")
    table.add_column("风险", style="white", width=6)
    table.add_column("检测时间", style="dim")

    for r in results:
        level = r['risk_level']
        style = level_style.get(level, "white")

        # 截断科室列表
        depts = ",".join(r['departments'][:3])
        if len(r['departments']) > 3:
            depts += "..."

        table.add_row(
            str(r['id']),
            r['patient_id'],
            r['drug_name'][:15],
            r['atc_code'][:8] if r['atc_code'] else "-",
            depts,
            str(r['prescription_count']),
            str(r['overlap_days']),
            f"[{style}]{level}[/{style}]",
            r['detected_at'][:16] if r['detected_at'] else "-"
        )

    console.print(table)

    # 统计摘要
    level_counts = {"severe": 0, "moderate": 0, "mild": 0}
    for r in results:
        if r['risk_level'] in level_counts:
            level_counts[r['risk_level']] += 1

    console.print(f"\n[dim]风险等级分布: 重度 {level_counts['severe']} / 中度 {level_counts['moderate']} / 轻度 {level_counts['mild']}[/dim]")

    # 如果只有1条结果，自动显示详情
    if len(results) == 1:
        console.print("\n[cyan]单条结果，自动显示详情...[/cyan]")
        return cmd_list_detail_one(results[0])

    return 0


def cmd_list_detail_one(result):
    """显示单条检测结果的详情时间线"""
    try:
        patient_id = result['patient_id']
        conn = get_connection()
        cursor = conn.cursor()

        # 查询该患者的所有处方（时间窗口内）
        cursor.execute("""
            SELECT department, doctor, drug_name, atc_code, quantity, unit,
                   usage, start_date, end_date, prescription_type
            FROM prescriptions
            WHERE patient_id = ?
            ORDER BY start_date
        """, (patient_id,))
        prescriptions = cursor.fetchall()
        conn.close()

        if not prescriptions:
            console.print("[yellow]未找到相关处方记录[/yellow]")
            return 0

        # 过滤出同ATC的处方
        target_atc = result['atc_code']
        related = [p for p in prescriptions if p['atc_code'] and p['atc_code'].startswith(target_atc[:5])]

        # 显示基本信息
        console.print(f"\n[bold cyan]检测结果详情 - ID: {result['id']}[/bold cyan]")
        console.print(f"[white]患者ID:[/white] {patient_id}")
        console.print(f"[white]风险药品:[/white] {result['drug_name']} ({result['atc_code']})")
        console.print(f"[white]涉及科室:[/white] {', '.join(result['departments'])}")
        console.print(f"[white]处方数量:[/white] {result['prescription_count']}")
        console.print(f"[white]重叠天数:[/white] {result['overlap_days']}")

        level_colors = {"severe": "red", "moderate": "yellow", "mild": "cyan"}
        level_names = {"severe": "重度", "moderate": "中度", "mild": "轻度"}
        level = result['risk_level']
        console.print(f"[white]风险等级:[/white] [{level_colors[level]}]{level_names[level]}[/{level_colors[level]}]")

        # ASCII时间线
        console.print("\n[bold]处方时间线:[bold]")

        # 按日期分组
        date_groups = {}
        for p in prescriptions:
            date = p['start_date']
            if date not in date_groups:
                date_groups[date] = []
            date_groups[date].append(p)

        sorted_dates = sorted(date_groups.keys())

        for date in sorted_dates:
            day_prescriptions = date_groups[date]
            console.print(f"\n[dim]{date}[/dim]")

            for p in day_prescriptions:
                atc_match = " *" if (p['atc_code'] and p['atc_code'].startswith(target_atc[:5])) else ""
                dept_marker = "[red]![/red]" if p['department'] in result['departments'] else ""

                console.print(f"  {p['department']:<8} {p['drug_name']:<12} {p['atc_code'] or '-':<10} {p['quantity'] or 0:.0f} {p['unit'] or ''} {atc_match}{dept_marker}")

        console.print("\n[dim]* = 同ATC药品  [!] = 涉及风险的科室[/dim]")

    except Exception as e:
        console.print(f"[red]显示详情失败: {e}[/red]")
        import traceback
        console.print(traceback.format_exc())
        return 1

    return 0


def cmd_stats(args):
    """显示统计信息"""
    try:
        # 处方统计
        total_rx = get_row_count("prescriptions")
        total_patients = len(get_patients_with_prescriptions())

        console.print(Panel.fit(
            f"[cyan]处方总数:[/cyan] {total_rx}\n"
            f"[cyan]患者总数:[/cyan] {total_patients}",
            title="[bold]数据统计[/bold]"
        ))

        # 风险统计
        results = get_detection_results(limit=10000)
        if not results:
            console.print("[yellow]暂无检测结果[/yellow]")
            return 0

        # 按风险等级分组
        by_level = {"severe": [], "moderate": [], "mild": []}
        for r in results:
            if r['risk_level'] in by_level:
                by_level[r['risk_level']].append(r)

        table = Table(title="风险等级分布", box=box.ROUNDED)
        table.add_column("风险等级", style="white")
        table.add_column("数量", style="white", justify="center")
        table.add_column("占比", style="white", justify="center")
        table.add_column("说明", style="dim")

        total = len(results)
        level_info = [
            ("severe", "重度", "red", f"重叠>{RISK_OVERLAP_SEVERE}天且≥2科室"),
            ("moderate", "中度", "yellow", f"重叠>{RISK_OVERLAP_MODERATE}天且≥2科室"),
            ("mild", "轻度", "cyan", f"重叠>{RISK_OVERLAP_MILD}天且≥2科室"),
        ]

        for key, label, color, desc in level_info:
            count = len(by_level[key])
            pct = (count / total * 100) if total > 0 else 0
            table.add_row(
                f"[{color}]{label}[/{color}]",
                str(count),
                f"{pct:.1f}%",
                desc
            )

        console.print(table)

        # 高风险患者TOP10
        if by_level['severe'] or by_level['moderate']:
            console.print("\n[bold cyan]高风险患者TOP10:[/bold cyan]")

            # 按患者聚合
            patient_risks = {}
            for r in by_level['severe'] + by_level['moderate']:
                pid = r['patient_id']
                if pid not in patient_risks:
                    patient_risks[pid] = {"count": 0, "severe": 0, "moderate": 0, "drugs": set()}
                patient_risks[pid]["count"] += 1
                if r['risk_level'] == 'severe':
                    patient_risks[pid]["severe"] += 1
                else:
                    patient_risks[pid]["moderate"] += 1
                patient_risks[pid]["drugs"].add(r['drug_name'])

            sorted_patients = sorted(
                patient_risks.items(),
                key=lambda x: (x[1]["severe"], x[1]["count"]),
                reverse=True
            )[:10]

            top_table = Table(box=box.ROUNDED)
            top_table.add_column("排名", style="dim", width=4)
            top_table.add_column("患者ID", style="cyan")
            top_table.add_column("重度", style="red", justify="center")
            top_table.add_column("中度", style="yellow", justify="center")
            top_table.add_column("风险药品数", style="white", justify="center")

            for idx, (pid, data) in enumerate(sorted_patients, 1):
                top_table.add_row(
                    str(idx),
                    pid,
                    str(data["severe"]),
                    str(data["moderate"]),
                    str(len(data["drugs"]))
                )

            console.print(top_table)

    except Exception as e:
        console.print(f"[red]统计失败: {e}[/red]")
        import traceback
        console.print(traceback.format_exc())
        return 1

    return 0


def cmd_clear(args):
    """清空检测结果"""
    if not args.force:
        confirm = console.input("\n[yellow]确认清空所有检测结果? (y/N): [/yellow]")
        if confirm.lower() != 'y':
            console.print("[yellow]已取消[/yellow]")
            return 0

    try:
        count = clear_detection_results()
        console.print(f"[green]已清空 {count} 条检测结果[/green]")
    except Exception as e:
        console.print(f"[red]清空失败: {e}[/red]")
        return 1

    return 0


def cmd_atc_list(args):
    """列出ATC映射表"""
    try:
        mappings = list_atc_mappings(limit=args.limit, offset=0)

        if not mappings:
            console.print("[yellow]ATC映射表为空[/yellow]")
            return 0

        table = Table(title=f"ATC映射表 (共 {len(mappings)} 条)", box=box.ROUNDED)
        table.add_column("来源", style="dim", width=8)
        table.add_column("药品名称", style="cyan")
        table.add_column("ATC编码", style="yellow")
        table.add_column("分类", style="white")

        for drug_code, drug_name, atc_code, source in mappings:
            src_style = "green" if source == "builtin" else "blue"
            table.add_row(
                f"[{src_style}]{source}[/{src_style}]",
                drug_name if drug_name else drug_code,
                atc_code,
                "-"
            )

        console.print(table)
        console.print(f"\n[dim]来源: builtin=内置映射, db=用户添加[/dim]")

    except Exception as e:
        console.print(f"[red]查询失败: {e}[/red]")
        import traceback
        console.print(traceback.format_exc())
        return 1

    return 0


def cmd_atc_search(args):
    """搜索ATC映射"""
    if not args.keyword:
        console.print("[yellow]请提供搜索关键词[/yellow]")
        return 1

    try:
        results = search_atc_mappings(args.keyword)

        if not results:
            console.print(f"[yellow]未找到包含 '{args.keyword}' 的ATC映射[/yellow]")
            return 0

        table = Table(title=f"搜索结果: '{args.keyword}' (共 {len(results)} 条)", box=box.ROUNDED)
        table.add_column("来源", style="dim", width=8)
        table.add_column("药品名称", style="cyan")
        table.add_column("ATC编码", style="yellow")

        for drug_code, drug_name, atc_code, source in results:
            src_style = "green" if source == "builtin" else "blue"
            table.add_row(
                f"[{src_style}]{source}[/{src_style}]",
                drug_name if drug_name else drug_code,
                atc_code
            )

        console.print(table)

    except Exception as e:
        console.print(f"[red]搜索失败: {e}[/red]")
        return 1

    return 0


def cmd_atc_add(args):
    """添加自定义ATC映射"""
    try:
        success = add_atc_mapping(
            drug_code=args.drug_code,
            drug_name=args.drug_name,
            atc_code=args.atc_code,
            category=args.category if args.category else ""
        )

        if success:
            console.print(f"[green]成功添加ATC映射: {args.drug_name} -> {args.atc_code}[/green]")
        else:
            console.print("[red]添加失败[/red]")
            return 1

    except Exception as e:
        console.print(f"[red]添加失败: {e}[/red]")
        return 1

    return 0


def cmd_query_patient(args):
    """按患者ID查询所有处方"""
    if not args.patient_id:
        console.print("[yellow]请提供患者ID[/yellow]")
        return 1

    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT patient_id, department, doctor, drug_name, atc_code,
                   quantity, unit, usage, start_date, end_date, prescription_type
            FROM prescriptions
            WHERE patient_id = ?
            ORDER BY start_date DESC
        """, (args.patient_id,))
        rows = cursor.fetchall()
        conn.close()

        if not rows:
            console.print(f"[yellow]未找到患者 {args.patient_id} 的处方记录[/yellow]")
            return 0

        table = Table(title=f"患者 {args.patient_id} 的处方 (共 {len(rows)} 条)", box=box.ROUNDED)
        table.add_column("科室", style="cyan")
        table.add_column("医生", style="dim")
        table.add_column("药品", style="white")
        table.add_column("ATC", style="yellow", width=10)
        table.add_column("数量", style="white", justify="right")
        table.add_column("用法", style="dim")
        table.add_column("开始日期", style="white")

        for row in rows:
            table.add_row(
                row["department"],
                row["doctor"] or "-",
                row["drug_name"],
                row["atc_code"] or "-",
                f"{row['quantity']} {row['unit']}" if row["quantity"] else "-",
                row["usage"] or "-",
                row["start_date"]
            )

        console.print(table)

    except Exception as e:
        console.print(f"[red]查询失败: {e}[/red]")
        return 1

    return 0


def cmd_query_drug(args):
    """按药品名查询所有使用记录"""
    if not args.drug_name:
        console.print("[yellow]请提供药品名[/yellow]")
        return 1

    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT patient_id, department, doctor, drug_name, atc_code,
                   quantity, unit, start_date
            FROM prescriptions
            WHERE drug_name LIKE ?
            ORDER BY start_date DESC
        """, (f"%{args.drug_name}%",))
        rows = cursor.fetchall()
        conn.close()

        if not rows:
            console.print(f"[yellow]未找到药品 '{args.drug_name}' 的使用记录[/yellow]")
            return 0

        table = Table(title=f"药品 '{args.drug_name}' 使用记录 (共 {len(rows)} 条)", box=box.ROUNDED)
        table.add_column("患者ID", style="cyan")
        table.add_column("科室", style="magenta")
        table.add_column("医生", style="dim")
        table.add_column("ATC", style="yellow", width=10)
        table.add_column("数量", style="white", justify="right")
        table.add_column("日期", style="white")

        for row in rows:
            table.add_row(
                row["patient_id"],
                row["department"],
                row["doctor"] or "-",
                row["atc_code"] or "-",
                f"{row['quantity']} {row['unit']}" if row["quantity"] else "-",
                row["start_date"]
            )

        console.print(table)

    except Exception as e:
        console.print(f"[red]查询失败: {e}[/red]")
        return 1

    return 0


def cmd_query_department(args):
    """按科室查询处方汇总"""
    if not args.department:
        console.print("[yellow]请提供科室名[/yellow]")
        return 1

    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT department,
                   COUNT(*) as rx_count,
                   COUNT(DISTINCT patient_id) as patient_count,
                   COUNT(DISTINCT drug_name) as drug_count,
                   MIN(start_date) as first_date,
                   MAX(start_date) as last_date
            FROM prescriptions
            WHERE department LIKE ?
            GROUP BY department
        """, (f"%{args.department}%",))
        rows = cursor.fetchall()
        conn.close()

        if not rows:
            console.print(f"[yellow]未找到科室 '{args.department}' 的处方记录[/yellow]")
            return 0

        table = Table(title=f"科室 '{args.department}' 处方汇总", box=box.ROUNDED)
        table.add_column("科室", style="cyan")
        table.add_column("处方数", style="white", justify="right")
        table.add_column("患者数", style="white", justify="right")
        table.add_column("药品种类", style="white", justify="right")
        table.add_column("起始日期", style="dim")
        table.add_column("结束日期", style="dim")

        for row in rows:
            table.add_row(
                row["department"],
                str(row["rx_count"]),
                str(row["patient_count"]),
                str(row["drug_count"]),
                row["first_date"],
                row["last_date"]
            )

        console.print(table)

    except Exception as e:
        console.print(f"[red]查询失败: {e}[/red]")
        return 1

    return 0


def cmd_export_csv(args):
    """导出检测结果为CSV格式"""
    console.print("[cyan]正在导出检测结果为CSV...[/cyan]")

    try:
        results = get_detection_results(limit=args.limit if args.limit else 10000)

        if not results:
            console.print("[yellow]暂无检测结果[/yellow]")
            return 1

        # 确定输出路径
        if args.output:
            output_path = Path(args.output)
        else:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = DATA_DIR / "reports" / f"detection_results_{timestamp}.csv"

        # 确保目录存在
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # 写入CSV
        with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            # 写入表头
            writer.writerow([
                "ID", "患者ID", "药品名称", "ATC编码",
                "涉及科室", "医生数", "处方数", "重叠天数",
                "风险等级", "检测时间", "备注"
            ])

            # 写入数据
            for r in results:
                writer.writerow([
                    r["id"],
                    r["patient_id"],
                    r["drug_name"],
                    r["atc_code"],
                    "|".join(r["departments"]),
                    r["doctor_count"],
                    r["prescription_count"],
                    r["overlap_days"],
                    r["risk_level"],
                    r["detected_at"],
                    r.get("notes", "")
                ])

        console.print(f"[green]CSV导出成功![/green]")
        console.print(f"  文件路径: {output_path}")
        console.print(f"  记录数: {len(results)}")

    except Exception as e:
        console.print(f"[red]导出失败: {e}[/red]")
        import traceback
        console.print(traceback.format_exc())
        return 1

    return 0


def cmd_export(args):
    """导出HTML报告"""
    console.print("[cyan]正在生成HTML可视化报告...[/cyan]")

    # 检查是否有检测结果
    stats = get_detection_stats()
    if stats['total_risks'] == 0:
        console.print("[yellow]暂无检测结果，请先执行检测[/yellow]")
        return 1

    try:
        output_path = generate_html_report(
            output_path=args.output if args.output else None,
            include_details=not args.no_details
        )

        console.print(f"\n[green]报告导出成功![/green]")
        console.print(f"  报告路径: {output_path}")

        # 显示统计摘要
        console.print(f"\n[cyan]报告统计:[/cyan]")
        console.print(f"  总风险数: {stats['total_risks']}")
        console.print(f"  重度: [red]{stats['by_level']['severe']}[/red]")
        console.print(f"  中度: [yellow]{stats['by_level']['moderate']}[/yellow]")
        console.print(f"  轻度: [cyan]{stats['by_level']['mild']}[/cyan]")
        console.print(f"  涉及患者: {stats['patients_with_risks']}")

    except Exception as e:
        console.print(f"[red]报告生成失败: {e}[/red]")
        import traceback
        console.print(traceback.format_exc())
        return 1

    return 0


def main():
    """主入口"""
    parser = argparse.ArgumentParser(
        description="跨科室重复用药风险检测系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  python cli.py import data/sample_prescriptions.csv  导入处方数据
  python cli.py detect                            执行检测
  python cli.py detect --dry-run                   试运行(不保存结果)
  python cli.py list                              查看检测结果
  python cli.py list --risk-level severe          只看重度风险
  python cli.py list --patient-id P001            筛选特定患者
  python cli.py stats                             显示统计摘要
  python cli.py clear                             清空检测结果
  python cli.py clear --force                     强制清空
  python cli.py export                            导出HTML报告
  python cli.py export -o custom_report.html      自定义输出路径
  python cli.py export --no-details               导出简版报告
  python cli.py export-csv                        导出CSV格式
  python cli.py export-csv -o results.csv          自定义输出路径
  python cli.py atc list                          查看ATC映射表
  python cli.py atc list --limit 100              查看更多记录
  python cli.py atc search 阿司匹林              搜索特定药品
  python cli.py atc add --drug-code XXX --drug-name YYY --atc-code ZZZ  添加映射
  python cli.py query patient P001               查询患者P001的处方
  python cli.py query drug 氨氯地平             查询药品使用记录
  python cli.py query department 心内科           查询科室处方汇总
        """
    )

    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # import 命令
    import_parser = subparsers.add_parser("import", help="导入CSV处方数据（支持中英文表头、自动编码检测、跳过错误行）")
    import_parser.add_argument("csv_file", help="CSV文件路径（建议使用 UTF-8 编码）")
    import_parser.set_defaults(func=cmd_import)

    # detect 命令
    detect_parser = subparsers.add_parser("detect", help="执行跨科室重复用药检测（基于ATC前5位匹配+时间窗口规则）")
    detect_parser.add_argument("--dry-run", action="store_true", help="只统计不保存（用于数据验证）")
    detect_parser.set_defaults(func=cmd_detect)

    # list 命令
    list_parser = subparsers.add_parser("list", help="查看已保存的检测结果（支持按风险等级、患者ID筛选）")
    list_parser.add_argument("--risk-level", "-l", default="all",
                             choices=["all", "severe", "moderate", "mild"],
                             help="按风险等级筛选：severe=重度, moderate=中度, mild=轻度")
    list_parser.add_argument("--patient-id", "-p", help="按患者ID精确筛选")
    list_parser.add_argument("--limit", "-n", type=int, default=100, help="返回条数上限（默认100）")
    list_parser.set_defaults(func=cmd_list)

    # stats 命令
    stats_parser = subparsers.add_parser("stats", help="显示数据统计摘要（处方总数、患者数、风险等级分布、高风险患者TOP10）")
    stats_parser.set_defaults(func=cmd_stats)

    # clear 命令
    clear_parser = subparsers.add_parser("clear", help="清空所有已保存的检测结果（请谨慎操作）")
    clear_parser.add_argument("--force", "-f", action="store_true", help="跳过确认提示直接清空")
    clear_parser.set_defaults(func=cmd_clear)

    # export 命令
    export_parser = subparsers.add_parser("export", help="导出HTML可视化报告（包含风险表格、图表、处方详情）")
    export_parser.add_argument("--output", "-o", help="报告输出路径（默认生成到 data/reports/ 目录）")
    export_parser.add_argument("--no-details", action="store_true", help="不包含处方详情（减小报告体积）")
    export_parser.set_defaults(func=cmd_export)

    # export-csv 命令
    export_csv_parser = subparsers.add_parser("export-csv", help="导出检测结果为CSV格式（UTF-8编码，Excel兼容）")
    export_csv_parser.add_argument("--output", "-o", help="CSV输出路径（默认生成到 data/reports/detection_results_TIMESTAMP.csv）")
    export_csv_parser.add_argument("--limit", "-n", type=int, default=10000, help="最大导出条数（默认10000）")
    export_csv_parser.set_defaults(func=cmd_export_csv)

    # atc 命令
    atc_list_parser = subparsers.add_parser("atc", help="ATC药品编码映射表管理（查看、搜索、添加自定义映射）")
    atc_subparsers = atc_list_parser.add_subparsers(dest="atc_command", help="ATC子命令：list查看、search搜索、add添加")

    list_parser = atc_subparsers.add_parser("list", help="列出ATC映射表（内置128条+用户添加）")
    list_parser.add_argument("--limit", "-n", type=int, default=50, help="返回条数（默认50）")
    list_parser.set_defaults(func=cmd_atc_list)

    search_parser = atc_subparsers.add_parser("search", help="搜索ATC映射（支持按药品名、ATC编码关键词）")
    search_parser.add_argument("keyword", help="搜索关键词")
    search_parser.set_defaults(func=cmd_atc_search)

    add_parser = atc_subparsers.add_parser("add", help="添加自定义ATC映射（持久化到数据库）")
    add_parser.add_argument("--drug-code", required=True, help="药品代码（唯一标识）")
    add_parser.add_argument("--drug-name", required=True, help="药品名称（标准中文名）")
    add_parser.add_argument("--atc-code", required=True, help="ATC编码（如 C09AA05，格式：字母+数字+字母+数字）")
    add_parser.add_argument("--category", help="药品分类（可选，如'降压药'、'抗生素'）")
    add_parser.set_defaults(func=cmd_atc_add)

    # query 命令
    query_parser = subparsers.add_parser("query", help="处方数据多维度查询（患者、药品、科室）")
    query_subparsers = query_parser.add_subparsers(dest="query_type", help="查询类型：patient按患者、drug按药品、department按科室")

    patient_parser = query_subparsers.add_parser("patient", help="按患者ID查询该患者所有处方记录")
    patient_parser.add_argument("patient_id", help="患者ID（如 P001）")
    patient_parser.set_defaults(func=cmd_query_patient)

    drug_parser = query_subparsers.add_parser("drug", help="按药品名模糊搜索所有使用记录")
    drug_parser.add_argument("drug_name", help="药品名称（支持模糊匹配）")
    drug_parser.set_defaults(func=cmd_query_drug)

    dept_parser = query_subparsers.add_parser("department", help="按科室名查询处方汇总统计")
    dept_parser.add_argument("department", help="科室名称（支持模糊匹配）")
    dept_parser.set_defaults(func=cmd_query_department)

    # 如果没有子命令，打印帮助

    args = parser.parse_args()

    # 如果没有子命令，打印帮助
    if not args.command:
        print_banner()
        parser.print_help()
        return 0

    # 初始化数据库
    try:
        init_database()
    except Exception as e:
        console.print(f"[red]数据库初始化失败: {e}[/red]")
        return 1

    # 执行子命令
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

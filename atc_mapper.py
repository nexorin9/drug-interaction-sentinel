"""
跨科室重复用药风险检测 - ATC编码映射管理模块
提供药品ATC编码查询、模糊匹配和扩展管理功能
"""

import re
import sqlite3
from typing import Optional, List, Tuple
from pathlib import Path
from config import DB_PATH
from db_models import get_connection


# ========== 内置ATC映射表（50+常见药品） ==========
# ATC编码前5位用于同类药品判定
BUILTIN_ATC_MAPPINGS = {
    # 心血管系统 (C)
    "氨氯地平": ("C08CA01", "氨氯地平", "钙通道阻滞剂"),
    "硝苯地平": ("C08CA05", "硝苯地平", "钙通道阻滞剂"),
    "贝那普利": ("C09AA05", "贝那普利", "ACE抑制剂"),
    "厄贝沙坦": ("C09CA04", "厄贝沙坦", "血管紧张素II拮抗剂"),
    "美托洛尔": ("C07AB02", "美托洛尔", "β受体阻滞剂"),
    "比索洛尔": ("C07AB07", "比索洛尔", "β受体阻滞剂"),
    "阿托伐他汀": ("C10AA05", "阿托伐他汀", "他汀类降脂药"),
    "辛伐他汀": ("C10AA01", "辛伐他汀", "他汀类降脂药"),
    "瑞舒伐他汀": ("C10AA07", "瑞舒伐他汀", "他汀类降脂药"),
    "螺内酯": ("C03DA01", "螺内酯", "保钾利尿剂"),
    "呋塞米": ("C03CA01", "呋塞米", "袢利尿剂"),
    "氢氯噻嗪": ("C03AA03", "氢氯噻嗪", "噻嗪类利尿剂"),
    "地高辛": ("C01AA05", "地高辛", "强心苷"),
    "胺碘酮": ("C01BD01", "胺碘酮", "抗心律失常药"),
    "单硝酸异山梨酯": ("C01DA14", "单硝酸异山梨酯", "硝酸酯类"),
    "氯吡格雷": ("B01AC04", "氯吡格雷", "抗血小板药"),
    "替格瑞洛": ("B01AC24", "替格瑞洛", "抗血小板药"),

    # 神经系统 (N)
    "阿司匹林": ("N02BA01", "阿司匹林", "水杨酸类镇痛药"),
    "对乙酰氨基酚": ("N02BE01", "对乙酰氨基酚", "苯胺类解热镇痛药"),
    "布洛芬": ("N02BG02", "布洛芬", "丙酸类解热镇痛药"),
    "曲马多": ("N02AX02", "曲马多", "中枢性镇痛药"),
    "吗啡": ("N02AA01", "吗啡", "阿片类镇痛药"),
    "芬太尼": ("N01AH02", "芬太尼", "麻醉性镇痛药"),
    "地佐辛": ("N02AX03", "地佐辛", "混合型镇痛药"),
    "加巴喷丁": ("N02AX06", "加巴喷丁", "抗癫痫/镇痛药"),
    "普瑞巴林": ("N02AX08", "普瑞巴林", "抗癫痫/镇痛药"),
    "卡马西平": ("N03AF01", "卡马西平", "抗癫痫药"),
    "丙戊酸钠": ("N03AG01", "丙戊酸钠", "抗癫痫药"),
    "左乙拉西坦": ("N03AX14", "左乙拉西坦", "抗癫痫药"),
    "奥卡西平": ("N03AF02", "奥卡西平", "抗癫痫药"),
    "氯硝西泮": ("N03AC01", "氯硝西泮", "苯二氮卓类抗癫痫药"),
    "阿普唑仑": ("N05BA04", "阿普唑仑", "苯二氮卓类抗焦虑药"),
    "艾司唑仑": ("N05CD02", "艾司唑仑", "苯二氮卓类催眠药"),
    "地西泮": ("N05CD01", "地西泮", "苯二氮卓类安定药"),
    "舍曲林": ("N06AB06", "舍曲林", "SSRI抗抑郁药"),
    "帕罗西汀": ("N06AB05", "帕罗西汀", "SSRI抗抑郁药"),
    "氟哌噻吨": ("N05AF05", "氟哌噻吨", "抗精神病药"),
    "奥氮平": ("N05AH03", "奥氮平", "非典型抗精神病药"),
    "喹硫平": ("N05AH04", "喹硫平", "非典型抗精神病药"),
    "利培酮": ("N05AX08", "利培酮", "非典型抗精神病药"),
    "多奈哌齐": ("N06DA02", "多奈哌齐", "胆碱酯酶抑制剂"),
    "美金刚": ("N06DX01", "美金刚", "NMDA受体拮抗剂"),

    # 消化系统 (A)
    "奥美拉唑": ("A02BC01", "奥美拉唑", "质子泵抑制剂"),
    "泮托拉唑": ("A02BC02", "泮托拉唑", "质子泵抑制剂"),
    "兰索拉唑": ("A02BC03", "兰索拉唑", "质子泵抑制剂"),
    "雷贝拉唑": ("A02BC04", "雷贝拉唑", "质子泵抑制剂"),
    "埃索美拉唑": ("A02BC05", "埃索美拉唑", "质子泵抑制剂"),
    "铝碳酸镁": ("A02AD01", "铝碳酸镁", "抗酸药"),
    "泮托拉唑钠": ("A02BC02", "泮托拉唑", "质子泵抑制剂"),
    "莫沙必利": ("A03FA02", "莫沙必利", "促胃肠动力药"),
    "多潘立酮": ("A03FA03", "多潘立酮", "促胃肠动力药"),
    "甲氧氯普胺": ("A03FA01", "甲氧氯普胺", "促胃肠动力药"),
    "蒙脱石散": ("A07BC01", "蒙脱石散", "止泻药"),
    "双歧杆菌": ("A07FA01", "双歧杆菌", "微生态制剂"),
    "枯草杆菌": ("A07FA02", "枯草杆菌", "微生态制剂"),
    "乳果糖": ("A06AD11", "乳果糖", "泻药"),
    "还原型谷胱甘肽": ("A05BA01", "还原型谷胱甘肽", "保肝药"),

    # 抗感染药 (J)
    "头孢呋辛": ("J01DC02", "头孢呋辛", "第二代头孢菌素"),
    "头孢曲松": ("J01DD04", "头孢曲松", "第三代头孢菌素"),
    "头孢哌酮": ("J01DD12", "头孢哌酮", "第三代头孢菌素"),
    "头孢他啶": ("J01DD02", "头孢他啶", "第三代头孢菌素"),
    "头孢克洛": ("J01DC04", "头孢克洛", "第二代头孢菌素"),
    "阿莫西林": ("J01CA04", "阿莫西林", "青霉素类"),
    "阿莫西林克拉维酸钾": ("J01CR02", "阿莫西林克拉维酸钾", "青霉素类+酶抑制剂"),
    "哌拉西林他唑巴坦": ("J01CR05", "哌拉西林他唑巴坦", "青霉素类+酶抑制剂"),
    "左氧氟沙星": ("J01MA12", "左氧氟沙星", "氟喹诺酮类"),
    "莫西沙星": ("J01MA15", "莫西沙星", "氟喹诺酮类"),
    "阿奇霉素": ("J01FA10", "阿奇霉素", "大环内酯类"),
    "克拉霉素": ("J01FA09", "克拉霉素", "大环内酯类"),
    "罗红霉素": ("J01FA06", "罗红霉素", "大环内酯类"),
    "甲硝唑": ("J01XD01", "甲硝唑", "抗厌氧菌药"),
    "替硝唑": ("J01XD02", "替硝唑", "抗厌氧菌药"),
    "氟康唑": ("J02AC01", "氟康唑", "抗真菌药"),
    "伏立康唑": ("J02AC03", "伏立康唑", "抗真菌药"),
    "利巴韦林": ("J05AP01", "利巴韦林", "抗病毒药"),
    "奥司他韦": ("J05AH02", "奥司他韦", "抗流感病毒药"),
    "阿昔洛韦": ("J05AB01", "阿昔洛韦", "抗病毒药"),
    "更昔洛韦": ("J05AB06", "更昔洛韦", "抗病毒药"),
    "恩替卡韦": ("J05BF01", "恩替卡韦", "抗乙肝病毒药"),
    "替比夫定": ("J05BF01", "替比夫定", "抗乙肝病毒药"),
    "替诺福韦": ("J05AF08", "替诺福韦", "抗病毒药"),

    # 呼吸系统 (R)
    "氨溴索": ("R05CB06", "氨溴索", "祛痰药"),
    "溴己新": ("R05CB02", "溴己新", "祛痰药"),
    "乙酰半胱氨酸": ("R05CB01", "乙酰半胱氨酸", "祛痰药"),
    "复方甘草": ("R05FA02", "复方甘草", "镇咳祛痰复方制剂"),
    "右美沙芬": ("R05DA09", "右美沙芬", "镇咳药"),
    "可待因": ("R05DA04", "可待因", "镇咳药"),
    "孟鲁司特": ("R03DC03", "孟鲁司特", "白三烯受体拮抗剂"),
    "布地奈德": ("R03AK02", "布地奈德", "吸入性糖皮质激素"),
    "沙丁胺醇": ("R03AC02", "沙丁胺醇", "β2受体激动剂"),
    "特布他林": ("R03AC03", "特布他林", "β2受体激动剂"),
    "异丙托溴铵": ("R03BB01", "异丙托溴铵", "抗胆碱能支气管扩张剂"),
    "茶碱": ("R03DA04", "茶碱", "茶碱类支气管扩张剂"),

    # 内分泌系统 (H)
    "二甲双胍": ("A10BA02", "二甲双胍", "双胍类降糖药"),
    "格列齐特": ("A10BB09", "格列齐特", "磺脲类降糖药"),
    "格列美脲": ("A10BB12", "格列美脲", "磺脲类降糖药"),
    "瑞格列奈": ("A10BX02", "瑞格列奈", "非磺脲类促泌剂"),
    "阿卡波糖": ("A10BF01", "阿卡波糖", "α-葡萄糖苷酶抑制剂"),
    "西格列汀": ("A10BH01", "西格列汀", "DPP-4抑制剂"),
    "利拉鲁肽": ("A10BJ01", "利拉鲁肽", "GLP-1受体激动剂"),
    "胰岛素": ("A10AB01", "胰岛素", "胰岛素类降糖药"),
    "甘精胰岛素": ("A10AE04", "甘精胰岛素", "长效胰岛素类似物"),
    "地特胰岛素": ("A10AE05", "地特胰岛素", "长效胰岛素类似物"),
    "甲亢": ("H03BA01", "甲亢", "抗甲状腺药"),
    "甲巯咪唑": ("H03BB01", "甲巯咪唑", "硫脲类抗甲状腺药"),
    "左甲状腺素钠": ("H03AA01", "左甲状腺素钠", "甲状腺激素"),

    # 肌肉骨骼系统 (M)
    "对乙酰氨基酚": ("N02BE01", "对乙酰氨基酚", "解热镇痛药"),
    "双氯芬酸": ("M01AB05", "双氯芬酸", "非甾体抗炎药"),
    "塞来昔布": ("M01AH01", "塞来昔布", "COX-2抑制剂"),
    "洛索洛芬": ("M01AG01", "洛索洛芬", "非甾体抗炎药"),
    "依托考昔": ("M01AH02", "依托考昔", "COX-2抑制剂"),
    "氨基葡萄糖": ("M01AX05", "氨基葡萄糖", "骨关节用药"),
    "碳酸钙D3": ("A12AA04", "碳酸钙D3", "钙补充剂"),
    "骨化三醇": ("A11CC03", "骨化三醇", "维生素D类似物"),

    # 血液系统 (B)
    "琥珀酸亚铁": ("B03AA02", "琥珀酸亚铁", "铁剂"),
    "多糖铁": ("B03AC02", "多糖铁", "铁剂"),
    "叶酸": ("B03BB01", "叶酸", "叶酸类抗贫血药"),
    "维生素B12": ("B03BB01", "维生素B12", "维生素类抗贫血药"),
    "重组人促红素": ("B03XA01", "重组人促红素", "抗贫血药"),

    # 泌尿系统 (G)
    "坦索罗辛": ("G04CA03", "坦索罗辛", "α受体阻滞剂"),
    "非那雄胺": ("G04CB01", "非那雄胺", "5α-还原酶抑制剂"),
    "托特罗定": ("G04BD07", "托特罗定", "M受体拮抗剂"),
    "索利那新": ("G04BD08", "索利那新", "M受体拮抗剂"),

    # 眼科 (S)
    "左氧氟沙星滴眼液": ("S01AE05", "左氧氟沙星", "氟喹诺酮类眼用制剂"),
    "妥布霉素滴眼液": ("S01AA12", "妥布霉素", "氨基糖苷类眼用制剂"),
    "阿昔洛韦滴眼液": ("S01AD03", "阿昔洛韦", "抗病毒眼用制剂"),

    # 皮肤科 (D)
    "莫匹罗星": ("D06AX09", "莫匹罗星", "外用抗菌药"),
    "卤米松": ("D07AB02", "卤米松", "外用糖皮质激素"),
    "维A酸": ("D10AD01", "维A酸", "维A酸类抗痤疮药"),
}


def get_atc_code(drug_name_or_code: str) -> Optional[Tuple[str, str, str]]:
    """
    根据药品名称或药品代码获取ATC编码信息

    Args:
        drug_name_or_code: 药品名称（支持模糊匹配）或药品代码

    Returns:
        (atc_code, drug_name, category) 元组，未找到返回None
    """
    if not drug_name_or_code or not isinstance(drug_name_or_code, str):
        return None

    search_term = drug_name_or_code.strip()

    # 1. 先尝试精确匹配内置映射表（按药品名）
    for name, (atc_code, std_name, category) in BUILTIN_ATC_MAPPINGS.items():
        if name == search_term:
            return (atc_code, std_name, category)

    # 2. 尝试模糊匹配（包含关系）
    fuzzy_results = []
    search_lower = search_term.lower()
    for name, (atc_code, std_name, category) in BUILTIN_ATC_MAPPINGS.items():
        if search_lower in name.lower() or name.lower() in search_lower:
            fuzzy_results.append((atc_code, std_name, category))

    if len(fuzzy_results) == 1:
        return fuzzy_results[0]
    elif len(fuzzy_results) > 1:
        # 多个匹配时返回第一个（最短匹配优先）
        fuzzy_results.sort(key=lambda x: len(x[1]))
        return fuzzy_results[0]

    # 3. 尝试从数据库查询
    db_result = _get_atc_from_db(search_term)
    if db_result:
        return db_result

    # 4. 正则表达式模糊匹配（分词匹配）
    regex_result = _regex_fuzzy_match(search_term)
    if regex_result:
        return regex_result

    return None


def _regex_fuzzy_match(search_term: str) -> Optional[Tuple[str, str, str]]:
    """
    使用正则表达式进行分词模糊匹配

    将搜索词分词后，匹配每个分词对应的药品
    """
    # 常见分词模式
    patterns = [
        r'([\u4e00-\u9fa5]+)',  # 中文
        r'(\d+)',               # 数字
        r'([a-zA-Z]+)',         # 英文
    ]

    tokens = []
    for pattern in patterns:
        tokens.extend(re.findall(pattern, search_term))

    if not tokens:
        return None

    # 过滤掉太短的词
    tokens = [t for t in tokens if len(t) >= 2]

    if not tokens:
        return None

    # 查找包含任一分词的药品
    for token in tokens:
        token_lower = token.lower()
        for name, (atc_code, std_name, category) in BUILTIN_ATC_MAPPINGS.items():
            if token_lower in name.lower() or name.lower() in token_lower:
                return (atc_code, std_name, category)

    return None


def _get_atc_from_db(drug_identifier: str) -> Optional[Tuple[str, str, str]]:
    """
    从数据库查询ATC映射

    Args:
        drug_identifier: 药品名称或药品代码

    Returns:
        (atc_code, drug_name, category) 元组，未找到返回None
    """
    try:
        conn = get_connection()
        cursor = conn.cursor()

        # 尝试按药品代码查询
        cursor.execute(
            "SELECT atc_code, drug_name, COALESCE(category, '') FROM atc_mapping WHERE drug_code = ?",
            (drug_identifier,)
        )
        row = cursor.fetchone()
        if row:
            conn.close()
            return (row[0], row[1], row[2])

        # 尝试按药品名称模糊查询
        cursor.execute(
            "SELECT atc_code, drug_name, COALESCE(category, '') FROM atc_mapping WHERE drug_name LIKE ?",
            (f"%{drug_identifier}%",)
        )
        rows = cursor.fetchall()
        conn.close()

        if len(rows) == 1:
            row = rows[0]
            return (row[0], row[1], row[2])
        elif len(rows) > 1:
            # 返回第一个
            row = rows[0]
            return (row[0], row[1], row[2])

    except Exception as e:
        print(f"数据库查询ATC映射失败: {e}")

    return None


def add_atc_mapping(drug_code: str, drug_name: str, atc_code: str, category: str = "") -> bool:
    """
    添加自定义ATC映射到数据库

    Args:
        drug_code: 药品代码
        drug_name: 药品名称
        atc_code: ATC编码
        category: 药品分类（可选）

    Returns:
        是否添加成功
    """
    if not all([drug_code, drug_name, atc_code]):
        print("错误: 药品代码、名称和ATC编码不能为空")
        return False

    # 验证ATC编码格式（应为字母和数字组合）
    if not re.match(r'^[A-Z]\d{2}[A-Z]{2}\d{2}$', atc_code):
        print(f"警告: ATC编码格式可能不正确: {atc_code}")
        # 不拒绝，继续添加

    try:
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT OR REPLACE INTO atc_mapping (drug_code, drug_name, atc_code, category)
            VALUES (?, ?, ?, ?)
            """,
            (drug_code, drug_name, atc_code, category)
        )

        conn.commit()
        conn.close()
        print(f"成功添加ATC映射: {drug_name} -> {atc_code}")
        return True

    except Exception as e:
        print(f"添加ATC映射失败: {e}")
        return False


def list_atc_mappings(limit: int = 50, offset: int = 0) -> List[Tuple[str, str, str, str]]:
    """
    列出ATC映射（内置+数据库）

    Args:
        limit: 返回数量限制
        offset: 偏移量

    Returns:
        [(drug_code, drug_name, atc_code, source)] 列表，source为"builtin"或"db"
    """
    results = []

    # 添加内置映射
    for name, (atc_code, std_name, category) in sorted(BUILTIN_ATC_MAPPINGS.items()):
        results.append((name, std_name, atc_code, "builtin"))

    # 添加数据库映射
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT drug_code, drug_name, atc_code, COALESCE(category, '') FROM atc_mapping ORDER BY drug_name"
        )
        db_mappings = cursor.fetchall()
        conn.close()

        # 合并，排除与内置重复的
        builtin_names = set(name.lower() for name in BUILTIN_ATC_MAPPINGS.keys())
        for row in db_mappings:
            if row[1].lower() not in builtin_names:
                results.append((row[0], row[1], row[2], "db"))

    except Exception as e:
        print(f"查询数据库ATC映射失败: {e}")

    # 应用分页
    return results[offset:offset + limit]


def search_atc_mappings(keyword: str) -> List[Tuple[str, str, str, str]]:
    """
    搜索ATC映射

    Args:
        keyword: 搜索关键词

    Returns:
        [(drug_code, drug_name, atc_code, source)] 列表
    """
    if not keyword:
        return []

    keyword_lower = keyword.lower()
    results = []

    # 搜索内置映射
    for name, (atc_code, std_name, category) in BUILTIN_ATC_MAPPINGS.items():
        if keyword_lower in name.lower() or keyword_lower in std_name.lower() or keyword_lower in atc_code.lower():
            results.append((name, std_name, atc_code, "builtin"))

    # 搜索数据库映射
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT drug_code, drug_name, atc_code, COALESCE(category, '')
            FROM atc_mapping
            WHERE drug_name LIKE ? OR atc_code LIKE ? OR drug_code LIKE ?
            """,
            (f"%{keyword}%", f"%{keyword}%", f"%{keyword}%")
        )
        db_results = cursor.fetchall()
        conn.close()

        # 合并
        builtin_atc = set(atc for atc, _, _ in BUILTIN_ATC_MAPPINGS.values())
        for row in db_results:
            if row[2] not in builtin_atc:  # 避免重复
                results.append((row[0], row[1], row[2], "db"))

    except Exception as e:
        print(f"搜索ATC映射失败: {e}")

    return results


def get_atc_prefix(atc_code: str, prefix_len: int = 5) -> str:
    """
    获取ATC编码的前N位（用于同类药品判定）

    Args:
        atc_code: 完整ATC编码
        prefix_len: 前缀长度，默认5位

    Returns:
        ATC编码前缀
    """
    if not atc_code:
        return ""
    return atc_code[:min(prefix_len, len(atc_code))]


def initialize_builtin_mappings_in_db() -> int:
    """
    将内置ATC映射批量导入数据库（用于扩展查询）

    Returns:
        导入的记录数
    """
    count = 0
    try:
        conn = get_connection()
        cursor = conn.cursor()

        for name, (atc_code, std_name, category) in BUILTIN_ATC_MAPPINGS.items():
            cursor.execute(
                """
                INSERT OR IGNORE INTO atc_mapping (drug_code, drug_name, atc_code, category)
                VALUES (?, ?, ?, ?)
                """,
                (name, std_name, atc_code, category)
            )
            count += 1

        conn.commit()
        conn.close()
        print(f"已导入 {count} 条内置ATC映射到数据库")

    except Exception as e:
        print(f"批量导入ATC映射失败: {e}")

    return count


if __name__ == "__main__":
    # 测试代码
    print("=" * 50)
    print("ATC编码映射测试")
    print("=" * 50)

    test_drugs = [
        "氨氯地平",
        "奥美拉唑",
        "头孢曲松",
        "阿司匹林",
        "二甲双胍",
        "左氧氟沙星",
        "美托洛尔",
    ]

    print(f"\n内置映射表共 {len(BUILTIN_ATC_MAPPINGS)} 条记录\n")

    for drug in test_drugs:
        result = get_atc_code(drug)
        if result:
            print(f"[OK] {drug}: {result[0]} ({result[1]}) - {result[2]}")
        else:
            print(f"[NOT FOUND] {drug}")

    print("\n" + "=" * 50)
    print("搜索测试: '他汀'")
    results = search_atc_mappings("他汀")
    for r in results:
        print(f"  {r[1]}: {r[2]}")

    print("\n" + "=" * 50)
    print("搜索测试: '头孢'")
    results = search_atc_mappings("头孢")
    for r in results:
        print(f"  {r[1]}: {r[2]}")
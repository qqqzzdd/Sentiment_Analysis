# backend/config.py
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

NEWS_PATH = DATA_DIR / "news.jsonl"
ANALYSIS_PATH = DATA_DIR / "analysis.jsonl"
DB_PATH = DATA_DIR / "News.db"
BOND_XLSX = DATA_DIR / "GovernmentBonds.xlsx"
INDEX_PATH = DATA_DIR / "faiss.index"
ID_MAP_PATH = DATA_DIR / "id_map.json"

# 收益率向量索引路径（按期限存储）
YIELD_INDEX_DIR = DATA_DIR / "yield_indices"

# 期限映射：中文 -> 数据库字段名
PERIOD_MAP = {
    "3月": "m3",
    "6月": "m6",
    "1年": "y1",
    "2年": "y2",
    "3年": "y3",
    "5年": "y5",
    "7年": "y7",
    "10年": "y10",
    "30年": "y30",
}

# 反向映射：数据库字段名 -> 中文
PERIOD_REVERSE_MAP = {v: k for k, v in PERIOD_MAP.items()}

# ========== 分析模型配置 ==========
# 模型优先级：按顺序查询分析结果，优先级从高到低
# 格式: [模型名称1, 模型名称2, ...]
ANALYSIS_MODEL_PRIORITY = [
    "deepseek",  # DeepSeek API分析（优先级最高）
    "default",  # 默认占位分析（优先级最低）
]

# 模型配置：定义每个模型的元信息
ANALYSIS_MODELS = {
    "deepseek": {
        "name": "DeepSeek",
        "description": "基于DeepSeek API的智能分析",
        "enabled": True,
    },
    "default": {
        "name": "默认分析",
        "description": "默认占位分析结果",
        "enabled": True,
    },
}

# ========== 因子定义 ==========
# 预定义的因子列表，AI 分析时只能从此列表中提取因子
# 结构: {category: {subcategory: [(code, name, type), ...]}}
# type: "quantitative" 量化因子, "conceptual" 概念因子

FACTOR_DEFINITIONS = {
    "MACRO": {
        "供给侧": [
            # Quantitative
            ("INDUSTRIAL_VALUE_ADDED", "工业增加值", "quantitative"),
            ("MANUFACTURING_PMI", "制造业PMI", "quantitative"),
            ("BLAST_FURNACE_UTILIZATION", "高炉开工率", "quantitative"),
            ("ELECTRICITY_OUTPUT", "发电量", "quantitative"),
            ("CAPACITY_UTILIZATION", "产能利用率", "quantitative"),
            # Conceptual
            ("PRODUCTION_MOMENTUM", "生产动能强弱", "conceptual"),
            ("NEW_OLD_KINETIC_CONVERSION", "新旧动能转换", "conceptual"),
            ("SUPPLY_CHAIN_STABILITY", "供应链稳定性", "conceptual"),
        ],
        "需求侧": [
            # Quantitative
            ("RETAIL_SALES", "社零总额", "quantitative"),
            ("REAL_ESTATE_INVESTMENT", "地产投资", "quantitative"),
            ("INFRASTRUCTURE_INVESTMENT", "基建投资", "quantitative"),
            ("EXPORT_VALUE", "出口金额", "quantitative"),
            ("IMPORT_DATA", "进口数据", "quantitative"),
            # Conceptual
            ("CONSUMER_CONFIDENCE", "消费信心", "conceptual"),
            ("REAL_ESTATE_EXPECTATION", "地产预期", "conceptual"),
            ("EXTERNAL_DEMAND_RESILIENCE", "外需韧性", "conceptual"),
            ("DOMESTIC_DEMAND_RECOVERY", "内需修复成色", "conceptual"),
        ],
        "通胀信号": [
            # Quantitative
            ("CPI", "CPI", "quantitative"),
            ("PPI", "PPI", "quantitative"),
            ("CORE_CPI", "核心CPI", "quantitative"),
            ("PORK_PRICE", "猪肉价格", "quantitative"),
            ("OIL_PRICE", "油价", "quantitative"),
            ("NANHUA_COMMODITY_INDEX", "南华商品指数", "quantitative"),
            # Conceptual
            ("INFLATION_EXPECTATION", "通胀预期", "conceptual"),
            ("STAGFLATION_CONCERN", "滞胀担忧", "conceptual"),
            ("LIVING_COST_PRESSURE", "生活成本压力", "conceptual"),
            ("COST_PASS_THROUGH", "成本传导效应", "conceptual"),
        ],
        "信用环境": [
            # Quantitative
            ("TSF_GROWTH", "社融增速", "quantitative"),
            ("M1_M2_GROWTH", "M1/M2增速", "quantitative"),
            ("M1_M2_SPREAD", "M1-M2剪刀差", "quantitative"),
            ("BILL_FINANCING_RATIO", "票据融资占比", "quantitative"),
            ("NEW_LOANS", "新增贷款", "quantitative"),
            # Conceptual
            ("CREDIT_EASING_EXPECTATION", "宽信用预期", "conceptual"),
            ("FUND_ACTIVATION", "资金活化程度", "conceptual"),
            ("FINANCING_DEMAND_RECOVERY", "融资需求回暖", "conceptual"),
        ],
        "库存周期": [
            # Quantitative
            ("INVENTORY_YOY", "工业企业成品库存同比", "quantitative"),
            ("INVENTORY_TURNOVER_DAYS", "产成品周转天数", "quantitative"),
            ("SALES_RATIO", "产销率", "quantitative"),
            # Conceptual
            ("INVENTORY_CYCLE_STAGE", "主动补库/被动去库阶段识别", "conceptual"),
            ("INVENTORY_BUILDUP_CONCERN", "库存积压担忧", "conceptual"),
        ],
        "劳动力市场": [
            # Quantitative
            ("URBAN_UNEMPLOYMENT_RATE", "城镇调查失业率", "quantitative"),
            ("NEW_EMPLOYMENT", "新增就业人数", "quantitative"),
            ("JOB_VACANCY_RATIO", "求人倍率", "quantitative"),
            # Conceptual
            ("LABOR_MARKET_RESILIENCE", "劳动力市场韧性", "conceptual"),
            ("WAGE_GROWTH_EXPECTATION", "薪资增长预期", "conceptual"),
            ("EMPLOYMENT_QUALITY", "就业质量评价", "conceptual"),
        ],
    },
    "POLICY": {
        "货币政策工具操作": [
            # Quantitative
            ("OMO_RATE", "OMO利率", "quantitative"),
            ("MLF_NET_INJECTION", "MLF净投放量", "quantitative"),
            ("RRR", "存准率", "quantitative"),
            ("PSL", "PSL", "quantitative"),
            ("M0_M1_M2_GROWTH", "M0/M1/M2增速", "quantitative"),
            # Conceptual
            ("RATE_CUT_EXPECTATION", "降息/降准预期", "conceptual"),
            ("WINDOW_GUIDANCE", "窗口指导", "conceptual"),
            ("OMO_VOLUME_SIGNAL", "公开市场操作放量/收缩语义", "conceptual"),
        ],
        "财政政策与债务管理": [
            # Quantitative
            ("GOV_BOND_NET_FINANCING", "政府债净融资额", "quantitative"),
            ("DEFICIT_RATIO", "赤字率安排", "quantitative"),
            ("LOCAL_GOV_BOND_LIMIT", "地方政府债限额", "quantitative"),
            ("FISCAL_EXPENDITURE_PACE", "财政支出节奏", "quantitative"),
            # Conceptual
            ("SPECIAL_BOND_ISSUANCE_EXPECTATION", "特别国债发行预期", "conceptual"),
            ("DEBT_RESOLUTION_PLAN", "化债方案（债务置换）", "conceptual"),
            ("FISCAL_POLICY_STANCE", "积极/紧缩财政定调", "conceptual"),
        ],
        "监管政策与制度变革": [
            # Quantitative
            ("WEALTH_MGMT_SCALE_CHANGE", "理财规模变动", "quantitative"),
            ("NCD_QUOTA", "同业存单额度", "quantitative"),
            ("CAPITAL_ADEQUACY_RATIO", "资本充足率指标", "quantitative"),
            ("LEVERAGE_LIMIT", "杠杆率上限", "quantitative"),
            # Conceptual
            ("ASSET_MGMT_REGULATION_REVISION", "资管新规修订", "conceptual"),
            ("ANTI_IDLING_POLICY", "防空转", "conceptual"),
            ("DELEVERAGING_POLICY", "去杠杆", "conceptual"),
            ("STRICT_REGULATION_DIRECTION", "严监管导向", "conceptual"),
            ("DEPOSIT_RATE_CEILING_REGULATION", "存款利率上限监管", "conceptual"),
        ],
        "政策表态与预期引导": [
            # Quantitative
            ("PBOC_HAWKISH_DOVISH_INDEX", "央行鹰鸽指数得分", "quantitative"),
            ("MEETING_MINUTES_KEYWORD_FREQ", "会议纪要关键词频率", "quantitative"),
            # Conceptual
            ("MONETARY_POLICY_REPORT_TONE", "货币政策执行报告定调", "conceptual"),
            ("FORWARD_GUIDANCE", "预期引导（Forward Guidance）", "conceptual"),
            ("LIQUIDITY_QUALITATIVE_DESC", "对流动性的定性描述", "conceptual"),
        ],
    },
    "MARKET": {
        "一级市场发行": [
            # Quantitative
            ("BID_TO_COVER_RATIO", "全场认购倍数", "quantitative"),
            ("MARGINAL_BID_RATIO", "边际倍数", "quantitative"),
            ("FINAL_COUPON_RATE", "最终票面利率", "quantitative"),
            ("ISSUANCE_SIZE", "发行规模", "quantitative"),
            ("SUBSCRIBER_DISTRIBUTION", "认购群体分布（银行/非银）", "quantitative"),
            # Conceptual
            ("INSTITUTIONAL_ALLOCATION_WILLINGNESS", "机构配置意愿强弱", "conceptual"),
            (
                "PRIMARY_SECONDARY_PRICING_ANCHOR",
                "一级对二级的定价锚定效应",
                "conceptual",
            ),
            ("AUCTION_HEAT_EXPECTATION", "招标热度预期", "conceptual"),
        ],
        "资金面与流动性": [
            # Quantitative
            ("DR001_DR007", "DR001/DR007", "quantitative"),
            ("R_DR_SPREAD", "R-DR利差（非银-银行）", "quantitative"),
            ("REPO_VOLUME", "回购成交量", "quantitative"),
            ("BIG_BANK_NET_LENDING", "大行资金净拆出量", "quantitative"),
            # Conceptual
            ("FUNDING_SENTIMENT", "资金面情绪", "conceptual"),
            ("QUARTER_END_TENSION_EXPECTATION", "跨季/跨节紧张预期", "conceptual"),
            ("LIQUIDITY_ADEQUACY", "流动性合理充裕感", "conceptual"),
        ],
        "机构行为与情绪": [
            # Quantitative
            ("COMMERCIAL_BANK_NET_BUY", "商业银行净买入额", "quantitative"),
            (
                "WEALTH_MGMT_FUND_DURATION_CHANGE",
                "理财/公募基金久期变动",
                "quantitative",
            ),
            ("LEVERAGE_RATIO_INDICATOR", "杠杆率指标", "quantitative"),
            ("FOREIGN_INSTITUTION_HOLDING_CHANGE", "境外机构增减持", "quantitative"),
            # Conceptual
            ("UNDERWEIGHT_PRESSURE", "欠配压力", "conceptual"),
            ("PROFIT_TAKING_INTENTION", "止盈盘意向", "conceptual"),
            ("TRADING_CROWDEDNESS", "交易拥挤度", "conceptual"),
            ("BIG_BANK_BEHAVIOR_SHIFT", "大行行为转向信号（买转卖）", "conceptual"),
        ],
        "微观结构与曲线": [
            # Quantitative
            ("YIELD_SPREAD_10Y_2Y", "10Y-2Y利差", "quantitative"),
            ("TURNOVER_RATE", "换手率", "quantitative"),
            ("KEY_TENOR_ACTIVE_BOND_PRICE", "关键期限活跃券成交价", "quantitative"),
            ("SELL_BUY_ORDER_RATIO", "卖出/买入申报比", "quantitative"),
            # Conceptual
            ("CURVE_SHAPE_EXPECTATION", "曲线形态预期（牛陡/熊平）", "conceptual"),
            ("PATTERN_MATCHING", "形态学匹配", "conceptual"),
            ("TRADING_FRICTION_COST", "交易摩擦成本", "conceptual"),
        ],
    },
    "NEWS": {
        "全球市场溢出": [
            # Quantitative
            ("US_TREASURY_YIELD", "美债收益率", "quantitative"),
            ("USD_INDEX", "美元指数", "quantitative"),
            ("CN_US_SPREAD", "中外利差", "quantitative"),
            # Conceptual
            ("FED_RATE_EXPECTATION", "美联储议息预期", "conceptual"),
            ("GLOBAL_LIQUIDITY_TRANSMISSION", "全球流动性传导", "conceptual"),
            ("OVERSEAS_INFLATION_CONCERN", "海外通胀担忧", "conceptual"),
        ],
        "地缘政治与避险": [
            # Quantitative
            ("SAFE_HAVEN_PREMIUM", "避险资产溢价", "quantitative"),
            ("GOLD_PRICE_VOLATILITY", "金价波动", "quantitative"),
            ("VIX_INDEX", "VIX指数", "quantitative"),
            # Conceptual
            ("WAR_CONFLICT", "局部战争/冲突", "conceptual"),
            ("INTERNATIONAL_SANCTIONS", "国际制裁", "conceptual"),
            ("GEOPOLITICAL_TENSION_ESCALATION", "地缘紧张局势升级", "conceptual"),
        ],
        "信用风险事件": [
            # Quantitative
            ("DEFAULT_AMOUNT", "违约金额", "quantitative"),
            ("SPREAD_SUDDEN_CHANGE", "利差突变", "quantitative"),
            ("CDS_PRICE", "CDS价格", "quantitative"),
            # Conceptual
            ("SYSTEMIC_FINANCIAL_PRESSURE", "系统性金融压力", "conceptual"),
            ("MAJOR_ENTITY_DEFAULT_EXPECTATION", "大型主体违约预期", "conceptual"),
            ("RISK_CONTAGION_CONCERN", "风险扩散担忧", "conceptual"),
        ],
        "突发公共事件": [
            # Quantitative
            ("EVENT_SPECIFIC_METRICS", "视具体事件而定的数值", "quantitative"),
            # Conceptual
            ("MAJOR_REGULATORY_CHANGE", "重大法律法规变动", "conceptual"),
            ("ASYMMETRIC_RISK_WARNING", "非对称风险预警", "conceptual"),
            ("BLACK_SWAN_SHOCK", "黑天鹅冲击", "conceptual"),
        ],
    },
}


def get_all_factors() -> list:
    """
    获取所有因子的扁平列表
    返回: [{"code": str, "name": str, "category": str, "subcategory": str, "factor_type": str}, ...]
    """
    factors = []
    for category, subcategories in FACTOR_DEFINITIONS.items():
        for subcategory, factor_list in subcategories.items():
            for code, name, factor_type in factor_list:
                factors.append(
                    {
                        "code": code,
                        "name": name,
                        "category": category,
                        "subcategory": subcategory,
                        "factor_type": factor_type,
                    }
                )
    return factors


def get_factor_codes() -> set:
    """获取所有因子代码的集合"""
    codes = set()
    for category, subcategories in FACTOR_DEFINITIONS.items():
        for subcategory, factor_list in subcategories.items():
            for code, name, factor_type in factor_list:
                codes.add(code)
    return codes


def get_factor_prompt_text() -> str:
    """
    生成用于 prompt 的因子列表文本
    格式化为 AI 可读的结构化文本
    """
    lines = []
    for category, subcategories in FACTOR_DEFINITIONS.items():
        lines.append(f"\n【{category}】")
        for subcategory, factor_list in subcategories.items():
            lines.append(f"  {subcategory}:")
            quantitative = [f for f in factor_list if f[2] == "quantitative"]
            conceptual = [f for f in factor_list if f[2] == "conceptual"]
            if quantitative:
                lines.append(
                    "    Quantitative（量化）: "
                    + ", ".join([f"{f[0]}({f[1]})" for f in quantitative])
                )
            if conceptual:
                lines.append(
                    "    Conceptual（非量化）: "
                    + ", ".join([f"{f[0]}({f[1]})" for f in conceptual])
                )
    return "\n".join(lines)

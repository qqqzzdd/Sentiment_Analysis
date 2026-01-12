# 国债收益率相似度分析系统

## 概述

本系统实现了基于国债收益率逐日走势的行情相似度分析，并与新闻文本相似度进行多维融合。

## 功能特性

### ✅ 已完成功能

1. **收益率数据库**
   - 从Excel导入收益率数据到SQLite数据库
   - 支持前值填充策略处理非交易日缺失值
   - 支持9个期限：3月、6月、1年、2年、3年、5年、7年、10年、30年

2. **收益率走势特征表**
   - 预计算逐日变化序列（daily_changes）
   - 支持多窗口大小：7、14、30、60天
   - 存储L2范数用于加速相似度计算

3. **行情相似度算法**
   - 基于余弦相似度计算逐日走势相似度
   - 只比较相同期限的收益率走势
   - 支持多期限加权组合

4. **新闻收益率特征**
   - 计算新闻发布前后窗口的收益率走势
   - 支持自定义前后窗口大小

5. **多维相似度融合**
   - 文本相似度（FAISS向量相似度）
   - 收益率走势相似度
   - 组合相似度：α * text_sim + β * yield_trend_sim

6. **API接口**
   - `POST /api/yields/similar` - 行情相似时间段搜索
   - `POST /api/news/similar/multi` - 新闻多维相似度
   - `GET /api/news/{news_id}/yield` - 获取新闻收益率数据

## 安装与初始化

### 1. 安装依赖

```bash
pip install fastapi uvicorn pandas openpyxl numpy sentence-transformers faiss-cpu
```

### 2. 初始化收益率数据库

运行初始化脚本：

```bash
python init_yield_db.py
```

该脚本会：
- 创建收益率相关数据库表
- 从 `data/GovernmentBonds.xlsx` 导入数据
- 预计算所有窗口大小的走势特征（可能需要几分钟）

### 3. 启动后端服务

```bash
uvicorn main:app --reload
```

后端服务将在 `http://127.0.0.1:8000` 启动

### 4. 启动前端服务

```bash
cd frontend
npm install
npm run dev
```

## API 使用示例

### 1. 查找相似时间段

```bash
curl -X POST "http://127.0.0.1:8000/api/yields/similar" \
  -H "Content-Type: application/json" \
  -d '{
    "start_date": "2025-01-01",
    "end_date": "2025-01-14",
    "periods": "10年",
    "top_k": 5
  }'
```

### 2. 新闻多维相似度

```bash
curl -X POST "http://127.0.0.1:8000/api/news/similar/multi" \
  -H "Content-Type: application/json" \
  -d '{
    "news_id": 123,
    "period": "10年",
    "text_weight": 0.6,
    "yield_weight": 0.4,
    "top_k": 5,
    "window_before": 7,
    "window_after": 7
  }'
```

### 3. 获取新闻收益率数据

```bash
curl "http://127.0.0.1:8000/api/news/123/yield?period=10年&window_before=7&window_after=7"
```

## 核心算法说明

### 逐日变化序列

对于收益率序列 `[y1, y2, y3, ..., yn]`，逐日变化序列为：

```
daily_changes = [y2-y1, y3-y2, ..., yn-y(n-1)]
```

长度 = `window_size - 1`

### 余弦相似度

两个逐日变化序列的相似度：

```
sim(X, Y) = (X · Y) / (||X|| * ||Y||)
```

相似度范围：[0, 1]，其中：
- 1.0 表示完全相同的走势
- 0.0 表示完全不相关

### 组合相似度

```
combined_sim = α * text_sim + β * yield_trend_sim
```

默认权重：
- α = 0.6（文本相似度）
- β = 0.4（收益率相似度）

## 数据库表结构

### government_bonds

原始收益率表：

```sql
CREATE TABLE government_bonds (
    date TEXT PRIMARY KEY,
    m3 REAL, m6 REAL, y1 REAL, y2 REAL, y3 REAL,
    y5 REAL, y7 REAL, y10 REAL, y30 REAL
);
```

### yield_trend_features

收益率走势特征表：

```sql
CREATE TABLE yield_trend_features (
    start_date TEXT,
    end_date TEXT,
    window_size INTEGER,
    period TEXT,
    daily_changes TEXT,  -- JSON array
    norm REAL,
    PRIMARY KEY (start_date, end_date, window_size, period)
);
```

### news_yield_trend_features

新闻收益率特征表：

```sql
CREATE TABLE news_yield_trend_features (
    news_id INTEGER PRIMARY KEY,
    period TEXT,
    window_before INTEGER,
    window_after INTEGER,
    daily_changes TEXT,  -- JSON array
    norm REAL,
    period_start TEXT,
    period_end TEXT,
    FOREIGN KEY (news_id) REFERENCES news(id)
);
```

## 运行测试

```bash
python -m pytest tests/test_yield_similarity.py -v
```

## 注意事项

1. **只比较相同期限**：10年期新闻只和10年期历史窗口比较，不允许跨期限混合

2. **相似度定义**：相似度 = 逐日走势相似，不是收益率水平接近。比较的是涨跌节奏、拐点位置、方向一致性

3. **禁止使用Excel**：运行期禁止直接读取Excel，所有数据必须从数据库读取

4. **前值填充**：非交易日缺失值使用前一个有效值填充

5. **性能要求**：行情相似度查询应在2秒内完成（~1000窗口）

## 文件结构

```
.
├── backend/
│   ├── yield_db.py          # 收益率数据库模块
│   ├── yield_similarity.py  # 相似度计算模块
│   ├── vector_store.py      # FAISS向量存储
│   └── ...
├── frontend/
│   └── src/
│       ├── api.ts           # API调用
│       └── ...
├── data/
│   ├── GovernmentBonds.xlsx # 原始收益率数据
│   └── News.db              # SQLite数据库
├── tests/
│   └── test_yield_similarity.py  # 单元测试
├── init_yield_db.py         # 初始化脚本
└── main.py                  # FastAPI主程序
```

## 后续扩展（P1）

- [ ] DTW（动态时间规整）相似度算法
- [ ] 多新闻对比图表
- [ ] 结果缓存（24小时）
- [ ] 更多窗口大小选项

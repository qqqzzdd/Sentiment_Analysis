# 技术报告：债券市场新闻情感分析系统

## 1. 特定新闻文章的分析报告生成

特定新闻的分析报告通过 `backend/analyzer.py` 中的 `analyze_bond_yield()` 函数生成，该函数调用DeepSeek AI进行智能分析。

**提供给AI的焦点内容包括：**
- **新闻正文**：完整的新闻内容作为主要分析对象
- **最相似历史收益率走势**：新闻发布前14个交易日的收益率变化序列，用于识别模式
- **最相似历史事件**：通过文本+收益率相似度查找的历史类似事件，作为参考

**AI分析流程：**
```python
# 构建prompt的示例（简化）
prompt = f"""
分析以下新闻对{period}期国债收益率的影响：

新闻内容：
{news_content}

最相似历史收益率走势（前14天）：
{yield_changes}

最相似历史事件：
{similar_events}

请判断影响方向（正面/负面/中性）、时域（短期/中期/长期）和相关因子。
"""
```

AI返回结构化JSON，包含direction、horizon、reason、factors等字段。

## 2. 文本相似度计算

文本相似度使用 `backend/vector_store.py` 中的FAISS向量搜索引擎计算。

**核心原理：**
- 使用SentenceTransformer模型（"all-MiniLM-L6-v2"）将文本转换为384维向量
- 采用余弦相似度（cosine similarity）进行向量匹配
- 公式：$$similarity = \frac{\vec{a} \cdot \vec{b}}{||\vec{a}|| \times ||\vec{b}||}$$

**计算步骤：**
```python
# 1. 文本编码为向量
emb = self.model.encode([text], normalize_embeddings=True)

# 2. FAISS搜索最相似向量
scores, idxs = self.index.search(emb, top_k)
```

**特点：**
- 向量已预归一化，相似度范围[-1,1]
- 支持高效的近似最近邻搜索
- 单例模式避免重复加载模型

## 3. 收益率相似度计算

收益率相似度通过 `backend/yield_similarity.py` 计算，使用余弦相似度比较收益率变化序列。

**核心原理：**
- 将收益率时间序列转换为"逐日变化特征向量"
- 计算两个向量的余弦相似度
- 相似度公式：$$similarity = \frac{\sum_{i=1}^{n} (x_i \cdot y_i)}{\sqrt{\sum_{i=1}^{n} x_i^2} \cdot \sqrt{\sum_{i=1}^{n} y_i^2}}$$

**计算流程：**
```python
# 1. 计算逐日变化序列
def calculate_daily_changes(values):
    changes = []
    for i in range(1, len(values)):
        change = values[i] - values[i-1]
        changes.append(change)
    norm = np.linalg.norm(changes)  # L2范数
    return changes, norm

# 2. 余弦相似度计算
def cosine_similarity_vec(vec1, vec2):
    dot = np.dot(vec1, vec2)
    norm1 = np.linalg.norm(vec1)
    norm2 = np.linalg.norm(vec2)
    return (dot / (norm1 * norm2) + 1) / 2  # 归一化到[0,1]
```

**优化策略：**
- 同一天事件共享特征向量，避免重复计算
- 使用向量化批量计算，提高效率

## 4. 综合相似度计算

综合相似度在 `backend/yield_similarity.py` 的 `compute_multi_similarity()` 函数中实现，结合文本和收益率相似度。

**计算公式：**
$$综合相似度 = 0.6 \times 文本相似度 + 0.4 \times 收益率相似度$$

**实现细节：**
```python
# 权重配置
text_weight = 0.6
yield_weight = 0.4

# 综合评分
combined_sim = text_weight * text_sim + yield_weight * yield_sim
```

**计算流程：**
1. 使用FAISS计算文本相似度候选（top_k=50）
2. 对每个候选计算收益率相似度（前14天窗口）
3. 按综合相似度排序返回前k个结果
4. 为避免重复，同一日期只计算一次收益率相似度

## 5. generate_report.py生成最新一天汇总预测报告

`backend/analysis/generate_report.py` 生成的是市场预测报告，不是单篇新闻分析。

**原理：**
- 汇总当日所有新闻的要点
- 结合最新收益率数据
- 调用LLM预测未来走势（日/周/月）

**提供给AI的内容：**
- **新闻摘要**：当日前5条新闻的标题和前200字符内容
- **收益率数据**：过去20天+当日的最新收益率水平
- **预测要求**：涨跌概率、基点预测和理由

**prompt示例：**
```python
prompt = f"""
基于以下债券市场新闻和收益率数据，预测未来市场走势。

新闻摘要：
- {news1[:200]}...
- {news2[:200]}...

收益率数据（最新）：
{period}: {latest_value} (as of {latest_date})

请以JSON格式返回日/周/月预测。
"""
```

**输出格式：**
```json
{
  "day": {
    "rise_prob": 0.6,
    "fall_prob": 0.4,
    "rise_bp": 5,
    "fall_bp": -3,
    "reason": "基于新闻分析，市场情绪偏向乐观"
  }
}
```

## 6. 新闻检索代理实现

新闻检索代理通过 `backend/tools.py` 和 `backend/tool_executors.py` 实现，作为聊天系统的工具调用功能。

**实现架构：**
- **工具定义**：`NewsSearchTool` 类定义搜索接口
- **执行器**：`NewsSearchExecutor` 实现具体搜索逻辑
- **集成**：通过FastAPI的 `/api/chat` 端点，支持工具调用

**响应搜索需求：**
- **关键词搜索**：标题和内容中的关键词匹配
- **日期过滤**：指定日期或"昨天"
- **因子过滤**：按宏观因子（如CPI、利率等）筛选
- **结果限制**：最多返回10条结果

**工具参数：**
```json
{
  "keyword": "通胀",
  "date": "2024-01-15",
  "factors": ["CPI", "GDP"],
  "limit": 5
}
```

**返回结果包含三层结构：**
- **raw**：完整结构化数据
- **llm_input**：LLM友好的文本摘要
- **ui_payload**：前端展示用数据

## 7. 因子完整流程

因子完整生命周期通过 `backend/factor_candidate_pool.py` 管理。

**完整流程：**

1. **因子生成阶段**
   - 在新闻分析过程中，AI从新闻内容提取新因子
   - 存储到 `factor_candidate` 表，状态为"pending"

2. **相似度分析阶段**
   - 使用 `backend/factor_similarity.py` 计算与标准因子的相似度
   - 综合评分：70%语义相似度 + 30%关键词重合度
   - 语义相似度使用text2vec-large-chinese模型
   - 关键词重合度使用 jieba 分词计算 Jaccard 相似度

3. **候选池管理阶段**
   - 根据相似度阈值给出AI推荐：
     - 大于0.8：直接匹配现有因子
     - 0.50-0.8：人工审核
     - 小于0.50：创建候选因子
   - 存储相似度分析结果和推荐意见

4. **审核流程阶段**
   - 审核队列按相似度优先级排序（中等相似度优先）
   - 支持三种审核操作：
     - **approve**：批准并添加到标准库
     - **reject**：拒绝并记录原因
     - **merge**：合并到现有因子

5. **版本管理阶段**
   - 记录因子变更历史到 `factor_version_history` 表
   - 支持添加、修改、弃用等操作类型

**数据库表结构：**
- `factor_candidate`：候选因子表
- `factor_similarity_cache`：相似度缓存
- `factor_version_history`：版本历史

**AI辅助审核：**
系统为每个候选提供智能推荐，帮助审核人员快速决策，提高治理效率。


# 技术方案与产品化规划

## 一、技术架构概览

### 1. 后端（Backend）
- **框架**：Python / FastAPI  
- **数据库**：SQLite（当前）  
- **向量搜索**：FAISS  
- **AI 集成**：DeepSeek  

### 2. 前端（Frontend）
- **框架**：TypeScript / Vite  
- **数据可视化**：Chart.js  

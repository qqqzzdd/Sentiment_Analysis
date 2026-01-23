import {
  fetchNewsByDate,
  fetchNewsById,
  fetchSimilarNews,
  fetchMultiSimilarity,
  fetchNewsYieldData,
  fetchNewsByFactor,
  analyzeNews,
  type FactorNewsResponse,
} from "./api";
import { renderNewsYieldChart, calculateBPStats } from "./chart";

import type { NewsItem } from "./types";

function formatContent(text?: string): string {
  if (!text) return "";
  return text
    .split(/\n\s*\n/)
    .map((block) => `<p>${block.replace(/\n/g, "<br/>")}</p>`)
    .join("");
}

/**
 * 格式化原因逻辑链显示
 */
function formatReasonChain(reason: string): string {
  if (!reason || !reason.includes("→")) {
    // 如果没有箭头，直接显示
    return `<div class="reason-text">${reason}</div>`;
  }

  // 按箭头分割
  const steps = reason
    .split("→")
    .map((s) => s.trim())
    .filter((s) => s);

  if (steps.length === 0) {
    return `<div class="reason-text">${reason}</div>`;
  }

  // 构建逻辑链HTML
  let html = "";
  steps.forEach((step, index) => {
    // 移除方括号（如果有）
    const cleanStep = step.replace(/^\[|\]$/g, "");

    // 判断步骤类型
    let stepClass = "reason-step";
    if (index === 0) {
      stepClass += " reason-step-trigger";
    } else if (index === steps.length - 1) {
      stepClass += " reason-step-conclusion";
    } else {
      stepClass += " reason-step-intermediate";
    }

    html += `
      <div class="${stepClass}">
        <div class="reason-step-number">${index + 1}</div>
        <div class="reason-step-content">${cleanStep}</div>
      </div>
    `;

    // 如果不是最后一步，添加向下箭头
    if (index < steps.length - 1) {
      html += `<div class="reason-arrow">↓</div>`;
    }
  });

  return html;
}

export async function loadNewsList(
  date: string,
  listEl: HTMLDivElement,
  onSelect: (id: number) => void
) {
  listEl.innerHTML = `加载 ${date} 新闻中...`;
  const news = await fetchNewsByDate(date);

  if (!news.length) {
    listEl.innerHTML = "无新闻";
    return;
  }

  listEl.innerHTML = "";
  news.forEach((n) => {
    const div = document.createElement("div");
    div.className = "news-item";

    // 创建分析标签
    const analysisBadge =
      n.direction || n.horizon
        ? `<div class="analysis-badges">
           ${
             n.direction
               ? `<span class="analysis-badge direction-${n.direction}">${n.direction}</span>`
               : ""
           }
           ${
             n.horizon
               ? `<span class="analysis-badge horizon-${n.horizon}">${n.horizon}</span>`
               : ""
           }
         </div>`
        : "";

    div.innerHTML = `
      <div class="news-item-title">${n.title}</div>
      ${analysisBadge}
    `;
    div.onclick = () => onSelect(n.id);
    listEl.appendChild(div);
  });
}

export async function loadNewsDetail(
  newsId: number,
  contentEl: HTMLDivElement,
  similarEl: HTMLDivElement,
  period: string = "10年"
) {
  // 先销毁之前的图表（如果存在）
  const oldCanvas = contentEl.querySelector(
    "#newsYieldChart"
  ) as HTMLCanvasElement;
  if (oldCanvas) {
    const existingChart = (oldCanvas as any).chart;
    if (existingChart && typeof existingChart.destroy === "function") {
      existingChart.destroy();
    }
  }

  contentEl.innerHTML = "加载新闻正文...";
  similarEl.innerHTML = "—";

  const n: NewsItem = await fetchNewsById(newsId);

  // 加载收益率数据和多维相似度（前后14个交易日）
  const [yieldData, multiSimilar] = await Promise.all([
    fetchNewsYieldData(newsId, period, 14).catch(() => null),
    fetchMultiSimilarity(newsId, period, 0.6, 0.4, 5, 14).catch(() => []),
  ]);

  // 渲染新闻内容
  let yieldChartHtml = "";
  if (yieldData) {
    yieldChartHtml = `
      <div class="news-yield-section">
        <h4>${period}期国债收益率走势（新闻发布前后14个交易日）</h4>
        <canvas id="newsYieldChart" style="max-height: 300px;"></canvas>
        <div class="yield-stats">
          <p>总变化: ${yieldData.relative_changes
            .reduce((a, b) => a + b, 0)
            .toFixed(2)}%</p>
          <p>最大单日变化: ${Math.max(
            ...yieldData.relative_changes.map((c) => Math.abs(c))
          ).toFixed(2)}%</p>
        </div>
      </div>
    `;
  }

  // 构建分析信息HTML
  let analysisHtml = "";
  if (n.direction || n.horizon || n.reason) {
    const directionClass =
      n.direction === "看涨"
        ? "direction-up"
        : n.direction === "看跌"
        ? "direction-down"
        : "direction-neutral";

    // 构建因子列表HTML - 分主要因子和次要因子显示
    let factorsHtml = "";
    if (n.factors && n.factors.length > 0) {
      // 分离主要和次要因子
      const primaryFactors = n.factors.filter(f => f.factor_type === 'primary' || !f.factor_type);
      const secondaryFactors = n.factors.filter(f => f.factor_type === 'secondary');

      const renderFactorItem = (f: any, typeLabel: string) => `
        <div class="factor-item factor-item-${f.factor_type || 'primary'}" data-factor-code="${f.code}">
          <div class="factor-header">
            <span class="factor-name factor-clickable" data-factor-code="${f.code}">${f.name || f.code}</span>
            <div class="factor-badges">
              <span class="factor-type-badge factor-type-${f.factor_type || 'primary'}">${typeLabel}</span>
              ${
                f.direction
                  ? `<span class="factor-direction direction-${f.direction}">${
                      f.direction === "positive"
                        ? "正向"
                        : f.direction === "negative"
                        ? "负向"
                        : "中性"
                    }</span>`
                  : ""
              }
            </div>
          </div>
          ${
            f.category
              ? `<div class="factor-category">类别: ${f.category}</div>`
              : ""
          }
          ${
            f.logic_impact
              ? `<div class="factor-logic-impact">逻辑影响: ${f.logic_impact}</div>`
              : f.evidence
              ? `<div class="factor-evidence">${f.evidence}</div>`
              : ""
          }
          ${
            f.type
              ? `<div class="factor-type">类型: ${
                  f.type === "quantitative" ? "量化" : "概念"
                }</div>`
              : ""
          }
        </div>
      `;

      factorsHtml = `<div class="factors-section">`;

      // 主要因子部分
      if (primaryFactors.length > 0) {
        factorsHtml += `
          <div class="factor-group factor-group-primary">
            <h5>📊 主要因子</h5>
            <div class="factors-list">
              ${primaryFactors.map(f => renderFactorItem(f, "主要")).join("")}
            </div>
          </div>
        `;
      }

      // 次要因子部分
      if (secondaryFactors.length > 0) {
        factorsHtml += `
          <div class="factor-group factor-group-secondary">
            <h5>🔗 次要因子</h5>
            <div class="factors-list">
              ${secondaryFactors.map(f => renderFactorItem(f, "次要")).join("")}
            </div>
          </div>
        `;
      }

      factorsHtml += `</div>`;
    }

    analysisHtml = `
      <div class="analysis-section">
        <h4>📊 分析结果</h4>
        <div class="analysis-content">
          ${
            n.direction
              ? `
            <div class="analysis-item">
              <span class="analysis-label">方向：</span>
              <span class="analysis-value direction-${n.direction}">${n.direction}</span>
            </div>
          `
              : ""
          }
          ${
            n.horizon
              ? `
            <div class="analysis-item">
              <span class="analysis-label">期限：</span>
              <span class="analysis-value horizon-${n.horizon}">${n.horizon}</span>
            </div>
          `
              : ""
          }
          ${
            n.reason
              ? `
            <div class="analysis-item reason-item">
              <span class="analysis-label">原因：</span>
              <div class="analysis-reason-chain">
                ${formatReasonChain(n.reason)}
              </div>
            </div>
          `
              : ""
          }
          ${
            n.model
              ? `
            <div class="analysis-item">
              <span class="analysis-label">模型：</span>
              <span class="analysis-model">${n.model}</span>
            </div>
          `
              : ""
          }
        </div>
        ${factorsHtml}
        ${
          n.predictions
            ? `
          <div class="predictions-section">
            <h5>📈 涨跌概率预测</h5>
            <div class="predictions-grid">
              ${
                n.predictions.daily
                  ? `
                <div class="prediction-item">
                  <div class="prediction-title">日度预测</div>
                  <div class="prediction-probabilities">
                    <div class="prob-item up">上涨: ${(
                      n.predictions.daily.up_probability * 100
                    ).toFixed(1)}%</div>
                    <div class="prob-item down">下跌: ${(
                      n.predictions.daily.down_probability * 100
                    ).toFixed(1)}%</div>
                    <div class="prob-item neutral">持平: ${(
                      n.predictions.daily.neutral_probability * 100
                    ).toFixed(1)}%</div>
                  </div>
                  <div class="prediction-range">预期范围: ${
                    n.predictions.daily.expected_bp_range || "—"
                  }</div>
                </div>
              `
                  : ""
              }
              ${
                n.predictions.weekly
                  ? `
                <div class="prediction-item">
                  <div class="prediction-title">周度预测</div>
                  <div class="prediction-probabilities">
                    <div class="prob-item up">上涨: ${(
                      n.predictions.weekly.up_probability * 100
                    ).toFixed(1)}%</div>
                    <div class="prob-item down">下跌: ${(
                      n.predictions.weekly.down_probability * 100
                    ).toFixed(1)}%</div>
                    <div class="prob-item neutral">持平: ${(
                      n.predictions.weekly.neutral_probability * 100
                    ).toFixed(1)}%</div>
                  </div>
                  <div class="prediction-range">预期范围: ${
                    n.predictions.weekly.expected_bp_range || "—"
                  }</div>
                </div>
              `
                  : ""
              }
              ${
                n.predictions.monthly
                  ? `
                <div class="prediction-item">
                  <div class="prediction-title">月度预测</div>
                  <div class="prediction-probabilities">
                    <div class="prob-item up">上涨: ${(
                      n.predictions.monthly.up_probability * 100
                    ).toFixed(1)}%</div>
                    <div class="prob-item down">下跌: ${(
                      n.predictions.monthly.down_probability * 100
                    ).toFixed(1)}%</div>
                    <div class="prob-item neutral">持平: ${(
                      n.predictions.monthly.neutral_probability * 100
                    ).toFixed(1)}%</div>
                  </div>
                  <div class="prediction-range">预期范围: ${
                    n.predictions.monthly.expected_bp_range || "—"
                  }</div>
                </div>
              `
                  : ""
              }
            </div>
          </div>
        `
            : ""
        }
      </div>
    `;
  }

  // 添加分析按钮（所有新闻都显示，允许重新分析）
  let analyzeButtonHtml = "";
  const hasAnalysis = n.direction || n.horizon || n.reason;
  const buttonText = hasAnalysis ? "🔄 重新分析新闻" : "📊 分析新闻";
  analyzeButtonHtml = `
    <div class="analyze-section">
      <button id="analyzeButton" class="analyze-button">${buttonText}</button>
      <div id="analyzeStatus" class="analyze-status" style="display: none;"></div>
    </div>
  `;

  contentEl.innerHTML = `
    <div class="news-article">
      <h3 class="news-title">${n.title}</h3>
      <div class="news-meta">${n.publish_time || ""}</div>
      ${analyzeButtonHtml}
      ${analysisHtml}
      ${n.summary ? `<div class="news-summary">${n.summary}</div>` : ""}
      <div class="news-body">
        ${formatContent(n.content)}
      </div>
      ${yieldChartHtml}
    </div>
  `;

  // 添加分析按钮事件处理
  const analyzeButton = contentEl.querySelector("#analyzeButton") as HTMLButtonElement;
  const analyzeStatus = contentEl.querySelector("#analyzeStatus") as HTMLDivElement;

  if (analyzeButton) {
    analyzeButton.addEventListener("click", async () => {
      analyzeButton.disabled = true;
      analyzeButton.textContent = "分析中...";
      analyzeStatus.style.display = "block";
      analyzeStatus.textContent = "正在分析新闻，请稍候...";

      try {
        const result = await analyzeNews(newsId, period);
        if (result.success) {
          analyzeStatus.textContent = "分析完成，正在刷新页面...";
          // 重新加载新闻详情
          await loadNewsDetail(newsId, contentEl, similarEl, period);
        } else {
          analyzeStatus.textContent = `分析失败: ${result.error || "未知错误"}`;
          analyzeButton.disabled = false;
          analyzeButton.textContent = "📊 分析新闻";
        }
      } catch (error) {
        analyzeStatus.textContent = `分析失败: ${error}`;
        analyzeButton.disabled = false;
        analyzeButton.textContent = "📊 分析新闻";
      }
    });
  }

  // 渲染收益率图表
  if (yieldData) {
    // 等待DOM更新后再渲染图表
    // 使用 requestAnimationFrame 确保DOM已完全更新
    requestAnimationFrame(() => {
      setTimeout(() => {
        const chartCanvas = document.getElementById(
          "newsYieldChart"
        ) as HTMLCanvasElement;
        if (chartCanvas) {
          // 再次检查并销毁之前的图表（如果存在）
          const existingChart = (chartCanvas as any).chart;
          if (existingChart && typeof existingChart.destroy === "function") {
            existingChart.destroy();
            (chartCanvas as any).chart = null;
          }

          // 创建新图表
          try {
            const chart = renderNewsYieldChart(chartCanvas, yieldData);
            (chartCanvas as any).chart = chart; // 保存图表引用以便后续销毁
          } catch (error) {
            console.error("渲染收益率图表失败:", error);
          }
        }
      }, 50);
    });
  }

  // 添加因子点击事件
  setupFactorClickHandlers(contentEl, similarEl, period);

  // 显示多维相似度结果
  if (multiSimilar.length > 0) {
    similarEl.innerHTML = "<h4>多维相似新闻（文本+收益率）</h4>";
    multiSimilar.forEach((s) => {
      const div = document.createElement("div");
      div.className = "similar-item";
      div.innerHTML = `
        <div class="similar-title">${s.title || `新闻 ${s.news_id}`}</div>
        <div class="similar-meta">${s.publish_date || ""}</div>
        <div class="similar-scores" style="display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; text-align: center;">
          <div>
            <div style="font-weight: bold; margin-bottom: 4px;">文本相似</div>
            <div>${s.text_similarity.toFixed(3)}</div>
          </div>
          <div>
            <div style="font-weight: bold; margin-bottom: 4px;">收益率相似</div>
            <div>${s.yield_similarity.toFixed(3)}</div>
          </div>
          <div>
            <div style="font-weight: bold; margin-bottom: 4px;">综合相似</div>
            <div class="combined-score">${s.combined_similarity.toFixed(
              3
            )}</div>
          </div>
        </div>
      `;
      div.onclick = () =>
        loadNewsDetail(s.news_id, contentEl, similarEl, period);
      similarEl.appendChild(div);
    });
  } else {
    // 回退到文本相似度
    const similar = await fetchSimilarNews(newsId);
    if (!similar.length) {
      similarEl.innerHTML = "无相似新闻";
      return;
    }

    similarEl.innerHTML = "<h4>文本相似新闻</h4>";
    similar.forEach((s) => {
      const div = document.createElement("div");
      div.className = "similar-item";
      div.innerHTML = `${s.title} <span class="score">(${s.score})</span>`;
      div.onclick = () =>
        loadNewsDetail(s.news_id, contentEl, similarEl, period);
      similarEl.appendChild(div);
    });
  }
}

/**
 * 设置因子点击事件处理
 */
function setupFactorClickHandlers(
  contentEl: HTMLDivElement,
  similarEl: HTMLDivElement,
  period: string
) {
  const factorElements = contentEl.querySelectorAll(
    ".factor-name.factor-clickable"
  );
  factorElements.forEach((el) => {
    el.addEventListener("click", async (e) => {
      e.stopPropagation();
      const factorCode = (el as HTMLElement).dataset.factorCode;
      if (factorCode) {
        await showFactorNews(factorCode, contentEl, similarEl, period);
      }
    });
  });
}

/**
 * 显示包含指定因子的所有新闻
 */
async function showFactorNews(
  factorCode: string,
  contentEl: HTMLDivElement,
  similarEl: HTMLDivElement,
  period: string
) {
  contentEl.innerHTML = "加载因子相关新闻...";
  similarEl.innerHTML = "—";

  try {
    const response: FactorNewsResponse = await fetchNewsByFactor(factorCode);

    if (!response.factor) {
      contentEl.innerHTML = `<div class="error-message">未找到因子: ${factorCode}</div>`;
      return;
    }

    const { factor, news, count } = response;

    // 构建因子信息HTML
    const factorInfoHtml = `
      <div class="factor-info-section">
        <h3>📊 因子: ${factor.name || factor.code}</h3>
        <div class="factor-meta">
          ${
            factor.category
              ? `<span class="factor-category-badge">${factor.category}</span>`
              : ""
          }
          ${
            factor.subcategory
              ? `<span class="factor-subcategory-badge">${factor.subcategory}</span>`
              : ""
          }
          <span class="news-count">共 ${count} 条相关新闻</span>
        </div>
      </div>
    `;

    // 构建新闻列表HTML
    if (news.length === 0) {
      contentEl.innerHTML = `
        ${factorInfoHtml}
        <div class="no-news-message">暂无包含此因子的新闻</div>
      `;
      return;
    }

    const newsListHtml = news
      .map(
        (n) => `
      <div class="factor-news-item" data-news-id="${n.id}">
        <div class="factor-news-header">
          <h4 class="factor-news-title">${n.title}</h4>
          <div class="factor-news-meta">
            <span class="factor-news-date">${
              n.publish_date || n.publish_time
            }</span>
            ${
              n.direction
                ? `<span class="analysis-badge direction-${n.direction}">${n.direction}</span>`
                : ""
            }
            ${
              n.horizon
                ? `<span class="analysis-badge horizon-${n.horizon}">${n.horizon}</span>`
                : ""
            }
          </div>
        </div>
        <div class="factor-news-stats">
          ${
            n.factor_direction
              ? `<span class="factor-direction-badge direction-${
                  n.factor_direction
                }">${
                  n.factor_direction === "positive"
                    ? "正向"
                    : n.factor_direction === "negative"
                    ? "负向"
                    : "中性"
                }</span>`
              : ""
          }
        </div>
      </div>
    `
      )
      .join("");

    contentEl.innerHTML = `
      ${factorInfoHtml}
      <div class="factor-news-list">
        ${newsListHtml}
      </div>
    `;

    // 添加新闻点击事件
    const newsItems = contentEl.querySelectorAll(".factor-news-item");
    newsItems.forEach((item) => {
      item.addEventListener("click", () => {
        const newsId = parseInt((item as HTMLElement).dataset.newsId || "0");
        if (newsId) {
          loadNewsDetail(newsId, contentEl, similarEl, period);
        }
      });
    });
  } catch (error) {
    console.error("加载因子新闻失败:", error);
    contentEl.innerHTML = `<div class="error-message">加载失败: ${error}</div>`;
  }
}

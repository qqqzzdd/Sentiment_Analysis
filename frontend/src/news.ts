import {
  fetchNewsByDate,
  fetchNewsById,
  fetchSimilarNews,
  fetchMultiSimilarity,
  fetchNewsYieldData,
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

    // 构建因子列表HTML
    let factorsHtml = "";
    if (n.factors && n.factors.length > 0) {
      factorsHtml = `
        <div class="factors-section">
          <h5>相关因子</h5>
          <div class="factors-list">
            ${n.factors
              .map(
                (f) => `
              <div class="factor-item">
                <div class="factor-header">
                  <span class="factor-code">${f.code}</span>
                  ${
                    f.name && f.name !== f.code
                      ? `<span class="factor-name">${f.name}</span>`
                      : ""
                  }
                  ${
                    f.direction
                      ? `<span class="factor-direction direction-${
                          f.direction
                        }">${
                          f.direction === "positive"
                            ? "正向"
                            : f.direction === "negative"
                            ? "负向"
                            : "中性"
                        }</span>`
                      : ""
                  }
                </div>
                ${
                  f.category
                    ? `<div class="factor-category">类别: ${f.category}</div>`
                    : ""
                }
                ${
                  f.intensity !== undefined && f.intensity !== null
                    ? `<div class="factor-intensity">强度: ${f.intensity.toFixed(
                        2
                      )}</div>`
                    : ""
                }
                ${
                  f.evidence
                    ? `<div class="factor-evidence">${f.evidence}</div>`
                    : ""
                }
              </div>
            `
              )
              .join("")}
          </div>
        </div>
      `;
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
            <div class="analysis-item">
              <span class="analysis-label">原因：</span>
              <span class="analysis-reason">${n.reason}</span>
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
      </div>
    `;
  }

  contentEl.innerHTML = `
    <div class="news-article">
      <h3 class="news-title">${n.title}</h3>
      <div class="news-meta">${n.publish_time || ""}</div>
      ${analysisHtml}
      ${n.summary ? `<div class="news-summary">${n.summary}</div>` : ""}
      <div class="news-body">
        ${formatContent(n.content)}
      </div>
      ${yieldChartHtml}
    </div>
  `;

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

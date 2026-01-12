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
    div.textContent = n.title;
    div.onclick = () => onSelect(n.id);
    listEl.appendChild(div);
  });
}

export async function loadNewsDetail(
  newsId: number,
  contentEl: HTMLDivElement,
  similarEl: HTMLDivElement
) {
  contentEl.innerHTML = "加载新闻正文...";
  similarEl.innerHTML = "—";

  const n: NewsItem = await fetchNewsById(newsId);

  // 加载收益率数据和多维相似度
  const [yieldData, multiSimilar] = await Promise.all([
    fetchNewsYieldData(newsId, "10年", 7, 7).catch(() => null),
    fetchMultiSimilarity(newsId, "10年", 0.6, 0.4, 5, 7, 7).catch(() => []),
  ]);

  // 渲染新闻内容
  let yieldChartHtml = "";
  if (yieldData) {
    yieldChartHtml = `
      <div class="news-yield-section">
        <h4>收益率走势（新闻发布前后7天）</h4>
        <canvas id="newsYieldChart" style="max-height: 300px;"></canvas>
        <div class="yield-stats">
          <p>总变化: ${yieldData.daily_changes
            .reduce((a, b) => a + b, 0)
            .toFixed(2)}%</p>
          <p>最大单日变化: ${Math.max(
            ...yieldData.daily_changes.map((c) => Math.abs(c))
          ).toFixed(2)}%</p>
        </div>
      </div>
    `;
  }

  contentEl.innerHTML = `
    <div class="news-article">
      <h3 class="news-title">${n.title}</h3>
      <div class="news-meta">${n.publish_time || ""}</div>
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
    setTimeout(() => {
      const chartCanvas = document.getElementById(
        "newsYieldChart"
      ) as HTMLCanvasElement;
      if (chartCanvas) {
        // 销毁之前的图表（如果存在）
        const existingChart = (chartCanvas as any).chart;
        if (existingChart) {
          existingChart.destroy();
        }
        const chart = renderNewsYieldChart(chartCanvas, yieldData);
        (chartCanvas as any).chart = chart; // 保存图表引用以便后续销毁
      }
    }, 100);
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
      div.onclick = () => loadNewsDetail(s.news_id, contentEl, similarEl);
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
      div.onclick = () => loadNewsDetail(s.news_id, contentEl, similarEl);
      similarEl.appendChild(div);
    });
  }
}

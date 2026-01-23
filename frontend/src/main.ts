import { fetchYields, searchNews } from "./api";
import { renderYieldChart } from "./chart";
import { loadNewsList, loadNewsDetail } from "./news";
import { initChat, setMainPageElements } from "./chat";
import { renderForecastPanel } from "./forecast";
import { renderCandidatesPanel } from "./candidates";

import Chart from "chart.js/auto";

const chartEl = document.getElementById("chart") as HTMLCanvasElement;
const newsListEl = document.getElementById("newsList") as HTMLDivElement;
const newsContentEl = document.getElementById("newsContent") as HTMLDivElement;
const similarEl = document.getElementById("similarNews") as HTMLDivElement;
const forecastPanelEl = document.getElementById("forecastPanel") as HTMLDivElement;
const candidatesPanelEl = document.getElementById("candidatesPanel") as HTMLDivElement;

// 搜索相关元素
const searchInputEl = document.getElementById("searchInput") as HTMLInputElement;
const searchBtnEl = document.getElementById("searchBtn") as HTMLButtonElement;

let chart: Chart | null = null;

async function loadYields() {
  const start = (document.getElementById("startDate") as HTMLInputElement)
    .value;
  const end = (document.getElementById("endDate") as HTMLInputElement).value;
  const type = (document.getElementById("bondType") as HTMLSelectElement).value;

  const data = await fetchYields(start, end, type);
  if (!data.length) {
    alert("无收益率数据");
    return;
  }

  if (chart) chart.destroy();

  chart = renderYieldChart(chartEl, type, data, (date) => {
    loadNewsList(date, newsListEl, (id) => {
      loadNewsDetail(id, newsContentEl, similarEl, type);
    });
  });
}

(document.getElementById("loadBtn") as HTMLButtonElement).onclick = loadYields;

// 初始化
loadYields();

// 初始化预测报告面板
renderForecastPanel(forecastPanelEl);

// 初始化搜索功能
initSearch();

// 初始化候选审核功能
initCandidates();

// 初始化聊天组件
initChat();
setMainPageElements(newsContentEl, similarEl);

/**
 * 初始化搜索功能
 */
function initSearch() {
  if (!searchBtnEl || !searchInputEl) {
    console.error("搜索相关DOM元素未找到");
    return;
  }

  // 搜索按钮点击事件
  searchBtnEl.addEventListener("click", performSearch);

  // 输入框回车事件
  searchInputEl.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      performSearch();
    }
  });
}

/**
 * 执行搜索
 */
async function performSearch() {
  const keyword = searchInputEl.value.trim();

  if (!keyword) {
    alert("请输入搜索关键词");
    return;
  }

  // 显示加载状态
  searchBtnEl.disabled = true;
  searchBtnEl.textContent = "搜索中...";

  try {
    const result = await searchNews(keyword, 20);

    if (result.error) {
      alert(`搜索失败: ${result.error}`);
      return;
    }

    // 显示搜索结果
    displaySearchResults(result);

  } catch (error) {
    console.error("搜索失败:", error);
    alert("搜索失败，请稍后重试");
  } finally {
    // 恢复按钮状态
    searchBtnEl.disabled = false;
    searchBtnEl.textContent = "搜索";
  }
}

/**
 * 显示搜索结果到主页面
 */
export function displaySearchResultsOnPage(result: any, source: string = "搜索") {
  // 在新闻列表区域显示搜索结果
  newsListEl.innerHTML = `
    <div class="search-results-header">
      <h4>🔍 ${source}结果</h4>
      <p>${result.keyword ? `关键词"${result.keyword}"，` : ""}找到 ${result.count} 条相关新闻</p>
    </div>
  `;

  if (result.news.length === 0) {
    newsListEl.innerHTML += "<div class='no-news-message'>未找到相关新闻</div>";
    return;
  }

  // 显示新闻列表
  result.news.forEach((news: any) => {
    const div = document.createElement("div");
    div.className = "news-item";

    // 创建分析标签
    const analysisBadge = (news.direction || news.horizon) ? `
      <div class="analysis-badges">
        ${news.direction ? `<span class="analysis-badge direction-${news.direction}">${news.direction}</span>` : ""}
        ${news.horizon ? `<span class="analysis-badge horizon-${news.horizon}">${news.horizon}</span>` : ""}
      </div>
    ` : "";

    div.innerHTML = `
      <div class="news-item-title">${news.title}</div>
      ${analysisBadge}
      <div style="font-size: 12px; color: #666; margin-top: 4px;">
        ${news.publish_date || news.publish_time || ""}
      </div>
    `;

    div.onclick = () => {
      loadNewsDetail(news.id, newsContentEl, similarEl, "10年");
    };

    newsListEl.appendChild(div);
  });
}

/**
 * 显示搜索结果（兼容旧函数）
 */
function displaySearchResults(result: any) {
  displaySearchResultsOnPage(result, "搜索");
}

/**
 * 初始化候选审核功能
 */
function initCandidates() {
  const showCandidatesBtn = document.getElementById("showCandidatesBtn") as HTMLButtonElement;

  if (!showCandidatesBtn || !candidatesPanelEl) {
    console.error("候选审核相关DOM元素未找到");
    return;
  }

  showCandidatesBtn.addEventListener("click", () => {
    // 隐藏其他面板
    forecastPanelEl.style.display = "none";

    // 显示候选面板
    candidatesPanelEl.style.display = "block";

    // 渲染候选审核面板
    renderCandidatesPanel(candidatesPanelEl);

    // 滚动到候选面板
    candidatesPanelEl.scrollIntoView({ behavior: "smooth" });
  });
}

import { fetchYields } from "./api";
import { renderYieldChart } from "./chart";
import { loadNewsList, loadNewsDetail } from "./news";
import { initChat } from "./chat";
import { renderForecastPanel } from "./forecast";

import Chart from "chart.js/auto";

const chartEl = document.getElementById("chart") as HTMLCanvasElement;
const newsListEl = document.getElementById("newsList") as HTMLDivElement;
const newsContentEl = document.getElementById("newsContent") as HTMLDivElement;
const similarEl = document.getElementById("similarNews") as HTMLDivElement;
const forecastPanelEl = document.getElementById("forecastPanel") as HTMLDivElement;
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

// 初始化聊天组件
initChat();

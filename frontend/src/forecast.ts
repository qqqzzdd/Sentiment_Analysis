import { fetchForecastReport, fetchForecastHistory, type ForecastResponse, type ForecastHistoryResponse } from "./api";

export function renderForecastPanel(container: HTMLElement): void {
  container.innerHTML = `
    <div class="forecast-panel">
      <h3>📊 债券市场预测报告</h3>
      <div id="forecastContent">
        <div class="forecast-loading">正在加载预测报告...</div>
      </div>
      <div class="forecast-controls">
        <button id="refreshForecast" class="forecast-refresh-btn">刷新</button>
        <button id="showHistory" class="forecast-history-btn">历史记录</button>
      </div>
    </div>
  `;

  // 绑定事件
  const refreshBtn = container.querySelector('#refreshForecast') as HTMLButtonElement;
  const historyBtn = container.querySelector('#showHistory') as HTMLButtonElement;

  refreshBtn.addEventListener('click', () => loadLatestForecast());
  historyBtn.addEventListener('click', () => loadForecastHistory());

  // 初始化加载最新报告
  loadLatestForecast();
}

async function loadLatestForecast(): Promise<void> {
  const content = document.getElementById('forecastContent');
  if (!content) return;

  try {
    const data: ForecastResponse = await fetchForecastReport();

    if (data.reports.length === 0) {
      content.innerHTML = `
        <div class="no-forecast">
          <p>暂无预测报告数据</p>
          <p>请先运行 generate_report.py 生成预测报告</p>
        </div>
      `;
      return;
    }

    // 按类型分组报告
    const reportsByType: { [key: string]: any } = {};
    data.reports.forEach(report => {
      reportsByType[report.forecast_type] = report;
    });

    const latestDate = data.reports[0]?.trade_date || '';

    content.innerHTML = `
      <div class="forecast-header">
        <h4>最新预测报告 - ${latestDate}</h4>
        <div class="forecast-meta">
          <span class="model-info">模型: ${data.reports[0]?.model_name || '未知'}</span>
          <span class="version-info">版本: ${data.reports[0]?.prompt_version || '未知'}</span>
        </div>
      </div>
      <div class="forecast-grid">
        ${renderForecastCard('day', reportsByType.day)}
        ${renderForecastCard('week', reportsByType.week)}
        ${renderForecastCard('month', reportsByType.month)}
      </div>
    `;

  } catch (error) {
    content.innerHTML = `
      <div class="forecast-error">
        <p>加载预测报告失败: ${error instanceof Error ? error.message : '未知错误'}</p>
      </div>
    `;
  }
}

async function loadForecastHistory(): Promise<void> {
  const content = document.getElementById('forecastContent');
  if (!content) return;

  try {
    const data: ForecastHistoryResponse = await fetchForecastHistory(10);

    if (data.history.length === 0) {
      content.innerHTML = `
        <div class="no-history">
          <p>暂无历史预测数据</p>
        </div>
      `;
      return;
    }

    content.innerHTML = `
      <div class="forecast-history">
        <h4>预测历史记录</h4>
        <div class="history-list">
          ${data.history.map(item => renderHistoryItem(item)).join('')}
        </div>
      </div>
    `;

  } catch (error) {
    content.innerHTML = `
      <div class="forecast-error">
        <p>加载历史记录失败: ${error instanceof Error ? error.message : '未知错误'}</p>
      </div>
    `;
  }
}

function renderForecastCard(type: string, report: any): string {
  if (!report) {
    return `
      <div class="forecast-card empty">
        <h5>${getTypeLabel(type)}</h5>
        <p>暂无数据</p>
      </div>
    `;
  }

  const prediction = report.prediction;
  const dominantDirection = prediction.rise_prob > prediction.fall_prob ? 'rise' : 'fall';
  const confidence = Math.max(prediction.rise_prob, prediction.fall_prob);

  return `
    <div class="forecast-card">
      <h5>${getTypeLabel(type)}</h5>
      <div class="forecast-chart">
        ${renderProbabilityChart(prediction)}
      </div>
      <div class="forecast-details">
        <div class="forecast-direction ${dominantDirection}">
          <span class="direction-label">${dominantDirection === 'rise' ? '上涨' : '下跌'}</span>
          <span class="confidence">${(confidence * 100).toFixed(1)}%</span>
        </div>
        <div class="forecast-range">
          <span class="range-label">预测幅度:</span>
          <span class="range-value">
            ${dominantDirection === 'rise' ?
              `+${prediction.rise_bp}bp` :
              `-${prediction.fall_bp}bp`}
          </span>
        </div>
        <div class="forecast-reason">
          <p>${prediction.reason}</p>
        </div>
      </div>
    </div>
  `;
}

function renderProbabilityChart(prediction: any): string {
  const risePercent = prediction.rise_prob * 100;
  const fallPercent = prediction.fall_prob * 100;

  return `
    <div class="probability-chart">
      <div class="probability-bar">
        <div class="rise-bar" style="width: ${risePercent}%">
          <span class="bar-label">${risePercent.toFixed(1)}%</span>
        </div>
        <div class="fall-bar" style="width: ${fallPercent}%">
          <span class="bar-label">${fallPercent.toFixed(1)}%</span>
        </div>
      </div>
      <div class="probability-labels">
        <span class="rise-label">上涨概率</span>
        <span class="fall-label">下跌概率</span>
      </div>
    </div>
  `;
}

function renderHistoryItem(item: any): string {
  const date = new Date(item.date);
  const formattedDate = date.toLocaleDateString('zh-CN');

  return `
    <div class="history-item">
      <div class="history-date">${formattedDate}</div>
      <div class="history-reports">
        ${item.reports.day ? `<span class="history-type day">日</span>` : ''}
        ${item.reports.week ? `<span class="history-type week">周</span>` : ''}
        ${item.reports.month ? `<span class="history-type month">月</span>` : ''}
      </div>
    </div>
  `;
}

function getTypeLabel(type: string): string {
  const labels: { [key: string]: string } = {
    'day': '日度预测',
    'week': '周度预测',
    'month': '月度预测'
  };
  return labels[type] || type;
}
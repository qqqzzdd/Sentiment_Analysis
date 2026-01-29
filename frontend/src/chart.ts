import Chart from "chart.js/auto";
import type { YieldPoint, NewsYieldData } from "./types";

export function renderYieldChart(
  el: HTMLCanvasElement,
  type: string,
  data: YieldPoint[],
  onClickDate: (date: string) => void
): Chart {
  const labels = data.map((d) => d.date);
  const values = data.map((d) => d.value);

return new Chart(el, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: `${type}期国债收益率`,
          data: values,
          pointRadius: 4,
          borderColor: "rgb(75, 192, 192)",
          backgroundColor: "rgba(75, 192, 192, 0.2)",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      onClick: (_, elements) => {
        if (!elements.length) return;
        const index = elements[0].index;
        onClickDate(labels[index]);
      },
      plugins: {
        legend: {
          labels: {
            color: "#ffffff",
          },
        },
        tooltip: {
          backgroundColor: "#2d2d2d",
          titleColor: "#ffffff",
          bodyColor: "#ffffff",
          borderColor: "#404040",
          borderWidth: 1,
        },
      },
      scales: {
        x: {
          grid: {
            color: "#404040",
            borderColor: "#666666",
          },
          ticks: {
            color: "#cccccc",
          },
        },
        y: {
          grid: {
            color: "#404040",
            borderColor: "#666666",
          },
          ticks: {
            color: "#cccccc",
          },
        },
      },
    },
  });
}

/**
 * 渲染新闻收益率窗口图表
 * 展示新闻发布前后的收益率走势，标注新闻发布日
 */
export function renderNewsYieldChart(
  el: HTMLCanvasElement,
  yieldData: NewsYieldData
): Chart {
  const labels = yieldData.data.map((d) => d.date);
  const values = yieldData.data.map((d) => d.value);

  // 找到新闻发布日的位置
  const publishIndex = labels.findIndex(
    (date) => date === yieldData.publish_date
  );

  // 构造数据集
  const datasets: any[] = [
    {
      label: `${yieldData.period}期国债收益率`,
      data: values,
      pointRadius: 4,
      borderColor: "rgb(75, 192, 192)",
      backgroundColor: "rgba(75, 192, 192, 0.2)",
      tension: 0.1,
    },
  ];

  // 添加新闻发布日垂直线
  if (publishIndex >= 0) {
    datasets.push({
      type: "line",
      label: "新闻发布日",
      data: new Array(labels.length)
        .fill(null)
        .map((_, i) => (i === publishIndex ? values[publishIndex] : null)),
      pointRadius: 8,
      pointBackgroundColor: "rgb(255, 99, 132)",
      pointBorderColor: "rgb(255, 99, 132)",
      borderColor: "rgb(255, 99, 132)",
      borderWidth: 2,
      borderDash: [5, 5],
      showLine: false,
    });
  }

return new Chart(el, {
    type: "line",
    data: {
      labels,
      datasets,
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          display: true,
          position: "top",
          labels: {
            color: "#ffffff",
          },
        },
        tooltip: {
          backgroundColor: "#2d2d2d",
          titleColor: "#ffffff",
          bodyColor: "#ffffff",
          borderColor: "#404040",
          borderWidth: 1,
          callbacks: {
            label: (context: any) => {
              if (context.datasetIndex === 0) {
                const value = context.parsed.y;
                return `${context.dataset.label}: ${value.toFixed(2)}%`;
              }
              return "";
            },
          },
        },
      },
      scales: {
        y: {
          title: {
            display: true,
            text: "收益率 (%)",
            color: "#ffffff",
          },
          grid: {
            color: "#404040",
            borderColor: "#666666",
          },
          ticks: {
            color: "#cccccc",
          },
        },
        x: {
          title: {
            display: true,
            text: "日期",
            color: "#ffffff",
          },
          grid: {
            color: "#404040",
            borderColor: "#666666",
          },
          ticks: {
            color: "#cccccc",
          },
        },
      },
    },
  });
}

/**
 * 计算BP变化统计
 */
export function calculateBPStats(dailyChanges: number[]): {
  total: number;
  max: number;
  min: number;
  avg: number;
} {
  if (dailyChanges.length === 0) {
    return { total: 0, max: 0, min: 0, avg: 0 };
  }

  // 转换为BP（基点，1% = 100 BP）
  const changesBP = dailyChanges.map((c) => c * 100);

  return {
    total: changesBP.reduce((a, b) => a + b, 0),
    max: Math.max(...changesBP),
    min: Math.min(...changesBP),
    avg: changesBP.reduce((a, b) => a + b, 0) / changesBP.length,
  };
}

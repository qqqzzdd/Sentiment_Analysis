import Chart from "chart.js/auto";
import type { YieldPoint } from "./types";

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
    },
  });
}

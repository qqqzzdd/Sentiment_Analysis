import { fetchNewsByDate, fetchNewsById, fetchSimilarNews } from "./api";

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

  contentEl.innerHTML = `
    <div class="news-article">
      <h3 class="news-title">${n.title}</h3>
      <div class="news-meta">${n.publish_time || ""}</div>
      ${n.summary ? `<div class="news-summary">${n.summary}</div>` : ""}
      <div class="news-body">
        ${formatContent(n.content)}
      </div>
    </div>
  `;

  const similar = await fetchSimilarNews(newsId);
  if (!similar.length) {
    similarEl.innerHTML = "无相似新闻";
    return;
  }

  similarEl.innerHTML = "";
  similar.forEach((s) => {
    const div = document.createElement("div");
    div.className = "similar-item";
    div.innerHTML = `${s.title} <span class="score">(${s.score})</span>`;
    div.onclick = () => loadNewsDetail(s.news_id, contentEl, similarEl);
    similarEl.appendChild(div);
  });
}

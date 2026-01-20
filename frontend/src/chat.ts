/**
 * 聊天组件模块
 * 实现悬浮对话框的交互逻辑
 */

import { sendChatMessageStream, type ChatMessage } from "./api";

// 消息历史
let messageHistory: ChatMessage[] = [];

// DOM 元素
let chatFab: HTMLButtonElement;
let chatContainer: HTMLDivElement;
let chatClose: HTMLButtonElement;
let chatMessages: HTMLDivElement;
let chatInput: HTMLTextAreaElement;
let chatSend: HTMLButtonElement;
let chatSuggestions: HTMLDivElement;

// 状态
let isOpen = false;
let isLoading = false;

/**
 * 初始化聊天组件
 */
export function initChat() {
  // 获取 DOM 元素
  chatFab = document.getElementById("chatFab") as HTMLButtonElement;
  chatContainer = document.getElementById("chatContainer") as HTMLDivElement;
  chatClose = document.getElementById("chatClose") as HTMLButtonElement;
  chatMessages = document.getElementById("chatMessages") as HTMLDivElement;
  chatInput = document.getElementById("chatInput") as HTMLTextAreaElement;
  chatSend = document.getElementById("chatSend") as HTMLButtonElement;
  chatSuggestions = document.getElementById(
    "chatSuggestions"
  ) as HTMLDivElement;

  if (
    !chatFab ||
    !chatContainer ||
    !chatClose ||
    !chatMessages ||
    !chatInput ||
    !chatSend
  ) {
    console.error("聊天组件 DOM 元素未找到");
    return;
  }

  // 绑定事件
  chatFab.addEventListener("click", toggleChat);
  chatClose.addEventListener("click", closeChat);
  chatSend.addEventListener("click", sendMessage);

  // 输入框事件
  chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });

  // 自动调整输入框高度
  chatInput.addEventListener("input", () => {
    chatInput.style.height = "auto";
    chatInput.style.height = Math.min(chatInput.scrollHeight, 100) + "px";
  });

  // 快捷问题点击
  if (chatSuggestions) {
    chatSuggestions.querySelectorAll(".chat-suggestion").forEach((btn) => {
      btn.addEventListener("click", () => {
        const question = btn.textContent || "";
        chatInput.value = question;
        sendMessage();
      });
    });
  }
}

/**
 * 切换对话框显示状态
 */
function toggleChat() {
  if (isOpen) {
    closeChat();
  } else {
    openChat();
  }
}

/**
 * 打开对话框
 */
function openChat() {
  isOpen = true;
  chatContainer.classList.add("visible");
  chatFab.classList.add("active");
  chatInput.focus();
}

/**
 * 关闭对话框
 */
function closeChat() {
  isOpen = false;
  chatContainer.classList.remove("visible");
  chatFab.classList.remove("active");
}

/**
 * 发送消息
 */
async function sendMessage() {
  const content = chatInput.value.trim();
  if (!content || isLoading) return;

  // 隐藏快捷问题
  if (chatSuggestions) {
    chatSuggestions.style.display = "none";
  }

  // 添加用户消息
  addMessage("user", content);
  messageHistory.push({ role: "user", content });

  // 清空输入框
  chatInput.value = "";
  chatInput.style.height = "auto";

  // 显示加载状态
  isLoading = true;
  chatSend.disabled = true;
  const loadingEl = addLoadingMessage();

  // 创建助手消息元素（用于流式显示）
  const assistantEl = document.createElement("div");
  assistantEl.className = "chat-message assistant";
  assistantEl.innerHTML = "";

  let fullContent = "";

  try {
    await sendChatMessageStream(
      messageHistory,
      // onChunk
      (chunk) => {
        // 移除加载动画（如果还在）
        if (loadingEl.parentNode) {
          loadingEl.remove();
          chatMessages.appendChild(assistantEl);
        }

        fullContent += chunk;
        // 渲染 Markdown
        assistantEl.innerHTML = renderMarkdown(fullContent);
        scrollToBottom();
      },
      // onDone
      () => {
        if (fullContent) {
          messageHistory.push({ role: "assistant", content: fullContent });
        }
        isLoading = false;
        chatSend.disabled = false;
      },
      // onError
      (error) => {
        loadingEl.remove();
        addMessage("assistant", `⚠️ 出错了: ${error}`);
        isLoading = false;
        chatSend.disabled = false;
      }
    );
  } catch (error) {
    loadingEl.remove();
    addMessage(
      "assistant",
      `⚠️ 请求失败: ${error instanceof Error ? error.message : "未知错误"}`
    );
    isLoading = false;
    chatSend.disabled = false;
  }
}

/**
 * 添加消息到聊天区域
 */
function addMessage(role: "user" | "assistant", content: string): HTMLElement {
  // 移除欢迎消息
  const welcome = chatMessages.querySelector(".chat-welcome");
  if (welcome) {
    welcome.remove();
  }

  const messageEl = document.createElement("div");
  messageEl.className = `chat-message ${role}`;

  if (role === "assistant") {
    messageEl.innerHTML = renderMarkdown(content);
  } else {
    messageEl.textContent = content;
  }

  chatMessages.appendChild(messageEl);
  scrollToBottom();

  return messageEl;
}

/**
 * 添加加载消息
 */
function addLoadingMessage(): HTMLElement {
  const loadingEl = document.createElement("div");
  loadingEl.className = "chat-message assistant loading";
  loadingEl.innerHTML = "<span></span><span></span><span></span>";
  chatMessages.appendChild(loadingEl);
  scrollToBottom();
  return loadingEl;
}

/**
 * 滚动到底部
 */
function scrollToBottom() {
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

/**
 * 简单的 Markdown 渲染
 */
function renderMarkdown(text: string): string {
  let html = text;

  // 转义 HTML
  html = html
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");

  // 代码块
  html = html.replace(/```(\w*)\n([\s\S]*?)```/g, (_, lang, code) => {
    return `<pre><code class="language-${lang}">${code.trim()}</code></pre>`;
  });

  // 行内代码
  html = html.replace(/`([^`]+)`/g, "<code>$1</code>");

  // 标题
  html = html.replace(/^### (.+)$/gm, "<h3>$1</h3>");
  html = html.replace(/^## (.+)$/gm, "<h2>$1</h2>");
  html = html.replace(/^# (.+)$/gm, "<h1>$1</h1>");

  // 粗体
  html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");

  // 斜体
  html = html.replace(/\*([^*]+)\*/g, "<em>$1</em>");

  // 逻辑链（箭头）- 特殊处理
  html = html.replace(
    /([^→\n]+)→([^→\n]+(?:→[^→\n]+)*)/g,
    (match) => {
      const steps = match.split("→").map((s) => s.trim());
      return `<div class="logic-chain">${steps.join('<span class="logic-arrow"> → </span>')}</div>`;
    }
  );

  // 无序列表
  html = html.replace(/^[*-] (.+)$/gm, "<li>$1</li>");
  html = html.replace(/(<li>.*<\/li>\n?)+/g, "<ul>$&</ul>");

  // 有序列表
  html = html.replace(/^\d+\. (.+)$/gm, "<li>$1</li>");

  // 引用
  html = html.replace(/^> (.+)$/gm, "<blockquote>$1</blockquote>");

  // 段落（连续的换行变成段落）
  html = html.replace(/\n\n/g, "</p><p>");
  html = html.replace(/\n/g, "<br>");

  // 包裹在段落中
  if (!html.startsWith("<")) {
    html = `<p>${html}</p>`;
  }

  return html;
}

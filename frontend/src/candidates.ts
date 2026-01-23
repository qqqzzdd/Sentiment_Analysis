import {
  fetchFactorCandidates,
  fetchCandidatesStats,
  fetchReviewQueue,
  reviewFactorCandidate,
  type FactorCandidate,
  type CandidatesStats,
  type ReviewResponse,
} from './api';

/**
 * 渲染候选因子管理面板
 */
export function renderCandidatesPanel(container: HTMLElement): void {
  container.innerHTML = `
    <div class="candidates-panel">
      <div class="panel-header">
        <h2>📋 因子候选审核</h2>
        <div class="stats-section" id="candidatesStats"></div>
      </div>

      <div class="filters-section">
        <select id="statusFilter">
          <option value="">全部状态</option>
          <option value="pending">待审核</option>
          <option value="reviewing">审核中</option>
          <option value="approved">已批准</option>
          <option value="rejected">已拒绝</option>
          <option value="merged">已合并</option>
        </select>
        <button id="loadCandidatesBtn">加载候选</button>
        <button id="loadReviewQueueBtn">审核队列</button>
      </div>

      <div class="candidates-list" id="candidatesList">
        <div class="loading">点击"加载候选"开始</div>
      </div>
    </div>
  `;

  // 绑定事件
  setupCandidatesEventListeners(container);

  // 加载统计信息
  loadCandidatesStats();
}

/**
 * 设置事件监听器
 */
function setupCandidatesEventListeners(container: HTMLElement): void {
  const statusFilter = container.querySelector('#statusFilter') as HTMLSelectElement;
  const loadBtn = container.querySelector('#loadCandidatesBtn') as HTMLButtonElement;
  const reviewQueueBtn = container.querySelector('#loadReviewQueueBtn') as HTMLButtonElement;

  loadBtn.addEventListener('click', () => {
    const status = statusFilter.value;
    loadCandidates(container, status);
  });

  reviewQueueBtn.addEventListener('click', () => {
    loadReviewQueue(container);
  });

  statusFilter.addEventListener('change', () => {
    const status = statusFilter.value;
    loadCandidates(container, status);
  });
}

/**
 * 加载候选统计信息
 */
async function loadCandidatesStats(): Promise<void> {
  try {
    const stats = await fetchCandidatesStats();
    const statsEl = document.getElementById('candidatesStats');
    if (statsEl) {
      statsEl.innerHTML = `
        <div class="stats-grid">
          <div class="stat-item">
            <span class="stat-label">总数</span>
            <span class="stat-value">${stats.total}</span>
          </div>
          <div class="stat-item pending">
            <span class="stat-label">待审核</span>
            <span class="stat-value">${stats.pending}</span>
          </div>
          <div class="stat-item reviewing">
            <span class="stat-label">审核中</span>
            <span class="stat-value">${stats.reviewing}</span>
          </div>
          <div class="stat-item approved">
            <span class="stat-label">已批准</span>
            <span class="stat-value">${stats.approved}</span>
          </div>
          <div class="stat-item rejected">
            <span class="stat-label">已拒绝</span>
            <span class="stat-value">${stats.rejected}</span>
          </div>
          <div class="stat-item merged">
            <span class="stat-label">已合并</span>
            <span class="stat-value">${stats.merged}</span>
          </div>
        </div>
      `;
    }
  } catch (error) {
    console.error('加载候选统计失败:', error);
  }
}

/**
 * 加载候选因子列表
 */
async function loadCandidates(container: HTMLElement, status?: string): Promise<void> {
  const listEl = container.querySelector('#candidatesList') as HTMLElement;
  listEl.innerHTML = '<div class="loading">加载中...</div>';

  try {
    const response = await fetchFactorCandidates(status);
    renderCandidatesList(listEl, response.candidates);
  } catch (error) {
    console.error('加载候选列表失败:', error);
    listEl.innerHTML = '<div class="error">加载失败，请重试</div>';
  }
}

/**
 * 加载审核队列
 */
async function loadReviewQueue(container: HTMLElement): Promise<void> {
  const listEl = container.querySelector('#candidatesList') as HTMLElement;
  listEl.innerHTML = '<div class="loading">加载审核队列...</div>';

  try {
    const candidates = await fetchReviewQueue();
    renderCandidatesList(listEl, candidates, true);
  } catch (error) {
    console.error('加载审核队列失败:', error);
    listEl.innerHTML = '<div class="error">加载失败，请重试</div>';
  }
}

/**
 * 渲染候选列表
 */
function renderCandidatesList(
  container: HTMLElement,
  candidates: FactorCandidate[],
  isReviewQueue: boolean = false
): void {
  if (candidates.length === 0) {
    container.innerHTML = '<div class="no-data">暂无候选因子</div>';
    return;
  }

  container.innerHTML = '';

  candidates.forEach(candidate => {
    const candidateEl = createCandidateCard(candidate, isReviewQueue);
    container.appendChild(candidateEl);
  });
}

/**
 * 创建候选卡片
 */
function createCandidateCard(candidate: FactorCandidate, isReviewQueue: boolean): HTMLElement {
  const card = document.createElement('div');
  card.className = `candidate-card status-${candidate.status}`;

  const statusText = {
    pending: '待审核',
    reviewing: '审核中',
    approved: '已批准',
    rejected: '已拒绝',
    merged: '已合并'
  }[candidate.status] || candidate.status;

  const statusClass = `status-${candidate.status}`;

  card.innerHTML = `
    <div class="candidate-header">
      <div class="candidate-title">
        <span class="candidate-code">${candidate.code}</span>
        <span class="candidate-name">${candidate.name}</span>
      </div>
      <div class="candidate-status ${statusClass}">${statusText}</div>
    </div>

    <div class="candidate-meta">
      <div class="meta-item">
        <span class="meta-label">分类：</span>
        <span class="meta-value">${candidate.category}</span>
      </div>
      <div class="meta-item">
        <span class="meta-label">相似度：</span>
        <span class="meta-value">${(candidate.similarity_score * 100).toFixed(1)}%</span>
      </div>
      <div class="meta-item">
        <span class="meta-label">创建时间：</span>
        <span class="meta-value">${new Date(candidate.created_at).toLocaleString()}</span>
      </div>
    </div>

    <div class="candidate-news">
      <div class="news-title">来源新闻：${candidate.news_title}</div>
    </div>

    <div class="candidate-recommendation">
      <div class="rec-label">AI建议：</div>
      <div class="rec-content">${candidate.ai_recommendation}</div>
    </div>

    ${candidate.reviewer_notes ? `
      <div class="candidate-notes">
        <div class="notes-label">审核备注：</div>
        <div class="notes-content">${candidate.reviewer_notes}</div>
      </div>
    ` : ''}

    ${isReviewQueue ? `
      <div class="review-actions">
        <button class="review-btn approve-btn" data-action="approve" data-id="${candidate.id}">批准</button>
        <button class="review-btn reject-btn" data-action="reject" data-id="${candidate.id}">拒绝</button>
        <button class="review-btn merge-btn" data-action="merge" data-id="${candidate.id}">合并</button>
      </div>

      <div class="review-form" id="reviewForm-${candidate.id}" style="display: none;">
        <textarea placeholder="审核备注（可选）" id="reviewNotes-${candidate.id}" rows="3"></textarea>
        <div class="form-actions">
          <button class="confirm-btn" data-action="confirm" data-id="${candidate.id}">确认</button>
          <button class="cancel-btn" data-action="cancel" data-id="${candidate.id}">取消</button>
        </div>
      </div>
    ` : ''}
  `;

  // 绑定审核事件
  if (isReviewQueue) {
    setupReviewEventListeners(card, candidate.id);
  }

  return card;
}

/**
 * 设置审核事件监听器
 */
function setupReviewEventListeners(card: HTMLElement, candidateId: number): void {
  const actionBtns = card.querySelectorAll('.review-btn');
  const confirmBtn = card.querySelector('.confirm-btn') as HTMLButtonElement;
  const cancelBtn = card.querySelector('.cancel-btn') as HTMLButtonElement;
  const reviewForm = card.querySelector('.review-form') as HTMLElement;

  actionBtns.forEach(btn => {
    btn.addEventListener('click', (e) => {
      const action = (e.target as HTMLElement).dataset.action;
      if (action === 'approve' || action === 'reject' || action === 'merge') {
        showReviewForm(card, action);
      }
    });
  });

  confirmBtn?.addEventListener('click', () => {
    const action = reviewForm.dataset.action;
    const notes = (card.querySelector(`#reviewNotes-${candidateId}`) as HTMLTextAreaElement).value;
    performReview(candidateId, action as any, notes);
  });

  cancelBtn?.addEventListener('click', () => {
    hideReviewForm(card);
  });
}

/**
 * 显示审核表单
 */
function showReviewForm(card: HTMLElement, action: string): void {
  const reviewForm = card.querySelector('.review-form') as HTMLElement;
  const reviewActions = card.querySelector('.review-actions') as HTMLElement;

  reviewForm.dataset.action = action;
  reviewForm.style.display = 'block';
  reviewActions.style.display = 'none';

  // 设置确认按钮文本
  const confirmBtn = reviewForm.querySelector('.confirm-btn') as HTMLButtonElement;
  const actionText = {
    approve: '批准',
    reject: '拒绝',
    merge: '合并'
  }[action] || '确认';

  confirmBtn.textContent = actionText;
}

/**
 * 隐藏审核表单
 */
function hideReviewForm(card: HTMLElement): void {
  const reviewForm = card.querySelector('.review-form') as HTMLElement;
  const reviewActions = card.querySelector('.review-actions') as HTMLElement;

  reviewForm.style.display = 'none';
  reviewActions.style.display = 'flex';
}

/**
 * 执行审核操作
 */
async function performReview(candidateId: number, action: 'approve' | 'reject' | 'merge', notes: string): Promise<void> {
  const reviewer = 'frontend_user'; // 可以从用户系统获取

  try {
    const response: ReviewResponse = await reviewFactorCandidate(candidateId, {
      action,
      reviewer,
      notes: notes || undefined
    });

    if (response.success) {
      alert(`审核成功: ${action}`);
      // 重新加载列表
      const container = document.querySelector('.candidates-panel') as HTMLElement;
      if (container) {
        loadReviewQueue(container);
        loadCandidatesStats();
      }
    } else {
      alert(`审核失败: ${response.message}`);
    }
  } catch (error) {
    console.error('审核失败:', error);
    alert('审核失败，请重试');
  }
}
/* QueryMind Vanilla JS Application */

(() => {
  const state = {
    user: null,
    isRegisterMode: false,
    activeConversationId: null,
    activeChart: null,
    currentView: 'workspace',
  };

  const PALETTE = [
    '#6366f1',
    '#10b981',
    '#f59e0b',
    '#3b82f6',
    '#ec4899',
    '#8b5cf6',
    '#14b8a6',
    '#f97316',
  ];

  const el = (id) => document.getElementById(id);

  function getCookie(name) {
    const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
    return match ? decodeURIComponent(match[2]) : '';
  }

  async function apiFetch(url, options = {}) {
    const method = (options.method || 'GET').toUpperCase();
    const headers = { ...(options.headers || {}) };
    if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
      headers['X-CSRFToken'] = getCookie('csrftoken');
    }
    if (options.body && !headers['Content-Type']) {
      headers['Content-Type'] = 'application/json';
    }
    const resp = await fetch(url, {
      credentials: 'same-origin',
      ...options,
      method,
      headers,
    });
    if (resp.status === 204) {
      return null;
    }
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const msg = data.detail || data.error || JSON.stringify(data) || `HTTP ${resp.status}`;
      throw new Error(msg);
    }
    return data;
  }

  function escapeHtml(value) {
    return String(value ?? '')
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&#39;');
  }

  function formatCell(value) {
    if (value === null || value === undefined) return '—';
    if (typeof value === 'number') {
      return Number.isInteger(value) ? value.toLocaleString() : value.toLocaleString(undefined, { maximumFractionDigits: 2 });
    }
    return String(value);
  }

  /* Navigation & Auth UI */
  function setView(viewName) {
    state.currentView = viewName;
    document.querySelectorAll('.nav-item').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.view === viewName);
    });
    document.querySelectorAll('.view-section').forEach((sec) => {
      sec.classList.toggle('hidden', sec.id !== `view-${viewName}`);
    });
    const titles = {
      workspace: 'Analytical Workspace',
      dashboard: 'Executive Dashboard',
      history: 'Analysis History',
      settings: 'Schema & Settings',
    };
    el('topbar-title').textContent = titles[viewName] || 'QueryMind';
    el('sidebar').classList.remove('open');

    if (state.user) {
      if (viewName === 'dashboard' || viewName === 'history') loadDashboardStats();
      if (viewName === 'settings') loadSchemaExplorer();
    }
  }

  function updateAuthUI() {
    const authPanel = el('auth-panel');
    const authBtn = el('auth-action-btn');
    if (state.user) {
      authPanel.classList.add('hidden');
      el('user-name').textContent = state.user.username;
      el('user-status').textContent = 'Authenticated';
      el('user-avatar').textContent = state.user.username.slice(0, 1).toUpperCase();
      authBtn.textContent = 'Sign Out';
      setView(state.currentView);
      loadConversations();
      loadDashboardStats();
    } else {
      authPanel.classList.remove('hidden');
      document.querySelectorAll('.view-section').forEach((s) => s.classList.add('hidden'));
      el('user-name').textContent = 'Not signed in';
      el('user-status').textContent = 'Guest';
      el('user-avatar').textContent = '?';
      authBtn.textContent = 'Sign In';
      el('conversation-list').innerHTML = '<li class="empty-muted">Sign in to view history</li>';
    }
  }

  async function checkSession() {
    try {
      state.user = await apiFetch('/api/auth/me/');
    } catch {
      state.user = null;
    }
    updateAuthUI();
  }

  async function checkDatabaseStatus() {
    const pill = el('db-status-pill');
    const text = el('db-status-text');
    try {
      const data = await apiFetch('/api/database/status/');
      pill.classList.toggle('ok', Boolean(data.database_connected));
      pill.classList.toggle('err', !data.database_connected);
      text.textContent = data.database_connected
        ? `PostgreSQL Connected`
        : 'DB Disconnected';
      el('settings-db-info').innerHTML = `
        <p><strong>Status:</strong> ${escapeHtml(data.status)}</p>
        <p><strong>Engine:</strong> ${escapeHtml(data.database_engine)}</p>
        <p><strong>Detail:</strong> ${escapeHtml(data.detail)}</p>
      `;
    } catch (err) {
      pill.classList.add('err');
      text.textContent = 'DB Error';
      el('settings-db-info').innerHTML = `<p class="error-banner">${escapeHtml(err.message)}</p>`;
    }
  }

  /* Conversations & History */
  async function loadConversations() {
    if (!state.user) return;
    try {
      const items = await apiFetch('/api/conversations/');
      const list = el('conversation-list');
      if (!items.length) {
        list.innerHTML = '<li class="empty-muted">No conversations yet</li>';
        return;
      }
      list.innerHTML = items
        .map(
          (c) => `
          <li class="conversation-item ${c.id === state.activeConversationId ? 'active' : ''}" data-id="${escapeHtml(c.id)}">
            <span class="conversation-title">${escapeHtml(c.title)}</span>
          </li>`
        )
        .join('');
      list.querySelectorAll('.conversation-item').forEach((item) => {
        item.addEventListener('click', () => {
          state.activeConversationId = item.dataset.id;
          loadConversations();
          setView('workspace');
        });
      });
    } catch {
      // Ignore transient load error
    }
  }

  async function loadDashboardStats() {
    if (!state.user) return;
    try {
      const data = await apiFetch('/api/dashboard/stats/');
      const kpis = data.ecommerce_kpis || {};
      el('kpi-grid').innerHTML = `
        <div class="kpi-card">
          <div class="kpi-label">E-Commerce Revenue</div>
          <div class="kpi-value">$${Number(kpis.total_revenue || 0).toLocaleString()}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Valid Orders</div>
          <div class="kpi-value">${Number(kpis.total_orders || 0).toLocaleString()}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Avg Order Value</div>
          <div class="kpi-value">$${Number(kpis.avg_order_value || 0).toLocaleString()}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Your Analyses</div>
          <div class="kpi-value">${data.completed_analyses} / ${data.total_analyses}</div>
        </div>
      `;

      const renderHistoryRows = (targetId) => {
        const container = el(targetId);
        const recent = data.recent_analyses || [];
        if (!recent.length) {
          container.innerHTML = '<p class="empty-muted">No analyses executed yet.</p>';
          return;
        }
        container.innerHTML = recent
          .map(
            (a) => `
            <div class="history-row" data-analysis-id="${escapeHtml(a.id)}">
              <div>
                <div><strong>${escapeHtml(a.question)}</strong></div>
                <div class="muted">${new Date(a.created_at).toLocaleString()} · ${a.execution_time}s</div>
              </div>
              <span class="badge ${a.execution_status === 'completed' ? 'badge-done' : 'badge-error'}">
                ${escapeHtml(a.execution_status)}
              </span>
            </div>`
          )
          .join('');
        container.querySelectorAll('.history-row').forEach((row) => {
          row.addEventListener('click', () => loadAnalysisById(row.dataset.analysisId));
        });
      };

      renderHistoryRows('recent-analyses-list');
      renderHistoryRows('history-list');
    } catch {
      // Ignore
    }
  }

  async function loadSchemaExplorer() {
    if (!state.user) return;
    try {
      const data = await apiFetch('/api/schema/');
      const container = el('schema-explorer');
      container.innerHTML = (data.tables || [])
        .map(
          (tbl) => `
          <div class="schema-table-card">
            <h4>${escapeHtml(data.schema)}.${escapeHtml(tbl.table_name)}</h4>
            ${(tbl.columns || [])
              .map(
                (col) => `
                <div class="schema-col">
                  <span>${escapeHtml(col.name)}</span>
                  <span class="muted">${escapeHtml(col.data_type)}</span>
                </div>`
              )
              .join('')}
          </div>`
        )
        .join('');
    } catch (err) {
      el('schema-explorer').innerHTML = `<div class="error-banner">${escapeHtml(err.message)}</div>`;
    }
  }

  /* Rendering Results & Chart.js */
  function renderChart(chartCfg) {
    const card = el('chart-card');
    if (state.activeChart) {
      state.activeChart.destroy();
      state.activeChart = null;
    }

    if (!chartCfg || !chartCfg.should_render || !(chartCfg.labels || []).length) {
      card.classList.add('hidden');
      return;
    }

    card.classList.remove('hidden');
    el('chart-title').textContent = chartCfg.title || 'Visualization';

    const rawType = chartCfg.chart_type || 'bar';
    let chartJsType = rawType;
    let indexAxis = 'x';
    let fillArea = false;

    if (rawType === 'horizontal_bar') {
      chartJsType = 'bar';
      indexAxis = 'y';
    } else if (rawType === 'grouped_bar') {
      chartJsType = 'bar';
    } else if (rawType === 'area') {
      chartJsType = 'line';
      fillArea = true;
    }

    const isCircular = chartJsType === 'pie' || chartJsType === 'doughnut';
    const datasets = (chartCfg.datasets || []).map((ds, idx) => {
      const color = PALETTE[idx % PALETTE.length];
      return {
        label: ds.label,
        data: ds.data,
        backgroundColor: isCircular
          ? chartCfg.labels.map((_, i) => PALETTE[i % PALETTE.length])
          : fillArea
            ? 'rgba(99, 102, 241, 0.25)'
            : color,
        borderColor: isCircular ? '#0b1020' : color,
        borderWidth: isCircular ? 2 : 2,
        fill: fillArea,
        tension: 0.3,
      };
    });

    const ctx = el('analysis-chart').getContext('2d');
    state.activeChart = new Chart(ctx, {
      type: chartJsType,
      data: {
        labels: chartCfg.labels,
        datasets,
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        indexAxis,
        plugins: {
          legend: { labels: { color: '#eef2ff' } },
        },
        scales: isCircular
          ? {}
          : {
              x: { ticks: { color: '#94a3b8' }, grid: { color: 'rgba(148,163,184,0.12)' } },
              y: { ticks: { color: '#94a3b8' }, grid: { color: 'rgba(148,163,184,0.12)' } },
            },
      },
    });
  }

  function renderAnalysis(analysis) {
    el('workspace-empty').classList.add('hidden');
    el('results-container').classList.remove('hidden');

    const resultData = analysis.result_data || {};
    const columns = resultData.columns || [];
    const rows = resultData.rows || [];
    const meta = resultData.execution_metadata || {};

    el('result-summary').textContent = analysis.result_summary || 'No summary returned.';
    el('execution-meta-pills').innerHTML = `
      <span class="meta-pill">Status: ${escapeHtml(analysis.execution_status)}</span>
      <span class="meta-pill">Time: ${analysis.execution_time}s</span>
      <span class="meta-pill">Rows: ${rows.length}</span>
    `;

    el('generated-sql-code').textContent = analysis.generated_sql || '-- No SQL generated';
    el('sql-explanation-text').textContent = resultData.sql_explanation || '';

    // Table
    el('row-count-label').textContent = `${rows.length} row(s)`;
    const thead = el('results-table').querySelector('thead');
    const tbody = el('results-table').querySelector('tbody');
    if (columns.length && rows.length) {
      thead.innerHTML = `<tr>${columns.map((c) => `<th>${escapeHtml(c)}</th>`).join('')}</tr>`;
      tbody.innerHTML = rows
        .map(
          (r) =>
            `<tr>${columns.map((c) => `<td>${escapeHtml(formatCell(r[c]))}</td>`).join('')}</tr>`
        )
        .join('');
    } else {
      thead.innerHTML = '';
      tbody.innerHTML = '<tr><td class="empty-muted">No rows returned.</td></tr>';
    }

    // Chart
    renderChart(resultData.chart_configuration);

    // Trace & MCP tools
    const toolsUsed = meta.mcp_tools_used || [];
    const trace = meta.trace || [];
    el('trace-details').innerHTML = `
      <p class="muted"><strong>MCP Tools Used:</strong> ${toolsUsed.length ? escapeHtml(toolsUsed.join(', ')) : 'None'}</p>
      <ol class="stepper" style="margin-top: 12px;">
        ${trace
          .map(
            (t) => `
            <li class="step-item done">
              <div class="step-node">${escapeHtml(t.node)}</div>
              <div>${escapeHtml(t.detail)}</div>
            </li>`
          )
          .join('')}
      </ol>
    `;
  }

  async function loadAnalysisById(analysisId) {
    setView('workspace');
    el('workspace-error').classList.add('hidden');
    try {
      const analysis = await apiFetch(`/api/analysis/${analysisId}/`);
      state.activeConversationId = analysis.conversation_id;
      el('question-input').value = analysis.question;
      renderAnalysis(analysis);
    } catch (err) {
      el('workspace-error').textContent = err.message;
      el('workspace-error').classList.remove('hidden');
    }
  }

  /* SSE Streaming Query Execution */
  async function runStreamingAnalysis(question) {
    const submitBtn = el('submit-query-btn');
    const progressCard = el('progress-card');
    const stepper = el('agent-stepper');
    const statusBadge = el('progress-status-badge');
    const errBanner = el('workspace-error');

    submitBtn.disabled = true;
    submitBtn.textContent = 'Analyzing...';
    errBanner.classList.add('hidden');
    el('workspace-empty').classList.add('hidden');
    progressCard.classList.remove('hidden');
    stepper.innerHTML = '';
    statusBadge.className = 'badge badge-running';
    statusBadge.textContent = 'Running';

    try {
      const resp = await fetch('/api/analyze/stream/', {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': getCookie('csrftoken'),
        },
        body: JSON.stringify({
          question,
          conversation_id: state.activeConversationId,
        }),
      });

      if (!resp.ok || !resp.body) {
        const errData = await resp.json().catch(() => ({}));
        throw new Error(errData.detail || `Request failed with status ${resp.status}`);
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let completedAnalysisId = null;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const frames = buffer.split('\n\n');
        buffer = frames.pop() || '';

        for (const frame of frames) {
          const lines = frame.split('\n');
          let eventName = 'message';
          let dataStr = '';
          for (const line of lines) {
            if (line.startsWith('event:')) eventName = line.slice(6).trim();
            if (line.startsWith('data:')) dataStr += line.slice(5).trim();
          }
          if (!dataStr) continue;
          const payload = JSON.parse(dataStr);

          if (payload.conversation_id) {
            state.activeConversationId = payload.conversation_id;
          }

          if (eventName === 'progress') {
            const li = document.createElement('li');
            li.className = 'step-item done';
            li.innerHTML = `<div class="step-node">${escapeHtml(payload.node)}</div><div>${escapeHtml(payload.message)}</div>`;
            stepper.appendChild(li);
          } else if (eventName === 'completed') {
            completedAnalysisId = payload.analysis_id;
            statusBadge.className = 'badge badge-done';
            statusBadge.textContent = `Done (${payload.execution_time}s)`;
          } else if (eventName === 'error') {
            throw new Error(payload.error || 'Analysis failed.');
          }
        }
      }

      if (completedAnalysisId) {
        const fullAnalysis = await apiFetch(`/api/analysis/${completedAnalysisId}/`);
        renderAnalysis(fullAnalysis);
        loadConversations();
        loadDashboardStats();
      }
    } catch (err) {
      statusBadge.className = 'badge badge-error';
      statusBadge.textContent = 'Failed';
      errBanner.textContent = err.message;
      errBanner.classList.remove('hidden');
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = 'Run Analysis';
    }
  }

  /* Event Bindings */
  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.nav-item').forEach((btn) => {
      btn.addEventListener('click', () => setView(btn.dataset.view));
    });

    el('sidebar-open').addEventListener('click', () => el('sidebar').classList.add('open'));
    el('sidebar-close').addEventListener('click', () => el('sidebar').classList.remove('open'));

    el('new-analysis-btn').addEventListener('click', () => {
      state.activeConversationId = null;
      el('question-input').value = '';
      el('results-container').classList.add('hidden');
      el('progress-card').classList.add('hidden');
      el('workspace-error').classList.add('hidden');
      el('workspace-empty').classList.remove('hidden');
      setView('workspace');
      loadConversations();
    });

    el('auth-toggle-btn').addEventListener('click', () => {
      state.isRegisterMode = !state.isRegisterMode;
      el('auth-title').textContent = state.isRegisterMode
        ? 'Create QueryMind Account'
        : 'Sign in to QueryMind';
      el('auth-submit-btn').textContent = state.isRegisterMode ? 'Register' : 'Sign In';
      el('auth-toggle-btn').textContent = state.isRegisterMode
        ? 'Already have an account? Sign In'
        : 'Need an account? Register';
      el('auth-email-group').classList.toggle('hidden', !state.isRegisterMode);
      el('auth-error').classList.add('hidden');
    });

    el('auth-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      el('auth-error').classList.add('hidden');
      const username = el('auth-username').value.trim();
      const password = el('auth-password').value;
      const email = el('auth-email').value.trim();
      try {
        if (state.isRegisterMode) {
          state.user = await apiFetch('/api/auth/register/', {
            method: 'POST',
            body: JSON.stringify({ username, email, password }),
          });
        } else {
          state.user = await apiFetch('/api/auth/login/', {
            method: 'POST',
            body: JSON.stringify({ username, password }),
          });
        }
        updateAuthUI();
      } catch (err) {
        el('auth-error').textContent = err.message;
        el('auth-error').classList.remove('hidden');
      }
    });

    el('auth-action-btn').addEventListener('click', async () => {
      if (state.user) {
        await apiFetch('/api/auth/logout/', { method: 'POST' });
        state.user = null;
        state.activeConversationId = null;
        updateAuthUI();
      } else {
        el('auth-panel').classList.remove('hidden');
      }
    });

    el('query-form').addEventListener('submit', (e) => {
      e.preventDefault();
      const question = el('question-input').value.trim();
      if (question.length >= 3) {
        runStreamingAnalysis(question);
      }
    });

    document.querySelectorAll('#examples-row .chip').forEach((chip) => {
      chip.addEventListener('click', () => {
        el('question-input').value = chip.dataset.question;
        runStreamingAnalysis(chip.dataset.question);
      });
    });

    el('copy-sql-btn').addEventListener('click', async () => {
      const sql = el('generated-sql-code').textContent;
      await navigator.clipboard.writeText(sql);
      el('copy-sql-btn').textContent = 'Copied!';
      setTimeout(() => {
        el('copy-sql-btn').textContent = 'Copy SQL';
      }, 1500);
    });

    el('refresh-dashboard-btn').addEventListener('click', loadDashboardStats);
    el('refresh-history-btn').addEventListener('click', loadDashboardStats);

    checkDatabaseStatus();
    checkSession();
  });
})();

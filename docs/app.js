(() => {
  'use strict';

  const STAR_KEY = 'china_disaster_monitor_stars_v1';
  const PAGE_SIZE = 30;

  const CAT_COLORS = {
    earthquake: { fg: '#b91c1c', bg: '#fef2f2' },
    flood: { fg: '#0f766e', bg: '#f0fdfa' },
    typhoon: { fg: '#1d4ed8', bg: '#eff6ff' },
    landslide: { fg: '#4d7c0f', bg: '#f7fee7' },
    extreme_weather: { fg: '#b45309', bg: '#fffbeb' },
    fire: { fg: '#c2410c', bg: '#fff7ed' },
    other: { fg: '#52525b', bg: '#f4f4f5' },
  };

  const GROUP_LABELS = {
    international: '外國傳媒',
    hk: '香港傳媒',
    official: '官方警報',
  };

  const state = {
    data: null,
    group: 'all',
    category: 'all',
    region: 'all',
    priorityOnly: false,
    priorityId: null,
    dateKey: null,
    dateEndKey: null,
    timeframe: '180d',
    query: '',
    starredOnly: false,
    breakdownMode: 'category',
    digestScope: 'filtered',
    visibleLimit: PAGE_SIZE,
    stars: loadStars(),
  };

  const el = (id) => document.getElementById(id);

  function loadStars() {
    try {
      const raw = JSON.parse(localStorage.getItem(STAR_KEY) || '[]');
      return new Set(Array.isArray(raw) ? raw : []);
    } catch {
      return new Set();
    }
  }

  function saveStars() {
    try {
      localStorage.setItem(STAR_KEY, JSON.stringify([...state.stars]));
    } catch {
      // ignore storage errors
    }
  }

  function esc(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function hktDateKey(isoStr) {
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return '';
    // Shift UTC by +8 hours to format HKT date key YYYY-MM-DD
    const hkt = new Date(d.getTime() + 8 * 3600 * 1000);
    return hkt.toISOString().slice(0, 10);
  }

  function formatHKT(isoStr) {
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return '—';
    const hkt = new Date(d.getTime() + 8 * 3600 * 1000);
    const iso = hkt.toISOString();
    return `${iso.slice(0, 10)} ${iso.slice(11, 16)} HKT`;
  }

  function relativeTime(isoStr) {
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return '';
    const diffMin = Math.floor((Date.now() - d.getTime()) / 60000);
    if (diffMin < 1) return '剛剛';
    if (diffMin < 60) return `${diffMin} 分鐘前`;
    const diffHr = Math.floor(diffMin / 60);
    if (diffHr < 24) return `${diffHr} 小時前`;
    const diffDay = Math.floor(diffHr / 24);
    if (diffDay < 60) return `${diffDay} 日前`;
    return `${Math.floor(diffDay / 30)} 個月前`;
  }

  function shortRegion(region) {
    if (!region) return '中國內地';
    return region.split(' ')[0];
  }

  function catLabel(catKey) {
    return state.data?.categories?.[catKey]?.label_zh || catKey;
  }

  function catColor(catKey) {
    return CAT_COLORS[catKey] || CAT_COLORS.other;
  }

  function showToast(msg) {
    const node = el('toast');
    node.textContent = msg;
    node.hidden = false;
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => {
      node.hidden = true;
    }, 2400);
  }

  function getFilteredArticles(ignoreDate = false) {
    const all = state.data?.articles || [];
    const now = Date.now();
    const q = state.query.trim().toLowerCase();

    return all.filter((art) => {
      if (state.group !== 'all' && art.group !== state.group) return false;
      if (state.category !== 'all' && art.category !== state.category) return false;
      if (state.region !== 'all' && art.region !== state.region) return false;
      if (state.priorityOnly && !art.is_priority) return false;
      if (state.priorityId && !(art.priority_ids || []).includes(state.priorityId)) return false;
      if (state.starredOnly && !state.stars.has(art.id)) return false;

      if (state.timeframe !== 'all') {
        const pubMs = new Date(art.published_at).getTime();
        if (!Number.isNaN(pubMs)) {
          const daysMap = { '24h': 1, '7d': 7, '30d': 30, '90d': 90, '180d': 185 };
          const days = daysMap[state.timeframe] || 185;
          if (now - pubMs > days * 86400 * 1000) return false;
        }
      }

      if (!ignoreDate && state.dateKey) {
        const dk = hktDateKey(art.published_at);
        if (state.dateEndKey) {
          if (dk < state.dateKey || dk > state.dateEndKey) return false;
        } else if (dk !== state.dateKey) {
          return false;
        }
      }

      if (q) {
        const hay = [
          art.title,
          art.summary,
          art.source_name,
          art.source_short,
          art.region,
          ...(art.keywords || []),
        ]
          .join(' ')
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function renderHeader() {
    const meta = state.data?.meta || {};
    const ok = meta.sources_ok ?? 0;
    const total = meta.sources_total ?? 0;
    el('last-updated').textContent = meta.updated_hkt || '—';
    el('footer-updated').textContent = `Data refreshed: ${meta.updated_hkt || '—'}`;
    el('sources-summary').textContent = `${ok}/${total}`;
    el('starred-count').textContent = String(state.stars.size);

    const dot = el('health-dot');
    dot.className = 'status-dot';
    if (total > 0 && ok < total) {
      dot.classList.add(ok === 0 ? 'err' : 'warn');
    }
  }

  function renderKPIs(filtered) {
    const all = state.data?.articles || [];
    const now = Date.now();
    const count24h = all.filter((a) => now - new Date(a.published_at).getTime() <= 86400 * 1000).length;
    const outlets = new Set(filtered.map((a) => a.source_name));
    const regionCounts = new Map();
    filtered.forEach((a) => {
      const r = shortRegion(a.region);
      regionCounts.set(r, (regionCounts.get(r) || 0) + 1);
    });
    const sortedRegions = [...regionCounts.entries()].sort((a, b) => b[1] - a[1]);

    el('kpi-total').textContent = String(filtered.length);
    el('kpi-total-note').textContent = `全部收錄共 ${all.length} 則`;
    el('kpi-24h').textContent = String(count24h);
    el('kpi-outlets').textContent = String(outlets.size);
    el('kpi-outlets-note').textContent = `監察清單 ${state.data?.meta?.sources_total ?? 0} 個來源`;
    el('kpi-regions').textContent = String(regionCounts.size);
    el('kpi-top-region').textContent = sortedRegions.length
      ? `主要：${sortedRegions[0][0]}（${sortedRegions[0][1]} 則）`
      : '主要：—';
  }

  function renderCategoryPills() {
    const cats = state.data?.categories || {};
    const wrap = el('category-pills');
    const items = [
      `<button type="button" class="cat-pill ${state.category === 'all' ? 'active' : ''}" data-cat="all" id="cat-all">全部災種</button>`,
    ];
    for (const [key, info] of Object.entries(cats)) {
      const col = catColor(key);
      const isAct = state.category === key;
      items.push(
        `<button type="button" class="cat-pill ${isAct ? 'active' : ''}" data-cat="${esc(key)}" id="cat-${esc(key)}">` +
          `<span class="cat-dot" style="background:${isAct ? '#fff' : col.fg}"></span>` +
          `${esc(info.label_zh)}</button>`
      );
    }
    wrap.innerHTML = items.join('');
    wrap.querySelectorAll('[data-cat]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.category = btn.dataset.cat;
        state.visibleLimit = PAGE_SIZE;
        render();
      });
    });
  }

  function renderPriorityStrip() {
    const list = state.data?.priority_regions || [];
    const wrap = el('priority-chips');
    const all = state.data?.articles || [];
    const now = Date.now();

    const inTimeframe = all.filter((a) => {
      if (state.timeframe === 'all') return true;
      const pubMs = new Date(a.published_at).getTime();
      if (Number.isNaN(pubMs)) return true;
      const daysMap = { '24h': 1, '7d': 7, '30d': 30, '90d': 90, '180d': 185 };
      const days = daysMap[state.timeframe] || 185;
      return now - pubMs <= days * 86400 * 1000;
    });

    const totalPriority = inTimeframe.filter((a) => a.is_priority).length;
    el('priority-total-count').textContent = String(totalPriority);

    const allBtn = el('btn-priority-only');
    allBtn.classList.toggle('active', state.priorityOnly && !state.priorityId);
    allBtn.setAttribute('aria-pressed', String(state.priorityOnly && !state.priorityId));

    wrap.innerHTML = list
      .map((pr) => {
        const count = inTimeframe.filter((a) => (a.priority_ids || []).includes(pr.id)).length;
        const isAct = state.priorityId === pr.id;
        return (
          `<button type="button" class="priority-chip ${isAct ? 'active' : ''} ${count > 0 ? 'has-hits' : ''}" data-priority="${esc(pr.id)}" id="pr-${esc(pr.id)}">` +
            `<span>${esc(pr.label)}</span>` +
            `<span class="priority-count">${count}</span>` +
          `</button>`
        );
      })
      .join('');

    wrap.querySelectorAll('[data-priority]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const pid = btn.dataset.priority;
        if (state.priorityId === pid) {
          state.priorityId = null;
        } else {
          state.priorityId = pid;
          state.priorityOnly = false;
          state.region = 'all';
        }
        state.visibleLimit = PAGE_SIZE;
        render();
      });
    });
  }

  function renderActiveFilters() {
    const tags = [];
    if (state.priorityId) {
      const pr = (state.data?.priority_regions || []).find((p) => p.id === state.priorityId);
      tags.push(
        `<span class="filter-tag">重點地區：${esc(pr ? pr.label : state.priorityId)} <button type="button" data-clear="priorityId" aria-label="清除重點地區篩選">×</button></span>`
      );
    } else if (state.priorityOnly) {
      tags.push(
        `<span class="filter-tag">只睇全部重點地區 <button type="button" data-clear="priorityOnly" aria-label="清除重點篩選">×</button></span>`
      );
    }
    if (state.region !== 'all') {
      tags.push(
        `<span class="filter-tag">地區：${esc(shortRegion(state.region))} <button type="button" data-clear="region" aria-label="清除地區篩選">×</button></span>`
      );
    }
    if (state.dateKey) {
      const dLabel = state.dateEndKey ? `${state.dateKey}–${state.dateEndKey}` : state.dateKey;
      tags.push(
        `<span class="filter-tag">時段：${esc(dLabel)} <button type="button" data-clear="date" aria-label="清除日期篩選">×</button></span>`
      );
    }
    if (state.group !== 'all' || state.category !== 'all' || state.region !== 'all' || state.priorityOnly || state.priorityId || state.dateKey || state.query || state.starredOnly) {
      tags.push(`<button type="button" class="btn-reset" id="btn-reset-all">重設全部篩選</button>`);
    }
    const wrap = el('active-filters');
    wrap.innerHTML = tags.join('');
    wrap.querySelectorAll('[data-clear="priorityId"]').forEach((b) =>
      b.addEventListener('click', () => {
        state.priorityId = null;
        render();
      })
    );
    wrap.querySelectorAll('[data-clear="priorityOnly"]').forEach((b) =>
      b.addEventListener('click', () => {
        state.priorityOnly = false;
        render();
      })
    );
    wrap.querySelectorAll('[data-clear="region"]').forEach((b) =>
      b.addEventListener('click', () => {
        state.region = 'all';
        render();
      })
    );
    wrap.querySelectorAll('[data-clear="date"]').forEach((b) =>
      b.addEventListener('click', () => {
        state.dateKey = null;
        state.dateEndKey = null;
        render();
      })
    );
    const resetBtn = el('btn-reset-all');
    if (resetBtn) {
      resetBtn.addEventListener('click', () => {
        state.group = 'all';
        state.category = 'all';
        state.region = 'all';
        state.priorityOnly = false;
        state.priorityId = null;
        state.dateKey = null;
        state.dateEndKey = null;
        state.query = '';
        state.starredOnly = false;
        state.timeframe = '180d';
        el('search-input').value = '';
        el('time-filter').value = '180d';
        el('btn-starred-only').classList.remove('active');
        el('btn-starred-only').setAttribute('aria-pressed', 'false');
        document.querySelectorAll('.toolbar .seg-btn').forEach((b) => {
          const act = b.dataset.group === 'all';
          b.classList.toggle('active', act);
          b.setAttribute('aria-selected', String(act));
        });
        state.visibleLimit = PAGE_SIZE;
        render();
      });
    }
  }

  function renderTimeline(articlesForChart) {
    const wrap = el('timeline-chart');
    const titleEl = el('timeline-title');
    const todayHkt = hktDateKey(new Date().toISOString());
    const [y, m, d] = todayHkt.split('-').map(Number);
    const baseUtc = Date.UTC(y, m - 1, d);
    const useWeekly = state.timeframe === '90d' || state.timeframe === '180d' || state.timeframe === 'all';
    const buckets = [];

    if (useWeekly) {
      const weeks = state.timeframe === '90d' ? 13 : 26;
      titleEl.textContent = state.timeframe === '90d' ? '過去 3 個月報導趨勢（每週）' : '過去半年報導趨勢（每週）';
      for (let i = weeks - 1; i >= 0; i--) {
        const endMs = baseUtc - i * 7 * 86400 * 1000;
        const startMs = endMs - 6 * 86400 * 1000;
        const startKey = new Date(startMs).toISOString().slice(0, 10);
        const endKey = new Date(endMs).toISOString().slice(0, 10);
        buckets.push({ startKey, endKey, label: `${startKey.slice(5)}–${endKey.slice(5)}`, shortLabel: startKey.slice(5), count: 0 });
      }
      articlesForChart.forEach((a) => {
        const k = hktDateKey(a.published_at);
        for (const b of buckets) {
          if (k >= b.startKey && k <= b.endKey) {
            b.count += 1;
            break;
          }
        }
      });
    } else {
      const days = 30;
      titleEl.textContent = '過去 30 日報導趨勢（每日）';
      for (let i = days - 1; i >= 0; i--) {
        const key = new Date(baseUtc - i * 86400 * 1000).toISOString().slice(0, 10);
        buckets.push({ startKey: key, endKey: null, label: key, shortLabel: key.slice(5), count: 0 });
      }
      const idxMap = new Map(buckets.map((b, i) => [b.startKey, i]));
      articlesForChart.forEach((a) => {
        const i = idxMap.get(hktDateKey(a.published_at));
        if (i !== undefined) buckets[i].count += 1;
      });
    }

    const n = buckets.length;
    const maxCount = Math.max(1, ...buckets.map((b) => b.count));
    const w = 640;
    const h = 160;
    const padL = 28;
    const padR = 8;
    const padT = 12;
    const padB = 26;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;
    const step = plotW / n;
    const barW = Math.max(8, step - 5);

    const gridLines = [0, Math.ceil(maxCount / 2), maxCount]
      .filter((v, idx, arr) => arr.indexOf(v) === idx)
      .map((v) => {
        const yPos = padT + plotH - (v / maxCount) * plotH;
        return (
          `<line class="grid-line" x1="${padL}" y1="${yPos}" x2="${w - padR}" y2="${yPos}" />` +
          `<text class="axis-label" x="${padL - 6}" y="${yPos + 3}" text-anchor="end">${v}</text>`
        );
      })
      .join('');

    const labelStep = Math.max(1, Math.round(n / 5));
    const bars = buckets
      .map((b, idx) => {
        const val = b.count;
        const bh = val === 0 ? 3 : Math.max(4, (val / maxCount) * plotH);
        const x = padL + idx * step + (step - barW) / 2;
        const yPos = padT + plotH - bh;
        const isSelected = state.dateKey === b.startKey && (state.dateEndKey || null) === (b.endKey || null);
        const cls = ['bar-rect'];
        if (val === 0) cls.push('zero');
        if (isSelected) cls.push('selected');
        else if (state.dateKey && val > 0) cls.push('dimmed');

        const showLbl = idx === 0 || idx === n - 1 || (idx % labelStep === 0 && n - 1 - idx >= Math.ceil(labelStep / 2));
        const label = showLbl
          ? `<text class="axis-label" x="${x + barW / 2}" y="${h - 6}" text-anchor="middle">${b.shortLabel}</text>`
          : '';
        return `<rect class="${cls.join(' ')}" x="${x.toFixed(1)}" y="${yPos.toFixed(1)}" width="${barW.toFixed(1)}" height="${bh.toFixed(1)}" rx="2" data-start="${b.startKey}" data-end="${b.endKey || ''}" data-label="${b.label}" data-count="${val}" />${label}`;
      })
      .join('');

    wrap.innerHTML = `<svg class="timeline-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid meet">${gridLines}${bars}</svg>`;
    const activeRange = state.dateEndKey ? `${state.dateKey}–${state.dateEndKey}` : state.dateKey;
    el('timeline-hint').textContent = state.dateKey
      ? `已篩選 ${activeRange}（再點一下取消）`
      : useWeekly
        ? '點擊長條可篩選該週報導'
        : '點擊長條可篩選該日報導';

    const tip = el('chart-tooltip');
    wrap.querySelectorAll('.bar-rect').forEach((rect) => {
      rect.addEventListener('mouseenter', () => {
        const c = Number(rect.dataset.count);
        tip.textContent = `${rect.dataset.label}：${c} 則報導`;
        tip.hidden = false;
      });
      rect.addEventListener('mousemove', (e) => {
        tip.style.left = `${e.clientX + 12}px`;
        tip.style.top = `${e.clientY - 32}px`;
      });
      rect.addEventListener('mouseleave', () => {
        tip.hidden = true;
      });
      rect.addEventListener('click', () => {
        const c = Number(rect.dataset.count);
        if (c === 0) return;
        const sk = rect.dataset.start;
        const ek = rect.dataset.end || null;
        if (state.dateKey === sk && (state.dateEndKey || null) === ek) {
          state.dateKey = null;
          state.dateEndKey = null;
        } else {
          state.dateKey = sk;
          state.dateEndKey = ek;
        }
        state.visibleLimit = PAGE_SIZE;
        render();
      });
    });
  }

  function renderBreakdown(filtered) {
    const wrap = el('breakdown-list');
    const mode = state.breakdownMode;
    const map = new Map();

    filtered.forEach((a) => {
      const k = mode === 'category' ? a.category : a.region;
      map.set(k, (map.get(k) || 0) + 1);
    });

    const entries = [...map.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6);
    if (!entries.length) {
      wrap.innerHTML = `<div style="font-size:13px;color:var(--ink-muted);padding-top:12px;">目前篩選條件下未有分佈資料</div>`;
      return;
    }

    const max = entries[0][1];
    wrap.innerHTML = entries
      .map(([key, count]) => {
        const pct = Math.max(4, Math.round((count / max) * 100));
        const label = mode === 'category' ? catLabel(key) : shortRegion(key);
        const color = mode === 'category' ? catColor(key).fg : '#3f3f46';
        const isAct = mode === 'category' ? state.category === key : state.region === key;
        return (
          `<button type="button" class="breakdown-item ${isAct ? 'active' : ''}" data-bd-key="${esc(key)}">` +
            `<span class="bd-label">${esc(label)}</span>` +
            `<span class="bd-track"><span class="bd-fill" style="width:${pct}%;background:${color}"></span></span>` +
            `<span class="bd-count">${count}</span>` +
          `</button>`
        );
      })
      .join('');

    wrap.querySelectorAll('.breakdown-item').forEach((btn) => {
      btn.addEventListener('click', () => {
        const key = btn.dataset.bdKey;
        if (mode === 'category') {
          state.category = state.category === key ? 'all' : key;
        } else {
          state.region = state.region === key ? 'all' : key;
        }
        state.visibleLimit = PAGE_SIZE;
        render();
      });
    });
  }

  function renderFeed(filtered) {
    const list = el('feed-list');
    const countEl = el('feed-count');
    const moreWrap = el('load-more-wrap');

    countEl.textContent = filtered.length
      ? `顯示 ${Math.min(filtered.length, state.visibleLimit)} / 共 ${filtered.length} 則報導`
      : '沒有符合目前篩選條件的報導';

    if (!filtered.length) {
      list.innerHTML =
        `<div class="empty-state">` +
          `<h3>暫無符合條件的報導</h3>` +
          `<p>可以嘗試放寬時間範圍（例如「全部時間」）、清除搜尋關鍵字或切換來源分類。</p>` +
        `</div>`;
      moreWrap.hidden = true;
      return;
    }

    const slice = filtered.slice(0, state.visibleLimit);
    list.innerHTML = slice
      .map((art) => {
        const col = catColor(art.category);
        const isStar = state.stars.has(art.id);
        const sevHtml =
          art.severity === 'high'
            ? `<span class="tag tag-severity-high">重大警報</span>`
            : art.severity === 'medium'
              ? `<span class="tag tag-severity-medium">中度警戒</span>`
              : '';
        const priorityHtml = art.is_priority
          ? `<span class="tag tag-priority">重點 · ${esc((art.priority_labels || []).join('/'))}</span>`
          : '';
        const kwsHtml = (art.keywords || []).length
          ? `<div class="art-kws">${art.keywords.map((k) => `<span class="kw-chip">${esc(k)}</span>`).join('')}</div>`
          : '';
        const summaryHtml = art.summary ? `<p class="art-summary">${esc(art.summary)}</p>` : '';

        return (
          `<article class="article-row">` +
            `<div class="art-source-col">` +
              `<span class="art-outlet">${esc(art.source_short || art.source_name)}</span>` +
              `<span class="art-group-label">${esc(GROUP_LABELS[art.group] || art.group)}</span>` +
              `<span class="art-time-rel">${esc(relativeTime(art.published_at))}</span>` +
            `</div>` +
            `<div class="art-main">` +
              `<div class="art-tags">` +
                priorityHtml +
                sevHtml +
                `<span class="tag" style="color:${col.fg};background:${col.bg}">${esc(catLabel(art.category))}</span>` +
                `<span class="tag tag-region">${esc(shortRegion(art.region))}</span>` +
                `<span class="tag-date">${esc(formatHKT(art.published_at))}</span>` +
              `</div>` +
              `<h3 class="art-title"><a href="${esc(art.url)}" target="_blank" rel="noopener noreferrer">${esc(art.title)}</a></h3>` +
              summaryHtml +
              kwsHtml +
            `</div>` +
            `<button type="button" class="star-btn ${isStar ? 'starred' : ''}" data-star="${esc(art.id)}" aria-label="${isStar ? '取消標記' : '標記報導'}">${isStar ? '★' : '☆'}</button>` +
          `</article>`
        );
      })
      .join('');

    list.querySelectorAll('[data-star]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const id = btn.dataset.star;
        if (state.stars.has(id)) {
          state.stars.delete(id);
        } else {
          state.stars.add(id);
        }
        saveStars();
        el('starred-count').textContent = String(state.stars.size);
        render();
      });
    });

    moreWrap.hidden = filtered.length <= state.visibleLimit;
  }

  function renderSourcesModal() {
    const tbody = el('sources-tbody');
    const sources = state.data?.sources || [];
    el('modal-sources-sub').textContent = `上次掃描：${state.data?.meta?.updated_hkt || '—'} · 視窗：${state.data?.meta?.lookback_window || '—'}`;
    tbody.innerHTML = sources
      .map((s) => {
        const statusHtml =
          s.status === 'ok'
            ? `<span class="badge-ok">正常</span>`
            : `<span class="badge-err" title="${esc(s.error)}">錯誤</span>`;
        return (
          `<tr>` +
            `<td><strong>${esc(s.name)}</strong>${s.error ? `<div style="font-size:11px;color:#991b1b;margin-top:2px;">${esc(s.error)}</div>` : ''}</td>` +
            `<td>${esc(GROUP_LABELS[s.group] || s.group)}</td>` +
            `<td style="color:var(--ink-muted);font-size:12px;">${esc(s.note)}</td>` +
            `<td>${statusHtml}</td>` +
            `<td class="num">${s.fetched ?? 0}</td>` +
            `<td class="num">${s.matched ?? 0}</td>` +
          `</tr>`
        );
      })
      .join('');
  }

  function buildDigestText(scope) {
    const all = state.data?.articles || [];
    const now = Date.now();
    let items = [];
    let label = '';

    if (scope === 'filtered') {
      items = getFilteredArticles();
      label = '目前篩選結果';
    } else if (scope === 'priority') {
      items = all.filter((a) => a.is_priority);
      label = '重點關注地區（江西／廣東／雲南／貴州／陝西／天津）';
    } else if (scope === '24h') {
      items = all.filter((a) => now - new Date(a.published_at).getTime() <= 86400 * 1000);
      label = '過去 24 小時';
    } else if (scope === '7d') {
      items = all.filter((a) => now - new Date(a.published_at).getTime() <= 7 * 86400 * 1000);
      label = '過去 7 日';
    } else if (scope === 'starred') {
      items = all.filter((a) => state.stars.has(a.id));
      label = '已標記 ★';
    }

    const today = hktDateKey(new Date().toISOString());
    const lines = [
      `【中國內地天然災害傳媒監察簡報】${today}（${label}，共 ${items.length} 則）`,
      `最後更新：${state.data?.meta?.updated_hkt || '—'}`,
      '',
    ];

    if (!items.length) {
      lines.push('（此範圍暫無符合條件的報導）');
      return lines.join('\n');
    }

    items.forEach((a, i) => {
      const pr = a.is_priority ? `★重點·${(a.priority_labels || []).join('/')}｜` : '';
      lines.push(
        `${i + 1}. [${pr}${a.source_short || a.source_name}｜${catLabel(a.category)}｜${shortRegion(a.region)}] ${a.title}`
      );
      lines.push(`   時間：${formatHKT(a.published_at)}`);
      lines.push(`   連結：${a.url}`);
      lines.push('');
    });
    return lines.join('\n');
  }

  function exportCSV() {
    const rows = getFilteredArticles();
    if (!rows.length) {
      showToast('目前沒有可匯出的報導');
      return;
    }
    const headers = ['Title', 'Source', 'Group', 'Category', 'Region', 'PriorityRegions', 'PublishedAt_HKT', 'Keywords', 'URL'];
    const csvCell = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const lines = [headers.join(',')];
    rows.forEach((a) => {
      lines.push(
        [
          a.title,
          a.source_name,
          GROUP_LABELS[a.group] || a.group,
          catLabel(a.category),
          shortRegion(a.region),
          (a.priority_labels || []).join('/'),
          formatHKT(a.published_at),
          (a.keywords || []).join('; '),
          a.url,
        ]
          .map(csvCell)
          .join(',')
      );
    });
    const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' });
    const aTag = document.createElement('a');
    aTag.href = URL.createObjectURL(blob);
    aTag.download = `china-disaster-media-${hktDateKey(new Date().toISOString())}.csv`;
    aTag.click();
    URL.revokeObjectURL(aTag.href);
    showToast(`已匯出 ${rows.length} 則報導 CSV`);
  }

  function render() {
    const filtered = getFilteredArticles();
    const chartData = getFilteredArticles(true);
    renderHeader();
    renderKPIs(filtered);
    renderPriorityStrip();
    renderCategoryPills();
    renderActiveFilters();
    renderTimeline(chartData);
    renderBreakdown(filtered);
    renderFeed(filtered);
  }

  function openModal(id) {
    el(id).hidden = false;
  }

  function closeModal(id) {
    el(id).hidden = true;
  }

  function bindEvents() {
    el('btn-priority-only').addEventListener('click', () => {
      if (state.priorityOnly && !state.priorityId) {
        state.priorityOnly = false;
      } else {
        state.priorityOnly = true;
        state.priorityId = null;
        state.region = 'all';
      }
      state.visibleLimit = PAGE_SIZE;
      render();
    });

    document.querySelectorAll('.toolbar .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.group = btn.dataset.group;
        state.visibleLimit = PAGE_SIZE;
        document.querySelectorAll('.toolbar .seg-btn').forEach((b) => {
          const act = b === btn;
          b.classList.toggle('active', act);
          b.setAttribute('aria-selected', String(act));
        });
        render();
      });
    });

    document.querySelectorAll('.tab-mini-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.breakdownMode = btn.dataset.mode;
        document.querySelectorAll('.tab-mini-btn').forEach((b) => {
          const act = b === btn;
          b.classList.toggle('active', act);
          b.setAttribute('aria-selected', String(act));
        });
        renderBreakdown(getFilteredArticles());
      });
    });

    let searchTimer;
    el('search-input').addEventListener('input', (e) => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.query = e.target.value;
        state.visibleLimit = PAGE_SIZE;
        render();
      }, 150);
    });

    el('time-filter').addEventListener('change', (e) => {
      state.timeframe = e.target.value;
      state.dateKey = null;
      state.dateEndKey = null;
      state.visibleLimit = PAGE_SIZE;
      render();
    });

    el('btn-starred-only').addEventListener('click', (e) => {
      state.starredOnly = !state.starredOnly;
      e.currentTarget.classList.toggle('active', state.starredOnly);
      e.currentTarget.setAttribute('aria-pressed', String(state.starredOnly));
      state.visibleLimit = PAGE_SIZE;
      render();
    });

    el('btn-load-more').addEventListener('click', () => {
      state.visibleLimit += PAGE_SIZE;
      renderFeed(getFilteredArticles());
    });

    el('btn-export-csv').addEventListener('click', exportCSV);

    el('btn-sources').addEventListener('click', () => {
      renderSourcesModal();
      openModal('modal-sources');
    });

    el('btn-digest').addEventListener('click', () => {
      el('digest-textarea').value = buildDigestText(state.digestScope);
      openModal('modal-digest');
    });

    document.querySelectorAll('[data-digest]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.digestScope = btn.dataset.digest;
        document.querySelectorAll('[data-digest]').forEach((b) => b.classList.toggle('active', b === btn));
        el('digest-textarea').value = buildDigestText(state.digestScope);
      });
    });

    el('btn-copy-digest').addEventListener('click', async () => {
      const text = el('digest-textarea').value;
      try {
        await navigator.clipboard.writeText(text);
        showToast('已複製日報摘要');
      } catch {
        el('digest-textarea').select();
        document.execCommand('copy');
        showToast('已複製日報摘要');
      }
    });

    document.querySelectorAll('[data-close]').forEach((btn) => {
      btn.addEventListener('click', () => closeModal(btn.dataset.close));
    });

    document.querySelectorAll('.modal-backdrop').forEach((backdrop) => {
      backdrop.addEventListener('click', (e) => {
        if (e.target === backdrop) backdrop.hidden = true;
      });
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        closeModal('modal-sources');
        closeModal('modal-digest');
      }
    });
  }

  async function init() {
    bindEvents();
    try {
      const resp = await fetch(`./data/news.json?t=${Date.now()}`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      state.data = await resp.json();
      render();
    } catch (err) {
      el('feed-list').innerHTML =
        `<div class="empty-state">` +
          `<h3>暫時未能載入資料</h3>` +
          `<p>請確認 <code>docs/data/news.json</code> 存在且經 HTTP 伺服器或 GitHub Pages 存取（${esc(err.message)}）。</p>` +
        `</div>`;
    }
  }

  init();
})();

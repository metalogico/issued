/**
 * Issued web reader – browser & drawer: view toggle, ongoing, complete-all,
 * continue reading removal, and comic details/edit drawer.
 */
(() => {
  const esc = (s) =>
    String(s ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }[c]));

  const toast = (message) => {
    if (typeof window.issuedToast === 'function') {
      window.issuedToast(message);
    }
  };

  // --- View toggle (grid / table) ---

  const STORAGE_KEY = 'comics-view';

  const applyView = (view) => {
    const comicsSection = document.getElementById('comics-section');
    const gridBtn = document.getElementById('view-grid-btn');
    const tableBtn = document.getElementById('view-table-btn');
    if (!comicsSection) return;

    const normalized = view === 'table' ? 'table' : 'grid';
    const gridLists = comicsSection.querySelectorAll('.comics-grid-list');
    const tableLists = comicsSection.querySelectorAll('.comics-table-list');

    if (normalized === 'table') {
      gridLists.forEach((el) => el.classList.add('hidden'));
      tableLists.forEach((el) => el.classList.remove('hidden'));
    } else {
      tableLists.forEach((el) => el.classList.add('hidden'));
      gridLists.forEach((el) => el.classList.remove('hidden'));
    }

    gridBtn?.setAttribute('aria-pressed', String(normalized === 'grid'));
    tableBtn?.setAttribute('aria-pressed', String(normalized === 'table'));
  };

  window.issuedReapplyView = () => {
    let saved = 'grid';
    try {
      saved = localStorage.getItem(STORAGE_KEY) || 'grid';
    } catch (_) {}
    applyView(saved);
  };

  if (document.getElementById('comics-section')) {
    window.issuedReapplyView();
    document.getElementById('view-grid-btn')?.addEventListener('click', () => {
      try { localStorage.setItem(STORAGE_KEY, 'grid'); } catch (_) {}
      applyView('grid');
    });
    document.getElementById('view-table-btn')?.addEventListener('click', () => {
      try { localStorage.setItem(STORAGE_KEY, 'table'); } catch (_) {}
      applyView('table');
    });
  }

  // --- Ongoing series toggle ---

  const applyOngoingBtn = (btn, ongoing) => {
    btn.dataset.ongoing = ongoing ? 'true' : 'false';
    btn.setAttribute('aria-pressed', String(ongoing));
    btn.classList.toggle('active', ongoing);
    btn.title = ongoing ? 'Remove from Ongoing list' : 'Show on Ongoing page';
    const label = btn.querySelector('span');
    if (label) label.textContent = ongoing ? 'Following' : 'Follow series';
  };

  document.addEventListener('click', async (evt) => {
    const btn = evt.target.closest('.folder-ongoing-toggle');
    if (!btn) return;
    evt.preventDefault();
    if (btn.dataset.loading === 'true') return;
    const folderId = btn.dataset.folderId;
    if (!folderId) return;

    const next = btn.dataset.ongoing !== 'true';
    btn.dataset.loading = 'true';
    try {
      const res = await fetch(`/reader/api/folder/${folderId}/ongoing`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ongoing: next }),
      });
      if (!res.ok) {
        let msg = 'Could not update';
        try {
          const j = await res.json();
          if (j.detail) msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail);
        } catch (_) {}
        toast(msg);
        return;
      }
      const payload = await res.json();
      const ongoing = Boolean(payload?.ongoing);
      document.querySelectorAll('.folder-ongoing-toggle').forEach((b) => {
        if (b.dataset.folderId === folderId) applyOngoingBtn(b, ongoing);
      });
      const countEl = document.getElementById('sidebar-ongoing-count');
      if (countEl) {
        const cur = parseInt(countEl.textContent || '0', 10);
        if (!Number.isNaN(cur)) {
          countEl.textContent = String(Math.max(0, cur + (ongoing ? 1 : -1)));
        }
      }
      toast(ongoing ? 'Added to Ongoing' : 'Removed from Ongoing');
    } catch (_) {
      toast('Network error. Please try again.');
    } finally {
      btn.dataset.loading = 'false';
    }
  });

  // --- Series Actions dialog & Complete All ---

  const seriesActionsBtn = document.getElementById('series-actions-btn');
  const seriesActionsDialog = document.getElementById('series-actions-dialog');
  const seriesActionsClose = document.getElementById('series-actions-close');

  if (seriesActionsBtn && seriesActionsDialog) {
    seriesActionsBtn.addEventListener('click', () => seriesActionsDialog.showModal());
    const closeSeriesActions = () => {
      if (seriesActionsDialog.open) {
        seriesActionsDialog.close();
        seriesActionsBtn.focus();
      }
    };
    seriesActionsClose?.addEventListener('click', closeSeriesActions);
    seriesActionsDialog.addEventListener('cancel', (evt) => {
      evt.preventDefault();
      closeSeriesActions();
    });
    seriesActionsDialog.addEventListener('click', (evt) => {
      if (evt.target === seriesActionsDialog) {
        const r = seriesActionsDialog.getBoundingClientRect();
        if (evt.clientX < r.left || evt.clientX > r.right || evt.clientY < r.top || evt.clientY > r.bottom) {
          closeSeriesActions();
        }
      }
    });
  }

  document.addEventListener('click', async (evt) => {
    const completeAllBtn = evt.target.closest('.complete-all-btn');
    if (!completeAllBtn) return;
    const url = completeAllBtn.dataset.completeAllUrl;
    if (!url || completeAllBtn.dataset.loading === 'true') return;

    completeAllBtn.dataset.loading = 'true';
    try {
      const res = await fetch(url, { method: 'POST' });
      if (!res.ok) throw new Error(res.status);
      const html = await res.text();
      const section = document.getElementById('comics-section');
      if (section) {
        section.outerHTML = html;
      }
      if (seriesActionsDialog?.open) seriesActionsDialog.close();
      if (window.lucide) window.lucide.createIcons();
      window.issuedReapplyView?.();
      window.issuedReapplySort?.();
      toast('All comics marked as completed!');
    } catch (_) {
      toast('Could not mark all comics as completed.');
    } finally {
      completeAllBtn.dataset.loading = 'false';
    }
  });

  // --- Comic Completed State Sync ---

  const syncComicCompletedUi = (comicUuid, isCompleted) => {
    document.querySelectorAll('.comic-completed-toggle').forEach((btn) => {
      if (btn.dataset.comicUuid !== comicUuid) return;
      btn.dataset.isCompleted = isCompleted ? 'true' : 'false';
      btn.setAttribute('aria-pressed', String(isCompleted));
      btn.title = isCompleted ? 'Mark as not completed' : 'Mark as completed';
      btn.setAttribute('aria-label', btn.title);
    });

    document.querySelectorAll(`.comic-card[data-comic-uuid="${CSS.escape(comicUuid)}"] .cover-link`).forEach((coverLink) => {
      let badge = coverLink.querySelector('.cover-status');
      if (isCompleted && !badge) {
        badge = document.createElement('span');
        badge.className = 'cover-status';
        badge.textContent = 'READ';
        coverLink.appendChild(badge);
      } else if (!isCompleted && badge) {
        badge.remove();
      }
    });
  };

  const toggleComicCompleted = async (comicUuid) => {
    const res = await fetch(`/reader/api/comic/${encodeURIComponent(comicUuid)}/completed/toggle`, {
      method: 'POST',
    });

    let isCompleted;
    if (res.status === 404) {
      const progressRes = await fetch(`/reader/api/comic/${encodeURIComponent(comicUuid)}/progress`);
      if (!progressRes.ok) throw new Error(progressRes.status);
      const progressPayload = await progressRes.json();
      const nextCompleted = !Boolean(progressPayload?.is_completed);
      const nextPage = Number(progressPayload?.current_page) || 1;
      const patchRes = await fetch(`/reader/api/comic/${encodeURIComponent(comicUuid)}/progress`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ current_page: nextPage, is_completed: nextCompleted }),
      });
      if (!patchRes.ok) throw new Error(patchRes.status);
      isCompleted = nextCompleted;
    } else {
      if (!res.ok) throw new Error(res.status);
      const payload = await res.json();
      isCompleted = Boolean(payload?.is_completed);
    }

    syncComicCompletedUi(comicUuid, isCompleted);
    return isCompleted;
  };

  document.addEventListener('click', async (evt) => {
    const toggleBtn = evt.target.closest('.comic-completed-toggle');
    if (!toggleBtn) return;
    evt.preventDefault();
    evt.stopPropagation();

    if (toggleBtn.dataset.loading === 'true') return;
    const comicUuid = toggleBtn.dataset.comicUuid;
    if (!comicUuid) return;

    toggleBtn.dataset.loading = 'true';
    try {
      const isCompleted = await toggleComicCompleted(comicUuid);
      toast(isCompleted ? 'Marked as completed' : 'Marked as unread');
    } catch (_) {
      toast('Could not update status.');
    } finally {
      toggleBtn.dataset.loading = 'false';
    }
  });

  // --- Continue Reading Clear Progress ---

  const clearComicProgress = async (comicUuid) => {
    const res = await fetch(`/reader/api/comic/${encodeURIComponent(comicUuid)}/progress/clear`, {
      method: 'POST',
    });
    if (!res.ok) throw new Error(res.status);

    document.querySelectorAll(
      `.comic-card[data-comic-uuid="${CSS.escape(comicUuid)}"], .continue-reading-item[data-comic-uuid="${CSS.escape(comicUuid)}"]`
    ).forEach((el) => {
      const section = document.getElementById('comics-section');
      if (section?.dataset.isContinue === 'true' || el.classList.contains('continue-reading-item')) {
        el.remove();
      }
    });

    const section = document.getElementById('comics-section');
    if (section?.dataset.isContinue === 'true') {
      document.querySelectorAll('.comic-table-row').forEach((tr) => {
        if (tr.querySelector(`[data-comic-uuid="${CSS.escape(comicUuid)}"]`)) tr.remove();
      });
      const remaining = section.querySelectorAll('.comic-card').length;
      const headingCount = document.querySelector('.heading-count');
      if (headingCount) {
        headingCount.textContent = `${remaining} ${remaining === 1 ? 'issue' : 'issues'}`;
      }
      if (remaining === 0) {
        const empty = document.createElement('div');
        empty.className = 'empty';
        empty.innerHTML = '<i data-lucide="book-open" aria-hidden="true"></i><h2>Nothing in progress</h2><p>Start reading any comic in your library and your progress will appear here.</p><a href="/reader/" class="btn">Back to library</a>';
        section.replaceWith(empty);
        if (window.lucide) window.lucide.createIcons();
      }
    }

    const sidebarCount = document.getElementById('sidebar-continue-count');
    if (sidebarCount) {
      const cur = parseInt(sidebarCount.textContent || '0', 10);
      if (!Number.isNaN(cur) && cur > 0) sidebarCount.textContent = String(cur - 1);
    }
  };

  document.addEventListener('click', async (evt) => {
    const removeBtn = evt.target.closest('.continue-reading-remove');
    if (!removeBtn) return;
    evt.preventDefault();
    evt.stopPropagation();

    const comicUuid = removeBtn.dataset.comicUuid;
    if (!comicUuid || removeBtn.dataset.loading === 'true') return;
    removeBtn.dataset.loading = 'true';
    try {
      await clearComicProgress(comicUuid);
      toast('Removed from Continue reading');
    } catch (_) {
      toast('Could not clear progress.');
    } finally {
      removeBtn.dataset.loading = 'false';
    }
  });

  // --- Comic Details & Edit Drawer ---

  const modal = document.getElementById('comic-info-modal');
  const detailView = document.getElementById('comic-detail-view');
  const editView = document.getElementById('comic-edit-view');
  const detailBody = document.getElementById('comic-detail-body');
  const detailEditBtn = document.getElementById('comic-detail-edit-btn');
  const detailReadLink = document.getElementById('comic-detail-read-link');
  const form = document.getElementById('comic-info-form');
  const filenameEl = document.getElementById('comic-info-filename');

  if (!modal || !form || !detailView || !editView) return;

  const META_FIELDS = [
    'title', 'series', 'issue_number', 'collects', 'publisher', 'year', 'month',
    'writer', 'penciller', 'artist', 'summary', 'score', 'genre',
    'notes', 'web', 'language_iso',
  ];

  let currentUuid = null;
  let currentData = null;
  let currentTags = [];
  let drawerOpener = null;

  const showMode = (mode) => {
    const isEdit = mode === 'edit';
    detailView.classList.toggle('hidden', isEdit);
    editView.classList.toggle('hidden', !isEdit);
  };

  const closeDrawer = () => {
    if (!modal.open) return;
    modal.close();
    currentUuid = null;
    currentData = null;
    if (drawerOpener?.isConnected) drawerOpener.focus();
  };

  const renderDetailView = (data) => {
    currentData = data;
    const uuid = data.uuid;
    const pageCount = Number(data.page_count) || 0;
    const curPage = Number(data.current_page) || 0;
    const isCompleted = Boolean(data.is_completed);
    const pct = isCompleted ? 100 : pageCount > 0 && curPage > 0 ? Math.min(100, Math.round((curPage / pageCount) * 100)) : 0;
    const progressLabel = isCompleted
      ? 'Completed (100%)'
      : curPage > 0 && pageCount > 0
      ? `Page ${curPage} of ${pageCount} (${pct}%)`
      : 'Not started';
    const fmt = (data.format || (data.filename?.includes('.') ? data.filename.split('.').at(-1) : 'CBZ')).toUpperCase();
    const ym = [data.year, data.month ? String(data.month).padStart(2, '0') : null].filter(Boolean).join('-');
    const inContinue = !isCompleted && (curPage > 0 || Boolean(data.last_read_at));
    const tagsList = data.tags || [];

    if (detailReadLink) detailReadLink.href = `/reader/comic/${encodeURIComponent(uuid)}`;

    detailBody.innerHTML = `
      <img class="detail-cover" src="/opds/comic/${encodeURIComponent(uuid)}/thumbnail" alt="${esc(data.filename)} cover">
      ${data.publisher ? `<div class="eyebrow">${esc(data.publisher)}</div>` : ''}
      <h2 class="detail-title"></h2>
      ${data.series ? `<p class="muted">${esc(data.series)}</p>` : ''}
      <div class="progress-line"><span style="width:${pct}%"></span></div>
      <small>${esc(progressLabel)}</small>
      ${data.summary ? `<p class="detail-summary">${esc(data.summary)}</p>` : ''}
      ${tagsList.length ? `<div class="tag-chips" style="margin-top:12px">${tagsList.map((t) => `<span class="tag-chip"><a href="/reader/tags/${encodeURIComponent(t)}">${esc(t)}</a></span>`).join('')}</div>` : ''}
      <dl class="facts">
        ${data.issue_number != null ? `<div><dt>Issue</dt><dd>#${esc(data.issue_number)}</dd></div>` : ''}
        ${data.collects ? `<div class="full-span"><dt>Collects</dt><dd>${esc(data.collects)}</dd></div>` : ''}
        <div><dt>Format</dt><dd>${esc(fmt)}</dd></div>
        <div><dt>Length</dt><dd>${pageCount ? `${pageCount} pages` : '<span class="muted">Unknown</span>'}</dd></div>
        <div><dt>Year / Month</dt><dd>${ym ? esc(ym) : '<span class="muted">Not specified</span>'}</dd></div>
        <div><dt>Score</dt><dd>${data.score != null && data.score !== '' ? `${esc(data.score)} / 10` : '<span class="muted">Not rated</span>'}</dd></div>
        <div><dt>Writer</dt><dd>${data.writer ? esc(data.writer) : '<span class="muted">Not specified</span>'}</dd></div>
        <div><dt>Penciller</dt><dd>${data.penciller ? esc(data.penciller) : '<span class="muted">Not specified</span>'}</dd></div>
        <div><dt>Artist</dt><dd>${data.artist ? esc(data.artist) : '<span class="muted">Not specified</span>'}</dd></div>
        <div><dt>Genre</dt><dd>${data.genre ? esc(data.genre) : '<span class="muted">Not specified</span>'}</dd></div>
        <div><dt>Language</dt><dd>${data.language_iso ? esc(data.language_iso.toUpperCase()) : '<span class="muted">Not specified</span>'}</dd></div>
        <div><dt>Last read</dt><dd>${data.last_read_at ? esc(String(data.last_read_at).slice(0, 10)) : '<span class="muted">Never</span>'}</dd></div>
        ${data.web ? `<div class="full-span"><dt>Web</dt><dd><a href="${esc(data.web)}" target="_blank" rel="noopener noreferrer">${esc(data.web)}</a></dd></div>` : ''}
        ${data.notes ? `<div class="full-span"><dt>Notes</dt><dd>${esc(data.notes)}</dd></div>` : ''}
      </dl>
      <hr>
      <p class="muted" style="font-size:11px;margin-bottom:12px"><strong>File:</strong> ${esc(data.filename)}</p>
      <div class="menu-list">
        <button type="button" id="drawer-toggle-complete">
          <i data-lucide="circle-check" aria-hidden="true"></i>
          ${isCompleted ? 'Mark as unread' : 'Mark as completed'}
        </button>
        ${inContinue ? `<button type="button" id="drawer-clear-progress"><i data-lucide="x" aria-hidden="true"></i>Remove from Continue reading</button>` : ''}
        <a href="/reader/api/comic/${encodeURIComponent(uuid)}/download">
          <i data-lucide="download" aria-hidden="true"></i>
          Download original
        </a>
      </div>
    `;
    window.setComicFilename(detailBody.querySelector('.detail-title'), data.filename);
    if (window.lucide) window.lucide.createIcons();

    document.getElementById('drawer-toggle-complete')?.addEventListener('click', async () => {
      try {
        const nextCompleted = await toggleComicCompleted(uuid);
        currentData.is_completed = nextCompleted;
        renderDetailView(currentData);
        toast(nextCompleted ? 'Marked as completed' : 'Marked as unread');
      } catch (_) {
        toast('Could not update status.');
      }
    });

    document.getElementById('drawer-clear-progress')?.addEventListener('click', async () => {
      try {
        await clearComicProgress(uuid);
        currentData.current_page = null;
        currentData.last_read_at = null;
        currentData.is_completed = false;
        renderDetailView(currentData);
        toast('Removed from Continue reading');
      } catch (_) {
        toast('Could not clear progress.');
      }
    });
  };

  // --- Interactive Tag Chips inside Edit View ---

  const renderEditTags = (tags) => {
    const container = document.getElementById('comic-info-tags-chips');
    if (!container) return;
    container.innerHTML = '';
    if (!tags.length) {
      container.innerHTML = '<small class="muted">No tags assigned</small>';
      return;
    }
    tags.forEach((tag) => {
      const chip = document.createElement('span');
      chip.className = 'tag-chip';
      const link = document.createElement('a');
      link.href = `/reader/tags/${encodeURIComponent(tag)}`;
      link.textContent = tag;
      const del = document.createElement('button');
      del.type = 'button';
      del.title = 'Remove tag';
      del.setAttribute('aria-label', `Remove tag ${tag}`);
      del.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6 6 18M6 6l12 12"/></svg>';
      del.addEventListener('click', () => saveEditTags(currentTags.filter((t) => t !== tag)));
      chip.appendChild(link);
      chip.appendChild(del);
      container.appendChild(chip);
    });
  };

  const saveEditTags = async (nextTags) => {
    if (!currentUuid) return;
    try {
      const res = await fetch(`/reader/api/comic/${encodeURIComponent(currentUuid)}/tags`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tags: nextTags }),
      });
      if (!res.ok) throw new Error(res.status);
      const data = await res.json();
      if (data.ok) {
        currentTags = data.tags || [];
        if (currentData) currentData.tags = [...currentTags];
        renderEditTags(currentTags);
      }
    } catch (_) {
      toast('Could not update tags.');
    }
  };

  const addEditTag = (name) => {
    const clean = name.trim();
    if (!clean) return;
    if (currentTags.some((t) => t.toLowerCase() === clean.toLowerCase())) return;
    saveEditTags(currentTags.concat([clean]));
  };

  const loadTagSuggestions = async () => {
    try {
      const res = await fetch('/reader/api/tags');
      if (!res.ok) return;
      const data = await res.json();
      const dl = document.getElementById('comic-info-tag-suggestions');
      if (!dl) return;
      dl.innerHTML = '';
      (data.tags || []).forEach((t) => {
        const opt = document.createElement('option');
        opt.value = t;
        dl.appendChild(opt);
      });
    } catch (_) {}
  };

  const tagInput = document.getElementById('comic-info-tag-input');
  const tagAddBtn = document.getElementById('comic-info-tag-add');
  if (tagInput && tagAddBtn) {
    tagAddBtn.addEventListener('click', () => {
      addEditTag(tagInput.value);
      tagInput.value = '';
      tagInput.focus();
    });
    tagInput.addEventListener('keydown', (evt) => {
      if (evt.key === 'Enter') {
        evt.preventDefault();
        addEditTag(tagInput.value);
        tagInput.value = '';
      }
    });
  }

  const populateEditForm = (data) => {
    if (filenameEl) filenameEl.textContent = data.filename || '';
    form.dataset.uuid = data.uuid || '';
    META_FIELDS.forEach((name) => {
      const el = form.elements[name];
      if (el) el.value = data[name] ?? '';
    });
    currentTags = [...(data.tags || [])];
    renderEditTags(currentTags);
    loadTagSuggestions();
  };

  const openComicDrawer = async (comicUuid, opener) => {
    drawerOpener = opener || document.activeElement;
    currentUuid = comicUuid;
    showMode('detail');
    detailBody.innerHTML = '<p class="muted">Loading details…</p>';
    if (detailReadLink) detailReadLink.href = `/reader/comic/${encodeURIComponent(comicUuid)}`;
    if (!modal.open) modal.showModal();

    try {
      const res = await fetch(`/reader/api/comic/${encodeURIComponent(comicUuid)}/metadata`);
      if (!res.ok) throw new Error(res.status);
      const data = await res.json();
      if (currentUuid !== comicUuid) return;
      renderDetailView(data);
      document.getElementById('comic-info-close')?.focus();
    } catch (_) {
      closeDrawer();
      toast('Could not load comic info.');
    }
  };

  document.addEventListener('click', (evt) => {
    const infoBtn = evt.target.closest('.comic-info-btn');
    if (!infoBtn) return;
    evt.preventDefault();
    evt.stopPropagation();
    const comicUuid = infoBtn.dataset.comicUuid;
    if (comicUuid) openComicDrawer(comicUuid, infoBtn);
  });

  detailEditBtn?.addEventListener('click', () => {
    if (!currentData) return;
    populateEditForm(currentData);
    showMode('edit');
    document.getElementById('meta-title')?.focus();
  });

  form.addEventListener('submit', async (evt) => {
    evt.preventDefault();
    const uuid = form.dataset.uuid;
    if (!uuid) return;
    const payload = {};
    META_FIELDS.forEach((name) => {
      const el = form.elements[name];
      if (!el) return;
      const val = name === 'collects' ? el.value : el.value.trim();
      payload[name] = val === '' ? null : val;
    });

    try {
      const res = await fetch(`/reader/api/comic/${encodeURIComponent(uuid)}/metadata`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error(res.status);

      const refreshed = await fetch(`/reader/api/comic/${encodeURIComponent(uuid)}/metadata`);
      if (refreshed.ok) {
        const updated = await refreshed.json();
        renderDetailView(updated);
      }
      showMode('detail');
      toast('Saved!');
    } catch (_) {
      toast('Could not save changes. Please try again.');
    }
  });

  document.getElementById('comic-info-close')?.addEventListener('click', closeDrawer);
  document.getElementById('comic-edit-close')?.addEventListener('click', closeDrawer);
  document.getElementById('comic-info-cancel')?.addEventListener('click', () => {
    showMode('detail');
    detailEditBtn?.focus();
  });

  modal.addEventListener('cancel', (evt) => {
    evt.preventDefault();
    closeDrawer();
  });

  modal.addEventListener('click', (evt) => {
    if (evt.target === modal) {
      const r = modal.getBoundingClientRect();
      if (evt.clientX < r.left || evt.clientX > r.right || evt.clientY < r.top || evt.clientY > r.bottom) {
        closeDrawer();
      }
    }
  });
})();

(() => {
  window.setComicFilename = (node, filename, prefix = '') => {
    const dot = filename.lastIndexOf('.');
    if (dot <= 0) {
      node.textContent = prefix + filename;
      return;
    }
    const extension = document.createElement('span');
    extension.className = 'comic-filename-extension';
    extension.textContent = filename.slice(dot);
    node.replaceChildren(prefix + filename.slice(0, dot), extension);
  };

  const widthStorageKey = 'issued-layout-width';
  const sizeStorageKey = 'issued-thumbnail-size';
  const borderlessStorageKey = 'issued-borderless-collage';
  const hideFileTypesStorageKey = 'issued-hide-file-types';
  const folderTreeStorageKey = 'issued-folder-tree';
  const sortStorageKey = 'issued-sort-order';
  const validWidths = ['fixed', 'full'];
  const validSorts = ['az', 'za', 'newest', 'oldest'];
  const validSizes = ['tiny', 'extra-small', 'small', 'medium', 'large', 'extra-large', 'huge'];
  const sizeLabels = {
    tiny: 'Tiny',
    'extra-small': 'Extra small',
    small: 'Small',
    medium: 'Medium',
    large: 'Large',
    'extra-large': 'Extra large',
    huge: 'Huge',
  };

  const root = document.documentElement;
  const toggle = document.getElementById('display-settings-toggle');
  const panel = document.getElementById('display-settings-panel');
  const closeBtn = document.getElementById('display-settings-close');
  const doneBtn = document.getElementById('display-settings-done');
  const sizeLabel = document.getElementById('thumbnail-size-label');
  const decreaseButton = document.getElementById('thumbnail-size-decrease');
  const increaseButton = document.getElementById('thumbnail-size-increase');
  const borderlessToggle = document.getElementById('borderless-collage-toggle');
  const hideFileTypesToggle = document.getElementById('hide-file-types-toggle');
  const folderTreeToggle = document.getElementById('folder-tree-toggle');

  const persist = (key, value) => {
    try {
      localStorage.setItem(key, value);
    } catch (_) {}
  };

  // --- Shared Toast & Confirmation Dialog helpers ---

  let toastTimer = null;
  window.issuedToast = (message) => {
    const el = document.getElementById('toast');
    if (!el) return;
    el.textContent = message;
    el.classList.add('visible');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('visible'), 3200);
  };

  const confirmDialog = document.getElementById('confirm-dialog');
  window.issuedConfirm = ({ title, message, confirmLabel = 'Confirm' }) =>
    new Promise((resolve) => {
      if (!confirmDialog) {
        resolve(window.confirm(title));
        return;
      }
      const prevFocus = document.activeElement;
      confirmDialog.innerHTML = `
        <div class="panel-head">
          <h2 id="confirm-title">${String(title).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))}</h2>
          <button type="button" class="icon-btn" data-confirm-action="cancel" aria-label="Close">
            <i data-lucide="x" aria-hidden="true"></i>
          </button>
        </div>
        <div class="panel-body"><p>${message}</p></div>
        <div class="panel-foot">
          <button type="button" class="btn" data-confirm-action="cancel">Cancel</button>
          <button type="button" class="btn danger" data-confirm-action="accept">${String(confirmLabel).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))}</button>
        </div>
      `;
      if (window.lucide) window.lucide.createIcons();

      const cleanup = (accepted) => {
        confirmDialog.removeEventListener('click', onClick);
        confirmDialog.removeEventListener('cancel', onCancel);
        if (confirmDialog.open) confirmDialog.close();
        if (prevFocus?.isConnected) prevFocus.focus();
        resolve(accepted);
      };
      const onClick = (evt) => {
        if (evt.target === confirmDialog) {
          const r = confirmDialog.getBoundingClientRect();
          if (evt.clientX < r.left || evt.clientX > r.right || evt.clientY < r.top || evt.clientY > r.bottom) {
            cleanup(false);
          }
          return;
        }
        const act = evt.target.closest('[data-confirm-action]')?.dataset.confirmAction;
        if (act === 'accept') cleanup(true);
        else if (act === 'cancel') cleanup(false);
      };
      const onCancel = (evt) => {
        evt.preventDefault();
        cleanup(false);
      };

      confirmDialog.addEventListener('click', onClick);
      confirmDialog.addEventListener('cancel', onCancel);
      confirmDialog.showModal();
      confirmDialog.querySelector('[data-confirm-action="cancel"]')?.focus();
    });

  // --- Mobile Sidebar Navigation ---

  const sidebar = document.getElementById('sidebar');
  const sidebarScrim = document.getElementById('sidebar-scrim');
  const mobileMenuBtn = document.getElementById('mobile-menu-btn');
  const mainShell = document.getElementById('main-shell');
  const mobileMedia = window.matchMedia('(max-width: 1023px)');

  const syncMobileNav = () => {
    if (!sidebar) return;
    const isMobile = mobileMedia.matches;
    const isOpen = sidebar.classList.contains('open');
    sidebar.inert = isMobile && !isOpen;
    if (mainShell) mainShell.inert = isMobile && isOpen;
    sidebar.setAttribute('aria-hidden', String(isMobile && !isOpen));
  };

  const openMobileNav = () => {
    if (!sidebar) return;
    sidebar.classList.add('open');
    sidebarScrim?.classList.add('open');
    syncMobileNav();
    sidebar.querySelector('a, button')?.focus();
  };

  const closeMobileNav = (restore = true) => {
    if (!sidebar?.classList.contains('open')) return;
    sidebar.classList.remove('open');
    sidebarScrim?.classList.remove('open');
    syncMobileNav();
    if (restore) mobileMenuBtn?.focus();
  };

  mobileMenuBtn?.addEventListener('click', openMobileNav);
  sidebarScrim?.addEventListener('click', () => closeMobileNav(true));
  mobileMedia.addEventListener('change', syncMobileNav);
  syncMobileNav();

  // --- Resizable Sidebar (desktop) ---

  const sidebarWidthStorageKey = 'issued-sidebar-width';
  const defaultSidebarWidth = 272;
  const minSidebarWidth = 220;
  const maxSidebarWidth = 480;
  const sidebarResizer = document.getElementById('sidebar-resizer');

  const getMaxSidebarWidth = () =>
    Math.max(minSidebarWidth, Math.min(maxSidebarWidth, window.innerWidth - 360));

  const applySidebarWidth = (width, shouldPersist = false) => {
    const clamped = Math.max(minSidebarWidth, Math.min(getMaxSidebarWidth(), Math.round(width)));
    root.style.setProperty('--sidebar', `${clamped}px`);
    sidebarResizer?.setAttribute('aria-valuenow', String(clamped));
    if (shouldPersist) persist(sidebarWidthStorageKey, String(clamped));
    return clamped;
  };

  const resetSidebarWidth = () => {
    root.style.removeProperty('--sidebar');
    try {
      localStorage.removeItem(sidebarWidthStorageKey);
    } catch (_) {}
    sidebarResizer?.setAttribute('aria-valuenow', String(defaultSidebarWidth));
  };

  if (sidebarResizer) {
    const restoredWidth = parseInt(root.style.getPropertyValue('--sidebar'), 10);
    sidebarResizer.setAttribute(
      'aria-valuenow',
      String(Number.isNaN(restoredWidth) ? defaultSidebarWidth : restoredWidth)
    );

    let isDragging = false;
    let activePointerId = null;
    let startX = 0;
    let startWidth = defaultSidebarWidth;
    let lastWidth = Number.isNaN(restoredWidth) ? defaultSidebarWidth : restoredWidth;

    const finishDrag = () => {
      if (!isDragging) return;
      isDragging = false;
      root.classList.remove('sidebar-resizing');
      if (activePointerId !== null && sidebarResizer.hasPointerCapture?.(activePointerId)) {
        sidebarResizer.releasePointerCapture(activePointerId);
      }
      activePointerId = null;
      applySidebarWidth(lastWidth, true);
    };

    sidebarResizer.addEventListener('pointerdown', (evt) => {
      if (evt.button !== 0 || mobileMedia.matches || !sidebar) return;
      evt.preventDefault();
      isDragging = true;
      activePointerId = evt.pointerId;
      startX = evt.clientX;
      startWidth = sidebar.getBoundingClientRect().width;
      lastWidth = startWidth;
      root.classList.add('sidebar-resizing');
      sidebarResizer.setPointerCapture?.(evt.pointerId);
    });

    const handleDragMove = (evt) => {
      if (!isDragging) return;
      lastWidth = applySidebarWidth(startWidth + (evt.clientX - startX), false);
    };

    sidebarResizer.addEventListener('pointermove', handleDragMove);
    window.addEventListener('pointermove', handleDragMove);
    sidebarResizer.addEventListener('pointerup', finishDrag);
    window.addEventListener('pointerup', finishDrag);
    sidebarResizer.addEventListener('pointercancel', finishDrag);
    sidebarResizer.addEventListener('lostpointercapture', finishDrag);

    sidebarResizer.addEventListener('dblclick', resetSidebarWidth);

    sidebarResizer.addEventListener('keydown', (evt) => {
      if (mobileMedia.matches || !sidebar) return;
      const currentWidth = sidebar.getBoundingClientRect().width;
      if (evt.key === 'ArrowRight') {
        evt.preventDefault();
        applySidebarWidth(currentWidth + 16, true);
      } else if (evt.key === 'ArrowLeft') {
        evt.preventDefault();
        applySidebarWidth(currentWidth - 16, true);
      } else if (evt.key === 'Home') {
        evt.preventDefault();
        applySidebarWidth(minSidebarWidth, true);
      } else if (evt.key === 'End') {
        evt.preventDefault();
        applySidebarWidth(getMaxSidebarWidth(), true);
      } else if (evt.key === 'Enter' || evt.key === '0') {
        evt.preventDefault();
        resetSidebarWidth();
      }
    });
  }

  document.addEventListener('keydown', (evt) => {
    if ((evt.metaKey || evt.ctrlKey) && evt.key.toLowerCase() === 'k') {
      const searchInput = document.getElementById('global-search-input');
      if (searchInput) {
        evt.preventDefault();
        searchInput.focus();
      }
      return;
    }

    if (evt.key === 'Escape' && sidebar?.classList.contains('open')) {
      evt.preventDefault();
      closeMobileNav(true);
      return;
    }

    if (evt.key === 'Tab' && sidebar?.classList.contains('open')) {
      const nodes = Array.from(sidebar.querySelectorAll('a, button, summary')).filter(
        (n) => n.getClientRects().length > 0
      );
      const first = nodes[0];
      const last = nodes[nodes.length - 1];
      if (!first || !last) return;
      if (evt.shiftKey && document.activeElement === first) {
        evt.preventDefault();
        last.focus();
      } else if (!evt.shiftKey && document.activeElement === last) {
        evt.preventDefault();
        first.focus();
      }
    }
  });

  // --- Manual Library Scan (available on every sidebar page) ---

  const scanBtn = document.getElementById('scan-library-btn');
  if (scanBtn) {
    scanBtn.addEventListener('click', async () => {
      if (scanBtn.dataset.loading === 'true') return;
      scanBtn.dataset.loading = 'true';
      scanBtn.disabled = true;
      window.issuedToast('Scanning library…');
      try {
        const res = await fetch('/reader/api/library/scan', { method: 'POST' });
        if (!res.ok) {
          let detail = 'Please try again.';
          try {
            const payload = await res.json();
            if (payload?.detail && typeof payload.detail === 'string') detail = payload.detail;
          } catch (_) {}
          throw new Error(detail);
        }
        const payload = await res.json();
        const stats = payload?.stats || {};
        window.issuedToast(
          `Scan completed: +${stats.added || 0}, updated ${stats.updated || 0}, removed ${stats.deleted || 0}`
        );
        setTimeout(() => window.location.reload(), 600);
      } catch (err) {
        const message = err instanceof Error ? err.message : 'Scan failed';
        window.issuedToast(`Scan failed: ${message}`);
      } finally {
        scanBtn.dataset.loading = 'false';
        scanBtn.disabled = false;
      }
    });
  }

  // --- Display preferences ---

  const applyWidth = (width, shouldPersist = false) => {
    const normalizedWidth = validWidths.includes(width) ? width : 'full';
    root.dataset.layoutWidth = normalizedWidth;
    document.querySelectorAll('[data-layout-width]').forEach((button) => {
      button.setAttribute('aria-pressed', String(button.dataset.layoutWidth === normalizedWidth));
    });
    if (shouldPersist) persist(widthStorageKey, normalizedWidth);
  };

  const applySize = (size, shouldPersist = false) => {
    const normalizedSize = validSizes.includes(size) ? size : 'medium';
    const sizeIndex = validSizes.indexOf(normalizedSize);
    root.dataset.thumbnailSize = normalizedSize;
    if (sizeLabel) sizeLabel.textContent = sizeLabels[normalizedSize];
    if (decreaseButton) decreaseButton.disabled = sizeIndex === 0;
    if (increaseButton) increaseButton.disabled = sizeIndex === validSizes.length - 1;
    if (shouldPersist) persist(sizeStorageKey, normalizedSize);
  };

  const applyBorderless = (enabled, shouldPersist = false) => {
    const isEnabled = enabled === true || enabled === 'true';
    root.dataset.borderless = String(isEnabled);
    borderlessToggle?.setAttribute('aria-checked', String(isEnabled));
    if (shouldPersist) persist(borderlessStorageKey, String(isEnabled));
  };

  const applyHideFileTypes = (enabled, shouldPersist = false) => {
    const isEnabled = enabled !== false && enabled !== 'false';
    root.dataset.hideFileTypes = String(isEnabled);
    hideFileTypesToggle?.setAttribute('aria-checked', String(isEnabled));
    if (shouldPersist) persist(hideFileTypesStorageKey, String(isEnabled));
  };

  const applyFolderTree = (enabled, shouldPersist = false) => {
    const isEnabled = enabled !== false && enabled !== 'false';
    root.dataset.folderTree = String(isEnabled);
    folderTreeToggle?.setAttribute('aria-checked', String(isEnabled));
    if (shouldPersist) persist(folderTreeStorageKey, String(isEnabled));
  };

  applyWidth(root.dataset.layoutWidth);
  applySize(root.dataset.thumbnailSize);
  applyBorderless(root.dataset.borderless);
  applyHideFileTypes(root.dataset.hideFileTypes);
  applyFolderTree(root.dataset.folderTree);

  // --- Comic sorting (grid and table of the comics section only) ---

  const titleOf = (element) => element.dataset.title || '';
  const addedOf = (element) => element.dataset.added || '';
  const compareText = (a, b) => a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' });
  const compareAdded = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  const sortComparators = {
    az: (a, b) => compareText(titleOf(a), titleOf(b)) || compareAdded(addedOf(a), addedOf(b)),
    za: (a, b) => compareText(titleOf(b), titleOf(a)) || compareAdded(addedOf(b), addedOf(a)),
    newest: (a, b) => compareAdded(addedOf(b), addedOf(a)) || compareText(titleOf(a), titleOf(b)),
    oldest: (a, b) => compareAdded(addedOf(a), addedOf(b)) || compareText(titleOf(a), titleOf(b)),
  };

  const sortChildren = (container, childSelector, compare) => {
    const children = Array.from(container.querySelectorAll(`:scope > ${childSelector}`));
    children.sort(compare).forEach((child) => container.appendChild(child));
  };

  // Views opt out of sorting with data-sortable="false" (Recent & Continue keep server order).
  const isSortableView = () => {
    const section = document.getElementById('comics-section');
    return !!section && section.dataset.isSearch !== 'true' && section.dataset.sortable !== 'false';
  };

  const applySortToDom = (order) => {
    const compare = sortComparators[order];
    if (!compare || !isSortableView()) return;
    const section = document.getElementById('comics-section');
    section.querySelectorAll('.comics-grid-list').forEach((list) => sortChildren(list, 'li[data-title]', compare));
    section.querySelectorAll('.comics-table-list tbody').forEach((tbody) => sortChildren(tbody, 'tr[data-title]', compare));
  };

  const applySort = (order, shouldPersist = false) => {
    if (!isSortableView()) return;
    const normalizedOrder = validSorts.includes(order) ? order : 'az';
    root.dataset.comicSort = normalizedOrder;
    document.querySelectorAll('[data-sort-order]').forEach((button) => {
      button.setAttribute('aria-pressed', String(button.dataset.sortOrder === normalizedOrder));
    });
    applySortToDom(normalizedOrder);
    if (shouldPersist) persist(sortStorageKey, normalizedOrder);
  };

  let savedSort = null;
  try {
    savedSort = localStorage.getItem(sortStorageKey);
  } catch (_) {}
  applySort(savedSort);
  window.issuedReapplySort = () => applySort(root.dataset.comicSort || savedSort);

  document.querySelectorAll('[data-sort-order]').forEach((button) => {
    button.addEventListener('click', () => applySort(button.dataset.sortOrder, true));
  });

  // --- Display dialog open / close ---

  if (!panel) return;

  let displayOpener = null;

  const openPanel = (opener) => {
    if (panel.open) return;
    displayOpener = opener || document.activeElement;
    closeMobileNav(false);
    panel.showModal();
    toggle?.setAttribute('aria-expanded', 'true');
  };

  const closePanel = () => {
    if (!panel.open) return;
    panel.close();
    toggle?.setAttribute('aria-expanded', 'false');
    if (mobileMedia.matches && sidebar?.contains(displayOpener)) {
      mobileMenuBtn?.focus();
    } else if (displayOpener?.isConnected) {
      displayOpener.focus();
    }
  };

  toggle?.addEventListener('click', () => openPanel(toggle));
  closeBtn?.addEventListener('click', closePanel);
  doneBtn?.addEventListener('click', closePanel);

  panel.addEventListener('cancel', (evt) => {
    evt.preventDefault();
    closePanel();
  });

  panel.addEventListener('click', (evt) => {
    if (evt.target === panel) {
      const r = panel.getBoundingClientRect();
      if (evt.clientX < r.left || evt.clientX > r.right || evt.clientY < r.top || evt.clientY > r.bottom) {
        closePanel();
      }
    }
  });

  document.querySelectorAll('[data-layout-width]').forEach((button) => {
    button.addEventListener('click', () => applyWidth(button.dataset.layoutWidth, true));
  });

  decreaseButton?.addEventListener('click', () => {
    const currentIndex = validSizes.indexOf(root.dataset.thumbnailSize);
    const nextSize = validSizes[Math.max(0, currentIndex - 1)];
    applySize(nextSize, true);
    if (decreaseButton.disabled) increaseButton?.focus();
  });

  increaseButton?.addEventListener('click', () => {
    const currentIndex = validSizes.indexOf(root.dataset.thumbnailSize);
    const nextSize = validSizes[Math.min(validSizes.length - 1, currentIndex + 1)];
    applySize(nextSize, true);
    if (increaseButton.disabled) decreaseButton?.focus();
  });

  borderlessToggle?.addEventListener('click', () => {
    applyBorderless(root.dataset.borderless !== 'true', true);
  });

  hideFileTypesToggle?.addEventListener('click', () => {
    applyHideFileTypes(root.dataset.hideFileTypes !== 'true', true);
  });

  folderTreeToggle?.addEventListener('click', () => {
    applyFolderTree(root.dataset.folderTree === 'false', true);
  });
})();

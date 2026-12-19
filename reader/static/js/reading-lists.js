function element(tag, className = '', text = '') {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

function setComicTitle(node, title, prefix = '') {
  const match = title.match(/^(.+)(\.(?:cbz|cbr|cb7|pdf))$/i);
  if (!match) {
    node.textContent = prefix + title;
    return;
  }
  node.replaceChildren(prefix + match[1], element('span', 'comic-filename-extension', match[2]));
}

function button(text, handler, label = text) {
  const node = element('button', 'btn', text);
  node.type = 'button';
  node.setAttribute('aria-label', label);
  node.title = label;
  node.addEventListener('click', handler);
  return node;
}

async function requestJSON(url, method = 'GET', body) {
  const response = await fetch(url, {
    method,
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: 'no-store',
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const error = new Error(typeof data.detail === 'string' ? data.detail : 'Unable to save the reading list.');
    error.status = response.status;
    throw error;
  }
  return response.json();
}

function cover(url) {
  const placeholder = () => element('span', 'reading-list-thumb placeholder', '—');
  if (!url) return placeholder();
  const image = element('img', 'reading-list-thumb');
  image.src = url;
  image.alt = '';
  image.loading = 'lazy';
  image.draggable = false;
  image.addEventListener('error', () => image.replaceWith(placeholder()), { once: true });
  return image;
}

function setOptions(select, chapters, selected) {
  select.replaceChildren(...chapters.map((chapter) => {
    const option = element('option', '', chapter.name);
    option.value = chapter.id;
    return option;
  }));
  if (chapters.some((chapter) => chapter.id === selected)) select.value = selected;
}

function setupIndex(root) {
  const form = root.querySelector('form');
  const input = form.elements.name;
  const error = root.querySelector('[role="alert"]');
  for (const image of root.querySelectorAll('.reading-list-cover img')) {
    const showPlaceholder = () => image.replaceWith(element('span', '', '—'));
    if (image.complete && !image.naturalWidth) showPlaceholder();
    else image.addEventListener('error', showPlaceholder, { once: true });
  }
  const showForm = () => {
    form.hidden = false;
    input.focus();
  };
  root.querySelector('#create-reading-list').addEventListener('click', showForm);
  root.querySelector('[data-create-reading-list]')?.addEventListener('click', showForm);
  root.querySelector('#cancel-create-reading-list').addEventListener('click', () => {
    form.hidden = true;
    root.querySelector('#create-reading-list').focus();
  });
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const submit = form.querySelector('[type="submit"]');
    submit.disabled = true;
    error.hidden = true;
    try {
      const list = await requestJSON(root.dataset.api, 'POST', { name: input.value });
      location.assign(root.dataset.listUrl + '/' + list.id + '?edit=1');
    } catch (failure) {
      error.textContent = failure.message;
      error.hidden = false;
      submit.disabled = false;
    }
  });
}

function setupEditor(root) {
  const byId = (id) => document.getElementById('reading-list-' + id);
  let list = JSON.parse(byId('data').textContent);
  let editing = root.dataset.editing === 'true';
  let destination = list.chapters[0].id;
  let chapterSelection = destination;
  let relinking = null;
  let busy = false;
  let groups = [];
  let searchTimer;
  let searchSequence = 0;
  let searchOffset = 0;
  let moreResults = false;
  let searching = false;
  let searchError = '';
  let dragging = null;
  let dialogAction;

  const sectionContainer = byId('sections');
  const library = byId('library');
  const search = byId('search');
  const results = byId('search-results');
  const dialog = byId('dialog');
  const collapsedSections = new Set();
  const positionLabel = (position) => String(position).padStart(4, '0');
  const chapterName = (id) => list.chapters.find((chapter) => chapter.id === id)?.name || '';

  function showError(error) {
    byId('error').textContent = error.message || 'Unable to update the reading list.';
    byId('alert').hidden = false;
  }

  function applyList(updated) {
    list = updated;
    if (!list.chapters.some((chapter) => chapter.id === destination)) destination = list.chapters[0].id;
    if (!list.chapters.some((chapter) => chapter.id === chapterSelection)) chapterSelection = destination;
    if (relinking !== null && !list.items.some((item) => item.id === relinking && !item.uuid)) relinking = null;
    render();
  }

  async function mutate(path, method, fields = {}, message = 'Reading list saved.') {
    if (busy) return;
    busy = true;
    root.setAttribute('aria-busy', 'true');
    byId('alert').hidden = true;
    const focused = document.activeElement?.dataset.focusKey;
    try {
      const updated = await requestJSON(root.dataset.api + path, method, {
        ...fields,
        revision: list.revision,
      });
      if (updated.ok) {
        location.assign(root.dataset.indexUrl);
        return;
      }
      if (path === '/chapters' && method === 'POST') {
        destination = updated.chapters.at(-1).id;
        chapterSelection = destination;
      }
      applyList(updated);
      byId('status').textContent = message;
      if (focused) {
        const control = [...root.querySelectorAll('[data-focus-key]')]
          .find((node) => node.dataset.focusKey === focused);
        control?.focus();
      }
    } catch (error) {
      render();
      showError(error);
    } finally {
      busy = false;
      root.removeAttribute('aria-busy');
    }
  }

  async function reload() {
    if (busy) return;
    busy = true;
    try {
      applyList(await requestJSON(root.dataset.api));
      byId('alert').hidden = true;
    } catch (error) {
      showError(error);
    } finally {
      busy = false;
    }
  }

  function openDialog({ title, name = null, message = '', destinations = [], action, deleteList = false }) {
    if (busy) return;
    byId('dialog-title').textContent = title;
    byId('dialog-message').textContent = message;
    byId('dialog-message').hidden = !message;
    const nameInput = byId('dialog-name');
    nameInput.hidden = name === null;
    nameInput.required = name !== null;
    nameInput.value = name ?? '';
    byId('dialog-name-label').hidden = name === null;
    const select = byId('dialog-destination');
    select.hidden = destinations.length === 0;
    byId('dialog-destination-label').hidden = select.hidden;
    setOptions(select, destinations);
    byId('delete').hidden = !deleteList;
    dialogAction = action;
    dialog.showModal();
    (nameInput.hidden ? byId('dialog-submit') : nameInput).focus();
  }

  function setOrder(items, message) {
    return mutate('/order', 'PUT', {
      items: items.map((item) => ({ id: item.id, chapter_id: item.chapter_id })),
    }, message);
  }

  function moveItem(itemId, chapterId, index) {
    const original = list.items.findIndex((item) => item.id === itemId);
    if (original < 0) return;
    const items = [...list.items];
    const [item] = items.splice(original, 1);
    if (original < index) index--;
    items.splice(index, 0, { ...item, chapter_id: chapterId });
    if (original === index && item.chapter_id === chapterId) return;
    return setOrder(items, 'Comic moved.');
  }

  function shiftItem(item, amount) {
    const index = list.items.findIndex((entry) => entry.id === item.id);
    const target = index + amount;
    if (target < 0 || target >= list.items.length) return;
    const items = [...list.items];
    items.splice(index, 1);
    items.splice(target, 0, item);
    return setOrder(items, 'Comic moved.');
  }

  function addComic(uuid, chapterId = destination, index = null) {
    if (relinking !== null) {
      return mutate('/items/' + relinking, 'PATCH', { comic_uuid: uuid }, 'Comic relinked.');
    }
    if (index === null) {
      index = list.items.length;
      for (let i = list.items.length - 1; i >= 0; i--) {
        if (list.items[i].chapter_id === chapterId) {
          index = i + 1;
          break;
        }
      }
    }
    return mutate('/items', 'POST', {
      comic_uuid: uuid, chapter_id: chapterId, position: index + 1,
    }, 'Comic added.');
  }

  function clearDropIndicators() {
    root.querySelectorAll('.drop-before, .drop-after').forEach((node) => {
      node.classList.remove('drop-before', 'drop-after');
    });
  }

  function acceptDrop(node, chapterId, index, row = false) {
    const isAfter = (event) => row && event.clientY > node.getBoundingClientRect().top + node.offsetHeight / 2;
    const movable = () => dragging && !busy && (dragging.itemId || relinking === null);
    node.addEventListener('dragover', (event) => {
      if (!movable()) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = dragging.itemId ? 'move' : 'copy';
      clearDropIndicators();
      node.classList.add(isAfter(event) || node.classList.contains('reading-list-drop-end') ? 'drop-after' : 'drop-before');
    });
    node.addEventListener('drop', (event) => {
      if (!movable()) return;
      event.preventDefault();
      clearDropIndicators();
      const target = index + Number(isAfter(event));
      const source = dragging;
      dragging = null;
      if (source.itemId) moveItem(source.itemId, chapterId, target);
      else addComic(source.uuid, chapterId, target);
    });
  }

  function makeDraggable(node, data, effect) {
    node.draggable = true;
    node.addEventListener('dragstart', (event) => {
      if (busy || ['BUTTON', 'SELECT', 'OPTION'].includes(event.target.tagName)) {
        event.preventDefault();
        return;
      }
      dragging = data;
      event.dataTransfer.effectAllowed = effect;
      event.dataTransfer.setData('text/plain', String(data.itemId || data.uuid));
    });
    node.addEventListener('dragend', () => {
      dragging = null;
      clearDropIndicators();
    });
  }

  function rowProgress(item) {
    if (!item.uuid) return element('small', 'missing', 'Missing');
    if (item.is_completed) return element('small', 'completed', '✓ Read');
    const info = element('div');
    if ((item.current_page || item.last_read_at) && item.page_count) {
      const current = item.current_page || 1;
      info.append(element('small', '', 'Page ' + current + ' of ' + item.page_count));
      const progress = element('progress');
      progress.max = item.page_count;
      progress.value = current;
      progress.setAttribute('aria-label', 'Reading progress');
      info.append(progress);
    } else {
      info.append(element('small', '', 'Unread'));
    }
    return info;
  }

  function itemRow(item) {
    const row = element('div', 'reading-list-row');
    row.dataset.itemId = item.id;
    if (editing) {
      const handle = element('span', 'drag-handle', '⠿');
      handle.setAttribute('aria-hidden', 'true');
      row.append(handle);
    }
    row.append(element('span', 'position', positionLabel(item.position)), cover(item.thumbnail_url));
    const copy = element('div', 'reading-list-row-copy');
    const title = element('strong');
    if (!editing && item.uuid) {
      const link = element('a');
      setComicTitle(link, item.title);
      link.href = item.reader_url;
      title.append(link);
    } else {
      setComicTitle(title, item.title);
    }
    copy.append(title, rowProgress(item));
    row.append(copy);
    if (!editing) {
      if (item.uuid) {
        const label = item.is_completed ? 'Read again' : (item.current_page || item.last_read_at ? 'Resume' : 'Read');
        const read = element('a', 'btn', label);
        read.href = item.reader_url;
        read.setAttribute('aria-label', read.textContent + ' ' + item.title);
        row.append(read);
      }
      return row;
    }

    makeDraggable(row, { itemId: item.id }, 'move');
    acceptDrop(row, item.chapter_id, item.position - 1, true);
    const actions = element('div', 'reading-list-row-actions');
    const select = element('select');
    select.setAttribute('aria-label', 'Chapter for ' + item.title);
    select.dataset.focusKey = 'chapter-' + item.id;
    setOptions(select, list.chapters, item.chapter_id);
    select.addEventListener('change', () => {
      const chapterId = Number(select.value);
      setOrder(list.items.map((entry) => entry.id === item.id ? { ...entry, chapter_id: chapterId } : entry), 'Chapter changed.');
    });
    actions.append(select);
    for (const [amount, symbol, label] of [[-1, '↑', 'Move up'], [1, '↓', 'Move down']]) {
      const move = button(symbol, () => shiftItem(item, amount), label + ' ' + item.title);
      move.dataset.focusKey = label + '-' + item.id;
      move.disabled = item.position + amount < 1 || item.position + amount > list.items.length;
      actions.append(move);
    }
    if (!item.uuid) {
      actions.append(button('Relink', () => {
        relinking = item.id;
        renderLibrary();
        search.focus();
      }, 'Relink ' + item.title));
    }
    actions.append(button('×', () => mutate('/items/' + item.id, 'DELETE', {}, 'Comic removed.'), 'Remove ' + item.title));
    row.append(actions);
    return row;
  }

  function renderSections() {
    const items = new Map(list.items.map((item) => [item.id, item]));
    const sections = list.sections.map((section) => {
      const entries = section.item_ids.map((id) => items.get(id));
      const container = element(editing ? 'section' : 'details', 'reading-list-section');
      container.id = section.section_id;
      const heading = element(editing ? 'div' : 'summary', editing ? 'reading-list-section-heading' : '', section.name);
      if (editing) {
        acceptDrop(heading, section.chapter_id, entries[0] ? entries[0].position - 1 : list.items.length);
      } else {
        container.open = !collapsedSections.has(section.section_id);
        container.addEventListener('toggle', () => {
          if (container.open) collapsedSections.delete(section.section_id);
          else collapsedSections.add(section.section_id);
        });
        heading.append(element('small', '', entries.filter((item) => item.is_completed).length + ' of ' + entries.length + ' read'));
      }
      container.append(heading, ...entries.map(itemRow));
      if (editing) {
        const end = entries.length ? entries.at(-1).position : list.items.length;
        const dropTarget = button('Drop here or select chapter', () => {
          destination = section.chapter_id;
          byId('destination').value = destination;
          search.focus();
        }, 'Add to ' + section.name);
        dropTarget.className = 'reading-list-drop-end';
        acceptDrop(dropTarget, section.chapter_id, end);
        container.append(dropTarget);
      } else if (!entries.length) {
        container.append(element('p', 'reading-list-empty', 'No comics in this chapter.'));
      }
      return container;
    });
    sectionContainer.replaceChildren(...sections);
  }

  function renderLibrary() {
    const missing = list.items.find((item) => item.id === relinking);
    byId('relink').hidden = !missing;
    setComicTitle(byId('relink-title'), missing ? missing.title : '', missing ? 'Relink ' : '');
    byId('destination').disabled = !!missing;
    renderSearchResults();
  }

  function renderSearchResults() {
    if (!search.value.trim()) {
      results.replaceChildren(element('p', 'reading-list-empty', 'Search your library to add comics.'));
      return;
    }
    if (!groups.length) {
      const message = searchError || (searching ? 'Searching…' : 'No comics found.');
      results.replaceChildren(element('p', searchError ? 'reading-list-error' : 'reading-list-empty', message));
      return;
    }
    const used = new Map(list.items.filter((item) => item.uuid).map((item) => [item.uuid, item]));
    const nodes = [];
    for (const group of groups) {
      nodes.push(element('h3', 'reading-list-result-heading', group.series || 'Library'));
      for (const comic of group.comics) {
        const title = comic.title || comic.filename;
        const row = element('div', 'reading-list-result');
        const copy = element('div', 'reading-list-row-copy');
        const heading = element('strong');
        setComicTitle(heading, title);
        copy.append(heading);
        row.append(cover(comic.thumbnail_url), copy);
        if (used.has(comic.uuid)) {
          const item = used.get(comic.uuid);
          copy.append(element('small', '', '✓ ' + chapterName(item.chapter_id) + ' · ' + positionLabel(item.position)));
        } else {
          row.append(button(relinking === null ? '+' : 'Relink', () => addComic(comic.uuid), 'Add ' + title));
          if (relinking === null) makeDraggable(row, { uuid: comic.uuid }, 'copy');
        }
        nodes.push(row);
      }
    }
    if (searchError) nodes.push(element('p', 'reading-list-error', searchError));
    if (searching) nodes.push(element('p', 'reading-list-empty', 'Searching…'));
    else if (moreResults) {
      nodes.push(button('Load more', () => loadSearchPage(search.value.trim(), searchSequence, searchOffset)));
    }
    results.replaceChildren(...nodes);
  }

  async function loadSearchPage(query, sequence, offset) {
    searching = true;
    searchError = '';
    renderSearchResults();
    try {
      const found = await requestJSON(root.dataset.searchUrl + '?q=' + encodeURIComponent(query) + '&offset=' + offset);
      if (sequence !== searchSequence) return;
      const groupByName = new Map(groups.map((group) => [group.series, group]));
      let count = 0;
      for (const group of found) {
        count += group.comics.length;
        if (groupByName.has(group.series)) {
          groupByName.get(group.series).comics.push(...group.comics);
        } else {
          groups.push(group);
          groupByName.set(group.series, group);
        }
      }
      searchOffset = offset + count;
      moreResults = count === 100;
    } catch (error) {
      if (sequence === searchSequence) searchError = error.message;
    } finally {
      if (sequence === searchSequence) {
        searching = false;
        renderSearchResults();
      }
    }
  }

  function render() {
    byId('title').textContent = list.name;
    byId('breadcrumb').textContent = list.name;
    const comicCount = list.items.length + (list.items.length === 1 ? ' comic' : ' comics');
    const chapterCount = list.chapters.length + (list.chapters.length === 1 ? ' chapter' : ' chapters');
    byId('count').textContent = comicCount + ' · ' + chapterCount;
    byId('edit').textContent = editing ? 'Done' : 'Edit';
    byId('settings').hidden = !editing;
    byId('chapter-actions').hidden = !editing;
    byId('delete-chapter').disabled = list.chapters.length === 1;
    library.hidden = !editing;
    byId('layout').classList.toggle('editing', editing);
    setOptions(byId('chapter-select'), list.chapters, chapterSelection);
    setOptions(byId('destination'), list.chapters, destination);
    renderSections();
    if (editing) renderLibrary();
  }

  search.addEventListener('input', () => {
    clearTimeout(searchTimer);
    const sequence = ++searchSequence;
    const query = search.value.trim();
    groups = [];
    searchOffset = 0;
    moreResults = false;
    searchError = '';
    searching = Boolean(query);
    if (!query) {
      renderSearchResults();
      return;
    }
    renderSearchResults();
    searchTimer = setTimeout(() => loadSearchPage(query, sequence, 0), 250);
  });
  byId('edit').addEventListener('click', () => {
    if (busy) return;
    editing = !editing;
    relinking = null;
    const url = new URL(location.href);
    if (editing) url.searchParams.set('edit', '1');
    else url.searchParams.delete('edit');
    history.replaceState(null, '', url);
    render();
  });
  byId('reload').addEventListener('click', reload);
  byId('destination').addEventListener('change', (event) => { destination = Number(event.target.value); });
  byId('chapter-select').addEventListener('change', (event) => { chapterSelection = Number(event.target.value); });
  byId('cancel-relink').addEventListener('click', () => {
    relinking = null;
    renderLibrary();
  });
  byId('settings').addEventListener('click', () => openDialog({
    title: 'Reading list settings', name: list.name, deleteList: true,
    action: (name) => mutate('', 'PATCH', { name }),
  }));
  byId('delete').addEventListener('click', () => {
    if (!confirm('Delete this reading list? The comics in your library will be kept.')) return;
    dialog.close();
    mutate('', 'DELETE');
  });
  byId('add-chapter').addEventListener('click', () => openDialog({
    title: 'New chapter', name: 'Chapter ' + (list.chapters.length + 1),
    action: (name) => mutate('/chapters', 'POST', { name }),
  }));
  byId('rename-chapter').addEventListener('click', () => openDialog({
    title: 'Rename chapter', name: chapterName(chapterSelection),
    action: (name) => mutate('/chapters/' + chapterSelection, 'PATCH', { name }),
  }));
  byId('delete-chapter').addEventListener('click', () => {
    const populated = list.items.some((item) => item.chapter_id === chapterSelection);
    openDialog({
      title: 'Delete ' + chapterName(chapterSelection),
      message: populated ? 'Choose a destination for its comics. Their positions will be kept.' : 'Remove this empty chapter?',
      destinations: populated ? list.chapters.filter((chapter) => chapter.id !== chapterSelection) : [],
      action: (_, destinationId) => mutate('/chapters/' + chapterSelection, 'DELETE', { destination_id: destinationId }),
    });
  });
  byId('dialog-cancel').addEventListener('click', () => dialog.close());
  byId('dialog-form').addEventListener('submit', (event) => {
    event.preventDefault();
    const name = byId('dialog-name').value;
    const destinationId = Number(byId('dialog-destination').value) || null;
    dialog.close();
    dialogAction(name, destinationId);
  });

  render();
  if (location.hash) {
    const target = sectionContainer.querySelector('[id="' + CSS.escape(location.hash.slice(1)) + '"]');
    target?.scrollIntoView();
  }
}

const index = document.getElementById('reading-lists-index');
if (index) setupIndex(index);
const editor = document.getElementById('reading-list');
if (editor) setupEditor(editor);

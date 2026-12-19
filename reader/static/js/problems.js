document.querySelector('.problems-index')?.addEventListener('click', async (event) => {
  const button = event.target.closest('.problem-action');
  if (!button || button.disabled) return;
  const row = button.closest('.problem-row');
  const section = row.closest('.problem-section');
  const error = row.querySelector('.problem-error');
  button.disabled = true;
  error.hidden = true;
  try {
    const response = await fetch(button.dataset.url, { method: 'POST' });
    const result = await response.json().catch(() => ({}));
    if (!response.ok || !result.ok) {
      throw new Error(result.detail || 'Could not resolve problem.');
    }
    row.remove();
    const count = section.querySelectorAll('.problem-row').length;
    section.querySelector('.problem-count').textContent = count;
    section.querySelector('.problem-empty').hidden = count !== 0;
    const hint = section.querySelector('.problem-hint');
    if (hint) hint.hidden = count === 0;
    const total = document.querySelectorAll('.problem-row').length;
    document.getElementById('problems-total').textContent = total + (total === 1 ? ' problem' : ' problems');
    window.issuedToast?.('Problem resolved');
  } catch (exception) {
    error.textContent = exception.message || 'Could not resolve problem.';
    error.hidden = false;
    button.disabled = false;
  }
});

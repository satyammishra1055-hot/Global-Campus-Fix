const input=document.getElementById('photos');
if(input){input.addEventListener('change',()=>{const files=[...input.files];const preview=document.getElementById('preview');preview.innerHTML='';if(files.length>15){alert('Maximum 15 photos per upload.');input.value='';return;}files.forEach(file=>{if(!file.type.startsWith('image/'))return;const img=document.createElement('img');img.alt='Selected photo preview';img.src=URL.createObjectURL(file);preview.appendChild(img);});});}

// Admin dashboard: poll for new complaints and status changes without reloading.
const liveTable = document.getElementById('latest-complaints');
if (liveTable) {
  const liveUrl = liveTable.dataset.liveUrl;
  let newestId = Number(liveTable.dataset.maxId || 0);
  const alertBox = document.getElementById('new-complaint-alert');
  const liveStatus = document.getElementById('live-status');
  const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const setText = (id, value) => { const el = document.getElementById(id); if (el) el.textContent = value; };
  async function refreshAdminDashboard() {
    try {
      const response = await fetch(liveUrl, {headers: {'Accept': 'application/json'}, cache: 'no-store'});
      if (!response.ok) throw new Error(`Server returned ${response.status}`);
      const data = await response.json();
      setText('metric-total', data.total);
      Object.entries(data.statuses).forEach(([status, count]) => {
        const key = status.toLowerCase().replaceAll(' ', '-');
        setText(`metric-${key}`, count);
        setText(`status-${key}`, count);
        const bar = document.getElementById(`bar-${key}`);
        if (bar) bar.style.width = `${data.total ? (count / data.total * 100) : 0}%`;
      });
      const ids = data.latest.map(item => item.id);
      const newItems = data.latest.filter(item => item.id > newestId);
      liveTable.innerHTML = data.latest.length ? data.latest.map(item => `
        <tr data-complaint-id="${item.id}">
          <td><a href="${escapeHtml(item.url)}">${escapeHtml(item.tracking_id)}</a></td>
          <td><b>${escapeHtml(item.title)}</b><small>${escapeHtml(item.location)} · ${escapeHtml(item.category)}</small></td>
          <td>${escapeHtml(item.student)}</td><td>${escapeHtml(item.department)}</td>
          <td><span class="pill ${escapeHtml(item.status.toLowerCase().replaceAll(' ', '-'))}">${escapeHtml(item.status)}</span></td>
          <td>${escapeHtml(item.created_at)}</td>
        </tr>`).join('') : '<tr><td colspan="6" class="empty">No complaints yet.</td></tr>';
      if (newItems.length) {
        newestId = Math.max(newestId, ...ids);
        const count = newItems.length;
        alertBox.hidden = false;
        alertBox.textContent = `${count} new complaint${count === 1 ? '' : 's'} received. Open a tracking ID below to review and assign staff.`;
        if ('Notification' in window && Notification.permission === 'granted') {
          new Notification('Global Campus Fix', {body: `${count} new student complaint${count === 1 ? '' : 's'} received.`});
        }
      }
      if (liveStatus) liveStatus.textContent = `Live updates active · last checked ${new Date().toLocaleTimeString()}`;
    } catch (error) {
      if (liveStatus) liveStatus.textContent = 'Live update connection interrupted · retrying automatically';
    }
  }
  refreshAdminDashboard();
  window.setInterval(refreshAdminDashboard, 5000);
}

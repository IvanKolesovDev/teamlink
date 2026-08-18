(() => {
  const API_BASE = "http://localhost:8000";
  const WS_HOST = window.location.host;
  const TOKEN_KEY = "teamlink_token";
  const token = localStorage.getItem(TOKEN_KEY);

  const receiverId = Number(window.location.pathname.replace(/^\/dm\//, "").replace(/\/$/, ""));

  const els = {
    peerAvatar: document.getElementById("peer-avatar"),
    peerName: document.getElementById("peer-name"),
    statusDot: document.getElementById("status-dot"),
    statusLabel: document.getElementById("status-label"),
    messages: document.getElementById("messages"),
    authNotice: document.getElementById("auth-notice"),
    form: document.getElementById("dm-form"),
    input: document.getElementById("dm-input"),
    sendBtn: document.getElementById("send-btn"),
  };

  let myId = null;
  let ws = null;
  let reconnectAttempts = 0;
  let reconnectTimer = null;

  function setStatus(state, label) {
    els.statusDot.className = `status-dot ${state}`;
    els.statusLabel.textContent = label;
  }

  function lockInput(message) {
    els.input.disabled = true;
    els.sendBtn.disabled = true;
    els.input.placeholder = message;
  }

  function unlockInput() {
    els.input.disabled = false;
    els.sendBtn.disabled = false;
    els.input.placeholder = "Написать сообщение...";
  }

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  function formatTime(iso) {
    const d = new Date(iso);
    return d.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
  }

  function isNearBottom() {
    const el = els.messages;
    return el.scrollHeight - el.scrollTop - el.clientHeight < 120;
  }

  function scrollToBottom() { els.messages.scrollTop = els.messages.scrollHeight; }

  function renderMessage(m) {
    const shouldStick = isNearBottom();
    const isMine = m.sender_id === myId;
    const row = document.createElement("div");
    row.className = `msg-row flex flex-col ${isMine ? "items-end self-end" : "items-start self-start"}`;
    row.innerHTML = `
      <div class="px-4 py-2.5 rounded-lg text-sm leading-snug break-words ${isMine ? "bubble-out" : "bubble-in"}">
        ${escapeHtml(m.text)}
      </div>
      <span class="text-[10px] text-[var(--muted)]/60 mt-1 px-1">${formatTime(m.created_at)}</span>
    `;
    els.messages.appendChild(row);
    if (shouldStick) scrollToBottom();
  }

  async function loadMe() {
    if (!token) return null;
    try {
      const res = await fetch(`${API_BASE}/api/auth/me`, { headers: { Authorization: `Bearer ${token}` } });
      if (!res.ok) return null;
      return await res.json();
    } catch { return null; }
  }

  async function loadPeerProfile() {
    try {
      const res = await fetch(`${API_BASE}/api/profile/id/${receiverId}`);
      if (!res.ok) throw new Error();
      const user = await res.json();
      els.peerAvatar.src = user.avatar_url;
      els.peerAvatar.classList.remove("skeleton");
      els.peerName.textContent = user.display_name || `@${user.username}`;
      els.peerName.classList.remove("skeleton", "h-4", "w-28", "rounded");
    } catch {
      els.peerAvatar.classList.remove("skeleton");
      els.peerName.textContent = `Пользователь #${receiverId}`;
      els.peerName.classList.remove("skeleton", "h-4", "w-28", "rounded");
    }
  }

  function connect() {
    if (!token) {
      lockInput("Войдите для общения");
      els.authNotice.classList.remove("hidden");
      setStatus("offline", "Не авторизован");
      return;
    }
    setStatus("connecting", "Подключение...");
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    ws = new WebSocket(`${protocol}//${WS_HOST}/ws/dm?token=${encodeURIComponent(token)}`);

    ws.onopen = () => { reconnectAttempts = 0; setStatus("online", "В сети"); unlockInput(); };

    ws.onmessage = (event) => {
      let data;
      try { data = JSON.parse(event.data); } catch { return; }
      if (data.type !== "dm") return;
      const belongsToThread =
        (data.sender_id === receiverId && data.receiver_id === myId) ||
        (data.sender_id === myId && data.receiver_id === receiverId);
      if (belongsToThread) renderMessage(data);
    };

    ws.onclose = (event) => {
      if (event.code === 4001) {
        setStatus("offline", "Ошибка авторизации");
        lockInput("Сессия недействительна");
        return;
      }
      setStatus("offline", "Соединение потеряно");
      lockInput("Переподключение...");
      scheduleReconnect();
    };

    ws.onerror = () => { ws.close(); };
  }

  function scheduleReconnect() {
    clearTimeout(reconnectTimer);
    reconnectAttempts += 1;
    const delay = Math.min(1000 * 2 ** reconnectAttempts, 15000);
    reconnectTimer = setTimeout(connect, delay);
  }

  els.form.addEventListener("submit", (e) => {
    e.preventDefault();
    const text = els.input.value.trim();
    if (!text || !ws || ws.readyState !== WebSocket.OPEN) return;
    ws.send(JSON.stringify({ receiver_id: receiverId, text }));
    els.input.value = "";
  });

  (async () => {
    const me = await loadMe();
    if (me) myId = me.id;
    await loadPeerProfile();
    connect();
  })();
})();

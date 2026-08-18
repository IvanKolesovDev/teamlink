(() => {
  const WS_HOST = window.location.host;
  const TOKEN_KEY = "teamlink_token";
  const token = localStorage.getItem(TOKEN_KEY);

  const gameId = window.location.pathname.replace(/^\/game\//, "").replace(/\/$/, "");

  const els = {
    gameTitle: document.getElementById("game-title"),
    statusDot: document.getElementById("status-dot"),
    statusLabel: document.getElementById("status-label"),
    messages: document.getElementById("messages"),
    authNotice: document.getElementById("auth-notice"),
    form: document.getElementById("chat-form"),
    input: document.getElementById("chat-input"),
    sendBtn: document.getElementById("send-btn"),
  };

  els.gameTitle.textContent = `${gameId.toUpperCase()} LOBBY`;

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
    els.input.placeholder = "Написать в чат...";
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
    const row = document.createElement("div");
    row.className = "msg-row flex gap-2.5 items-start";
    row.innerHTML = `
      <img src="${m.avatar}" alt="${escapeHtml(m.author)}" class="w-8 h-8 rounded-full border hairline object-cover shrink-0" />
      <div class="min-w-0">
        <div class="flex items-baseline gap-2">
          <span class="text-[13px] text-[var(--muted)] font-medium">${escapeHtml(m.author)}</span>
          <span class="text-[10px] text-[var(--muted)]/60">${formatTime(m.created_at)}</span>
        </div>
        <p class="text-sm text-[var(--text)] leading-snug break-words">${escapeHtml(m.text)}</p>
      </div>
    `;
    els.messages.appendChild(row);
    if (shouldStick) scrollToBottom();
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
    ws = new WebSocket(`${protocol}//${WS_HOST}/ws/game/${encodeURIComponent(gameId)}?token=${encodeURIComponent(token)}`);

    ws.onopen = () => { reconnectAttempts = 0; setStatus("online", "В сети"); unlockInput(); };

    ws.onmessage = (event) => {
      let data;
      try { data = JSON.parse(event.data); } catch { return; }
      if (data.type === "message") renderMessage(data);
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
    e.preventDefault(); // 🛑 Блокирует перезагрузку страницы при отправке!

    const text = els.input.value.trim();

    // Проверяем, что текст есть и вебсокет подключен
    if (!text || !ws || ws.readyState !== WebSocket.OPEN) return;

    // Отправляем сообщение на сервер
    ws.send(JSON.stringify({ text }));

    // Очищаем поле ввода
    els.input.value = "";
});

  connect();
})();

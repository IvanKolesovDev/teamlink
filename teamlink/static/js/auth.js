(() => {
  const API_BASE = window.location.origin;
  const TOKEN_KEY = "teamlink_token";

  const state = { token: localStorage.getItem(TOKEN_KEY) || null, user: null };

  async function apiRegister(username, displayName, password) {
    const res = await fetch(`${API_BASE}/api/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, display_name: displayName, password }),
    });
    if (!res.ok) throw new Error((await safeJson(res))?.detail || "Ошибка регистрации");
    return res.json();
  }

  async function apiLogin(username, password) {
    const form = new URLSearchParams();
    form.append("username", username);
    form.append("password", password);
    const res = await fetch(`${API_BASE}/api/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: form,
    });
    if (!res.ok) throw new Error((await safeJson(res))?.detail || "Неверный логин или пароль");
    return res.json();
  }

  async function apiMe() {
    const res = await fetch(`${API_BASE}/api/auth/me`, { headers: { Authorization: `Bearer ${state.token}` } });
    if (!res.ok) throw new Error("Сессия истекла");
    return res.json();
  }

  async function safeJson(res) { try { return await res.json(); } catch { return null; } }

  function setToken(token) { state.token = token; localStorage.setItem(TOKEN_KEY, token); }
  function clearSession() { state.token = null; state.user = null; localStorage.removeItem(TOKEN_KEY); renderLoggedOut(); }

  async function tryRestoreSession() {
    if (!state.token) return;
    try { state.user = await apiMe(); renderLoggedIn(state.user); } catch { clearSession(); }
  }

  let modalMode = "login";

  function buildModal() {
    const overlay = document.createElement("div");
    overlay.id = "auth-overlay";
    overlay.className = "fixed inset-0 z-[999] bg-black/80 backdrop-blur-sm flex items-center justify-center px-4 hidden";
    overlay.innerHTML = `
      <div class="w-full max-w-sm bg-[#0a0a0b] border border-[#1c1c1f] p-6 relative">
        <button id="auth-close" class="absolute top-4 right-4 text-[#6b6b70] hover:text-white text-xl leading-none">&times;</button>
        <div class="flex gap-2 mb-6 font-display">
          <button id="tab-login" class="flex-1 text-xs tracking-widest py-2 border border-[#1c1c1f]">ВХОД</button>
          <button id="tab-register" class="flex-1 text-xs tracking-widest py-2 border border-[#1c1c1f]">РЕГИСТРАЦИЯ</button>
        </div>
        <div id="auth-error" class="hidden text-xs text-red-400 mb-4 border border-red-900 bg-red-950/40 px-3 py-2"></div>
        <form id="auth-form" class="flex flex-col gap-3">
          <div id="field-display-name" class="hidden">
            <input type="text" name="display_name" placeholder="Отображаемое имя" class="w-full bg-black border border-[#1c1c1f] px-3 py-2.5 text-sm outline-none focus:border-[#d7ff3d]" />
          </div>
          <input type="text" name="username" placeholder="@username" required class="w-full bg-black border border-[#1c1c1f] px-3 py-2.5 text-sm outline-none focus:border-[#d7ff3d]" />
          <input type="password" name="password" placeholder="Пароль" required minlength="6" class="w-full bg-black border border-[#1c1c1f] px-3 py-2.5 text-sm outline-none focus:border-[#d7ff3d]" />
          <button type="submit" id="auth-submit" class="mt-2 bg-[#d7ff3d] text-black font-display text-xs tracking-widest py-3 hover:bg-black hover:text-[#d7ff3d] hover:shadow-[inset_0_0_0_1.5px_#d7ff3d] transition-all">ВОЙТИ</button>
        </form>
      </div>
    `;
    document.body.appendChild(overlay);
    return overlay;
  }

  function setModalMode(mode) {
    modalMode = mode;
    const overlay = document.getElementById("auth-overlay");
    const tabLogin = overlay.querySelector("#tab-login");
    const tabRegister = overlay.querySelector("#tab-register");
    const fieldDisplayName = overlay.querySelector("#field-display-name");
    const submitBtn = overlay.querySelector("#auth-submit");
    const error = overlay.querySelector("#auth-error");
    error.classList.add("hidden");
    const active = "border-[#d7ff3d] text-[#d7ff3d]";
    const inactive = "border-[#1c1c1f] text-[#6b6b70]";
    if (mode === "login") {
      tabLogin.className = `flex-1 text-xs tracking-widest py-2 border ${active}`;
      tabRegister.className = `flex-1 text-xs tracking-widest py-2 border ${inactive}`;
      fieldDisplayName.classList.add("hidden");
      fieldDisplayName.querySelector("input").required = false;
      submitBtn.textContent = "ВОЙТИ";
    } else {
      tabRegister.className = `flex-1 text-xs tracking-widest py-2 border ${active}`;
      tabLogin.className = `flex-1 text-xs tracking-widest py-2 border ${inactive}`;
      fieldDisplayName.classList.remove("hidden");
      fieldDisplayName.querySelector("input").required = true;
      submitBtn.textContent = "СОЗДАТЬ АККАУНТ";
    }
  }

  function openModal(mode = "login") {
    document.getElementById("auth-overlay").classList.remove("hidden");
    setModalMode(mode);
  }

  function closeModal() {
    document.getElementById("auth-overlay").classList.add("hidden");
    document.getElementById("auth-form").reset();
    document.getElementById("auth-error").classList.add("hidden");
  }

  function showError(message) {
    const error = document.getElementById("auth-error");
    error.textContent = message;
    error.classList.remove("hidden");
  }

  function attachModalEvents() {
    const overlay = document.getElementById("auth-overlay");
    overlay.querySelector("#auth-close").addEventListener("click", closeModal);
    overlay.addEventListener("click", (e) => { if (e.target === overlay) closeModal(); });
    overlay.querySelector("#tab-login").addEventListener("click", () => setModalMode("login"));
    overlay.querySelector("#tab-register").addEventListener("click", () => setModalMode("register"));

    overlay.querySelector("#auth-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const username = fd.get("username").trim();
      const password = fd.get("password");
      try {
        let tokenData;
        if (modalMode === "register") {
          const displayName = fd.get("display_name").trim();
          tokenData = await apiRegister(username, displayName, password);
        } else {
          tokenData = await apiLogin(username, password);
        }
        setToken(tokenData.access_token);
        state.user = await apiMe();
        renderLoggedIn(state.user);
        closeModal();
      } catch (err) {
        showError(err.message);
      }
    });
  }

  function renderLoggedOut() {
    const slot = document.getElementById("auth-slot");
    if (!slot) return;
    slot.innerHTML = `<button id="login-btn" class="btn-acid font-display text-xs px-4 py-2.5">ВОЙТИ</button>`;
    document.getElementById("login-btn").addEventListener("click", () => openModal("login"));
  }

  function renderLoggedIn(user) {
    const slot = document.getElementById("auth-slot");
    if (!slot) return;
    slot.innerHTML = `
      <div class="relative">
        <button id="user-menu-btn" class="w-9 h-9 rounded-full overflow-hidden border border-[#1c1c1f]">
          <img src="${user.avatar_url}" class="w-full h-full object-cover" alt="${user.display_name}" />
        </button>
        <div id="user-menu" class="hidden absolute right-0 mt-2 w-44 bg-[#0a0a0b] border border-[#1c1c1f] text-xs">
          <div class="px-4 py-3 border-b border-[#1c1c1f] text-[#6b6b70]">@${user.username}</div>
          <a href="/profile" class="block px-4 py-3 hover:text-[#d7ff3d]">Мой профиль</a>
          <button id="logout-btn" class="w-full text-left px-4 py-3 hover:text-[#d7ff3d]">Выйти</button>
        </div>
      </div>
    `;
    const menuBtn = document.getElementById("user-menu-btn");
    const menu = document.getElementById("user-menu");
    menuBtn.addEventListener("click", () => menu.classList.toggle("hidden"));
    document.getElementById("logout-btn").addEventListener("click", clearSession);
    document.addEventListener("click", (e) => {
      if (!menuBtn.contains(e.target) && !menu.contains(e.target)) menu.classList.add("hidden");
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    let slot = document.getElementById("auth-slot");
    if (!slot) {
      const navRight = document.querySelector("header .flex.items-center.gap-3");
      if (navRight) {
        slot = document.createElement("div");
        slot.id = "auth-slot";
        navRight.prepend(slot);
      }
    }
    buildModal();
    attachModalEvents();
    renderLoggedOut();
    tryRestoreSession();
  });
})();

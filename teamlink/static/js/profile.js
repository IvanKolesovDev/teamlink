(() => {
  const API_BASE = window.location.origin;
  const TOKEN_KEY = "teamlink_token";
  const token = localStorage.getItem(TOKEN_KEY);

  const els = {
    error: document.getElementById("profile-error"),
    avatarImg: document.getElementById("avatar-img"),
    avatarWrap: document.getElementById("avatar-wrap"),
    avatarInput: document.getElementById("avatar-input"),
    heading: document.getElementById("profile-heading"),
    usernameLabel: document.getElementById("profile-username"),
    form: document.getElementById("profile-form"),
    displayName: document.getElementById("input-display-name"),
    username: document.getElementById("input-username"),
    bio: document.getElementById("input-bio"),
    saveBtn: document.getElementById("save-btn"),
    saveError: document.getElementById("save-error"),
    saveSuccess: document.getElementById("save-success"),
  };

  function redirectHome() { window.location.href = "/"; }

  if (!token) { redirectHome(); return; }

  function authHeaders(extra = {}) { return { Authorization: `Bearer ${token}`, ...extra }; }

  function showFatalError(message) {
    els.error.textContent = message;
    els.error.classList.remove("hidden");
  }

  function fillProfile(user) {
    els.avatarImg.src = user.avatar_url;
    els.heading.textContent = user.display_name;
    els.usernameLabel.textContent = `@${user.username}`;
    els.displayName.value = user.display_name || "";
    els.username.value = user.username || "";
    els.bio.value = user.bio || "";
  }

  async function loadMe() {
    let res;
    try {
      res = await fetch(`${API_BASE}/api/auth/me`, { headers: authHeaders() });
    } catch {
      showFatalError("Не удалось связаться с сервером");
      return;
    }
    if (res.status === 401 || res.status === 403) {
      localStorage.removeItem(TOKEN_KEY);
      redirectHome();
      return;
    }
    if (!res.ok) { showFatalError("Не удалось загрузить профиль"); return; }
    const user = await res.json();
    fillProfile(user);
  }

  function resetSaveMessages() {
    els.saveError.classList.add("hidden");
    els.saveSuccess.classList.add("hidden");
  }

  els.form.addEventListener("submit", async (e) => {
    e.preventDefault();
    resetSaveMessages();
    els.saveBtn.disabled = true;
    els.saveBtn.textContent = "СОХРАНЕНИЕ...";

    const fd = new FormData();
    fd.append("display_name", els.displayName.value.trim());
    fd.append("username", els.username.value.trim());
    fd.append("bio", els.bio.value.trim());

    try {
      const res = await fetch(`${API_BASE}/api/profile/me`, { method: "PATCH", headers: authHeaders(), body: fd });
      if (res.status === 401 || res.status === 403) {
        localStorage.removeItem(TOKEN_KEY);
        redirectHome();
        return;
      }
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        throw new Error(data?.detail || "Не удалось сохранить изменения");
      }
      els.saveSuccess.textContent = "Изменения сохранены";
      els.saveSuccess.classList.remove("hidden");
      els.heading.textContent = els.displayName.value.trim();
      els.usernameLabel.textContent = `@${els.username.value.trim()}`;
    } catch (err) {
      els.saveError.textContent = err.message;
      els.saveError.classList.remove("hidden");
    } finally {
      els.saveBtn.disabled = false;
      els.saveBtn.textContent = "СОХРАНИТЬ ИЗМЕНЕНИЯ";
    }
  });

  els.avatarWrap.addEventListener("click", () => els.avatarInput.click());

  els.avatarInput.addEventListener("change", async () => {
    const file = els.avatarInput.files[0];
    if (!file) return;
    const prevSrc = els.avatarImg.src;
    els.avatarImg.style.opacity = "0.4";
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch(`${API_BASE}/api/profile/me/avatar`, { method: "POST", headers: authHeaders(), body: fd });
      if (res.status === 401 || res.status === 403) {
        localStorage.removeItem(TOKEN_KEY);
        redirectHome();
        return;
      }
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        throw new Error(data?.detail || "Не удалось загрузить аватар");
      }
      const data = await res.json();
      els.avatarImg.src = data.avatar_url;
    } catch (err) {
      els.avatarImg.src = prevSrc;
      els.saveError.textContent = err.message;
      els.saveError.classList.remove("hidden");
    } finally {
      els.avatarImg.style.opacity = "1";
      els.avatarInput.value = "";
    }
  });

  loadMe();
})();

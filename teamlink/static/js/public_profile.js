(() => {
  const API_BASE = window.location.origin;
  const TOKEN_KEY = "teamlink_token";
  const token = localStorage.getItem(TOKEN_KEY);

  const username = decodeURIComponent(window.location.pathname.replace(/^\/user\//, "").replace(/\/$/, ""));

  const els = {
    loadError: document.getElementById("load-error"),
    avatarImg: document.getElementById("avatar-img"),
    displayName: document.getElementById("display-name"),
    usernameLabel: document.getElementById("username-label"),
    bioText: document.getElementById("bio-text"),
    statAverage: document.getElementById("stat-average"),
    statCount: document.getElementById("stat-count"),
    formSection: document.getElementById("review-form-section"),
    loginPrompt: document.getElementById("login-prompt"),
    form: document.getElementById("review-form"),
    starPicker: document.getElementById("star-picker"),
    scoreInput: document.getElementById("score-input"),
    reviewText: document.getElementById("review-text"),
    reviewError: document.getElementById("review-error"),
    submitBtn: document.getElementById("review-submit-btn"),
    reviewsList: document.getElementById("reviews-list"),
    reviewsEmpty: document.getElementById("reviews-empty"),
  };

  let targetUserId = null;

  function showLoadError(message) {
    els.loadError.textContent = message;
    els.loadError.classList.remove("hidden");
  }

  function starsMarkup(score) {
    let html = "";
    for (let i = 1; i <= 5; i++) html += `<span class="review-star ${i > score ? "empty" : ""}">★</span>`;
    return html;
  }

  function formatDate(iso) {
    const d = new Date(iso);
    return d.toLocaleDateString("ru-RU", { day: "2-digit", month: "short", year: "numeric" });
  }

  function renderReview(r) {
    const card = document.createElement("div");
    card.className = "bg-[var(--panel)] border hairline p-5";
    card.innerHTML = `
      <div class="flex items-center justify-between mb-2">
        <div class="flex gap-0.5 text-sm">${starsMarkup(r.score)}</div>
        <span class="text-[11px] text-[var(--muted)]">${formatDate(r.created_at)}</span>
      </div>
      <p class="text-sm text-[var(--text)] leading-relaxed">${r.text ? escapeHtml(r.text) : ""}</p>
    `;
    return card;
  }

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  function renderReviewsList(reviews) {
    els.reviewsList.innerHTML = "";
    if (!reviews.length) { els.reviewsEmpty.classList.remove("hidden"); return; }
    els.reviewsEmpty.classList.add("hidden");
    reviews.forEach((r) => els.reviewsList.appendChild(renderReview(r)));
  }

  async function loadProfile() {
    let res;
    try {
      res = await fetch(`${API_BASE}/api/profile/${encodeURIComponent(username)}`);
    } catch { showLoadError("Не удалось связаться с сервером"); return; }
    if (res.status === 404) { showLoadError("Пользователь не найден"); return; }
    if (!res.ok) { showLoadError("Не удалось загрузить профиль"); return; }

    const user = await res.json();
    targetUserId = user.id;

    els.avatarImg.src = user.avatar_url;
    els.avatarImg.classList.remove("skeleton");
    els.displayName.textContent = user.display_name;
    els.displayName.classList.remove("skeleton", "h-8", "w-48", "rounded");
    els.usernameLabel.textContent = `@${user.username}`;
    els.bioText.textContent = user.bio || "";

    setupReviewForm();
    await loadRatings();
  }

  async function loadRatings() {
    if (!targetUserId) return;
    let res;
    try { res = await fetch(`${API_BASE}/api/ratings/${targetUserId}`); } catch { return; }
    if (!res.ok) return;
    const data = await res.json();
    els.statAverage.textContent = data.average ? data.average.toFixed(2) : "0.00";
    els.statCount.textContent = data.count ?? 0;
    renderReviewsList(data.reviews || []);
  }

  function setupReviewForm() {
    if (!token) { els.loginPrompt.classList.remove("hidden"); return; }
    els.formSection.classList.remove("hidden");
  }

  function setSelectedStars(score) {
    els.scoreInput.value = score;
    [...els.starPicker.children].forEach((star) => {
      star.classList.toggle("active", Number(star.dataset.score) <= score);
    });
  }

  els.starPicker.addEventListener("click", (e) => {
    const star = e.target.closest(".star-btn");
    if (!star) return;
    setSelectedStars(Number(star.dataset.score));
  });

  els.form.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.reviewError.classList.add("hidden");
    const score = Number(els.scoreInput.value);
    if (!score) {
      els.reviewError.textContent = "Выберите оценку от 1 до 5";
      els.reviewError.classList.remove("hidden");
      return;
    }
    els.submitBtn.disabled = true;
    els.submitBtn.textContent = "ПУБЛИКАЦИЯ...";
    try {
      const res = await fetch(`${API_BASE}/api/ratings`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ target_id: targetUserId, score, review_text: els.reviewText.value.trim() }),
      });
      if (res.status === 401 || res.status === 403) {
        localStorage.removeItem(TOKEN_KEY);
        els.reviewError.textContent = "Сессия истекла, войдите снова";
        els.reviewError.classList.remove("hidden");
        return;
      }
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        throw new Error(data?.detail || "Не удалось опубликовать отзыв");
      }
      els.reviewText.value = "";
      setSelectedStars(0);
      await loadRatings();
    } catch (err) {
      els.reviewError.textContent = err.message;
      els.reviewError.classList.remove("hidden");
    } finally {
      els.submitBtn.disabled = false;
      els.submitBtn.textContent = "ОПУБЛИКОВАТЬ";
    }
  });

  loadProfile();
})();

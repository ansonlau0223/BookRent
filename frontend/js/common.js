(() => {
    const token = () => localStorage.getItem("accessToken") || "";
    const setToken = value => localStorage.setItem("accessToken", value);
    const go = path => { window.location.href = path; };
    const authFetch = (path, options = {}) => fetch(path, {
        ...options, headers: { ...options.headers, ...(token() ? { Authorization: `Bearer ${token()}` } : {}) }
    });
    const show = (id, message) => {
        const element = document.getElementById(id);
        if (element) element.textContent = message;
    };
    const highlight = target => {
        document.querySelectorAll(".ai-highlight").forEach(el => el.classList.remove("ai-highlight"));
        if (!target) return false;
        const candidates = Array.from(document.querySelectorAll("[data-ai-target]"))
            .filter(el => el.dataset.aiTarget === target && !el.closest("[hidden]"));
        const element = candidates.find(el => el.closest("main")) || candidates[0];
        if (!element) return false;
        element.classList.add("ai-highlight");
        element.scrollIntoView({ behavior: "smooth", block: "center" });
        return true;
    };
    const addLink = (nav, text, href, target) => {
        const link = document.createElement("a"); link.textContent = text; link.href = href;
        if (target) link.dataset.aiTarget = target;
        const current = location.pathname === "/index.html" ? "/" : location.pathname;
        if (href === current || (href === "/" && current === "/book.html")) link.setAttribute("aria-current", "page");
        nav.appendChild(link);
    };
    async function profile() {
        if (!token()) return null;
        try {
            const response = await authFetch("/auth/profile");
            if (response.status === 401) { localStorage.removeItem("accessToken"); return null; }
            if (!response.ok) return null;
            return await response.json();
        } catch { return null; }
    }
    const authReady = profile();
    function logout() {
        localStorage.removeItem("accessToken");
        sessionStorage.removeItem("authMessage");
        sessionStorage.removeItem("aiTarget");
        go("/");
    }
    async function setupNav() {
        const nav = document.getElementById("site-nav");
        if (!nav) return;
        const user = await authReady;
        nav.replaceChildren();
        addLink(nav, "BookRent", "/"); nav.firstChild.className = "brand";
        const mark = document.createElement("span"); mark.className = "brand-mark"; mark.setAttribute("aria-hidden", "true"); mark.textContent = "B";
        nav.firstChild.prepend(mark);
        addLink(nav, "Home", "/");
        if (user) {
            addLink(nav, "Profile", "/profile.html", "profile-nav");
            if (user.role === "admin") addLink(nav, "Admin", "/admin.html", "admin-nav");
            const button = document.createElement("button"); button.textContent = "Logout"; button.addEventListener("click", logout); nav.appendChild(button);
        } else {
            addLink(nav, "Login", "/login.html", "login-nav");
            addLink(nav, "Register", "/register.html", "register-nav");
        }
        document.dispatchEvent(new Event("bookrent:nav-ready"));
    }
    function requireLogin(message = "Please log in to continue.") {
        if (token()) return true;
        sessionStorage.setItem("authMessage", message);
        go("/login.html");
        return false;
    }
    function detailLink(book, parent) {
        const link = document.createElement("a");
        link.href = `/book.html?id=${encodeURIComponent(book.id)}`;
        link.textContent = book.title;
        parent.appendChild(link);
    }
    async function readyBookIds() {
        if (!await authReady) return new Set();
        try {
            const response = await authFetch("/me/reservations");
            if (!response.ok) return null;
            return new Set((await response.json()).filter(item => item.status === "ready").map(item => item.bookId));
        } catch (_) { return null; }
    }
    function bookActions(availableCopies, ready) {
        if (ready === true) return ["rent"];
        if (availableCopies > 0) return ["rent"];
        return ready === null ? ["rent", "reserve"] : ["reserve"];
    }
    async function bookAction(bookId, action, pickup, onSuccess) {
        if (!requireLogin(`Please log in to ${action} a book.`)) return;
        try {
            const options = { method: "POST", headers: {} };
            if (action === "rent") {
                options.headers["Content-Type"] = "application/json";
                options.headers["Idempotency-Key"] = crypto.randomUUID();
                options.body = JSON.stringify({ rentalPeriodDays: 30, pickupLocation: (pickup || "").trim() || null });
            }
            const response = await authFetch(`/books/${bookId}/${action === "rent" ? "rentals" : "reservations"}`, options);
            const data = await response.json();
            if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Request failed.");
            const message = action === "rent"
                ? (data.pickupLocation
                    ? `Rental created. Pick up your book at ${data.pickupLocation}.`
                    : "Rental created. Your book is awaiting pickup.")
                : `Reservation created. ID: ${data.reservationId}`;
            show("message", message);
            if (onSuccess) await onSuccess();
        } catch (error) { show("message", error.message || "Request failed."); }
    }
    function badge(value) {
        const element = document.createElement("span");
        const status = String(value || "unknown");
        element.textContent = status.replaceAll("_", " ");
        const key = status.toLowerCase().replaceAll("_", "-");
        const types = ["available", "ready", "active", "unavailable", "waiting", "overdue", "cancelled", "failed"];
        element.className = `badge${types.includes(key) ? ` badge-${key}` : ""}`;
        return element;
    }
    function createPager(anchor, onChange) {
        let page = 1;
        const controls = document.createElement("div"), count = document.createElement("span"), previous = document.createElement("button"), next = document.createElement("button"), position = document.createElement("span");
        controls.className = "action-row"; previous.type = next.type = "button"; previous.textContent = "Previous"; next.textContent = "Next";
        controls.append(count, previous, position, next); anchor.after(controls);
        previous.addEventListener("click", () => { page--; onChange(); }); next.addEventListener("click", () => { page++; onChange(); });
        return {
            reset() { page = 1; },
            showIndex(index) { if (index >= 0) page = Math.floor(index / 30) + 1; },
            slice(items) {
                const pages = Math.max(1, Math.ceil(items.length / 30)); page = Math.min(Math.max(1, page), pages);
                const start = (page - 1) * 30; count.textContent = items.length ? `Showing ${start + 1}–${Math.min(start + 30, items.length)} of ${items.length}` : "Showing 0 of 0";
                position.textContent = `Page ${page} of ${pages}`; previous.disabled = page === 1; next.disabled = page === pages;
                return items.slice(start, start + 30);
            }
        };
    }
    function confirmDeleteBook(title) {
        return window.confirm(`Delete "${title}"?\n\nThis is only allowed when the book has no historical rental, reservation or review records.`);
    }
    window.BookRent = {
        readyBookIds, bookActions, confirmDeleteBook, createPager, badge,
        token, setToken, go, authFetch, authReady, show, highlight,
        requireLogin, logout, detailLink, bookAction
    };
    document.addEventListener("DOMContentLoaded", () => {
        setupNav();
        document.querySelectorAll(".password-toggle").forEach(button => {
            button.addEventListener("click", () => {
                const field = document.getElementById(button.getAttribute("aria-controls"));
                const show = field.type === "password";
                field.type = show ? "text" : "password";
                button.textContent = show ? "Hide" : "Show";
                button.setAttribute("aria-label", show ? "Hide password" : "Show password");
            });
        });
    });
})();

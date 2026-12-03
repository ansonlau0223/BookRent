(() => {
    const KEY = "bookrent.ai.history";
    const OPEN = "bookrent.ai.open";
    let history = [];
    try { const saved = JSON.parse(sessionStorage.getItem(KEY) || "[]"); if (Array.isArray(saved)) history = saved.slice(-40); } catch { history = []; }
    const save = () => sessionStorage.setItem(KEY, JSON.stringify(history.slice(-40)));
    const allowed = new Set(["/", "/index.html", "/login.html", "/register.html", "/book.html", "/profile.html"]);
    let panel, log, input, toggle;
    function pendingTarget() {
        const target = sessionStorage.getItem("aiTarget");
        if (target && target.trim().toLowerCase().startsWith("admin")) {
            sessionStorage.removeItem("aiTarget"); return;
        }
        if (target && BookRent.highlight(target)) sessionStorage.removeItem("aiTarget");
    }
    function setOpen(open) {
        panel.hidden = !open; toggle.hidden = open; toggle.setAttribute("aria-expanded", String(open));
        document.body.classList.toggle("ai-open", open);
        sessionStorage.setItem(OPEN, open ? "1" : "0");
        if (open) log.scrollTop = log.scrollHeight;
    }
    function addResult(container, book) {
        if (!Number.isInteger(book.id)) return;
        const line = document.createElement("p");
        BookRent.detailLink(book, line);
        line.appendChild(document.createTextNode(` — ${book.author || ""}, available: ${book.availableCopies ?? 0} `));
        for (const action of ["rent", "reserve"]) {
            const button = document.createElement("button"); button.textContent = action === "rent" ? "Rent" : "Reserve";
            button.dataset.aiTarget = `assistant-${action}-book-${book.id}`;
            button.addEventListener("click", () => BookRent.bookAction(book.id, action, document.getElementById("pickup-location")?.value, () => document.dispatchEvent(new Event("bookrent:refresh-catalog"))));
            line.appendChild(button);
        }
        container.appendChild(line);
    }
    function render() {
        log.replaceChildren();
        for (const item of history) {
            const message = document.createElement("div"); message.className = `ai-message ${item.role === "user" ? "user" : "assistant"}`;
            const text = document.createElement("p"); text.textContent = `${item.role === "user" ? "You" : "Assistant"}: ${item.message}`;
            message.appendChild(text);
            if (Array.isArray(item.books)) item.books.forEach(book => addResult(message, book));
            log.appendChild(message);
        }
        log.scrollTop = log.scrollHeight;
    }
    function navigate(page, target) {
        if (target && target.trim().toLowerCase().startsWith("admin")) return;
        let path = page;
        if (!path && target && !BookRent.highlight(target)) {
            if (target === "login") path = "/login.html";
            else if (target === "register") path = "/register.html";
            else if (target === "refresh-books" || target.startsWith("catalog-")) path = "/";
            else if (target.startsWith("profile")) path = "/profile.html";
        }
        if (path) {
            const destination = new URL(path, window.location.origin);
            if (destination.origin !== window.location.origin || !allowed.has(destination.pathname)) return;
            const current = window.location.pathname === "/index.html" ? "/" : window.location.pathname;
            const next = destination.pathname === "/index.html" ? "/" : destination.pathname;
            if (next !== current || destination.search !== window.location.search) {
                if (target) sessionStorage.setItem("aiTarget", target);
                setOpen(true); save(); BookRent.go(destination.pathname + destination.search); return;
            }
        }
        if (target && !BookRent.highlight(target)) {
            sessionStorage.setItem("aiTarget", target);
            if (/^catalog-(?:rent|reserve)-book-\d+$/.test(target) && (window.location.pathname === "/" || window.location.pathname === "/index.html")) document.dispatchEvent(new Event("bookrent:reveal-target"));
        }
    }
    async function send(event) {
        event.preventDefault(); const message = input.value.trim(); if (!message) return;
        input.value = ""; history.push({ role: "user", message }); save(); render();
        const targets = Array.from(document.querySelectorAll("[data-ai-target]"))
            .filter(el => el.getClientRects().length && !el.closest("[hidden]"))
            .map(el => el.dataset.aiTarget)
            .filter(target => !target.toLowerCase().startsWith("admin"));
        try {
            const response = await BookRent.authFetch("/ai/assistant", {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ query: message, pageContext: { currentPage: window.location.pathname, loggedIn: !!BookRent.token(), visibleTargets: targets } })
            });
            if (!response.ok) throw new Error("The assistant could not answer.");
            const data = await response.json();
            history.push({ role: "assistant", message: data.message || "", books: data.books || [] });
            save(); render(); navigate(data.page, data.target);
        } catch { history.push({ role: "assistant", message: "The assistant could not answer." }); save(); render(); }
    }
    function init() {
        toggle = document.createElement("button"); toggle.type = "button"; toggle.textContent = "AI Assistant"; toggle.className = "ai-toggle"; toggle.setAttribute("aria-controls", "ai-panel");
        panel = document.createElement("aside"); panel.id = "ai-panel"; panel.className = "ai-panel"; panel.setAttribute("aria-label", "AI assistant");
        const heading = document.createElement("div"); heading.className = "ai-header";
        const title = document.createElement("h2"); title.textContent = "AI Assistant";
        const close = document.createElement("button"); close.type = "button"; close.textContent = "Close";
        heading.append(title, close);
        log = document.createElement("div"); log.className = "ai-history"; log.setAttribute("aria-live", "polite");
        const form = document.createElement("form");
        const label = document.createElement("label"); label.textContent = "Ask the assistant"; label.htmlFor = "assistant-input";
        input = document.createElement("input"); input.id = "assistant-input"; input.autocomplete = "off"; input.placeholder = "Ask about BookRent";
        const button = document.createElement("button"); button.type = "submit"; button.textContent = "Send"; button.dataset.aiTarget = "ai-send";
        form.append(input, button); panel.append(heading, log, label, form); document.body.append(toggle, panel);
        toggle.addEventListener("click", () => setOpen(true)); close.addEventListener("click", () => setOpen(false)); form.addEventListener("submit", send);
        setOpen(sessionStorage.getItem(OPEN) === "1"); render(); pendingTarget();
        document.addEventListener("bookrent:nav-ready", pendingTarget);
        document.addEventListener("bookrent:page-ready", pendingTarget);
    }
    document.addEventListener("DOMContentLoaded", init);
})();

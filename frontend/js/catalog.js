(() => {
    const list = document.getElementById("books");
    const byId = id => document.getElementById(id);
    const fields = {search: "search", genre: "genre", available: "availability", minYear: "min-year", minRating: "min-rating", sort: "sort"};
    let requestNumber = 0;
    const selectedTags = new Set();
    const pager = BookRent.createPager(list, loadBooks);
    function readUrl() {
        const params = new URLSearchParams(location.search);
        for (const [key, id] of Object.entries(fields)) byId(id).value = params.get(key) || "";
        selectedTags.clear(); for (const tag of params.getAll("tag")) selectedTags.add(tag);
        document.querySelector(`input[name="tag-mode"][value="${params.get("tagMode") === "any" ? "any" : "all"}"]`).checked = true;
        renderTags();
    }
    function filterParams() {
        const params = new URLSearchParams();
        for (const [key, id] of Object.entries(fields)) {
            const value = byId(id).value.trim(); if (value) params.set(key, value);
        }
        for (const tag of selectedTags) params.append("tag", tag);
        if (selectedTags.size && document.querySelector('input[name="tag-mode"]:checked').value === "any") params.set("tagMode", "any");
        return params;
    }
    async function loadBooks() {
        const sequence = ++requestNumber;
        try {
            const query = filterParams().toString();
            const response = await fetch(`/books${query ? `?${query}` : ""}`);
            if (!response.ok) throw new Error("Could not load books.");
            const books = await response.json(), readyBooks = await BookRent.readyBookIds();
            if (sequence !== requestNumber) return;
            const target = sessionStorage.getItem("aiTarget");
            const targetMatch = target && /^catalog-(?:rent|reserve)-book-(\d+)$/.exec(target);
            if (targetMatch) {
                const index = books.findIndex(book => String(book.id) === targetMatch[1]);
                if (index >= 0) pager.showIndex(index);
                else { sessionStorage.removeItem("aiTarget"); BookRent.show("message", "The requested book is not in the current catalog results. Clear filters to find it."); }
            }
            list.replaceChildren(); byId("catalog-count").textContent = `Showing ${books.length} books`;
            if (!books.length) { pager.slice(books); list.textContent = "No books match your filters."; document.dispatchEvent(new Event("bookrent:page-ready")); return; }
            for (const book of pager.slice(books)) {
                const card = document.createElement("article"); card.className = "card book-card";
                const category = document.createElement("p"); category.className = "eyebrow"; category.textContent = book.genre;
                const title = document.createElement("h3"); BookRent.detailLink(book, title);
                const author = document.createElement("p"); author.className = "book-meta"; author.textContent = `By ${book.author} · ${book.publicationYear}`;
                const rating = document.createElement("p"); rating.className = "book-meta"; rating.textContent = book.averageRating == null ? "No ratings yet" : `${book.averageRating} / 5 · ${book.reviewCount} reviews`;
                const availability = BookRent.badge(book.availableCopies > 0 ? "available" : "unavailable");
                availability.textContent = book.availableCopies > 0 ? `${book.availableCopies} available` : "Unavailable";
                const tags = document.createElement("div"); tags.className = "book-tags";
                for (const tag of book.tags || []) {
                    const button = document.createElement("button"); button.type = "button"; button.className = "tag-chip"; button.textContent = tag;
                    button.addEventListener("click", () => { selectedTags.add(tag); renderTags(); applyFilters(); }); tags.appendChild(button);
                }
                const actions = document.createElement("div"); actions.className = "action-row book-actions";
                const detail = document.createElement("a"); detail.className = "button-link button-secondary"; detail.href = `/book.html?id=${encodeURIComponent(book.id)}`; detail.textContent = "View details";
                actions.appendChild(detail);
                const ready = readyBooks === null ? null : readyBooks.has(book.id);
                for (const action of BookRent.bookActions(book.availableCopies, ready)) {
                    const button = document.createElement("button"); button.textContent = action === "rent" ? (ready ? "Rent Reserved Copy" : "Rent") : "Reserve";
                    if (action === "reserve") button.className = "button-secondary";
                    button.dataset.aiTarget = `catalog-${action}-book-${book.id}`;
                    button.addEventListener("click", () => BookRent.bookAction(book.id, action, document.getElementById("pickup-location").value, loadBooks));
                    actions.appendChild(button);
                }
                card.append(category, title, author, rating, availability, tags, actions); list.appendChild(card);
            }
            document.dispatchEvent(new Event("bookrent:page-ready"));
        } catch (error) { BookRent.show("message", error.message || "Could not load books."); }
    }
    async function init() {
        try {
            const response = await fetch("/books");
            if (!response.ok) throw new Error("Could not load filter options.");
            const books = await response.json();
            for (const genre of [...new Set(books.map(book => book.genre).filter(Boolean))].sort()) {
                const option = document.createElement("option"); option.value = genre; option.textContent = genre; byId("genre").appendChild(option);
            }
            for (const tag of [...new Set(books.flatMap(book => book.tags || []))].sort()) {
                const button = document.createElement("button"); button.type = "button"; button.className = "tag-chip"; button.textContent = tag; button.dataset.tag = tag;
                button.addEventListener("click", () => { selectedTags.has(tag) ? selectedTags.delete(tag) : selectedTags.add(tag); renderTags(); applyFilters(); });
                byId("tag-options").appendChild(button);
            }
            readUrl(); await loadBooks();
        } catch (error) { BookRent.show("message", error.message || "Could not load books."); }
    }
    function renderTags() {
        for (const button of byId("tag-options").children) button.setAttribute("aria-pressed", String(selectedTags.has(button.dataset.tag)));
        const summary = byId("selected-tags"); summary.replaceChildren();
        for (const tag of selectedTags) {
            const button = document.createElement("button"); button.type = "button"; button.className = "tag-chip selected"; button.textContent = `${tag} ×`; button.setAttribute("aria-label", `Remove tag ${tag}`);
            button.addEventListener("click", () => { selectedTags.delete(tag); renderTags(); applyFilters(); }); summary.appendChild(button);
        }
        byId("clear-tags").hidden = !selectedTags.size;
        byId("tag-toggle").textContent = selectedTags.size ? `${selectedTags.size} selected ▾` : "Choose tags ▾";
        byId("tag-mode-help").textContent = document.querySelector('input[name="tag-mode"]:checked').value === "any" ? "Book may contain any selected tag." : "Book must contain every selected tag.";
    }
    function setTagPanel(open, restoreFocus = false) {
        byId("tag-panel").hidden = !open;
        byId("tag-toggle").setAttribute("aria-expanded", String(open));
        if (open) byId("tag-search").focus();
        else if (restoreFocus) byId("tag-toggle").focus();
    }
    byId("tag-toggle").addEventListener("click", () => setTagPanel(byId("tag-panel").hidden));
    byId("tag-done").addEventListener("click", () => setTagPanel(false, true));
    document.addEventListener("click", event => {
        if (!byId("tag-panel").contains(event.target) && !byId("tag-toggle").contains(event.target)) setTagPanel(false);
    });
    document.addEventListener("keydown", event => {
        if (event.key === "Escape" && !byId("tag-panel").hidden) { event.preventDefault(); setTagPanel(false, true); }
    });
    byId("tag-search").addEventListener("keydown", event => { if (event.key === "Enter") event.preventDefault(); });
    byId("tag-search").addEventListener("input", event => {
        const query = event.target.value.trim().toLowerCase(); let count = 0;
        for (const button of byId("tag-options").children) { button.hidden = !button.dataset.tag.toLowerCase().includes(query); if (!button.hidden) count++; }
        byId("tag-empty").hidden = count > 0;
    });
    function applyFilters() {
        pager.reset(); const query = filterParams().toString(); history.pushState(null, "", location.pathname + (query ? `?${query}` : "")); loadBooks();
    }
    byId("search-form").addEventListener("submit", event => { event.preventDefault(); applyFilters(); });
    byId("clear-tags").addEventListener("click", () => { selectedTags.clear(); renderTags(); applyFilters(); });
    document.querySelectorAll('input[name="tag-mode"]').forEach(input => input.addEventListener("change", () => { renderTags(); applyFilters(); }));
    byId("clear-catalog").addEventListener("click", () => {
        const pickup = byId("pickup-location").value; byId("search-form").reset(); byId("pickup-location").value = pickup;
        selectedTags.clear(); renderTags(); applyFilters();
    });
    byId("refresh-books-button").addEventListener("click", loadBooks);
    document.addEventListener("bookrent:refresh-catalog", loadBooks);
    document.addEventListener("bookrent:reveal-target", loadBooks);
    window.addEventListener("popstate", () => { pager.reset(); readUrl(); loadBooks(); });
    init();
})();

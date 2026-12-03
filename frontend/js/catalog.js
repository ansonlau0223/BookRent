(() => {
    const list = document.getElementById("books");
    const byId = id => document.getElementById(id);
    const fields = {search: "search", genre: "genre", available: "availability", minYear: "min-year", minRating: "min-rating", sort: "sort"};
    let requestNumber = 0;
    const pager = BookRent.createPager(list, loadBooks);
    function readUrl() {
        const params = new URLSearchParams(location.search);
        for (const [key, id] of Object.entries(fields)) byId(id).value = params.get(key) || "";
        const selected = params.getAll("tag");
        for (const option of byId("tags").options) option.selected = selected.includes(option.value);
    }
    function filterParams() {
        const params = new URLSearchParams();
        for (const [key, id] of Object.entries(fields)) {
            const value = byId(id).value.trim(); if (value) params.set(key, value);
        }
        for (const option of byId("tags").selectedOptions) params.append("tag", option.value);
        return params;
    }
    async function loadBooks() {
        const sequence = ++requestNumber;
        try {
            const query = filterParams().toString();
            const response = await fetch(`/books${query ? `?${query}` : ""}`);
            if (!response.ok) throw new Error("Could not load books.");
            const books = await response.json();
            if (sequence !== requestNumber) return;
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
                for (const tag of book.tags || []) tags.appendChild(BookRent.badge(tag));
                const actions = document.createElement("div"); actions.className = "action-row book-actions";
                const detail = document.createElement("a"); detail.className = "button-link button-secondary"; detail.href = `/book.html?id=${encodeURIComponent(book.id)}`; detail.textContent = "View details";
                actions.appendChild(detail);
                for (const action of ["rent", "reserve"]) {
                    const button = document.createElement("button"); button.textContent = action === "rent" ? "Rent" : "Reserve";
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
                const option = document.createElement("option"); option.value = tag; option.textContent = tag; byId("tags").appendChild(option);
            }
            readUrl(); await loadBooks();
        } catch (error) { BookRent.show("message", error.message || "Could not load books."); }
    }
    byId("search-form").addEventListener("submit", event => {
        event.preventDefault(); pager.reset(); const query = filterParams().toString();
        history.pushState(null, "", location.pathname + (query ? `?${query}` : "")); loadBooks();
    });
    byId("clear-catalog").addEventListener("click", () => {
        pager.reset(); const pickup = byId("pickup-location").value; byId("search-form").reset(); byId("pickup-location").value = pickup;
        history.pushState(null, "", location.pathname); loadBooks();
    });
    byId("refresh-books-button").addEventListener("click", loadBooks);
    document.addEventListener("bookrent:refresh-catalog", loadBooks);
    window.addEventListener("popstate", () => { pager.reset(); readUrl(); loadBooks(); });
    init();
})();

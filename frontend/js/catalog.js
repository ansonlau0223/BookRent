(() => {
    const list = document.getElementById("books");
    async function loadBooks() {
        try {
            const query = document.getElementById("search").value.trim();
            const response = await fetch(`/books${query ? `?search=${encodeURIComponent(query)}` : ""}`);
            if (!response.ok) throw new Error("Could not load books.");
            const books = await response.json(); list.replaceChildren();
            if (!books.length) { list.textContent = "No books found."; return; }
            for (const book of books) {
                const card = document.createElement("article"); card.className = "card";
                const title = document.createElement("h3"); BookRent.detailLink(book, title);
                const details = document.createElement("p"); details.textContent = `${book.author} | ${book.genre} | Available: ${book.availableCopies}`;
                card.append(title, details);
                for (const action of ["rent", "reserve"]) {
                    const button = document.createElement("button"); button.textContent = action === "rent" ? "Rent" : "Reserve";
                    button.dataset.aiTarget = `catalog-${action}-book-${book.id}`;
                    button.addEventListener("click", () => BookRent.bookAction(book.id, action, document.getElementById("pickup-location").value, loadBooks));
                    card.append(button, document.createTextNode(" "));
                }
                list.appendChild(card);
            }
            document.dispatchEvent(new Event("bookrent:page-ready"));
        } catch (error) { BookRent.show("message", error.message || "Could not load books."); }
    }
    document.getElementById("search-form").addEventListener("submit", event => { event.preventDefault(); loadBooks(); });
    document.getElementById("refresh-books-button").addEventListener("click", loadBooks);
    document.addEventListener("bookrent:refresh-catalog", loadBooks);
    loadBooks();
})();

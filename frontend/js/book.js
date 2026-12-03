(() => {
    const value = new URLSearchParams(window.location.search).get("id");
    const id = value && /^\d+$/.test(value) ? Number(value) : null;
    const details = document.getElementById("book-details"), reviews = document.getElementById("reviews");
    async function load() {
        if (!Number.isSafeInteger(id) || id < 1) { details.textContent = "Invalid book ID."; return; }
        try {
            const [bookResponse, reviewResponse] = await Promise.all([fetch(`/books/${id}`), fetch(`/books/${id}/reviews`)]);
            if (!bookResponse.ok || !reviewResponse.ok) throw new Error("Book not found or could not be loaded.");
            const book = await bookResponse.json(), reviewData = await reviewResponse.json(), readyBooks = await BookRent.readyBookIds();
            const ready = readyBooks === null ? null : readyBooks.has(book.id);
            details.replaceChildren();
            const category = document.createElement("p"); category.className = "eyebrow"; category.textContent = book.genre;
            const label = document.createElement("p"); label.className = "eyebrow"; label.textContent = "Book Information";
            const title = document.createElement("h1"); title.textContent = book.title;
            const author = document.createElement("p"); author.className = "lede"; author.textContent = `By ${book.author} · ${book.publicationYear}`;
            const info = document.createElement("div"); info.className = "book-info";
            const available = BookRent.badge(book.availableCopies > 0 ? "available" : "unavailable"); available.textContent = book.availableCopies > 0 ? `${book.availableCopies} available` : "Unavailable";
            const rating = document.createElement("span"); rating.className = "book-meta"; rating.textContent = `Rating: ${reviewData.averageRating ?? "No ratings"} (${reviewData.reviewCount} reviews)`;
            info.append(available, rating);
            const description = document.createElement("p"); description.className = "book-description"; description.textContent = book.description;
            const tags = document.createElement("div"); tags.className = "book-tags"; for (const tag of book.tags) { const link = document.createElement("a"); link.className = "tag-chip"; link.textContent = tag; link.href = `/?tag=${encodeURIComponent(tag)}`; tags.appendChild(link); }
            const actions = document.createElement("div"); actions.className = "book-actions-panel";
            const heading = document.createElement("h2"); heading.textContent = "Rent or reserve";
            const pickupLabel = document.createElement("label"); pickupLabel.htmlFor = "pickup-location"; pickupLabel.textContent = "Pickup location (optional)";
            const pickup = document.createElement("input"); pickup.id = "pickup-location"; pickup.maxLength = 200; pickup.placeholder = "e.g. Front Desk";
            const buttons = document.createElement("div"); buttons.className = "action-row book-actions";
            for (const action of BookRent.bookActions(book.availableCopies, ready)) {
                const button = document.createElement("button"); button.textContent = action === "rent" ? (ready ? "Rent Reserved Copy" : "Rent") : "Reserve";
                if (action === "reserve") button.className = "button-secondary";
                button.dataset.aiTarget = `catalog-${action}-book-${id}`;
                button.addEventListener("click", () => BookRent.bookAction(id, action, pickup.value, load)); buttons.appendChild(button);
            }
            actions.append(heading, pickupLabel, pickup, buttons); details.append(label, category, title, author, info, description, tags, actions);
            reviews.replaceChildren();
            if (!reviewData.reviews.length) reviews.textContent = "No reviews yet.";
            for (const review of reviewData.reviews) { const p = document.createElement("p"); p.className = "record"; p.textContent = `User ${review.userId}: ${review.rating}/5 — ${review.comment || ""}`; reviews.appendChild(p); }
            document.dispatchEvent(new Event("bookrent:page-ready"));
        } catch (error) { details.textContent = error.message || "Could not load book."; }
    }
    BookRent.authReady.then(user => {
        document.getElementById("review-form").hidden = !user;
        document.getElementById("review-login").hidden = !!user;
    });
    document.getElementById("review-form").addEventListener("submit", async event => {
        event.preventDefault(); if (!id || !BookRent.requireLogin("Please log in to write a review.")) return;
        try {
            const response = await BookRent.authFetch(`/books/${id}/reviews`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rating: Number(document.getElementById("rating").value), comment: document.getElementById("comment").value.trim() || null }) });
            const data = await response.json(); if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Could not submit review.");
            BookRent.show("message", "Review submitted."); event.target.reset(); await load();
        } catch (error) { BookRent.show("message", error.message || "Could not submit review."); }
    });
    load();
})();

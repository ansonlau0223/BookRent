(() => {
    const value = new URLSearchParams(window.location.search).get("id");
    const id = value && /^\d+$/.test(value) ? Number(value) : null;
    const details = document.getElementById("book-details"), reviews = document.getElementById("reviews");
    async function load() {
        if (!Number.isSafeInteger(id) || id < 1) { details.textContent = "Invalid book ID."; return; }
        try {
            const [bookResponse, reviewResponse] = await Promise.all([fetch(`/books/${id}`), fetch(`/books/${id}/reviews`)]);
            if (!bookResponse.ok || !reviewResponse.ok) throw new Error("Book not found or could not be loaded.");
            const book = await bookResponse.json(), reviewData = await reviewResponse.json();
            details.replaceChildren();
            const title = document.createElement("h1"); title.textContent = book.title; details.appendChild(title);
            for (const text of [`Author: ${book.author}`, `Genre: ${book.genre}`, `Year: ${book.publicationYear}`, book.description, `Tags: ${book.tags.join(", ") || "-"}`, `Rating: ${reviewData.averageRating ?? "No ratings"} (${reviewData.reviewCount} reviews)`, `Available copies: ${book.availableCopies}`]) {
                const p = document.createElement("p"); p.textContent = text; details.appendChild(p);
            }
            const label = document.createElement("label"); label.htmlFor = "pickup-location"; label.textContent = "Pickup location (optional)";
            const pickup = document.createElement("input"); pickup.id = "pickup-location"; pickup.maxLength = 200; details.append(label, pickup);
            for (const action of ["rent", "reserve"]) {
                const button = document.createElement("button"); button.textContent = action === "rent" ? "Rent" : "Reserve";
                button.dataset.aiTarget = `catalog-${action}-book-${id}`;
                button.addEventListener("click", () => BookRent.bookAction(id, action, pickup.value, load)); details.append(button, document.createTextNode(" "));
            }
            reviews.replaceChildren();
            if (!reviewData.reviews.length) reviews.textContent = "No reviews yet.";
            for (const review of reviewData.reviews) { const p = document.createElement("p"); p.textContent = `User ${review.userId}: ${review.rating}/5 — ${review.comment || ""}`; reviews.appendChild(p); }
            document.dispatchEvent(new Event("bookrent:page-ready"));
        } catch (error) { details.textContent = error.message || "Could not load book."; }
    }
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

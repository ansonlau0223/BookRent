(async () => {
    if (!BookRent.requireLogin("Please log in to open the admin page.")) return;
    const byId = id => document.getElementById(id), message = byId("message");
    const rawId = new URLSearchParams(location.search).get("bookId");
    if (!rawId || !/^\d+$/.test(rawId) || !Number.isSafeInteger(Number(rawId)) || Number(rawId) < 1) {
        message.textContent = "Invalid book ID."; return;
    }
    const bookId = Number(rawId), pageSize = 30;
    let book, page = 1;
    async function request(path, options = {}) {
        const response = await BookRent.authFetch(path, options);
        if (response.status === 401 || response.status === 403) { BookRent.go("/"); throw new Error("Admin access required."); }
        if (!response.ok) {
            let detail = "Request failed.";
            try { const body = await response.json(); if (typeof body.detail === "string") detail = body.detail; } catch (_) { /* Keep fallback. */ }
            throw new Error(detail);
        }
        return response.json();
    }
    function render() {
        byId("book-title").textContent = book.title;
        byId("book-id").textContent = `Book ID: ${book.id}`;
        byId("copy-summary").textContent = `Total active copies: ${book.totalCopies} · Available: ${book.availableCopies} · Rented: ${book.rentedCopies} · Reserved: ${book.reservedCopies}`;
        const query = byId("copy-search").value.trim().toLowerCase(), status = byId("copy-status").value, showRetired = byId("show-retired").checked;
        const copies = book.copies.filter(copy => (showRetired || copy.status !== "retired") && (!status || copy.status === status) && copy.bookCopyId.toLowerCase().includes(query));
        const sort = byId("copy-sort").value;
        copies.sort((a, b) => sort === "status" ? a.status.localeCompare(b.status) || a.bookCopyId.localeCompare(b.bookCopyId) : (sort === "id-desc" ? b.bookCopyId.localeCompare(a.bookCopyId) : a.bookCopyId.localeCompare(b.bookCopyId)));
        const pages = Math.max(1, Math.ceil(copies.length / pageSize)); page = Math.min(page, pages);
        const start = (page - 1) * pageSize, body = byId("copies"); body.replaceChildren();
        for (const copy of copies.slice(start, start + pageSize)) {
            const row = document.createElement("tr"), id = document.createElement("td"), state = document.createElement("td"), action = document.createElement("td");
            id.textContent = copy.bookCopyId; state.textContent = copy.status;
            if (copy.status === "available") {
                const button = document.createElement("button"); button.type = "button"; button.className = "button-danger"; button.textContent = "Retire";
                button.addEventListener("click", () => perform(`/admin/book-copies/${encodeURIComponent(copy.bookCopyId)}`, "DELETE", "Copy retired.", button)); action.appendChild(button);
            }
            row.append(id, state, action); body.appendChild(row);
        }
        byId("copy-count").textContent = copies.length ? `Showing ${start + 1}–${Math.min(start + pageSize, copies.length)} of ${copies.length}` : "Showing 0 of 0";
        byId("empty-copies").textContent = copies.length ? "" : "No matching records.";
        byId("copy-page").textContent = `Page ${page} of ${pages}`;
        byId("copy-previous").disabled = page <= 1; byId("copy-next").disabled = page >= pages;
    }
    async function load() {
        const books = await request("/admin/books?includeRetired=true");
        book = books.find(item => item.id === bookId); if (!book) throw new Error("Book not found.");
        render();
    }
    async function perform(path, method, success, button) {
        button.disabled = true;
        try { await request(path, {method}); await load(); message.textContent = success; }
        catch (error) { message.textContent = `Error: ${error.message}`; }
        finally { button.disabled = false; }
    }
    for (const id of ["copy-search", "copy-status", "copy-sort", "show-retired"]) byId(id).addEventListener("input", () => { page = 1; render(); });
    byId("copy-previous").addEventListener("click", () => { page--; render(); });
    byId("copy-next").addEventListener("click", () => { page++; render(); });
    byId("add-copy").addEventListener("click", event => perform(`/admin/books/${bookId}/copies`, "POST", "Copy added.", event.currentTarget));
    try {
        const user = await BookRent.authReady;
        if (!user || user.role !== "admin") { BookRent.go("/"); return; }
        await load(); byId("copy-controls").hidden = false; message.textContent = "";
    } catch (error) { message.textContent = `Error: ${error.message}`; }
})();

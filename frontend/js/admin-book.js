(async () => {
    if (!BookRent.requireLogin("Please log in to open the admin page.")) return;
    const message = document.getElementById("message"), form = document.getElementById("book-form"), tags = document.getElementById("tag-list");
    const rawId = new URLSearchParams(location.search).get("id");
    if (rawId !== null && (!/^\d+$/.test(rawId) || !Number.isSafeInteger(Number(rawId)) || Number(rawId) < 1)) { message.textContent = "Invalid book ID."; return; }
    const id = rawId === null ? null : Number(rawId);
    async function request(path, options = {}) {
        const response = await BookRent.authFetch(path, options);
        if (response.status === 401 || response.status === 403) { BookRent.go("/"); throw new Error("Admin access required."); }
        if (!response.ok) { const body = await response.json(); throw new Error(typeof body.detail === "string" ? body.detail : "Request failed."); }
        return response.json();
    }
    function addTag(name, selected = false) {
        const normalized = name.trim().toLowerCase(); if (!normalized) return;
        const found = Array.from(tags.querySelectorAll("input")).find(input => input.value.trim().toLowerCase() === normalized);
        if (found) { if (selected) found.checked = true; return; }
        const label = document.createElement("label"), box = document.createElement("input");
        box.type = "checkbox"; box.name = "tag"; box.value = name.trim(); box.checked = selected;
        label.append(box, document.createTextNode(` ${name.trim()}`)); tags.appendChild(label);
    }
    document.getElementById("add-tag").addEventListener("click", () => {
        const input = document.getElementById("new-tag"); addTag(input.value, true); input.value = "";
    });
    document.getElementById("delete-book").addEventListener("click", async () => {
        if (!BookRent.confirmDeleteBook(form.elements.title.value)) return;
        try {
            await request(`/admin/books/${id}`, { method: "DELETE" });
            sessionStorage.setItem("adminMessage", "Book deleted."); BookRent.go("/admin.html");
        } catch (error) { message.textContent = `Error: ${error.message}`; }
    });
    form.addEventListener("submit", async event => {
        event.preventDefault();
        const values = new FormData(form);
        const body = { title: values.get("title"), author: values.get("author"), genre: values.get("genre"), publicationYear: Number(values.get("publicationYear")), description: values.get("description"), tags: values.getAll("tag") };
        try {
            await request(id === null ? "/admin/books" : `/admin/books/${id}`, { method: id === null ? "POST" : "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
            sessionStorage.setItem("adminMessage", "Book saved."); BookRent.go("/admin.html");
        } catch (error) { message.textContent = `Error: ${error.message}`; }
    });
    try {
        const user = await BookRent.authReady; if (!user || user.role !== "admin") { BookRent.go("/"); return; }
        const [existingTags, books] = await Promise.all([request("/admin/tags"), id === null ? Promise.resolve([]) : request("/admin/books")]);
        for (const tag of existingTags) addTag(tag);
        if (id !== null) {
            const book = books.find(item => item.id === id); if (!book) throw new Error("Book not found.");
            for (const key of ["title", "author", "genre", "publicationYear", "description"]) form.elements[key].value = book[key];
            for (const tag of book.tags) addTag(tag, true);
            document.getElementById("editor-title").textContent = "Edit Book";
            document.getElementById("delete-book").hidden = false;
        }
        document.getElementById("editor").hidden = false; message.textContent = "";
    } catch (error) { message.textContent = `Error: ${error.message}`; }
})();

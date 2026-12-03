(async () => {
    if (!BookRent.requireLogin("Please log in to open the admin page.")) return;
    const byId = id => document.getElementById(id), message = byId("message"), body = byId("tags");
    let tags = [];
    const pager = BookRent.createPager(body.closest(".table-wrap"), render);
    async function request(path, options = {}) {
        const response = await BookRent.authFetch(path, options);
        if (response.status === 401 || response.status === 403) { BookRent.go("/"); throw new Error("Admin access required."); }
        if (!response.ok) { let detail = "Request failed."; try { const data = await response.json(); if (typeof data.detail === "string") detail = data.detail; } catch (_) {} throw new Error(detail); }
        return response.json();
    }
    function render() {
        const query = byId("tag-search").value.trim().toLowerCase();
        const visible = tags.filter(tag => tag.name.toLowerCase().includes(query)).sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: "base" }));
        body.replaceChildren();
        for (const tag of pager.slice(visible)) {
            const row = document.createElement("tr"), name = document.createElement("td"), count = document.createElement("td"), action = document.createElement("td"), button = document.createElement("button");
            name.textContent = tag.name; count.textContent = tag.bookCount; button.type = "button"; button.className = "button-danger"; button.textContent = "Delete Tag";
            button.addEventListener("click", async () => {
                if (!window.confirm(`Delete tag "${tag.name}"?\n\nThis tag is used by ${tag.bookCount} books. Deleting it will remove the tag from those books.`)) return;
                button.disabled = true;
                try { await request(`/admin/tags/${tag.id}`, {method: "DELETE"}); await load(); message.textContent = "Tag deleted."; }
                catch (error) { message.textContent = `Error: ${error.message}`; }
                finally { button.disabled = false; }
            });
            action.appendChild(button); row.append(name, count, action); body.appendChild(row);
        }
        byId("empty-tags").textContent = visible.length ? "" : "No matching tags.";
    }
    async function load() { tags = await request("/admin/tag-details"); render(); }
    byId("tag-search").addEventListener("input", () => { pager.reset(); render(); });
    try { const user = await BookRent.authReady; if (!user || user.role !== "admin") { BookRent.go("/"); return; } await load(); byId("tag-controls").hidden = false; message.textContent = ""; }
    catch (error) { message.textContent = `Error: ${error.message}`; }
})();

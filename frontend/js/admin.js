(() => {

        const message = document.getElementById("message");
        let bookNames = new Map(), userEmails = new Map();

        async function request(path, options = {}) {
            const response = await BookRent.authFetch(path, options);
            if (response.status === 401 || response.status === 403) {
                window.location.href = "/";
                throw new Error("Admin access required.");
            }
            if (!response.ok) {
                let detail = `Request failed (${response.status}).`;
                try {
                    const body = await response.json();
                    if (typeof body.detail === "string") detail = body.detail;
                } catch (error) { /* Keep the status message. */ }
                throw new Error(detail);
            }
            return response.json();
        }

        function makeTable(container, headings) {
            container.replaceChildren();
            const table = document.createElement("table"), head = document.createElement("thead"), header = document.createElement("tr");
            for (const heading of headings) { const cell = document.createElement("th"); cell.scope = "col"; cell.textContent = heading; header.appendChild(cell); }
            head.appendChild(header); table.append(head, document.createElement("tbody")); container.appendChild(table);
            return table.tBodies[0];
        }
        function addRow(body, values, data) {
            const row = document.createElement("tr");
            for (const value of values) { const cell = document.createElement("td"); cell.textContent = value ?? "-"; row.appendChild(cell); }
            Object.assign(row.dataset, data); body.appendChild(row); return row;
        }

        function addButton(line, label, action) {
            const button = document.createElement("button");
            button.textContent = label;
            if (["Admin Cancel", "Cancel", "Retire Copy", "Delete Book"].includes(label)) button.className = "button-danger";
            else if (["Edit Book", "Add Copy", "Retry"].includes(label)) button.className = "button-secondary";
            button.addEventListener("click", async () => {
                button.disabled = true;
                try { await action(); }
                finally { button.disabled = false; }
            });
            line.appendChild(document.createTextNode(" "));
            line.appendChild(button);
        }

        const controls = {
            catalog: ["filter-catalog", "catalog-availability", "catalog-genre", "catalog-tag"],
            rentals: ["filter-rentals", "rentals-from", "rentals-to", "rentals-pickup"],
            overdue: ["filter-overdue", "overdue-from", "overdue-to"],
            reservations: ["filter-reservations", "reservations-status"],
            users: ["filter-users", "users-role"],
            "failed-emails": ["filter-failed-emails", "emails-subject", "emails-retry"]
        };
        const pagers = Object.fromEntries(Object.keys(controls).map(id => [id, BookRent.createPager(document.getElementById(id), () => filterList(id))]));
        const value = id => document.getElementById(id).value.trim().toLowerCase();
        function filterList(id) {
            const query = value(`filter-${id}`), rows = [...document.querySelectorAll(`#${id} tbody tr`)];
            const matches = [];
            for (const row of rows) {
                const d = row.dataset;
                let match = d.search.includes(query);
                if (id === "catalog") match = match && (!value("catalog-availability") || d.availability.split(" ").includes(value("catalog-availability"))) && (!value("catalog-genre") || d.genre === value("catalog-genre")) && (!value("catalog-tag") || JSON.parse(d.tags).includes(value("catalog-tag")));
                if (id === "rentals" || id === "overdue") match = match && (!value(`${id}-from`) || d.due >= value(`${id}-from`)) && (!value(`${id}-to`) || d.due <= value(`${id}-to`));
                if (id === "rentals") match = match && (!value("rentals-pickup") || d.pickup === value("rentals-pickup"));
                if (id === "reservations") match = match && (!value("reservations-status") || d.status === value("reservations-status"));
                if (id === "users") match = match && (!value("users-role") || d.role === value("users-role"));
                if (id === "failed-emails") match = d.recipient.includes(query) && d.subject.includes(value("emails-subject")) && (!value("emails-retry") || d.retry === value("emails-retry"));
                row.hidden = true; if (match) matches.push(row);
            }
            const sort = value(`${id}-sort`);
            const keys = {"id-asc": ["id", 1], "id-desc": ["id", -1], "title-asc": ["title", 1], "title-desc": ["title", -1], author: ["author", 1], "year-desc": ["year", -1], "year-asc": ["year", 1], "copies-desc": ["copies", -1], "available-desc": ["available", -1], user: ["user", 1], book: ["book", 1], "start-desc": ["start", -1], "start-asc": ["start", 1], "due-asc": ["due", 1], "due-desc": ["due", -1], copy: ["copy", 1], status: ["status", 1], "email-asc": ["email", 1], "email-desc": ["email", -1], role: ["role", 1], "rentals-desc": ["rentals", -1], "rentals-asc": ["rentals", 1], "reservations-desc": ["reservations", -1], "reservations-asc": ["reservations", 1], "created-desc": ["created", -1], "created-asc": ["created", 1], recipient: ["recipient", 1], subject: ["subject", 1], "retry-desc": ["retry", -1], "retry-asc": ["retry", 1]};
            const [key, direction] = keys[sort] || ["id", 1], numeric = ["id", "year", "copies", "available", "rentals", "reservations", "retry"].includes(key);
            matches.sort((a, b) => key === "created" && (!a.dataset.created || !b.dataset.created) ? (a.dataset.created ? -1 : b.dataset.created ? 1 : 0) : direction * (numeric ? Number(a.dataset[key] || 0) - Number(b.dataset[key] || 0) : (a.dataset[key] || "").localeCompare(b.dataset[key] || "", undefined, {sensitivity: "base"})));
            const body = document.querySelector(`#${id} tbody`); for (const row of matches) body.appendChild(row);
            for (const row of pagers[id].slice(matches)) row.hidden = false;
            document.getElementById(`count-${id}`).textContent = `Matching ${matches.length} of ${rows.length}`;
            let empty = document.getElementById(`empty-${id}`);
            if (!empty) { empty = document.createElement("p"); empty.id = `empty-${id}`; document.getElementById(id).appendChild(empty); }
            empty.textContent = matches.length ? "" : "No matching records.";
        }
        for (const [id, inputs] of Object.entries(controls)) {
            for (const input of [...inputs, `${id}-sort`]) document.getElementById(input).addEventListener("input", () => { pagers[id].reset(); filterList(id); });
            document.querySelector(`[data-clear="${id}"]`).addEventListener("click", () => {
                for (const input of inputs) document.getElementById(input).value = "";
                document.getElementById(`${id}-sort`).selectedIndex = 0;
                pagers[id].reset(); filterList(id);
            });
        }
        function setOptions(id, values) {
            const select = document.getElementById(id), previous = select.value;
            select.replaceChildren(new Option("All", ""));
            for (const item of [...new Set(values.filter(Boolean))].sort()) select.add(new Option(item, item.toLowerCase()));
            select.value = previous;
        }

        async function loadDashboard() {
            const data = await request("/admin/dashboard");
            const container = document.getElementById("dashboard");
            container.replaceChildren();
            for (const [label, value] of [
                ["Total books", data.totalBooks], ["Total users", data.totalUsers],
                ["Active rentals", data.activeRentals], ["Overdue rentals", data.overdueRentals],
                ["Waiting reservations", data.waitingReservations], ["Failed emails", data.failedEmails]
            ]) {
                const stat = document.createElement("div"); stat.className = "dashboard-stat";
                const number = document.createElement("strong"); number.textContent = value;
                const title = document.createElement("span"); title.className = "book-meta"; title.textContent = label;
                stat.append(number, title); container.appendChild(stat);
            }
        }

        async function loadCatalog() {
            const books = await request("/admin/books"), container = document.getElementById("catalog");
            setOptions("catalog-genre", books.map(book => book.genre));
            setOptions("catalog-tag", books.flatMap(book => book.tags));
            const body = makeTable(container, ["ID", "Title", "Author", "Genre", "Copies", "Actions"]);
            for (const book of books) {
                const search = `${book.id} ${book.title} ${book.author} ${book.genre} ${book.tags.join(" ")} ${book.copies.map(copy => `${copy.bookCopyId} ${copy.status}`).join(" ")}`.toLowerCase();
                const row = addRow(body, [book.id, book.title, book.author, book.genre, `${book.totalCopies} total; ${book.availableCopies} available; ${book.rentedCopies} rented; ${book.reservedCopies} reserved`, ""], {
                    search, id: book.id, title: book.title, author: book.author, year: book.publicationYear, copies: book.totalCopies, available: book.availableCopies, genre: book.genre.toLowerCase(), tags: JSON.stringify(book.tags.map(tag => tag.toLowerCase())),
                    availability: ["available", "rented", "reserved"].filter(status => book[`${status}Copies`] > 0).join(" ")
                });
                const actions = row.lastElementChild;
                addButton(actions, "Edit Book", () => BookRent.go(`/admin-book.html?id=${book.id}`));
                addButton(actions, "Manage Copies", () => BookRent.go(`/admin-copies.html?bookId=${book.id}`));
                addButton(actions, "Delete Book", () => {
                    if (BookRent.confirmDeleteBook(book.title)) return performAction(`/admin/books/${book.id}`, "Book deleted.", async () => Promise.all([loadCatalog(), loadDashboard()]), "DELETE");
                });
            }
            filterList("catalog");
        }

        async function loadRentals(path, containerId) {
            const rentals = await request(path), body = makeTable(document.getElementById(containerId), ["ID", "User", "Book", "Copy", "Rental status", "Pickup status", "Start", "Due", "Pickup location", "Actions"]);
            for (const rental of rentals) {
                const user = `${rental.userId} ${userEmails.get(rental.userId) || ""}`, book = `${rental.bookId} ${bookNames.get(rental.bookId) || ""}`;
                const row = addRow(body, [rental.id, user, book, rental.bookCopyId, rental.status.replaceAll("_", " "), rental.pickupStatus === "picked_up" ? "Picked up" : "Awaiting pickup", rental.startDate, rental.dueDate, rental.pickupLocation || "-", ""], {
                    id: rental.id, user, book, pickup: rental.pickupStatus, start: rental.startDate || "", copy: rental.bookCopyId, search: `${rental.id} ${user} ${book} ${rental.bookCopyId} ${rental.pickupStatus} ${rental.pickupStatus.replaceAll("_", " ")} ${rental.status} ${rental.dueDate} ${rental.pickupLocation || ""}`.toLowerCase(), due: (rental.dueDate || "").slice(0, 10)
                });
                if (rental.pickupStatus === "awaiting_pickup") addButton(row.lastElementChild, "Confirm Pickup", () => performAction(`/admin/rentals/${rental.id}/pickup`, "Pickup confirmed.", refreshRentals));
                if (rental.pickupStatus === "picked_up") addButton(row.lastElementChild, "Confirm Return", () => performAction(`/admin/rentals/${rental.id}/return`, "Rental returned.", refreshRentals));
                addButton(row.lastElementChild, "Admin Cancel", () => performAction(`/admin/rentals/${rental.id}/cancel`, "Rental cancelled.", refreshRentals));
            }
            filterList(containerId);
        }

        async function refreshRentals() {
            await Promise.all([loadDashboard(), loadRentals("/admin/rentals/active", "rentals"), loadRentals("/admin/rentals/overdue", "overdue"), loadReservations(), loadUsers()]);
        }

        async function loadReservations() {
            const reservations = await request("/admin/reservations"), body = makeTable(document.getElementById("reservations"), ["ID", "User", "Book", "Status", "Copy", "Actions"]);
            for (const reservation of reservations) {
                const user = `${reservation.userId} ${userEmails.get(reservation.userId) || ""}`, book = `${reservation.bookId} ${bookNames.get(reservation.bookId) || ""}`;
                const copy = reservation.bookCopyId || "-";
                const row = addRow(body, [reservation.id, user, book, reservation.status, copy, ""], { id: reservation.id, created: reservation.createdAt || "", user, book, search: `${reservation.id} ${user} ${book} ${reservation.status} ${copy}`.toLowerCase(), status: reservation.status });
                if (["waiting", "ready"].includes(reservation.status)) addButton(row.lastElementChild, "Cancel", () => performAction(`/admin/reservations/${reservation.id}/cancel`, "Reservation cancelled.", async () => Promise.all([loadDashboard(), loadReservations(), loadUsers()])));
            }
            filterList("reservations");
        }

        async function loadUsers() {
            const users = await request("/admin/users"), body = makeTable(document.getElementById("users"), ["ID", "Email", "Role", "Active rentals", "Active reservations"]);
            for (const user of users) addRow(body, [user.id, user.email, user.role, user.activeRentals, user.activeReservations], { id: user.id, email: user.email, rentals: user.activeRentals, reservations: user.activeReservations, search: `${user.id} ${user.email} ${user.role}`.toLowerCase(), role: user.role });
            filterList("users");
        }

        function formatDateTime(value) {
            if (!value) return "-";
            const date = new Date(value);
            if (Number.isNaN(date.getTime())) return value;
            return date.toLocaleString(undefined, { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
        }

        async function loadFailedEmails() {
            const jobs = await request("/admin/failed-emails"), body = makeTable(document.getElementById("failed-emails"), ["ID", "Recipient", "Subject", "Retry count", "Created", "Next attempt", "Actions"]);
            for (const job of jobs) {
                const row = addRow(body, [job.id, job.recipient, job.subject, job.retryCount, formatDateTime(job.createdAt), formatDateTime(job.nextAttemptAt), ""], { id: job.id, created: job.createdAt || "", search: "", recipient: job.recipient.toLowerCase(), subject: job.subject.toLowerCase(), retry: String(job.retryCount) });
                addButton(row.lastElementChild, "Retry", () => performAction(`/admin/failed-emails/${job.id}/retry`, "Email retry completed.", async () => Promise.all([loadDashboard(), loadFailedEmails()])));
                addButton(row.lastElementChild, "Mark as Manually Sent", () => performAction(`/admin/failed-emails/${job.id}/mark-manually-sent`, "Email marked as manually sent.", async () => Promise.all([loadDashboard(), loadFailedEmails()])));
            }
            filterList("failed-emails");
        }

        async function performAction(path, success, refresh, method = "POST") {
            try {
                await request(path, { method });
                try {
                    await refresh();
                    message.textContent = success;
                } catch (error) {
                    message.textContent = `${success} Refresh failed: ${error.message}`;
                }
            } catch (error) {
                message.textContent = `Error: ${error.message}`;
                try { await refresh(); } catch (refreshError) { /* Keep the action error. */ }
            }
        }

        async function start() {
            if (!BookRent.requireLogin("Please log in to open the admin page.")) return;
            try {
                const profile = await BookRent.authReady;
                if (!profile) { BookRent.go("/"); return; }
                if (profile.role !== "admin") { window.location.href = "/"; return; }
                document.getElementById("admin-controls").hidden = false;
                message.textContent = sessionStorage.getItem("adminMessage") || "";
                sessionStorage.removeItem("adminMessage");
                document.dispatchEvent(new Event("bookrent:page-ready"));
                const [books, users] = await Promise.all([request("/admin/books"), request("/admin/users")]);
                bookNames = new Map(books.map(book => [book.id, book.title]));
                userEmails = new Map(users.map(user => [user.id, user.email]));
                await Promise.all([refreshRentals(), loadUsers(), loadFailedEmails(), loadCatalog()]);
            } catch (error) {
                message.textContent = `Error: ${error.message}`;
            }
        }
        start();
    
})();

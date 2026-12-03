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

        function addLine(container, text) {
            const line = document.createElement("p");
            line.textContent = text;
            line.dataset.search = text.toLowerCase();
            container.appendChild(line);
            return line;
        }

        function addButton(line, label, action) {
            const button = document.createElement("button");
            button.textContent = label;
            if (["Admin Cancel", "Cancel", "Retire Copy"].includes(label)) button.className = "button-danger";
            else if (["Edit Book", "Add Copy", "Retry"].includes(label)) button.className = "button-secondary";
            button.addEventListener("click", async () => {
                button.disabled = true;
                try { await action(); }
                finally { button.disabled = false; }
            });
            line.appendChild(document.createTextNode(" "));
            line.appendChild(button);
        }

        function filterList(id) {
            const query = document.getElementById(`filter-${id}`).value.trim().toLowerCase();
            const availability = id === "catalog" ? document.getElementById("catalog-availability").value : "";
            document.getElementById(id).querySelectorAll("p[data-search]").forEach(row => {
                row.hidden = !row.dataset.search.includes(query) || (availability && !row.dataset.availability?.split(" ").includes(availability));
            });
        }
        document.querySelectorAll("[data-filter-for]").forEach(input => input.addEventListener("input", () => filterList(input.dataset.filterFor)));

        document.getElementById("catalog-availability").addEventListener("change", () => filterList("catalog"));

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
            const books = await request("/admin/books");
            const container = document.getElementById("catalog");
            container.replaceChildren();
            if (!books.length) addLine(container, "No books.");
            for (const book of books) {
                const line = addLine(container, `ID ${book.id} | ${book.title} | ${book.author} | ${book.genre} | ${book.publicationYear} | Tags: ${book.tags.join(", ")} | Copies: ${book.totalCopies} | Available: ${book.availableCopies} | Rented: ${book.rentedCopies} | Reserved: ${book.reservedCopies}`);
                line.dataset.availability = ["available", "rented", "reserved"].filter(status => book[`${status}Copies`] > 0).join(" ");
                addButton(line, "Edit Book", () => BookRent.go(`/admin-book.html?id=${book.id}`));
                addButton(line, "Add Copy", () => performAction(`/admin/books/${book.id}/copies`, "Copy added.", async () => Promise.all([loadCatalog(), loadDashboard()])));
                for (const copy of book.copies) {
                    const copyLine = addLine(container, `Copy ${copy.bookCopyId} | ${copy.status}`);
                    copyLine.dataset.search += " " + line.dataset.search;
                    copyLine.dataset.availability = copy.status;
                    if (copy.status === "available") {
                        addButton(copyLine, "Retire Copy", () => performAction(`/admin/book-copies/${encodeURIComponent(copy.bookCopyId)}`, "Copy retired.", async () => Promise.all([loadCatalog(), loadDashboard()]), "DELETE"));
                    }
                }
            }
            filterList("catalog");
        }

        async function loadRentals(path, containerId) {
            const rentals = await request(path);
            const container = document.getElementById(containerId);
            container.replaceChildren();
            if (!rentals.length) addLine(container, "No rentals.");
            for (const rental of rentals) {
                const line = addLine(container, `Rental ${rental.id} | User ${rental.userId} ${userEmails.get(rental.userId) || ""} | Book ${rental.bookId} ${bookNames.get(rental.bookId) || ""} | Copy ${rental.bookCopyId} | Due ${rental.dueDate} | ${rental.status}`);
                if (rental.pickupLocation) {
                    line.appendChild(document.createTextNode(` | Pickup: ${rental.pickupLocation}`));
                }
                addButton(line, "Confirm Return", () => performAction(`/admin/rentals/${rental.id}/return`, "Rental returned.", refreshRentals));
                addButton(line, "Admin Cancel", () => performAction(`/admin/rentals/${rental.id}/cancel`, "Rental cancelled.", refreshRentals));
            }
            filterList(containerId);
        }

        async function refreshRentals() {
            await Promise.all([loadDashboard(), loadRentals("/admin/rentals/active", "rentals"), loadRentals("/admin/rentals/overdue", "overdue"), loadReservations(), loadUsers()]);
        }

        async function loadReservations() {
            const reservations = await request("/admin/reservations");
            const container = document.getElementById("reservations");
            container.replaceChildren();
            if (!reservations.length) addLine(container, "No reservations.");
            for (const reservation of reservations) {
                const line = addLine(container, `Reservation ${reservation.id} | User ${reservation.userId} ${userEmails.get(reservation.userId) || ""} | Book ${reservation.bookId} ${bookNames.get(reservation.bookId) || ""} | ${reservation.status}`);
                if (reservation.status === "waiting" || reservation.status === "ready") {
                    addButton(line, "Cancel", () => performAction(`/admin/reservations/${reservation.id}/cancel`, "Reservation cancelled.", async () => Promise.all([loadDashboard(), loadReservations(), loadUsers()])));
                }
            }
            filterList("reservations");
        }

        async function loadUsers() {
            const users = await request("/admin/users");
            const container = document.getElementById("users");
            container.replaceChildren();
            if (!users.length) addLine(container, "No users.");
            for (const user of users) addLine(container, `ID ${user.id} | ${user.email} | ${user.role} | Active rentals: ${user.activeRentals} | Active reservations: ${user.activeReservations}`);
            filterList("users");
        }

        async function loadFailedEmails() {
            const jobs = await request("/admin/failed-emails");
            const container = document.getElementById("failed-emails");
            container.replaceChildren();
            if (!jobs.length) addLine(container, "No failed emails.");
            for (const job of jobs) {
                const line = addLine(container, `ID ${job.id} | ${job.recipient} | ${job.subject} | ${job.status} | Retry count: ${job.retryCount} | Created: ${job.createdAt || "-"} | Next attempt: ${job.nextAttemptAt || "-"}`);
                addButton(line, "Retry", () => performAction(`/admin/failed-emails/${job.id}/retry`, "Email retry completed.", async () => Promise.all([loadDashboard(), loadFailedEmails()])));
                addButton(line, "Mark as Manually Sent", () => performAction(`/admin/failed-emails/${job.id}/mark-manually-sent`, "Email marked as manually sent.", async () => Promise.all([loadDashboard(), loadFailedEmails()])));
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

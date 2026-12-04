(async () => {
    if (!BookRent.requireLogin("Please log in to open your profile.")) return;
    let rentals = [], reservations = [], titles = new Map();
    const byId = id => document.getElementById(id);
    const rentalPager = BookRent.createPager(byId("profile-rentals"), render);
    const reservationPager = BookRent.createPager(byId("profile-reservations"), render);
    function addField(grid, label, value) {
        const field = document.createElement("div");
        const key = document.createElement("span"); key.className = "record-label"; key.textContent = label;
        const text = document.createElement("span"); text.className = "record-value"; text.textContent = value ?? "-";
        field.append(key, text); grid.appendChild(field);
    }
    function matches(item, search, status, extra = "") {
        return (!status || item.status === status) && `${titles.get(item.bookId) || ""} ${item.bookId} ${extra}`.toLowerCase().includes(search.trim().toLowerCase());
    }
    function render() {
        const rentalList = byId("profile-rentals"), reservationList = byId("profile-reservations");
        rentalList.replaceChildren(); reservationList.replaceChildren();
        const from = byId("rental-due-from").value, to = byId("rental-due-to").value;
        const title = item => (titles.get(item.bookId) || `Book ${item.bookId}`).toLowerCase();
        const compareText = (a, b) => String(a ?? "").localeCompare(String(b ?? ""));
        const visibleRentals = rentals.filter(item => {
            const due = (item.dueDate || "").slice(0, 10);
            return matches(item, byId("rental-search").value, byId("rental-status").value, item.bookCopyId)
                && (!from || (due && due >= from)) && (!to || (due && due <= to));
        });
        const rentalSort = byId("rental-sort").value;
        visibleRentals.sort((a, b) => {
            switch (rentalSort) {
                case "due-desc": return compareText(b.dueDate, a.dueDate);
                case "start-desc": return compareText(b.startDate, a.startDate);
                case "start-asc": return compareText(a.startDate, b.startDate);
                case "title": return compareText(title(a), title(b));
                case "title-desc": return compareText(title(b), title(a));
                case "status": return compareText(a.status, b.status);
                default: return compareText(a.dueDate, b.dueDate);
            }
        });
        const visibleReservations = reservations.filter(item => matches(item, byId("reservation-search").value, byId("reservation-status").value));
        const reservationSort = byId("reservation-sort").value;
        visibleReservations.sort((a, b) => {
            if (reservationSort === "newest" || reservationSort === "oldest") {
                if (!a.createdAt || !b.createdAt) return a.createdAt ? -1 : b.createdAt ? 1 : 0;
                return (reservationSort === "newest" ? -1 : 1) * (Date.parse(a.createdAt) - Date.parse(b.createdAt));
            }
            if (reservationSort === "title") return compareText(title(a), title(b));
            if (reservationSort === "title-desc") return compareText(title(b), title(a));
            if (reservationSort === "status") return compareText(a.status, b.status);
            return (a.queuePosition ?? Infinity) - (b.queuePosition ?? Infinity);
        });
        if (!visibleRentals.length) rentalList.textContent = "No matching rentals.";
        for (const rental of rentalPager.slice(visibleRentals)) {
            const card = document.createElement("article"); card.className = "record";
            const heading = document.createElement("h3"); heading.textContent = titles.get(rental.bookId) || `Book ${rental.bookId}`;
            const grid = document.createElement("div"); grid.className = "record-grid";
            addField(grid, "Book ID", rental.bookId); addField(grid, "Copy", rental.bookCopyId); addField(grid, "Start date", rental.startDate);
            addField(grid, "Due date", rental.dueDate);
            const pickupField = document.createElement("div"), pickupLabel = document.createElement("span");
            pickupLabel.className = "record-label"; pickupLabel.textContent = "Pickup status";
            const pickupBadge = BookRent.badge(rental.pickupStatus); pickupBadge.textContent = rental.pickupStatus === "picked_up" ? "Picked up" : "Awaiting pickup";
            pickupField.append(pickupLabel, pickupBadge); grid.appendChild(pickupField);
            addField(grid, "Pickup location", rental.pickupLocation || "-");
            card.append(heading, BookRent.badge(rental.status), grid); rentalList.appendChild(card);
        }
        if (!visibleReservations.length) reservationList.textContent = "No matching reservations.";
        for (const reservation of reservationPager.slice(visibleReservations)) {
            const card = document.createElement("article"); card.className = "record";
            const heading = document.createElement("h3"); heading.textContent = titles.get(reservation.bookId) || `Book ${reservation.bookId}`;
            const grid = document.createElement("div"); grid.className = "record-grid";
            addField(grid, "Book ID", reservation.bookId); addField(grid, "Queue position", reservation.queuePosition ?? "-");
            if (reservation.status === "ready" && reservation.bookCopyId) addField(grid, "Reserved copy", reservation.bookCopyId);
            card.append(heading, BookRent.badge(reservation.status), grid);
            if (reservation.status === "ready") {
                const explanation = document.createElement("p");
                explanation.textContent = "Your reserved copy is ready. Rent it to confirm the rental and collect it.";
                const rent = document.createElement("button");
                rent.type = "button";
                rent.textContent = "Rent now";
                rent.addEventListener("click", async () => {
                    rent.disabled = true;
                    try { await BookRent.bookAction(reservation.bookId, "rent", null, refresh); }
                    finally { rent.disabled = false; }
                });
                card.append(explanation, rent);
            }
            if (["waiting", "ready"].includes(reservation.status)) {
                const button = document.createElement("button"); button.type = "button"; button.className = "button-danger"; button.textContent = "Cancel Reservation";
                button.addEventListener("click", async () => {
                    button.disabled = true;
                    try {
                        const response = await BookRent.authFetch(`/reservations/${reservation.reservationId}`, { method: "DELETE" });
                        if (!response.ok) { const data = await response.json(); throw new Error(typeof data.detail === "string" ? data.detail : "Cancellation failed."); }
                        await refresh(); BookRent.show("message", "Reservation cancelled.");
                    } catch (error) { BookRent.show("message", error.message || "Cancellation failed."); }
                    finally { button.disabled = false; }
                });
                card.appendChild(button);
            }
            reservationList.appendChild(card);
        }
        document.dispatchEvent(new Event("bookrent:page-ready"));
    }
    async function refresh() {
        const [profileResponse, rentalResponse, reservationResponse, books] = await Promise.all([
            BookRent.authFetch("/auth/profile"), BookRent.authFetch("/me/rentals"), BookRent.authFetch("/me/reservations"),
            fetch("/books").then(response => response.ok ? response.json() : []).catch(() => [])
        ]);
        if ([profileResponse, rentalResponse, reservationResponse].some(response => response.status === 401)) { BookRent.logout(); return; }
        if ([profileResponse, rentalResponse, reservationResponse].some(response => !response.ok)) throw new Error("Unable to load profile.");
        const profile = await profileResponse.json(); rentals = await rentalResponse.json(); reservations = await reservationResponse.json();
        titles = new Map(books.map(book => [book.id, book.title]));
        const summary = document.createElement("div"); summary.className = "record-grid";
        addField(summary, "User ID", profile.id); addField(summary, "Email", profile.email); addField(summary, "Active rentals", profile.activeRentals);
        addField(summary, "Active reservations", profile.activeReservations);
        if (profile.reviewCount != null) addField(summary, "Reviews", profile.reviewCount);
        byId("profile-summary").replaceChildren(summary); render();
    }
    for (const id of ["rental-search", "rental-status", "rental-due-from", "rental-due-to", "rental-sort", "reservation-search", "reservation-status", "reservation-sort"]) {
        byId(id).addEventListener("input", () => { (id.startsWith("rental-") ? rentalPager : reservationPager).reset(); render(); });
    }
    byId("clear-rentals").addEventListener("click", () => {
        for (const id of ["rental-search", "rental-status", "rental-due-from", "rental-due-to"]) byId(id).value = "";
        byId("rental-sort").value = "due-asc"; rentalPager.reset(); render();
    });
    byId("clear-reservations").addEventListener("click", () => {
        for (const id of ["reservation-search", "reservation-status"]) byId(id).value = "";
        byId("reservation-sort").value = "queue"; reservationPager.reset(); render();
    });
    try { await refresh(); } catch (error) { BookRent.show("message", error.message || "Unable to load profile."); }
})();

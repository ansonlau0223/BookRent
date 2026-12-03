(async () => {
    if (!BookRent.requireLogin("Please log in to open your profile.")) return;
    function addField(grid, label, value) {
        const field = document.createElement("div");
        const key = document.createElement("span"); key.className = "record-label"; key.textContent = label;
        const text = document.createElement("span"); text.className = "record-value"; text.textContent = value ?? "-";
        field.append(key, text); grid.appendChild(field);
    }
    try {
        const profile = await BookRent.authReady;
        if (!profile) {
            if (!BookRent.token()) { sessionStorage.setItem("authMessage", "Please log in to open your profile."); BookRent.go("/login.html"); }
            else BookRent.show("message", "Unable to load profile.");
            return;
        }
        const summary = document.getElementById("profile-summary");
        const summaryGrid = document.createElement("div"); summaryGrid.className = "record-grid";
        addField(summaryGrid, "Email", profile.email); addField(summaryGrid, "Active rentals", profile.activeRentals);
        addField(summaryGrid, "Active reservations", profile.activeReservations);
        if (profile.reviewCount != null) addField(summaryGrid, "Reviews", profile.reviewCount);
        summary.replaceChildren(summaryGrid);
        const [rentalsResponse, reservationsResponse, books] = await Promise.all([
            BookRent.authFetch("/me/rentals"), BookRent.authFetch("/me/reservations"),
            fetch("/books").then(response => response.ok ? response.json() : []).catch(() => [])
        ]);
        if (rentalsResponse.status === 401 || reservationsResponse.status === 401) { BookRent.logout(); return; }
        if (!rentalsResponse.ok || !reservationsResponse.ok) throw new Error("Unable to load rentals or reservations.");
        const rentals = await rentalsResponse.json(), reservations = await reservationsResponse.json();
        const titles = new Map(books.map(book => [book.id, book.title]));
        const rentalList = document.getElementById("profile-rentals"), reservationList = document.getElementById("profile-reservations");
        if (!rentals.length) rentalList.textContent = "No rentals.";
        for (const rental of rentals) {
            const card = document.createElement("article"); card.className = "record";
            const heading = document.createElement("h3"); heading.textContent = titles.get(rental.bookId) || `Book ${rental.bookId}`;
            const grid = document.createElement("div"); grid.className = "record-grid";
            addField(grid, "Copy", rental.bookCopyId); addField(grid, "Start date", rental.startDate);
            addField(grid, "Due date", rental.dueDate); addField(grid, "Pickup", rental.pickupLocation || "-");
            card.append(heading, BookRent.badge(rental.status), grid); rentalList.appendChild(card);
        }
        if (!reservations.length) reservationList.textContent = "No reservations.";
        for (const reservation of reservations) {
            const card = document.createElement("article"); card.className = "record";
            const heading = document.createElement("h3"); heading.textContent = titles.get(reservation.bookId) || `Book ${reservation.bookId}`;
            const grid = document.createElement("div"); grid.className = "record-grid";
            addField(grid, "Queue position", reservation.queuePosition ?? "-");
            if (reservation.status === "ready" && reservation.bookCopyId) addField(grid, "Reserved copy", reservation.bookCopyId);
            card.append(heading, BookRent.badge(reservation.status), grid); reservationList.appendChild(card);
        }
        document.dispatchEvent(new Event("bookrent:page-ready"));
    } catch (error) { BookRent.show("message", error.message || "Unable to load profile."); }
})();

(async () => {
    if (!BookRent.requireLogin("Please log in to open your profile.")) return;
    try {
        const profile = await BookRent.authReady;
        if (!profile) {
            if (!BookRent.token()) { sessionStorage.setItem("authMessage", "Please log in to open your profile."); BookRent.go("/login.html"); }
            else BookRent.show("message", "Unable to load profile.");
            return;
        }
        document.getElementById("profile-summary").textContent = `${profile.email} | Active rentals: ${profile.activeRentals} | Active reservations: ${profile.activeReservations}`;
        const [rentalsResponse, reservationsResponse] = await Promise.all([BookRent.authFetch("/me/rentals"), BookRent.authFetch("/me/reservations")]);
        if (rentalsResponse.status === 401 || reservationsResponse.status === 401) { BookRent.logout(); return; }
        if (!rentalsResponse.ok || !reservationsResponse.ok) throw new Error("Unable to load rentals or reservations.");
        const rentals = await rentalsResponse.json(), reservations = await reservationsResponse.json();
        const rentalList = document.getElementById("profile-rentals"), reservationList = document.getElementById("profile-reservations");
        if (!rentals.length) rentalList.textContent = "No rentals.";
        for (const rental of rentals) {
            const p = document.createElement("p");
            p.textContent = `Book ID: ${rental.bookId} | Copy: ${rental.bookCopyId} | Due: ${rental.dueDate} | Status: ${rental.status} | Pickup: ${rental.pickupLocation || "-"}`; rentalList.appendChild(p);
        }
        if (!reservations.length) reservationList.textContent = "No reservations.";
        for (const reservation of reservations) {
            const p = document.createElement("p"); p.textContent = `Book ID: ${reservation.bookId} | Status: ${reservation.status} | Queue position: ${reservation.queuePosition ?? "-"}`; reservationList.appendChild(p);
        }
        document.dispatchEvent(new Event("bookrent:page-ready"));
    } catch (error) { BookRent.show("message", error.message || "Unable to load profile."); }
})();

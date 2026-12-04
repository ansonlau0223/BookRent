(() => {
    const fragment = new URLSearchParams(window.location.hash.slice(1));
    const query = new URLSearchParams(window.location.search);
    const token = fragment.get("token") || query.get("token");
    if (token) {
        // Remove the token from browser history as soon as it has been read.
        history.replaceState(null, "", "/verify-email.html");
        fetch("/auth/verify-email", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ token })
        }).then(async response => {
            const data = await response.json();
            BookRent.show("message", response.ok ? data.message : (data.detail || "Invalid verification link."));
        }).catch(() => BookRent.show("message", "Unable to verify email. Please try again or request a new link."));
    } else {
        BookRent.show("message", "Enter your email to request a verification link.");
    }
    document.getElementById("resend-form").addEventListener("submit", async event => {
        event.preventDefault();
        try {
            const response = await fetch("/auth/resend-verification", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ email: document.getElementById("email").value })
            });
            const data = await response.json();
            BookRent.show("message", response.ok ? data.message : "Unable to request a verification email.");
        } catch (_) {
            BookRent.show("message", "Unable to request a verification email.");
        }
    });
})();

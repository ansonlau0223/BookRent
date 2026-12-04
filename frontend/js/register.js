(() => {
    document.getElementById("register-form").addEventListener("submit", async event => {
        event.preventDefault();
        if (document.getElementById("password").value !== document.getElementById("confirm-password").value) {
            BookRent.show("message", "Passwords do not match.");
            return;
        }
        try {
            const response = await fetch("/auth/register", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: document.getElementById("email").value, password: document.getElementById("password").value }) });
            if (!response.ok) { const data = await response.json(); throw new Error(typeof data.detail === "string" ? data.detail : "Registration failed."); }
            BookRent.show("message", "Registration successful. Check your email to verify your account before logging in.");
        } catch (error) { BookRent.show("message", error.message || "Registration failed."); }
    });
})();

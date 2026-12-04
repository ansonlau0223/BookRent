(() => {
    const message = sessionStorage.getItem("authMessage");
    if (message) { BookRent.show("message", message); sessionStorage.removeItem("authMessage"); }
    document.getElementById("login-form").addEventListener("submit", async event => {
        event.preventDefault();
        try {
            const response = await fetch("/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: document.getElementById("email").value, password: document.getElementById("password").value }) });
            if (!response.ok) {
                if (response.status === 403) {
                    document.getElementById("resend-link").hidden = false;
                    throw new Error("Please verify your email before logging in.");
                }
                throw new Error("Login failed. Check your email and password.");
            }
            const data = await response.json(); BookRent.setToken(data.access_token); BookRent.go("/");
        } catch (error) { BookRent.show("message", error.message || "Login failed."); }
    });
})();

document.getElementById("admin-login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("admin-login-btn");
  btn.disabled = true;
  try {
    await apiRequest("/api/auth/admin/login", {
      method: "POST",
      body: {
        identifier: document.getElementById("admin-identifier").value.trim(),
        password: document.getElementById("admin-password").value,
      },
    });
    showToast("Admin authenticated. Opening dashboard...", "success");
    window.location.href = "/admin/dashboard";
  } catch (err) {
    showToast(err.message, "error");
    btn.disabled = false;
  }
});

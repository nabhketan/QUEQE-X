// Shared Theme, API, Toast, Formatting & Confirmation Helpers for QUEQE X

function getCurrentTheme() {
  return document.documentElement.getAttribute("data-theme") || localStorage.getItem("queqex_theme") || "light";
}

function applyTheme(theme) {
  const normalized = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", normalized);
  localStorage.setItem("queqex_theme", normalized);

  document.querySelectorAll(".theme-toggle-btn").forEach((btn) => {
    const icon = btn.querySelector("i");
    const label = btn.querySelector("span");
    if (normalized === "dark") {
      if (icon) icon.className = "fa-solid fa-sun";
      if (label) label.textContent = "Light Mode";
    } else {
      if (icon) icon.className = "fa-solid fa-moon";
      if (label) label.textContent = "Dark Mode";
    }
  });

  window.dispatchEvent(new CustomEvent("queqex:themechange", { detail: { theme: normalized } }));
}

function toggleTheme() {
  const next = getCurrentTheme() === "dark" ? "light" : "dark";
  applyTheme(next);
}

document.addEventListener("DOMContentLoaded", () => {
  applyTheme(getCurrentTheme());
});

async function apiRequest(url, options = {}) {
  const opts = {
    credentials: "same-origin",
    headers: {},
    ...options,
  };

  if (opts.body && !(opts.body instanceof FormData)) {
    opts.headers["Content-Type"] = "application/json";
    if (typeof opts.body !== "string") {
      opts.body = JSON.stringify(opts.body);
    }
  }

  const res = await fetch(url, opts);
  let data = {};
  try {
    data = await res.json();
  } catch {
    data = {};
  }

  if (!res.ok) {
    if (res.status === 401 && url.startsWith("/api/student")) {
      window.location.href = "/student/login";
    } else if (res.status === 403 && url.startsWith("/api/admin")) {
      window.location.href = "/admin/login";
    }
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function showToast(message, type = "info", title = "") {
  const container = document.getElementById("toast-container");
  if (!container) return;

  const toast = document.createElement("div");
  toast.className = `toast ${type}`;

  const iconMap = {
    success: "fa-circle-check text-success",
    error: "fa-circle-exclamation text-error",
    warning: "fa-bell text-warning",
    info: "fa-circle-info text-info",
  };

  toast.innerHTML = `
    <i class="fa-solid ${iconMap[type] || iconMap.info}" style="margin-top:2px;"></i>
    <div style="flex:1;">
      ${title ? `<div style="font-weight:700;margin-bottom:2px;">${escapeHtml(title)}</div>` : ""}
      <div>${escapeHtml(message)}</div>
    </div>
  `;

  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transform = "translateX(20px)";
    toast.style.transition = "all 0.2s ease";
    setTimeout(() => toast.remove(), 220);
  }, 4200);
}

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function formatCurrency(val) {
  return `₹${Number(val || 0).toFixed(2)}`;
}

function statusBadge(status) {
  const map = {
    "Order Placed": "badge-info",
    "Order Accepted": "badge-info",
    "Preparing": "badge-warning",
    "Ready for Pickup": "badge-success",
    "Completed": "badge-neutral",
    "Cancelled": "badge-error",
  };
  return `<span class="badge ${map[status] || "badge-neutral"}">${escapeHtml(status)}</span>`;
}

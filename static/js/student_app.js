const STAGES = ["Order Placed", "Order Accepted", "Preparing", "Ready for Pickup", "Completed"];
let state = {
  student: null,
  canteen: null,
  menuItems: [],
  categories: [],
  selectedCategory: "all",
  cart: JSON.parse(localStorage.getItem("queqex_cart") || "[]"),
  activeOrders: [],
  lastKnownStatuses: {},
  isSubmittingOrder: false,
};

function saveCart() {
  localStorage.setItem("queqex_cart", JSON.stringify(state.cart));
  updateCartUI();
}

function switchStudentView(viewName) {
  document.querySelectorAll(".view-section").forEach((s) => s.classList.remove("active"));
  document.querySelectorAll(".nav-tab").forEach((t) => t.classList.remove("active"));

  const target = document.getElementById(`view-${viewName}`);
  const tab = document.querySelector(`.nav-tab[data-view="${viewName}"]`);
  if (target) target.classList.add("active");
  if (tab) tab.classList.add("active");

  if (viewName === "dashboard") loadDashboard();
  if (viewName === "menu") loadMenu();
  if (viewName === "tracker") refreshActiveOrders();
  if (viewName === "history") loadOrderHistory();
  if (viewName === "profile") loadProfile();
}

async function loadDashboard() {
  try {
    const data = await apiRequest("/api/student/dashboard");
    state.student = data.student;
    state.canteen = data.canteen;
    state.activeOrders = data.active_orders;

    document.getElementById("welcome-heading").textContent = `Welcome, ${data.student.name}!`;
    const c = data.canteen;
    let statusText = c.is_open ? (c.is_paused ? "Paused" : "Open") : "Closed";
    document.getElementById("canteen-subtitle").textContent =
      `${c.canteen_name} • Hours: ${c.operating_hours} • Active Queue: ${c.active_queue_count} orders`;

    const statusEl = document.getElementById("dash-canteen-status");
    statusEl.textContent = statusText;
    statusEl.style.color = c.is_open && !c.is_paused ? "var(--success)" : "var(--error)";

    document.getElementById("dash-est-wait").textContent = `${c.estimated_wait_minutes} mins`;
    document.getElementById("dash-preparing-count").textContent = `${c.preparing_count} preparing`;

    const activeTokenEl = document.getElementById("dash-active-token");
    const activeBox = document.getElementById("dash-active-order-box");
    if (data.active_orders.length > 0) {
      const latest = data.active_orders[0];
      activeTokenEl.textContent = latest.token_number;
      activeBox.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
          <div>
            <span style="font-size:1.35rem; font-weight:800; color:var(--navy);">${escapeHtml(latest.token_number)}</span>
            <span style="color:var(--text-muted); font-size:0.85rem; margin-left:6px;">${escapeHtml(latest.order_code)}</span>
          </div>
          ${statusBadge(latest.status)}
        </div>
        <p style="font-size:0.88rem; color:var(--text-muted); margin:0 0 8px;">
          ${latest.items.map((i) => `${i.quantity}x ${escapeHtml(i.item_name)}`).join(", ")}
        </p>
        <div style="font-size:0.85rem; font-weight:600; color:var(--blue);">
          ${latest.status === "Ready for Pickup" ? "Ready at counter now!" : `Orders ahead: ${latest.orders_ahead} • Est. wait: ~${latest.estimated_wait_minutes} mins`}
        </div>
      `;
    } else {
      activeTokenEl.textContent = "None";
      activeBox.innerHTML = `<div class="empty-state" style="padding:20px;"><p style="margin:0;">No active orders right now. Hungry? Browse the menu!</p></div>`;
    }

    const recentBox = document.getElementById("dash-recent-orders");
    if (data.recent_orders.length === 0) {
      recentBox.innerHTML = `<div class="empty-state" style="padding:20px;"><p style="margin:0;">No past orders yet.</p></div>`;
    } else {
      recentBox.innerHTML = data.recent_orders
        .map(
          (o) => `
          <div style="display:flex; justify-content:space-between; align-items:center; padding:10px 0; border-bottom:1px solid var(--border);">
            <div>
              <div style="font-weight:600;">${escapeHtml(o.token_number)} <span style="color:var(--text-muted); font-weight:400; font-size:0.82rem;">• ${escapeHtml(o.order_code)}</span></div>
              <div style="font-size:0.8rem; color:var(--text-muted);">${escapeHtml(o.created_at)}</div>
            </div>
            <div style="text-align:right;">
              <div style="font-weight:700; margin-bottom:2px;">${formatCurrency(o.total_amount)}</div>
              ${statusBadge(o.status)}
            </div>
          </div>`
        )
        .join("");
    }
    updateActiveNotificationsUI(data.active_orders);
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function loadMenu() {
  const search = document.getElementById("menu-search").value.trim();
  const veg = document.getElementById("menu-veg-filter").value;
  const sort = document.getElementById("menu-sort").value;
  const params = new URLSearchParams({
    category: state.selectedCategory,
    search,
    veg,
    sort,
  });

  try {
    const data = await apiRequest(`/api/student/menu?${params.toString()}`);
    state.menuItems = data.items;
    state.categories = data.categories;
    state.canteen = data.canteen;

    const closedAlert = document.getElementById("menu-closed-alert");
    if (!data.canteen.is_open) {
      closedAlert.style.display = "block";
      document.getElementById("menu-closed-text").textContent = "Canteen is currently CLOSED. New orders cannot be placed.";
    } else if (data.canteen.is_paused) {
      closedAlert.style.display = "block";
      document.getElementById("menu-closed-text").textContent = "Ordering is temporarily PAUSED by canteen staff.";
    } else {
      closedAlert.style.display = "none";
    }

    const pills = document.getElementById("category-pills");
    pills.innerHTML =
      `<button class="pill-btn ${state.selectedCategory === "all" ? "active" : ""}" onclick="selectCategory('all', this)">All Items</button>` +
      data.categories
        .map(
          (c) =>
            `<button class="pill-btn ${state.selectedCategory === c.slug ? "active" : ""}" onclick="selectCategory('${escapeHtml(c.slug)}', this)">${escapeHtml(c.name)}</button>`
        )
        .join("");

    const grid = document.getElementById("menu-grid");
    if (data.items.length === 0) {
      grid.innerHTML = `<div class="card empty-state" style="grid-column:1/-1;"><i class="fa-solid fa-bowl-food"></i><p>No food items match your filters.</p></div>`;
      return;
    }

    grid.innerHTML = data.items
      .map((item) => {
        const avail = item.effective_available;
        return `
        <div class="card card-hover food-card ${avail ? "" : "unavailable"}">
          <div class="food-img-wrap">
            <img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.name)}" loading="lazy">
            <span class="veg-badge">
              <span class="veg-dot ${item.is_veg ? "veg" : "nonveg"}"></span>
              ${item.is_veg ? "VEG" : "NON-VEG"}
            </span>
          </div>
          <div class="food-body">
            <div style="font-size:0.75rem; font-weight:600; color:var(--blue); margin-bottom:2px;">${escapeHtml(item.category_name)} • ~${item.prep_time_minutes}m</div>
            <div class="food-title">${escapeHtml(item.name)}</div>
            <div class="food-desc">${escapeHtml(item.description)}</div>
            <div class="food-footer">
              <span class="food-price">${formatCurrency(item.price)}</span>
              ${
                avail
                  ? `<button class="btn btn-primary btn-sm" onclick="addToCart(${item.id})"><i class="fa-solid fa-plus"></i> Add to Cart</button>`
                  : `<span class="badge badge-error">Unavailable</span>`
              }
            </div>
          </div>
        </div>`;
      })
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

function selectCategory(slug) {
  state.selectedCategory = slug;
  loadMenu();
}

function addToCart(menuId) {
  const item = state.menuItems.find((m) => m.id === menuId);
  if (!item || !item.effective_available) {
    showToast("This item is currently unavailable.", "error");
    return;
  }
  const existing = state.cart.find((c) => c.menu_item_id === menuId);
  if (existing) {
    existing.quantity += 1;
  } else {
    state.cart.push({
      menu_item_id: item.id,
      name: item.name,
      price: item.price,
      quantity: 1,
    });
  }
  saveCart();
  showToast(`Added ${item.name} to cart`, "success");
}

function updateCartQty(menuId, delta) {
  const idx = state.cart.findIndex((c) => c.menu_item_id === menuId);
  if (idx === -1) return;
  state.cart[idx].quantity += delta;
  if (state.cart[idx].quantity <= 0) {
    state.cart.splice(idx, 1);
  }
  saveCart();
}

function removeFromCart(menuId) {
  state.cart = state.cart.filter((c) => c.menu_item_id !== menuId);
  saveCart();
}

function clearCart() {
  state.cart = [];
  saveCart();
}

function updateCartUI() {
  const totalCount = state.cart.reduce((s, c) => s + c.quantity, 0);
  const totalPrice = state.cart.reduce((s, c) => s + c.price * c.quantity, 0);
  document.getElementById("cart-count-badge").textContent = totalCount;
  document.getElementById("cart-total-amount").textContent = formatCurrency(totalPrice);

  const body = document.getElementById("cart-drawer-body");
  if (state.cart.length === 0) {
    body.innerHTML = `<div class="empty-state"><i class="fa-solid fa-cart-shopping"></i><p>Your cart is empty. Add delicious food from the menu!</p></div>`;
    return;
  }

  body.innerHTML = state.cart
    .map(
      (c) => `
      <div class="cart-item-row">
        <div style="flex:1;">
          <div style="font-weight:600; color:var(--navy);">${escapeHtml(c.name)}</div>
          <div style="font-size:0.82rem; color:var(--text-muted);">${formatCurrency(c.price)} each</div>
        </div>
        <div class="qty-control">
          <button onclick="updateCartQty(${c.menu_item_id}, -1)">-</button>
          <span>${c.quantity}</span>
          <button onclick="updateCartQty(${c.menu_item_id}, 1)">+</button>
        </div>
        <div style="text-align:right; min-width:66px;">
          <div style="font-weight:700;">${formatCurrency(c.price * c.quantity)}</div>
          <button style="border:none; background:none; color:var(--error); font-size:0.78rem; cursor:pointer; padding:0;" onclick="removeFromCart(${c.menu_item_id})">Remove</button>
        </div>
      </div>`
    )
    .join("");
}

function openCartDrawer() {
  updateCartUI();
  document.getElementById("cart-drawer-backdrop").classList.add("open");
}

function closeCartDrawer() {
  document.getElementById("cart-drawer-backdrop").classList.remove("open");
}

async function placeOrder() {
  if (state.isSubmittingOrder) return;
  if (state.cart.length === 0) {
    showToast("Your cart is empty.", "warning");
    return;
  }
  const btn = document.getElementById("confirm-order-btn");
  state.isSubmittingOrder = true;
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> Placing Order...`;

  try {
    const res = await apiRequest("/api/student/orders", {
      method: "POST",
      body: {
        items: state.cart.map((c) => ({ menu_item_id: c.menu_item_id, quantity: c.quantity })),
        payment_method: document.getElementById("checkout-payment").value,
        notes: document.getElementById("checkout-notes").value.trim(),
      },
    });
    clearCart();
    closeCartDrawer();
    document.getElementById("checkout-notes").value = "";
    showToast(res.message, "success", `Token ${res.order.token_number}`);
    switchStudentView("tracker");
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    state.isSubmittingOrder = false;
    btn.disabled = false;
    btn.innerHTML = `<i class="fa-solid fa-check-circle"></i> Confirm Order & Get Token`;
  }
}

function renderTracker(orders) {
  const container = document.getElementById("tracker-container");
  if (!orders || orders.length === 0) {
    container.innerHTML = `
      <div class="card empty-state">
        <i class="fa-solid fa-ticket"></i>
        <h3>No Active Orders in Queue</h3>
        <p>Place an order from the menu to receive your live queue token.</p>
        <button class="btn btn-primary" onclick="switchStudentView('menu')">Browse Menu</button>
      </div>`;
    return;
  }

  container.innerHTML = orders
    .map((o) => {
      const stageIdx = STAGES.indexOf(o.status);
      const stepsHtml = STAGES.map((stage, idx) => {
        let cls = "";
        if (idx < stageIdx) cls = "done";
        else if (idx === stageIdx) cls = "current";
        return `
          <div class="step-node ${cls}">
            <div class="step-circle">${idx < stageIdx ? '<i class="fa-solid fa-check"></i>' : idx + 1}</div>
            <div class="step-label">${stage}</div>
          </div>`;
      }).join("");

      return `
      <div class="card" style="margin-bottom:20px;">
        <div class="token-highlight">
          <div>
            <div style="font-size:0.8rem; text-transform:uppercase; letter-spacing:1px; color:#CBD5E1;">Queue Token</div>
            <div class="token-number-big">${escapeHtml(o.token_number)}</div>
            <div style="font-size:0.85rem; color:#E2E8F0;">Order ID: ${escapeHtml(o.order_code)} • Placed at ${escapeHtml(o.created_at)}</div>
          </div>
          <div style="text-align:right;">
            <div style="margin-bottom:6px;">${statusBadge(o.status)}</div>
            <div style="font-size:0.9rem; color:#F8FAFC;">
              ${
                o.status === "Ready for Pickup"
                  ? "<strong>Ready now! Please collect at counter.</strong>"
                  : `Orders ahead: <strong>${o.orders_ahead}</strong> • Est. wait: <strong>~${o.estimated_wait_minutes} mins</strong>`
              }
            </div>
          </div>
        </div>

        <div class="tracker-stepper">${stepsHtml}</div>

        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; gap:12px; padding-top:12px; border-top:1px solid var(--border); font-size:0.9rem;">
          <div>
            <strong>Items:</strong>
            ${o.items.map((i) => `${i.quantity}x ${escapeHtml(i.item_name)}`).join(", ")}
          </div>
          <div><strong>Total:</strong> ${formatCurrency(o.total_amount)} (${escapeHtml(o.payment_method)})</div>
        </div>
      </div>`;
    })
    .join("");
}

function updateActiveNotificationsUI(activeOrders) {
  const badge = document.getElementById("nav-active-badge");
  if (activeOrders.length > 0) {
    badge.style.display = "inline-flex";
    badge.textContent = activeOrders.length;
  } else {
    badge.style.display = "none";
  }

  const readyOrders = activeOrders.filter((o) => o.status === "Ready for Pickup");
  const banner = document.getElementById("ready-pickup-banner");
  if (readyOrders.length > 0) {
    banner.style.display = "block";
    document.getElementById("ready-banner-msg").textContent =
      `Token ${readyOrders.map((r) => r.token_number).join(", ")} ready for pickup at the canteen counter!`;
  } else {
    banner.style.display = "none";
  }

  activeOrders.forEach((o) => {
    const prev = state.lastKnownStatuses[o.id];
    if (prev && prev !== o.status) {
      if (o.status === "Ready for Pickup") {
        showToast(`Token ${o.token_number} is READY FOR PICKUP!`, "success", "Order Ready");
      } else {
        showToast(`Token ${o.token_number} status updated to: ${o.status}`, "info");
      }
    }
    state.lastKnownStatuses[o.id] = o.status;
  });
}

async function refreshActiveOrders() {
  try {
    const data = await apiRequest("/api/student/active-orders");
    state.activeOrders = data.active_orders;
    state.canteen = data.canteen;
    updateActiveNotificationsUI(data.active_orders);

    if (document.getElementById("view-tracker").classList.contains("active")) {
      renderTracker(data.active_orders);
    }
  } catch {
    // Silent during background poll
  }
}

async function loadOrderHistory() {
  try {
    const data = await apiRequest("/api/student/orders");
    const tbody = document.getElementById("history-table-body");
    if (data.orders.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="empty-state">No orders placed yet.</td></tr>`;
      return;
    }
    tbody.innerHTML = data.orders
      .map(
        (o) => `
        <tr>
          <td><strong>${escapeHtml(o.token_number)}</strong></td>
          <td>${escapeHtml(o.order_code)}</td>
          <td>${escapeHtml(o.created_at)}</td>
          <td>${o.items.map((i) => `${i.quantity}x ${escapeHtml(i.item_name)}`).join(", ")}</td>
          <td><strong>${formatCurrency(o.total_amount)}</strong></td>
          <td>${statusBadge(o.status)}</td>
          <td><button class="btn btn-outline btn-sm" onclick="viewOrderDetail(${o.id})">Details</button></td>
        </tr>`
      )
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function viewOrderDetail(orderId) {
  try {
    const data = await apiRequest(`/api/student/orders/${orderId}`);
    const o = data.order;
    document.getElementById("modal-order-title").textContent = `Order ${o.order_code} (${o.token_number})`;
    document.getElementById("modal-order-body").innerHTML = `
      <div style="margin-bottom:12px;">Status: ${statusBadge(o.status)}</div>
      <div style="font-size:0.88rem; color:var(--text-muted); margin-bottom:14px;">
        Placed: ${escapeHtml(o.created_at)} • Payment: ${escapeHtml(o.payment_method)} (${escapeHtml(o.payment_status)})
      </div>
      <table class="data-table" style="margin-bottom:14px;">
        <thead><tr><th>Item</th><th>Qty</th><th>Subtotal</th></tr></thead>
        <tbody>
          ${o.items
            .map(
              (i) => `<tr><td>${escapeHtml(i.item_name)}</td><td>${i.quantity}</td><td>${formatCurrency(i.subtotal)}</td></tr>`
            )
            .join("")}
        </tbody>
      </table>
      <div style="text-align:right; font-weight:700; font-size:1.05rem;">Total: ${formatCurrency(o.total_amount)}</div>
    `;
    document.getElementById("order-detail-modal").classList.add("open");
  } catch (err) {
    showToast(err.message, "error");
  }
}

function closeOrderDetailModal() {
  document.getElementById("order-detail-modal").classList.remove("open");
}

async function loadProfile() {
  try {
    const data = await apiRequest("/api/student/profile");
    const s = data.student;
    document.getElementById("prof-sid").value = s.student_id;
    document.getElementById("prof-name").value = s.name;
    document.getElementById("prof-email").value = s.email;
    document.getElementById("prof-phone").value = s.phone;
  } catch (err) {
    showToast(err.message, "error");
  }
}

document.getElementById("profile-update-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await apiRequest("/api/student/profile", {
      method: "PUT",
      body: {
        name: document.getElementById("prof-name").value.trim(),
        email: document.getElementById("prof-email").value.trim(),
        phone: document.getElementById("prof-phone").value.trim(),
      },
    });
    showToast(res.message, "success");
  } catch (err) {
    showToast(err.message, "error");
  }
});

document.getElementById("student-password-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await apiRequest("/api/student/change-password", {
      method: "PUT",
      body: {
        current_password: document.getElementById("cp-current").value,
        new_password: document.getElementById("cp-new").value,
      },
    });
    e.target.reset();
    showToast(res.message, "success");
  } catch (err) {
    showToast(err.message, "error");
  }
});

async function studentLogout() {
  await apiRequest("/api/auth/student/logout", { method: "POST" });
  window.location.href = "/student/login";
}

// Delete My Account Workflow
let stuDelTimers = { exp: null, cd: null };

function openDeleteAccountModal() {
  document.getElementById("delete-account-form").reset();
  document.getElementById("del-acc-otp-box").style.display = "none";
  document.getElementById("del-acc-send-otp-btn").disabled = false;
  document.getElementById("delete-account-modal").classList.add("open");
}

function closeDeleteAccountModal() {
  clearInterval(stuDelTimers.exp);
  clearInterval(stuDelTimers.cd);
  document.getElementById("delete-account-modal").classList.remove("open");
}

function startStudentDeleteTimers(expSec, cdSec) {
  clearInterval(stuDelTimers.exp);
  clearInterval(stuDelTimers.cd);

  let exp = expSec;
  const expEl = document.getElementById("del-acc-expiry");
  stuDelTimers.exp = setInterval(() => {
    const m = String(Math.floor(exp / 60)).padStart(2, "0");
    const s = String(exp % 60).padStart(2, "0");
    expEl.textContent = exp > 0 ? `${m}:${s}` : "Expired";
    if (exp <= 0) clearInterval(stuDelTimers.exp);
    exp--;
  }, 1000);

  let cd = cdSec;
  const cdEl = document.getElementById("del-acc-cd");
  const btn = document.getElementById("del-acc-send-otp-btn");
  btn.disabled = true;
  stuDelTimers.cd = setInterval(() => {
    if (cd <= 0) {
      clearInterval(stuDelTimers.cd);
      btn.disabled = false;
      cdEl.textContent = "Can resend OTP now";
    } else {
      cdEl.textContent = `Resend in ${cd}s`;
      cd--;
    }
  }, 1000);
}

async function sendStudentDeleteOtp() {
  if (!document.getElementById("del-acc-confirm-check").checked) {
    showToast("Please confirm that you understand account deletion is permanent.", "warning");
    return;
  }
  const password = document.getElementById("del-acc-password").value;
  if (!password) {
    showToast("Please enter your current password first.", "warning");
    return;
  }

  const btn = document.getElementById("del-acc-send-otp-btn");
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> Sending OTP...`;
  try {
    const res = await apiRequest("/api/student/delete-account/send-otp", {
      method: "POST",
      body: { password },
    });
    showToast(res.message, "success");
    document.getElementById("del-acc-otp-box").style.display = "block";
    startStudentDeleteTimers(res.expires_in_seconds || 300, res.cooldown_seconds || 60);
  } catch (err) {
    showToast(err.message, "error");
    btn.disabled = false;
  } finally {
    btn.innerHTML = `<i class="fa-solid fa-paper-plane"></i> Send 6-Digit OTP to Registered Email`;
  }
}

document.getElementById("delete-account-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("del-acc-submit-btn");
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> Deleting Account...`;

  try {
    const res = await apiRequest("/api/student/delete-account", {
      method: "DELETE",
      body: {
        password: document.getElementById("del-acc-password").value,
        otp: document.getElementById("del-acc-otp").value.trim(),
      },
    });
    localStorage.removeItem("queqex_cart");
    closeDeleteAccountModal();
    showToast(res.message, "success", "Account Deleted");
    setTimeout(() => {
      window.location.href = "/student/login";
    }, 1500);
  } catch (err) {
    showToast(err.message, "error");
    btn.disabled = false;
    btn.innerHTML = `<i class="fa-solid fa-trash-can"></i> Verify &amp; Permanently Delete Account`;
  }
});

// Initial boot + 4-second real-time sync polling
updateCartUI();
loadDashboard();
setInterval(() => {
  refreshActiveOrders();
  if (document.getElementById("view-dashboard").classList.contains("active")) {
    loadDashboard();
  }
}, 4000);

let adminState = {
  currentSection: "dashboard",
  orderFilter: "all",
  canteen: null,
  menuCategories: [],
  menuItems: [],
  inventoryItems: [],
  charts: {},
};

const SECTION_TITLES = {
  dashboard: "Dashboard Overview",
  orders: "Live Order Management",
  queue: "Queue Management",
  menu: "Menu Management",
  inventory: "Inventory Management",
  analytics: "Analytics & Reports",
  students: "Student Management",
  security: "Admin Account & Security",
  settings: "Canteen & Admin Settings",
};

function switchAdminSection(sec) {
  adminState.currentSection = sec;
  document.querySelectorAll(".admin-section").forEach((s) => s.classList.remove("active"));
  document.querySelectorAll(".sidebar-link").forEach((l) => l.classList.remove("active"));

  document.getElementById(`sec-${sec}`).classList.add("active");
  const btn = document.querySelector(`.sidebar-link[data-sec="${sec}"]`);
  if (btn) btn.classList.add("active");
  document.getElementById("admin-page-title").textContent = SECTION_TITLES[sec] || "Admin";
  document.getElementById("admin-sidebar").classList.remove("open");

  if (sec === "dashboard") loadAdminDashboard();
  if (sec === "orders") loadAdminOrders();
  if (sec === "queue") loadAdminQueue();
  if (sec === "menu") loadAdminMenu();
  if (sec === "inventory") loadAdminInventory();
  if (sec === "analytics") loadAnalytics();
  if (sec === "students") loadAdminStudents();
  if (sec === "security") loadAdminSecurity();
  if (sec === "settings") loadAdminSettings();
}

function updateTopbarCanteenBadge(canteen) {
  if (!canteen) return;
  adminState.canteen = canteen;
  const badge = document.getElementById("topbar-canteen-badge");
  if (!canteen.is_open) {
    badge.className = "badge badge-error";
    badge.textContent = "Canteen Closed";
  } else if (canteen.is_paused) {
    badge.className = "badge badge-warning";
    badge.textContent = "Orders Paused";
  } else {
    badge.className = "badge badge-success";
    badge.textContent = "Canteen Open";
  }
}

function renderChart(key, canvasId, config) {
  if (adminState.charts[key]) {
    adminState.charts[key].destroy();
  }
  const ctx = document.getElementById(canvasId);
  if (!ctx) return;

  const isDark = getCurrentTheme() === "dark";
  const textColor = isDark ? "#CBD5E1" : "#475569";
  const gridColor = isDark ? "rgba(148, 163, 184, 0.14)" : "rgba(15, 23, 42, 0.08)";

  const mergedOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { labels: { color: textColor } },
      ...(config.options?.plugins || {}),
    },
    ...(config.options || {}),
  };

  if (config.type !== "doughnut" && config.type !== "pie") {
    mergedOptions.scales = {
      x: { ticks: { color: textColor }, grid: { color: gridColor } },
      y: { ticks: { color: textColor }, grid: { color: gridColor } },
      ...(config.options?.scales || {}),
    };
  }

  adminState.charts[key] = new Chart(ctx, {
    ...config,
    options: mergedOptions,
  });
}

window.addEventListener("queqex:themechange", () => {
  if (adminState.currentSection === "dashboard") loadAdminDashboard();
  if (adminState.currentSection === "analytics") loadAnalytics();
});

async function loadAdminDashboard() {
  try {
    const data = await apiRequest("/api/admin/dashboard");
    const s = data.stats;
    document.getElementById("kpi-total-today").textContent = s.total_orders_today;
    document.getElementById("kpi-pending").textContent = s.pending_orders;
    document.getElementById("kpi-preparing").textContent = s.preparing_orders;
    document.getElementById("kpi-completed").textContent = s.completed_orders;
    document.getElementById("kpi-avg-prep").textContent = `${s.avg_prep_time}m`;
    document.getElementById("kpi-queue-len").textContent = s.current_queue_length;
    document.getElementById("kpi-sales-today").textContent = formatCurrency(s.total_sales_today);
    updateTopbarCanteenBadge(data.canteen);

    const hourly = data.charts.orders_per_hour;
    renderChart("hourly", "chart-hourly", {
      type: "bar",
      data: {
        labels: hourly.length ? hourly.map((h) => h.hour_label) : ["No data"],
        datasets: [{ label: "Orders", data: hourly.length ? hourly.map((h) => h.order_count) : [0], backgroundColor: "#2563EB", borderRadius: 6 }],
      },
    });

    const daily = data.charts.daily_trends;
    renderChart("daily", "chart-daily", {
      type: "line",
      data: {
        labels: daily.map((d) => d.day),
        datasets: [
          { label: "Orders", data: daily.map((d) => d.orders), borderColor: "#14213D", tension: 0.3 },
          { label: "Revenue (₹)", data: daily.map((d) => d.revenue), borderColor: "#FCA311", tension: 0.3 },
        ],
      },
    });

    const pop = data.charts.popular_items;
    renderChart("popular", "chart-popular", {
      type: "bar",
      data: {
        labels: pop.map((p) => p.item_name),
        datasets: [{ label: "Qty Sold", data: pop.map((p) => p.total_qty), backgroundColor: "#FCA311", borderRadius: 6 }],
      },
      options: { indexAxis: "y" },
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

function filterOrders(status, btn) {
  adminState.orderFilter = status;
  document.querySelectorAll("#order-status-filters .pill-btn").forEach((b) => b.classList.remove("active"));
  if (btn) btn.classList.add("active");
  loadAdminOrders();
}

async function loadAdminOrders() {
  const q = document.getElementById("order-search-input").value.trim();
  const params = new URLSearchParams({ status: adminState.orderFilter, q });
  try {
    const data = await apiRequest(`/api/admin/orders?${params.toString()}`);
    const tbody = document.getElementById("admin-orders-tbody");
    if (data.orders.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" class="empty-state">No orders match this filter.</td></tr>`;
      return;
    }

    tbody.innerHTML = data.orders
      .map((o) => {
        const actions = [];
        if (o.status === "Order Placed") {
          actions.push(`<button class="btn btn-primary btn-sm" onclick="updateOrderStatus(${o.id}, 'Order Accepted')">Accept</button>`);
        }
        if (o.status === "Order Accepted") {
          actions.push(`<button class="btn btn-accent btn-sm" onclick="updateOrderStatus(${o.id}, 'Preparing')">Start Preparing</button>`);
        }
        if (o.status === "Preparing") {
          actions.push(`<button class="btn btn-success btn-sm" onclick="updateOrderStatus(${o.id}, 'Ready for Pickup')">Mark Ready</button>`);
        }
        if (o.status === "Ready for Pickup") {
          actions.push(`<button class="btn btn-navy btn-sm" onclick="updateOrderStatus(${o.id}, 'Completed')">Complete</button>`);
        }
        if (!["Completed", "Cancelled"].includes(o.status)) {
          actions.push(`<button class="btn btn-danger btn-sm" onclick="confirmCancelOrder(${o.id}, '${escapeHtml(o.token_number)}')">Cancel</button>`);
        }

        return `
        <tr>
          <td><strong style="font-size:1.02rem; color:var(--navy);">${escapeHtml(o.token_number)}</strong></td>
          <td>${escapeHtml(o.order_code)}</td>
          <td>
            <div style="font-weight:600;">${escapeHtml(o.student_name)}</div>
            <div style="font-size:0.78rem; color:var(--text-muted);">${escapeHtml(o.student_roll)}</div>
          </td>
          <td>${o.items.map((i) => `${i.quantity}x ${escapeHtml(i.item_name)}`).join("<br>")}</td>
          <td style="font-size:0.82rem;">${escapeHtml(o.created_at)}</td>
          <td><strong>${formatCurrency(o.total_amount)}</strong></td>
          <td>${statusBadge(o.status)}</td>
          <td><div style="display:flex; flex-wrap:wrap; gap:6px;">${actions.join("") || '<span style="color:var(--text-muted); font-size:0.82rem;">Closed</span>'}</div></td>
        </tr>`;
      })
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function updateOrderStatus(orderId, newStatus) {
  try {
    const res = await apiRequest(`/api/admin/orders/${orderId}/status`, {
      method: "PUT",
      body: { status: newStatus },
    });
    showToast(res.message, "success");
    loadAdminOrders();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function confirmCancelOrder(orderId, token) {
  if (confirm(`Are you sure you want to cancel order ${token}?`)) {
    updateOrderStatus(orderId, "Cancelled");
  }
}

async function loadAdminQueue() {
  try {
    const data = await apiRequest("/api/admin/queue");
    const c = data.canteen;
    updateTopbarCanteenBadge(c);

    document.getElementById("qm-active-count").textContent = c.active_queue_count;
    document.getElementById("qm-pending-count").textContent = c.pending_count;
    document.getElementById("qm-preparing-count").textContent = c.preparing_count;
    document.getElementById("qm-est-wait").textContent = `${c.estimated_wait_minutes} mins`;
    document.getElementById("qm-avg-prep").value = c.avg_prep_time_minutes;
    document.getElementById("qm-counters").value = c.active_counters;

    const openBtn = document.getElementById("btn-toggle-open");
    openBtn.textContent = c.is_open ? "Mark Canteen Closed" : "Mark Canteen Open";
    openBtn.className = c.is_open ? "btn btn-danger" : "btn btn-success";

    const pauseBtn = document.getElementById("btn-toggle-pause");
    pauseBtn.textContent = c.is_paused ? "Resume New Orders" : "Pause New Orders";
    pauseBtn.className = c.is_paused ? "btn btn-success" : "btn btn-accent";

    const tbody = document.getElementById("admin-queue-tbody");
    if (data.queue.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="empty-state">Queue is currently empty!</td></tr>`;
      return;
    }
    tbody.innerHTML = data.queue
      .map(
        (q) => `
        <tr>
          <td><strong>#${q.queue_position}</strong></td>
          <td><strong>${escapeHtml(q.token_number)}</strong></td>
          <td>${escapeHtml(q.student_name)}</td>
          <td>${q.items.map((i) => `${i.quantity}x ${escapeHtml(i.item_name)}`).join(", ")}</td>
          <td>${statusBadge(q.status)}</td>
          <td>${q.estimated_wait_minutes} mins</td>
        </tr>`
      )
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function toggleCanteenOpen() {
  const next = !adminState.canteen.is_open;
  const res = await apiRequest("/api/admin/queue/settings", { method: "PUT", body: { is_open: next } });
  showToast(res.message, "success");
  loadAdminQueue();
}

async function toggleCanteenPause() {
  const next = !adminState.canteen.is_paused;
  const res = await apiRequest("/api/admin/queue/settings", { method: "PUT", body: { is_paused: next } });
  showToast(res.message, "success");
  loadAdminQueue();
}

async function saveQueueParams() {
  try {
    const res = await apiRequest("/api/admin/queue/settings", {
      method: "PUT",
      body: {
        avg_prep_time_minutes: Number(document.getElementById("qm-avg-prep").value),
        active_counters: Number(document.getElementById("qm-counters").value),
      },
    });
    showToast(res.message, "success");
    loadAdminQueue();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// Menu Management
async function loadAdminMenu() {
  try {
    const data = await apiRequest("/api/admin/menu");
    adminState.menuCategories = data.categories;
    adminState.menuItems = data.items;
    adminState.inventoryItems = data.inventory;

    const tbody = document.getElementById("admin-menu-tbody");
    tbody.innerHTML = data.items
      .map(
        (m) => `
        <tr>
          <td><img src="${escapeHtml(m.image_url)}" alt="" style="width:48px; height:36px; object-fit:cover; border-radius:6px;"></td>
          <td><strong>${escapeHtml(m.name)}</strong><div style="font-size:0.78rem; color:var(--text-muted);">${escapeHtml(m.description)}</div></td>
          <td>${escapeHtml(m.category_name)}</td>
          <td><strong>${formatCurrency(m.price)}</strong></td>
          <td><span class="badge ${m.is_veg ? "badge-success" : "badge-error"}">${m.is_veg ? "Veg" : "Non-Veg"}</span></td>
          <td>
            <button class="btn btn-sm ${m.is_available ? "btn-success" : "btn-outline"}" onclick="toggleMenuAvail(${m.id}, ${!m.is_available})">
              ${m.is_available ? "Available" : "Unavailable"}
            </button>
          </td>
          <td>
            <div style="display:flex; gap:6px;">
              <button class="btn btn-outline btn-sm" onclick="openMenuModal(${m.id})">Edit</button>
              <button class="btn btn-danger btn-sm" onclick="deleteMenuItem(${m.id}, '${escapeHtml(m.name)}')">Delete</button>
            </div>
          </td>
        </tr>`
      )
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

function openMenuModal(itemId = null) {
  const catSel = document.getElementById("m-category");
  catSel.innerHTML = adminState.menuCategories.map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join("");

  const invSel = document.getElementById("m-inventory");
  invSel.innerHTML = `<option value="">-- None --</option>` + adminState.inventoryItems.map((i) => `<option value="${i.id}">${escapeHtml(i.item_name)} (${i.quantity})</option>`).join("");

  document.getElementById("menu-item-form").reset();
  if (itemId) {
    const item = adminState.menuItems.find((m) => m.id === itemId);
    document.getElementById("menu-modal-title").textContent = "Edit Food Item";
    document.getElementById("m-id").value = item.id;
    document.getElementById("m-name").value = item.name;
    document.getElementById("m-category").value = item.category_id;
    document.getElementById("m-price").value = item.price;
    document.getElementById("m-prep").value = item.prep_time_minutes;
    document.getElementById("m-desc").value = item.description;
    document.getElementById("m-inventory").value = item.inventory_id || "";
    document.getElementById("m-veg").checked = Boolean(item.is_veg);
    document.getElementById("m-avail").checked = Boolean(item.is_available);
  } else {
    document.getElementById("menu-modal-title").textContent = "Add Food Item";
    document.getElementById("m-id").value = "";
  }
  document.getElementById("menu-modal").classList.add("open");
}

function closeMenuModal() {
  document.getElementById("menu-modal").classList.remove("open");
}

document.getElementById("menu-item-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = document.getElementById("m-id").value;
  const fd = new FormData();
  fd.append("name", document.getElementById("m-name").value.trim());
  fd.append("category_id", document.getElementById("m-category").value);
  fd.append("price", document.getElementById("m-price").value);
  fd.append("prep_time_minutes", document.getElementById("m-prep").value);
  fd.append("description", document.getElementById("m-desc").value.trim());
  fd.append("inventory_id", document.getElementById("m-inventory").value);
  fd.append("is_veg", document.getElementById("m-veg").checked ? "1" : "0");
  fd.append("is_available", document.getElementById("m-avail").checked ? "1" : "0");

  const imgInput = document.getElementById("m-image");
  if (imgInput.files && imgInput.files[0]) {
    fd.append("image", imgInput.files[0]);
  }

  try {
    const res = await apiRequest(id ? `/api/admin/menu/${id}` : "/api/admin/menu", {
      method: id ? "PUT" : "POST",
      body: fd,
    });
    showToast(res.message, "success");
    closeMenuModal();
    loadAdminMenu();
  } catch (err) {
    showToast(err.message, "error");
  }
});

async function toggleMenuAvail(id, nextAvail) {
  try {
    const res = await apiRequest(`/api/admin/menu/${id}`, {
      method: "PUT",
      body: { is_available: nextAvail },
    });
    showToast(res.message, "success");
    loadAdminMenu();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function deleteMenuItem(id, name) {
  if (!confirm(`Delete '${name}' from menu?`)) return;
  try {
    const res = await apiRequest(`/api/admin/menu/${id}`, { method: "DELETE" });
    showToast(res.message, "success");
    loadAdminMenu();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// Inventory Management
async function loadAdminInventory() {
  try {
    const data = await apiRequest("/api/admin/inventory");
    adminState.inventoryItems = data.inventory;
    const tbody = document.getElementById("admin-inventory-tbody");
    tbody.innerHTML = data.inventory
      .map((inv) => {
        let badge = `<span class="badge badge-success">In Stock</span>`;
        if (inv.is_out_of_stock || inv.quantity === 0) {
          badge = `<span class="badge badge-error">Out of Stock</span>`;
        } else if (inv.is_low_stock) {
          badge = `<span class="badge badge-warning">Low Stock</span>`;
        }
        return `
        <tr>
          <td><strong>${escapeHtml(inv.item_name)}</strong></td>
          <td><strong>${inv.quantity}</strong> ${escapeHtml(inv.unit)}</td>
          <td>&le; ${inv.low_stock_threshold} ${escapeHtml(inv.unit)}</td>
          <td>${badge}</td>
          <td>${inv.linked_menu_count}</td>
          <td>
            <div style="display:flex; gap:6px;">
              <button class="btn btn-outline btn-sm" onclick="openInventoryModal(${inv.id})">Update</button>
              <button class="btn btn-danger btn-sm" onclick="deleteInventory(${inv.id}, '${escapeHtml(inv.item_name)}')">Delete</button>
            </div>
          </td>
        </tr>`;
      })
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

function openInventoryModal(invId = null) {
  document.getElementById("inventory-form").reset();
  if (invId) {
    const inv = adminState.inventoryItems.find((i) => i.id === invId);
    document.getElementById("inv-modal-title").textContent = "Update Inventory";
    document.getElementById("inv-id").value = inv.id;
    document.getElementById("inv-name").value = inv.item_name;
    document.getElementById("inv-qty").value = inv.quantity;
    document.getElementById("inv-unit").value = inv.unit;
    document.getElementById("inv-thresh").value = inv.low_stock_threshold;
    document.getElementById("inv-oos").checked = Boolean(inv.is_out_of_stock);
  } else {
    document.getElementById("inv-modal-title").textContent = "Add Inventory Item";
    document.getElementById("inv-id").value = "";
  }
  document.getElementById("inventory-modal").classList.add("open");
}

function closeInventoryModal() {
  document.getElementById("inventory-modal").classList.remove("open");
}

document.getElementById("inventory-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = document.getElementById("inv-id").value;
  const payload = {
    item_name: document.getElementById("inv-name").value.trim(),
    quantity: Number(document.getElementById("inv-qty").value),
    unit: document.getElementById("inv-unit").value.trim(),
    low_stock_threshold: Number(document.getElementById("inv-thresh").value),
    is_out_of_stock: document.getElementById("inv-oos").checked,
  };
  try {
    const res = await apiRequest(id ? `/api/admin/inventory/${id}` : "/api/admin/inventory", {
      method: id ? "PUT" : "POST",
      body: payload,
    });
    showToast(res.message, "success");
    closeInventoryModal();
    loadAdminInventory();
  } catch (err) {
    showToast(err.message, "error");
  }
});

async function deleteInventory(id, name) {
  if (!confirm(`Delete inventory '${name}'?`)) return;
  try {
    const res = await apiRequest(`/api/admin/inventory/${id}`, { method: "DELETE" });
    showToast(res.message, "success");
    loadAdminInventory();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// Analytics
async function loadAnalytics() {
  const range = document.getElementById("analytics-range").value;
  try {
    const data = await apiRequest(`/api/admin/analytics?range=${range}`);
    const s = data.summary;
    document.getElementById("an-total-orders").textContent = s.total_orders;
    document.getElementById("an-revenue").textContent = formatCurrency(s.total_revenue);
    document.getElementById("an-avg-prep").textContent = `${s.avg_prep_time}m`;
    document.getElementById("an-cancelled").textContent = `${s.cancelled_orders} (${s.cancellation_rate}%)`;

    const ds = data.charts.daily_series;
    renderChart("anTrend", "an-chart-trend", {
      type: "line",
      data: {
        labels: ds.map((d) => d.day),
        datasets: [
          { label: "Revenue (₹)", data: ds.map((d) => d.revenue), borderColor: "#16A34A", tension: 0.3 },
          { label: "Orders", data: ds.map((d) => d.orders), borderColor: "#2563EB", tension: 0.3 },
        ],
      },
    });

    const ph = data.charts.peak_hours;
    renderChart("anHours", "an-chart-hours", {
      type: "bar",
      data: {
        labels: ph.map((p) => p.hour_label),
        datasets: [{ label: "Orders", data: ph.map((p) => p.orders), backgroundColor: "#FCA311", borderRadius: 6 }],
      },
    });

    const sb = data.charts.status_breakdown;
    renderChart("anStatus", "an-chart-status", {
      type: "doughnut",
      data: {
        labels: sb.map((x) => x.status),
        datasets: [{ data: sb.map((x) => x.count), backgroundColor: ["#2563EB", "#FCA311", "#16A34A", "#14213D", "#DC2626", "#64748B"] }],
      },
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

// Students
let adminStudentsCache = [];
let adminDelStuTimers = { exp: null, cd: null };

async function loadAdminStudents() {
  const q = document.getElementById("student-search-input").value.trim();
  try {
    const data = await apiRequest(`/api/admin/students?q=${encodeURIComponent(q)}`);
    adminStudentsCache = data.students;
    const tbody = document.getElementById("admin-students-tbody");
    if (data.students.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" class="empty-state">No students found.</td></tr>`;
      return;
    }
    tbody.innerHTML = data.students
      .map(
        (s) => `
        <tr>
          <td><strong>${escapeHtml(s.student_id)}</strong></td>
          <td>${escapeHtml(s.name)}</td>
          <td>${escapeHtml(s.email)}</td>
          <td>${escapeHtml(s.phone)}</td>
          <td>${s.order_count}</td>
          <td>${formatCurrency(s.total_spent)}</td>
          <td><span class="badge ${s.is_active ? "badge-success" : "badge-error"}">${s.is_active ? "Active" : "Inactive"}</span></td>
          <td>
            <div style="display:flex; flex-wrap:wrap; gap:6px;">
              <button class="btn btn-outline btn-sm" onclick="viewStudentProfile(${s.id})">View Profile</button>
              <button class="btn btn-outline btn-sm" onclick="viewStudentOrders(${s.id})">Order History</button>
              <button class="btn btn-sm ${s.is_active ? "btn-accent" : "btn-success"}" onclick="toggleStudentActive(${s.id}, '${escapeHtml(s.name)}')">
                ${s.is_active ? "Deactivate" : "Activate"}
              </button>
              <button class="btn btn-danger btn-sm" onclick="openAdminDeleteStudentModal(${s.id})">Delete Account</button>
            </div>
          </td>
        </tr>`
      )
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

function viewStudentProfile(studentId) {
  const s = adminStudentsCache.find((x) => x.id === studentId);
  if (!s) return;
  document.getElementById("stu-prof-title").textContent = `${s.name} (${s.student_id})`;
  document.getElementById("stu-prof-body").innerHTML = `
    <div style="display:grid; gap:10px; font-size:0.92rem; margin-bottom:18px;">
      <div><strong>Full Name:</strong> ${escapeHtml(s.name)}</div>
      <div><strong>Student ID:</strong> ${escapeHtml(s.student_id)}</div>
      <div><strong>Email:</strong> ${escapeHtml(s.email)}</div>
      <div><strong>Phone:</strong> ${escapeHtml(s.phone)}</div>
      <div><strong>Status:</strong> <span class="badge ${s.is_active ? "badge-success" : "badge-error"}">${s.is_active ? "Active" : "Inactive"}</span></div>
      <div><strong>Total Orders:</strong> ${s.order_count} &bull; <strong>Total Spent:</strong> ${formatCurrency(s.total_spent)}</div>
      <div><strong>Joined:</strong> ${escapeHtml(s.created_at)}</div>
    </div>
    <div style="display:flex; flex-wrap:wrap; gap:8px;">
      <button class="btn btn-outline btn-sm" onclick="closeStudentProfileModal(); viewStudentOrders(${s.id});">View Order History</button>
      <button class="btn btn-sm ${s.is_active ? "btn-accent" : "btn-success"}" onclick="closeStudentProfileModal(); toggleStudentActive(${s.id}, '${escapeHtml(s.name)}');">
        ${s.is_active ? "Deactivate Account" : "Activate Account"}
      </button>
      <button class="btn btn-danger btn-sm" onclick="closeStudentProfileModal(); openAdminDeleteStudentModal(${s.id});">Delete Account</button>
    </div>
  `;
  document.getElementById("student-profile-modal").classList.add("open");
}

function closeStudentProfileModal() {
  document.getElementById("student-profile-modal").classList.remove("open");
}

function openAdminDeleteStudentModal(studentId) {
  const s = adminStudentsCache.find((x) => x.id === studentId);
  if (!s) return;
  document.getElementById("admin-delete-student-form").reset();
  document.getElementById("adm-del-stu-id").value = s.id;
  document.getElementById("adm-del-stu-name").textContent = s.name;
  document.getElementById("adm-del-stu-roll").textContent = s.student_id;
  document.getElementById("adm-del-otp-box").style.display = "none";
  document.getElementById("adm-del-send-otp-btn").disabled = false;
  document.getElementById("admin-delete-student-modal").classList.add("open");
}

function closeAdminDeleteStudentModal() {
  clearInterval(adminDelStuTimers.exp);
  clearInterval(adminDelStuTimers.cd);
  document.getElementById("admin-delete-student-modal").classList.remove("open");
}

function startAdminDeleteStudentTimers(expSec, cdSec) {
  clearInterval(adminDelStuTimers.exp);
  clearInterval(adminDelStuTimers.cd);

  let exp = expSec;
  const expEl = document.getElementById("adm-del-expiry");
  adminDelStuTimers.exp = setInterval(() => {
    const m = String(Math.floor(exp / 60)).padStart(2, "0");
    const s = String(exp % 60).padStart(2, "0");
    expEl.textContent = exp > 0 ? `${m}:${s}` : "Expired";
    if (exp <= 0) clearInterval(adminDelStuTimers.exp);
    exp--;
  }, 1000);

  let cd = cdSec;
  const cdEl = document.getElementById("adm-del-cd");
  const btn = document.getElementById("adm-del-send-otp-btn");
  btn.disabled = true;
  adminDelStuTimers.cd = setInterval(() => {
    if (cd <= 0) {
      clearInterval(adminDelStuTimers.cd);
      btn.disabled = false;
      cdEl.textContent = "Can resend OTP now";
    } else {
      cdEl.textContent = `Resend in ${cd}s`;
      cd--;
    }
  }, 1000);
}

async function sendAdminDeleteStudentOtp() {
  if (!document.getElementById("adm-del-confirm-check").checked) {
    showToast("Please confirm permanent deletion first.", "warning");
    return;
  }
  const stuId = document.getElementById("adm-del-stu-id").value;
  const btn = document.getElementById("adm-del-send-otp-btn");
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> Sending OTP...`;

  try {
    const res = await apiRequest(`/api/admin/students/${stuId}/delete-otp`, { method: "POST" });
    showToast(res.message, "success");
    document.getElementById("adm-del-otp-box").style.display = "block";
    startAdminDeleteStudentTimers(res.expires_in_seconds || 300, res.cooldown_seconds || 60);
  } catch (err) {
    showToast(err.message, "error");
    btn.disabled = false;
  } finally {
    btn.innerHTML = `<i class="fa-solid fa-paper-plane"></i> Send 6-Digit OTP to Admin Email`;
  }
}

document.getElementById("admin-delete-student-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const stuId = document.getElementById("adm-del-stu-id").value;
  const otp = document.getElementById("adm-del-otp").value.trim();
  const btn = document.getElementById("adm-del-submit-btn");
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> Deleting...`;

  try {
    const res = await apiRequest(`/api/admin/students/${stuId}`, {
      method: "DELETE",
      body: { otp },
    });
    showToast(res.message, "success");
    closeAdminDeleteStudentModal();
    loadAdminStudents();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.innerHTML = `<i class="fa-solid fa-trash-can"></i> Verify OTP &amp; Delete Student Account`;
  }
});

async function viewStudentOrders(studentId) {
  try {
    const data = await apiRequest(`/api/admin/students/${studentId}/orders`);
    document.getElementById("stu-modal-title").textContent = `${data.student.name} (${data.student.student_id})`;
    const body = document.getElementById("stu-modal-body");
    if (data.orders.length === 0) {
      body.innerHTML = `<div class="empty-state">This student has no orders yet.</div>`;
    } else {
      body.innerHTML = `
        <table class="data-table">
          <thead><tr><th>Token</th><th>Order</th><th>Items</th><th>Total</th><th>Status</th></tr></thead>
          <tbody>
            ${data.orders
              .map(
                (o) => `
                <tr>
                  <td><strong>${escapeHtml(o.token_number)}</strong></td>
                  <td>${escapeHtml(o.order_code)}</td>
                  <td>${o.items.map((i) => `${i.quantity}x ${escapeHtml(i.item_name)}`).join(", ")}</td>
                  <td>${formatCurrency(o.total_amount)}</td>
                  <td>${statusBadge(o.status)}</td>
                </tr>`
              )
              .join("")}
          </tbody>
        </table>`;
    }
    document.getElementById("student-orders-modal").classList.add("open");
  } catch (err) {
    showToast(err.message, "error");
  }
}

function closeStudentOrdersModal() {
  document.getElementById("student-orders-modal").classList.remove("open");
}

async function toggleStudentActive(id, name) {
  if (!confirm(`Change account status for ${name}?`)) return;
  try {
    const res = await apiRequest(`/api/admin/students/${id}/toggle-active`, { method: "PUT" });
    showToast(res.message, "success");
    loadAdminStudents();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// Admin Account & Security (OTP-Verified Username & Password Changes)
const adminOtpTimers = {
  change_username: { exp: null, cd: null },
  change_password: { exp: null, cd: null },
};

async function loadAdminSecurity() {
  try {
    const data = await apiRequest("/api/admin/security/status");
    const ad = data.admin;
    document.getElementById("sec-admin-email").textContent = ad.email;
    document.getElementById("sec-current-username").textContent = ad.username;
    document.getElementById("default-pw-banner").style.display = ad.is_default_password ? "block" : "none";

    const tbody = document.getElementById("sec-audit-tbody");
    if (!data.audit_logs || data.audit_logs.length === 0) {
      tbody.innerHTML = `<tr><td colspan="4" class="empty-state">No security events recorded yet.</td></tr>`;
    } else {
      tbody.innerHTML = data.audit_logs
        .map(
          (l) => `
          <tr>
            <td style="font-size:0.82rem;">${escapeHtml(l.created_at)}</td>
            <td><span class="badge ${l.action.includes("FAILED") ? "badge-error" : "badge-info"}">${escapeHtml(l.action)}</span></td>
            <td>${escapeHtml(l.details)}</td>
            <td style="font-size:0.82rem; color:var(--text-muted);">${escapeHtml(l.ip_address || "-")}</td>
          </tr>`
        )
        .join("");
    }
  } catch (err) {
    showToast(err.message, "error");
  }
}

function startAdminSecTimers(action, expSec, cdSec) {
  const prefix = action === "change_username" ? "sec-user" : "sec-pw";
  clearInterval(adminOtpTimers[action].exp);
  clearInterval(adminOtpTimers[action].cd);

  let exp = expSec;
  const expEl = document.getElementById(`${prefix}-expiry`);
  adminOtpTimers[action].exp = setInterval(() => {
    const m = String(Math.floor(exp / 60)).padStart(2, "0");
    const s = String(exp % 60).padStart(2, "0");
    expEl.textContent = exp > 0 ? `${m}:${s}` : "Expired";
    if (exp <= 0) clearInterval(adminOtpTimers[action].exp);
    exp--;
  }, 1000);

  let cd = cdSec;
  const cdEl = document.getElementById(`${prefix}-cd`);
  const btn = document.getElementById(`${prefix}-send-otp-btn`);
  btn.disabled = true;
  adminOtpTimers[action].cd = setInterval(() => {
    if (cd <= 0) {
      clearInterval(adminOtpTimers[action].cd);
      btn.disabled = false;
      cdEl.textContent = "Can resend OTP now";
    } else {
      cdEl.textContent = `Resend in ${cd}s`;
      cd--;
    }
  }, 1000);
}

async function sendAdminSecurityOtp(action) {
  const isUser = action === "change_username";
  const btn = document.getElementById(isUser ? "sec-user-send-otp-btn" : "sec-pw-send-otp-btn");
  const payload = { action };

  if (isUser) {
    payload.new_username = document.getElementById("sec-new-username").value.trim();
  } else {
    payload.new_password = document.getElementById("sec-new-pw").value;
    payload.confirm_password = document.getElementById("sec-confirm-pw").value;
  }

  btn.disabled = true;
  const origHtml = btn.innerHTML;
  btn.innerHTML = `<span class="spinner"></span> Sending OTP...`;

  try {
    const res = await apiRequest("/api/admin/security/send-otp", {
      method: "POST",
      body: payload,
    });
    showToast(res.message, "success");
    document.getElementById(isUser ? "sec-user-otp-box" : "sec-pw-otp-box").style.display = "block";
    startAdminSecTimers(action, res.expires_in_seconds || 300, res.cooldown_seconds || 60);
  } catch (err) {
    showToast(err.message, "error");
    btn.disabled = false;
  } finally {
    btn.innerHTML = origHtml;
  }
}

document.getElementById("sec-username-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("sec-user-verify-btn");
  btn.disabled = true;
  try {
    const res = await apiRequest("/api/admin/security/change-username", {
      method: "PUT",
      body: {
        new_username: document.getElementById("sec-new-username").value.trim(),
        otp: document.getElementById("sec-user-otp").value.trim(),
      },
    });
    showToast(res.message, "success");
    e.target.reset();
    document.getElementById("sec-user-otp-box").style.display = "none";
    loadAdminSecurity();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("sec-password-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("sec-pw-verify-btn");
  btn.disabled = true;
  try {
    const res = await apiRequest("/api/admin/security/change-password", {
      method: "PUT",
      body: {
        new_password: document.getElementById("sec-new-pw").value,
        confirm_password: document.getElementById("sec-confirm-pw").value,
        otp: document.getElementById("sec-pw-otp").value.trim(),
      },
    });
    showToast(res.message, "success");
    setTimeout(() => {
      window.location.href = "/admin/login";
    }, 1200);
  } catch (err) {
    showToast(err.message, "error");
    btn.disabled = false;
  }
});

// Settings
async function loadAdminSettings() {
  try {
    const [sRes, pRes] = await Promise.all([apiRequest("/api/admin/settings"), apiRequest("/api/admin/profile")]);
    const st = sRes.settings;
    document.getElementById("set-canteen-name").value = st.canteen_name;
    document.getElementById("set-hours").value = st.operating_hours;
    document.getElementById("set-prep").value = st.avg_prep_time_minutes;
    document.getElementById("set-counters").value = st.active_counters;
    document.getElementById("set-notify").checked = Boolean(st.notify_on_ready);

    const ad = pRes.admin;
    document.getElementById("set-admin-name").value = ad.name;
    document.getElementById("set-admin-email").value = ad.email;
    document.getElementById("topbar-admin-name").textContent = ad.name;
  } catch (err) {
    showToast(err.message, "error");
  }
}

document.getElementById("canteen-settings-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await apiRequest("/api/admin/settings", {
      method: "PUT",
      body: {
        canteen_name: document.getElementById("set-canteen-name").value.trim(),
        operating_hours: document.getElementById("set-hours").value.trim(),
        avg_prep_time_minutes: Number(document.getElementById("set-prep").value),
        active_counters: Number(document.getElementById("set-counters").value),
        notify_on_ready: document.getElementById("set-notify").checked,
      },
    });
    showToast(res.message, "success");
  } catch (err) {
    showToast(err.message, "error");
  }
});

document.getElementById("admin-profile-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await apiRequest("/api/admin/profile", {
      method: "PUT",
      body: {
        name: document.getElementById("set-admin-name").value.trim(),
      },
    });
    document.getElementById("topbar-admin-name").textContent = res.admin.name;
    showToast(res.message, "success");
  } catch (err) {
    showToast(err.message, "error");
  }
});

async function adminLogout() {
  await apiRequest("/api/auth/admin/logout", { method: "POST" });
  window.location.href = "/admin/login";
}

// Initial boot & 5-second auto-refresh on live views
loadAdminDashboard();
apiRequest("/api/admin/profile").then((r) => {
  document.getElementById("topbar-admin-name").textContent = r.admin.name;
  document.getElementById("default-pw-banner").style.display = r.admin.is_default_password ? "block" : "none";
}).catch(() => {});

setInterval(() => {
  if (adminState.currentSection === "orders") loadAdminOrders();
  if (adminState.currentSection === "queue") loadAdminQueue();
  if (adminState.currentSection === "dashboard") loadAdminDashboard();
}, 5000);

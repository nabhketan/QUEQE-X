let pendingRegData = null;
let expiryInterval = null;
let cooldownInterval = null;

function switchAuthTab(tab) {
  const loginForm = document.getElementById("login-form");
  const regForm = document.getElementById("register-form");
  const otpForm = document.getElementById("otp-verify-form");
  const forgotForm = document.getElementById("forgot-form");
  const tabLogin = document.getElementById("tab-login");
  const tabReg = document.getElementById("tab-register");

  loginForm.style.display = tab === "login" ? "block" : "none";
  regForm.style.display = tab === "register" ? "block" : "none";
  otpForm.style.display = tab === "otp" ? "block" : "none";
  forgotForm.style.display = tab === "forgot" ? "block" : "none";

  tabLogin.classList.toggle("active", tab === "login");
  tabReg.classList.toggle("active", tab === "register" || tab === "otp");
}

function backToRegisterDetails() {
  switchAuthTab("register");
}

function startOtpTimers(expiresInSec, cooldownSec) {
  clearInterval(expiryInterval);
  clearInterval(cooldownInterval);

  let expRemaining = expiresInSec;
  const expEl = document.getElementById("otp-expiry-timer");
  const updateExp = () => {
    const m = String(Math.floor(expRemaining / 60)).padStart(2, "0");
    const s = String(expRemaining % 60).padStart(2, "0");
    expEl.textContent = `${m}:${s}`;
    if (expRemaining <= 0) {
      clearInterval(expiryInterval);
      expEl.textContent = "Expired";
    }
    expRemaining--;
  };
  updateExp();
  expiryInterval = setInterval(updateExp, 1000);

  let cdRemaining = cooldownSec;
  const resendBtn = document.getElementById("resend-otp-btn");
  const cdText = document.getElementById("otp-cooldown-text");
  resendBtn.disabled = true;

  const updateCd = () => {
    if (cdRemaining <= 0) {
      clearInterval(cooldownInterval);
      resendBtn.disabled = false;
      cdText.textContent = "You can resend OTP now";
    } else {
      cdText.textContent = `Resend in ${cdRemaining}s`;
      cdRemaining--;
    }
  };
  updateCd();
  cooldownInterval = setInterval(updateCd, 1000);
}

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("login-submit-btn");
  btn.disabled = true;
  try {
    await apiRequest("/api/auth/student/login", {
      method: "POST",
      body: {
        identifier: document.getElementById("login-identifier").value.trim(),
        password: document.getElementById("login-password").value,
      },
    });
    showToast("Welcome back! Redirecting to dashboard...", "success");
    window.location.href = "/student/app";
  } catch (err) {
    showToast(err.message, "error");
    btn.disabled = false;
  }
});

document.getElementById("register-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const pw = document.getElementById("reg-password").value;
  const confirmPw = document.getElementById("reg-confirm-password").value;
  if (pw !== confirmPw) {
    showToast("Password and Confirm Password do not match.", "error");
    return;
  }

  pendingRegData = {
    name: document.getElementById("reg-name").value.trim(),
    student_id: document.getElementById("reg-sid").value.trim(),
    email: document.getElementById("reg-email").value.trim(),
    phone: document.getElementById("reg-phone").value.trim(),
    password: pw,
    confirm_password: confirmPw,
  };

  const btn = document.getElementById("send-otp-btn");
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> Sending OTP...`;
  try {
    const res = await apiRequest("/api/auth/student/send-otp", {
      method: "POST",
      body: pendingRegData,
    });
    showToast(res.message, "success");
    document.getElementById("otp-target-email").textContent = pendingRegData.email;
    document.getElementById("reg-otp-input").value = "";
    switchAuthTab("otp");
    startOtpTimers(res.expires_in_seconds || 300, res.cooldown_seconds || 60);
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.innerHTML = `<i class="fa-solid fa-paper-plane"></i> Send OTP to Verify Email`;
  }
});

async function resendStudentOtp() {
  if (!pendingRegData) return;
  const btn = document.getElementById("resend-otp-btn");
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> Sending...`;
  try {
    const res = await apiRequest("/api/auth/student/send-otp", {
      method: "POST",
      body: pendingRegData,
    });
    showToast(res.message, "success");
    startOtpTimers(res.expires_in_seconds || 300, res.cooldown_seconds || 60);
  } catch (err) {
    showToast(err.message, "error");
    btn.disabled = false;
  } finally {
    btn.innerHTML = `<i class="fa-solid fa-rotate-right"></i> Resend OTP`;
  }
}

document.getElementById("otp-verify-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!pendingRegData) return;
  const otp = document.getElementById("reg-otp-input").value.trim();
  const btn = document.getElementById("verify-otp-btn");
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> Verifying...`;

  try {
    const res = await apiRequest("/api/auth/student/verify-register", {
      method: "POST",
      body: { ...pendingRegData, otp },
    });
    clearInterval(expiryInterval);
    clearInterval(cooldownInterval);
    showToast(res.message, "success");
    window.location.href = "/student/app";
  } catch (err) {
    showToast(err.message, "error");
    btn.disabled = false;
    btn.innerHTML = `<i class="fa-solid fa-circle-check"></i> Verify OTP &amp; Complete Registration`;
  }
});

document.getElementById("forgot-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await apiRequest("/api/auth/student/forgot-password", {
      method: "POST",
      body: {
        email: document.getElementById("fp-email").value.trim(),
        student_id: document.getElementById("fp-sid").value.trim(),
        new_password: document.getElementById("fp-new-pw").value,
      },
    });
    showToast(res.message, "success");
    switchAuthTab("login");
  } catch (err) {
    showToast(err.message, "error");
  }
});

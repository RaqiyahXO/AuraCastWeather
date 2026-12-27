/* AuraCast Frontend Interactions:
   - Transparent-to-blur sticky header
   - Rotating hero banner photography (every 6s)
   - Settings panel (language & light/dark theme with instant preview + cookie save)
   - Client-side Sign Up validation & Password suggestion generator
   - Toast auto-dismiss & mobile navigation
*/

document.addEventListener("DOMContentLoaded", () => {
  // 1. Header blur on scroll
  const header = document.getElementById("siteHeader");
  if (header) {
    const onScroll = () => {
      if (window.scrollY > 40) {
        header.classList.add("scrolled");
      } else {
        header.classList.remove("scrolled");
      }
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  // 2. Mobile menu toggle
  const mobileBtn = document.getElementById("mobileMenuBtn");
  const navLinks = document.getElementById("navLinks");
  if (mobileBtn && navLinks) {
    const setMenuOpen = (isOpen) => {
      navLinks.classList.toggle("open", isOpen);
      mobileBtn.setAttribute("aria-expanded", String(isOpen));
    };
    mobileBtn.addEventListener("click", () => {
      setMenuOpen(!navLinks.classList.contains("open"));
    });
    navLinks.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", () => setMenuOpen(false));
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") setMenuOpen(false);
    });
    const desktopQuery = window.matchMedia("(min-width: 901px)");
    const closeOnDesktop = (event) => {
      if (event.matches) setMenuOpen(false);
    };
    if (desktopQuery.addEventListener) {
      desktopQuery.addEventListener("change", closeOnDesktop);
    } else {
      desktopQuery.addListener(closeOnDesktop);
    }
  }

  // 3. Settings panel dropdown
  const settingsBtn = document.getElementById("settingsToggleBtn");
  const settingsPanel = document.getElementById("settingsPanel");
  if (settingsBtn && settingsPanel) {
    settingsBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      settingsPanel.classList.toggle("open");
    });
    document.addEventListener("click", (e) => {
      if (!settingsPanel.contains(e.target) && !settingsBtn.contains(e.target)) {
        settingsPanel.classList.remove("open");
      }
    });
  }

  // 4. Instant theme toggle preview
  const themeButtons = document.querySelectorAll("[data-set-theme]");
  const themeInput = document.getElementById("prefThemeInput");
  themeButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const nextTheme = btn.dataset.setTheme;
      document.documentElement.setAttribute("data-theme", nextTheme);
      localStorage.setItem("auracast_theme", nextTheme);
      if (themeInput) themeInput.value = nextTheme;
      themeButtons.forEach((b) => b.classList.toggle("active", b.dataset.setTheme === nextTheme));
    });
  });

  // Apply stored theme fallback if cookie didn't override
  const savedTheme = localStorage.getItem("auracast_theme");
  if (savedTheme && (savedTheme === "light" || savedTheme === "dark") && !document.documentElement.dataset.themeServer) {
    document.documentElement.setAttribute("data-theme", savedTheme);
  }

  // 5. Rotating hero banner background photos (cross-fade every 6 seconds)
  const slides = document.querySelectorAll(".hero-slide");
  const dots = document.querySelectorAll(".hero-dot");
  if (slides.length > 1) {
    let idx = 0;
    const goTo = (nextIdx) => {
      slides[idx].classList.remove("active");
      if (dots[idx]) dots[idx].classList.remove("active");
      idx = nextIdx % slides.length;
      slides[idx].classList.add("active");
      if (dots[idx]) dots[idx].classList.add("active");
    };
    let timer = setInterval(() => goTo(idx + 1), 6000);
    dots.forEach((dot, i) => {
      dot.addEventListener("click", () => {
        clearInterval(timer);
        goTo(i);
        timer = setInterval(() => goTo(idx + 1), 6000);
      });
    });
  }

  // 6. Auto-dismiss toasts
  document.querySelectorAll(".toast").forEach((toast) => {
    const closeBtn = toast.querySelector("[data-close-toast]");
    if (closeBtn) closeBtn.addEventListener("click", () => toast.remove());
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transition = "opacity 0.35s ease";
      setTimeout(() => toast.remove(), 350);
    }, 6500);
  });

  // 7. Password suggestion generator & client-side sign-up validation
  const useSuggestedBtn = document.getElementById("useSuggestedPasswordBtn");
  const refreshSuggestedBtn = document.getElementById("refreshSuggestedPasswordBtn");
  const suggestedText = document.getElementById("suggestedPasswordText");
  const pwdInput = document.getElementById("id_password");
  const confirmInput = document.getElementById("id_confirm_password");

  const applySuggested = () => {
    if (suggestedText && pwdInput && confirmInput) {
      const val = suggestedText.textContent.trim();
      pwdInput.value = val;
      confirmInput.value = val;
      pwdInput.type = "text";
      confirmInput.type = "text";
    }
  };
  if (useSuggestedBtn) useSuggestedBtn.addEventListener("click", applySuggested);

  if (refreshSuggestedBtn && suggestedText) {
    refreshSuggestedBtn.addEventListener("click", async () => {
      try {
        const res = await fetch("/api/suggest-password/");
        if (res.ok) {
          const data = await res.json();
          suggestedText.textContent = data.password;
        }
      } catch (_err) {
        // Silent fallback if offline
      }
    });
  }

  const signupForm = document.getElementById("signupForm");
  if (signupForm) {
    const alertBox = document.getElementById("clientFormAlert");
    const showError = (fieldEl, msg) => {
      fieldEl.classList.add("is-invalid");
      let err = fieldEl.parentElement.querySelector(".client-error");
      if (!err) {
        err = document.createElement("div");
        err.className = "field-error client-error";
        fieldEl.parentElement.appendChild(err);
      }
      err.textContent = msg;
    };
    const clearErrors = () => {
      signupForm.querySelectorAll(".is-invalid").forEach((el) => el.classList.remove("is-invalid"));
      signupForm.querySelectorAll(".client-error").forEach((el) => el.remove());
      if (alertBox) alertBox.style.display = "none";
    };

    signupForm.addEventListener("submit", (e) => {
      clearErrors();
      const userEl = document.getElementById("id_username");
      const emailEl = document.getElementById("id_email");
      let valid = true;

      if (userEl && !/^[a-zA-Z0-9_]{3,20}$/.test(userEl.value.trim())) {
        showError(userEl, "Username must be 3–20 letters, numbers, or underscores.");
        valid = false;
      }
      if (emailEl && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailEl.value.trim())) {
        showError(emailEl, "Please enter a valid email address.");
        valid = false;
      }
      if (pwdInput) {
        const p = pwdInput.value;
        if (p.length < 8 || !/[A-Za-z]/.test(p) || !/\d/.test(p)) {
          showError(pwdInput, "Password must be 8+ characters with at least one letter and one number.");
          valid = false;
        }
      }
      if (confirmInput && pwdInput && confirmInput.value !== pwdInput.value) {
        showError(confirmInput, "Passwords do not match.");
        valid = false;
      }
      if (!valid) {
        e.preventDefault();
        if (alertBox) {
          alertBox.textContent = "Please fix the highlighted fields below before continuing.";
          alertBox.style.display = "flex";
        }
      }
    });
  }
});

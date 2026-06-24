const root = document.documentElement;
const savedTheme = localStorage.getItem("qrshield-theme");
if (savedTheme) root.dataset.theme = savedTheme;

const syncThemeButtons = () => {
  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
    button.textContent = root.dataset.theme === "light" ? "Dark" : "Light";
  });
};
syncThemeButtons();

document.addEventListener("pointermove", (event) => {
  const x = `${event.clientX}px`;
  const y = `${event.clientY}px`;
  root.style.setProperty("--mx", x);
  root.style.setProperty("--my", y);
});

document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
  button.addEventListener("click", () => {
    root.dataset.theme = root.dataset.theme === "light" ? "" : "light";
    if (root.dataset.theme) {
      localStorage.setItem("qrshield-theme", root.dataset.theme);
    } else {
      localStorage.removeItem("qrshield-theme");
    }
    syncThemeButtons();
    window.showToast?.("Theme updated");
  });
});

const navToggle = document.querySelector("[data-nav-toggle]");
const navLinks = document.querySelector("[data-nav-links]");
navToggle?.addEventListener("click", () => navLinks?.classList.toggle("open"));

let lastScroll = 0;
const navbar = document.getElementById("navbar");
window.addEventListener("scroll", () => {
  const current = window.scrollY;
  navbar?.classList.toggle("nav-hidden", current > lastScroll && current > 120);
  lastScroll = current;
});

const revealObserver = new IntersectionObserver((entries) => {
  entries.forEach((entry) => {
    if (entry.isIntersecting) entry.target.classList.add("visible");
  });
}, { threshold: 0.12 });
document.querySelectorAll(".reveal").forEach((element) => revealObserver.observe(element));

document.querySelectorAll("[data-tilt]").forEach((card) => {
  card.addEventListener("pointermove", (event) => {
    const rect = card.getBoundingClientRect();
    const px = (event.clientX - rect.left) / rect.width - 0.5;
    const py = (event.clientY - rect.top) / rect.height - 0.5;
    card.style.transform = `perspective(900px) rotateX(${py * -7}deg) rotateY(${px * 9}deg) translateY(-4px)`;
  });
  card.addEventListener("pointerleave", () => {
    card.style.transform = "";
  });
});

document.querySelectorAll(".magnetic, .btn").forEach((button) => {
  button.addEventListener("pointermove", (event) => {
    const rect = button.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;
    button.style.setProperty("--bx", `${x}px`);
    button.style.setProperty("--by", `${y}px`);
    if (button.classList.contains("magnetic")) {
      button.style.transform = `translate(${(x / rect.width - 0.5) * 8}px, ${(y / rect.height - 0.5) * 8}px)`;
    }
  });
  button.addEventListener("pointerleave", () => {
    button.style.transform = "";
  });
});

window.showToast = (message, type = "info") => {
  const zone = document.querySelector("[data-toast-zone]");
  if (!zone) return;
  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  toast.textContent = message;
  zone.appendChild(toast);
  setTimeout(() => toast.remove(), 4200);
};

/* =====================================================================
   main.js - site-wide behaviour (no framework, plain JavaScript)
   1. Dark-mode toggle (remembers choice in localStorage)
   2. Navbar shadow + back-to-top button on scroll
   3. Scroll-reveal animations and animated counters
   4. Chatbot widget (talks to POST /api/chatbot)
   5. Small form helpers: password show/hide, dynamic prescription rows,
      confirm dialogs, auto-dismiss alerts
   ===================================================================== */
(function () {
    "use strict";

    const CSRF = document.querySelector('meta[name="csrf-token"]')?.content || "";

    /* ---------------- 1. Theme toggle ---------------- */
    function currentTheme() { return document.documentElement.getAttribute("data-bs-theme") || "light"; }
    function applyTheme(theme) {
        document.documentElement.setAttribute("data-bs-theme", theme);
        try { localStorage.setItem("medibook-theme", theme); } catch (e) { /* storage blocked */ }
        document.querySelectorAll("[data-theme-icon]").forEach(i => {
            i.className = theme === "dark" ? "bi bi-sun" : "bi bi-moon-stars";
        });
        document.dispatchEvent(new CustomEvent("themechange", { detail: theme }));   // charts re-colour
    }
    document.querySelectorAll("[data-toggle-theme]").forEach(btn =>
        btn.addEventListener("click", () => applyTheme(currentTheme() === "dark" ? "light" : "dark")));
    applyTheme(currentTheme());

    /* ---------------- 2. Scroll effects ---------------- */
    const nav = document.querySelector(".navbar-main");
    const topBtn = document.querySelector(".fab-top");
    function onScroll() {
        const y = window.scrollY;
        nav?.classList.toggle("scrolled", y > 10);
        topBtn?.classList.toggle("show", y > 500);
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    topBtn?.addEventListener("click", () => window.scrollTo({ top: 0 }));

    /* ---------------- 3. Reveal + counters ---------------- */
    function animateCounter(el) {
        const target = parseInt(el.dataset.count, 10) || 0;
        const duration = 1400, start = performance.now();
        function tick(now) {
            const p = Math.min((now - start) / duration, 1);
            el.textContent = Math.floor(target * (1 - Math.pow(1 - p, 3))).toLocaleString("en-IN") + (el.dataset.suffix || "");
            if (p < 1) requestAnimationFrame(tick);
        }
        requestAnimationFrame(tick);
    }
    if ("IntersectionObserver" in window) {
        const io = new IntersectionObserver(entries => {
            entries.forEach(e => {
                if (!e.isIntersecting) return;
                e.target.classList.add("visible");
                if (e.target.dataset.count !== undefined) animateCounter(e.target);
                io.unobserve(e.target);
            });
        }, { threshold: 0.15 });
        document.querySelectorAll(".reveal, [data-count]").forEach(el => io.observe(el));
    } else {
        document.querySelectorAll(".reveal").forEach(el => el.classList.add("visible"));
        document.querySelectorAll("[data-count]").forEach(el => el.textContent = el.dataset.count);
    }

    /* ---------------- 4. Chatbot ---------------- */
    const box = document.getElementById("chatbox");
    const body = document.getElementById("chatbox-body");
    const form = document.getElementById("chatbox-form");
    const input = document.getElementById("chatbox-input");
    const quick = document.getElementById("chatbox-quick");

    function addMessage(html, who, isHtml) {
        const div = document.createElement("div");
        div.className = "msg " + who;
        if (isHtml) div.innerHTML = html; else div.textContent = html;   // user text is never parsed as HTML
        body.appendChild(div);
        body.scrollTop = body.scrollHeight;
        return div;
    }
    function setSuggestions(list) {
        quick.innerHTML = "";
        (list || []).forEach(text => {
            const b = document.createElement("button");
            b.type = "button";
            b.className = "btn btn-sm btn-outline-primary";
            b.textContent = text;
            b.addEventListener("click", () => send(text));
            quick.appendChild(b);
        });
    }
    async function send(text) {
        text = (text || "").trim();
        if (!text) return;
        addMessage(text, "user", false);
        input.value = "";
        const typing = addMessage('<span class="typing"><span></span><span></span><span></span></span>', "bot", true);
        try {
            const res = await fetch(box.dataset.endpoint, {
                method: "POST",
                headers: { "Content-Type": "application/json", "X-CSRFToken": CSRF },
                body: JSON.stringify({ message: text })
            });
            const data = await res.json();
            typing.innerHTML = data.answer;          // server-built, escaped HTML
            setSuggestions(data.suggestions);
        } catch (e) {
            typing.textContent = "Sorry, I'm having trouble connecting. Please try again.";
        }
        body.scrollTop = body.scrollHeight;
    }
    if (box) {
        document.querySelectorAll("[data-open-chat]").forEach(b => b.addEventListener("click", () => {
            box.classList.toggle("open");
            if (box.classList.contains("open")) {
                if (!body.children.length) {
                    addMessage("Hi! 👋 I'm <b>MediBot</b>. How can I help you today?", "bot", true);
                    setSuggestions(["How do I book?", "Video consultation", "Departments", "Consultation fees", "Emergency"]);
                }
                input.focus();
            }
        }));
        document.querySelector("[data-close-chat]")?.addEventListener("click", () => box.classList.remove("open"));
        form.addEventListener("submit", e => { e.preventDefault(); send(input.value); });
    }

    /* ---------------- 5. Form helpers ---------------- */
    // Show / hide password
    document.querySelectorAll("[data-toggle-password]").forEach(btn => btn.addEventListener("click", () => {
        const field = document.getElementById(btn.dataset.togglePassword);
        const show = field.type === "password";
        field.type = show ? "text" : "password";
        btn.querySelector("i").className = show ? "bi bi-eye-slash" : "bi bi-eye";
    }));

    // Confirm before destructive submits: <form data-confirm="Are you sure?">
    document.querySelectorAll("form[data-confirm]").forEach(f => f.addEventListener("submit", e => {
        if (!confirm(f.dataset.confirm)) e.preventDefault();
    }));

    // Prevent double submits (double-click on "Confirm booking", "Pay", ...):
    // once a form is really being sent, disable its submit buttons.
    document.addEventListener("submit", e => {
        // getAttribute, not form.method: an <input name="method"> (payment forms) shadows that property
        if (e.defaultPrevented || (e.target.getAttribute("method") || "get").toLowerCase() !== "post") return;
        const form = e.target;
        setTimeout(() => form.querySelectorAll('button:not([type="button"])').forEach(b => {
            b.disabled = true;
            if (!b.querySelector(".spinner-border")) b.insertAdjacentHTML("afterbegin", '<span class="spinner-border spinner-border-sm me-1"></span>');
        }), 0);
    });
    // Pages restored from the back/forward cache must have their buttons enabled again
    window.addEventListener("pageshow", e => {
        if (e.persisted) document.querySelectorAll("form button[disabled]").forEach(b => {
            b.disabled = false; b.querySelector(".spinner-border")?.remove();
        });
    });

    // Prescription: add / remove medicine rows
    const medBody = document.getElementById("med-rows");
    document.getElementById("add-med")?.addEventListener("click", () => {
        const row = medBody.querySelector("tr").cloneNode(true);
        row.querySelectorAll("input").forEach(i => i.value = "");
        medBody.appendChild(row);
        row.querySelector("input").focus();
    });
    medBody?.addEventListener("click", e => {
        const btn = e.target.closest("[data-remove-row]");
        if (btn && medBody.querySelectorAll("tr").length > 1) btn.closest("tr").remove();
    });

    // Book page: video visits must be paid online -> lock the "pay at clinic" option
    const visitRadios = document.querySelectorAll('input[name="visit_type"]');
    const clinicPay = document.getElementById("pay-clinic");
    function syncPay() {
        const video = document.querySelector('input[name="visit_type"]:checked')?.value === "video";
        if (!clinicPay) return;
        clinicPay.disabled = video;
        if (video) document.getElementById("pay-online").checked = true;
        document.getElementById("video-note")?.classList.toggle("d-none", !video);
    }
    visitRadios.forEach(r => r.addEventListener("change", syncPay));
    syncPay();

    // Demo payment: card number spacing
    document.getElementById("card-number")?.addEventListener("input", e => {
        e.target.value = e.target.value.replace(/\D/g, "").slice(0, 16).replace(/(.{4})/g, "$1 ").trim();
    });

    // Auto-hide success/info alerts after 6 s
    document.querySelectorAll(".alert-autohide").forEach(a => setTimeout(() => {
        bootstrap.Alert.getOrCreateInstance(a).close();
    }, 6000));

    // Enable Bootstrap tooltips
    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(el => new bootstrap.Tooltip(el));
})();

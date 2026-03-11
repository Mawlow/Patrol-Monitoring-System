(function () {
    const storageKey = "patrol-dark-mode";
    const root = document.documentElement;
    function getPreferred() {
        const stored = localStorage.getItem(storageKey);
        if (stored !== null) return stored === "true";
        return window.matchMedia("(prefers-color-scheme: dark)").matches;
    }
    function apply(isDark) {
        if (isDark) root.classList.add("dark");
        else root.classList.remove("dark");
        localStorage.setItem(storageKey, String(isDark));
    }
    const toggle = document.getElementById("dark-mode-toggle");
    if (toggle) toggle.addEventListener("click", function () { apply(!root.classList.contains("dark")); });
    apply(getPreferred());
})();

const compactMenu = document.querySelector(".site-menu");

if (compactMenu) {
    const summary = compactMenu.querySelector("summary");

    document.addEventListener("click", (event) => {
        if (compactMenu.open &&
            (!compactMenu.contains(event.target) || event.target.closest(".site-menu nav a"))) {
            compactMenu.open = false;
        }
    });

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && compactMenu.open) {
            compactMenu.open = false;
            summary.focus();
        }
    });

    matchMedia("(max-width: 64rem)").addEventListener("change", (event) => {
        if (!event.matches) compactMenu.open = false;
    });
}

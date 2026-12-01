(function () {
    const nav = document.querySelector<HTMLElement>("[data-docs-nav]");
    const overlay = document.querySelector<HTMLElement>("[data-docs-nav-overlay]");
    const openButton = document.querySelector<HTMLElement>("[data-docs-nav-open]");
    const closeButton = nav?.querySelector<HTMLElement>("[data-docs-nav-close]");
    if (!nav || !overlay || !openButton) {
        return;
    }

    const desktop = window.matchMedia("(min-width: 1024px)");
    let inerted: Element[] = [];

    // aria-modal alone doesn't stop Tab from leaving the sheet, so everything around it goes inert.
    function setOutsideInert(on: boolean): void {
        if (!on) {
            inerted.forEach(el => el.removeAttribute("inert"));
            inerted = [];
            return;
        }
        for (let node: Element = nav!; node.parentElement && node !== document.body; node = node.parentElement) {
            for (const sibling of Array.from(node.parentElement.children)) {
                if (sibling === node || sibling === overlay || sibling.id === "onetrust-consent-sdk" || sibling.hasAttribute("inert")) {
                    continue;
                }
                sibling.setAttribute("inert", "");
                inerted.push(sibling);
            }
        }
    }

    function open(): void {
        nav!.dataset.state = "open";
        overlay!.dataset.state = "open";
        nav!.setAttribute("role", "dialog");
        nav!.setAttribute("aria-modal", "true");
        openButton!.setAttribute("aria-expanded", "true");
        document.body.style.overflow = "hidden";
        setOutsideInert(true);
        closeButton?.focus();
    }

    function close(): void {
        if (nav!.dataset.state !== "open") {
            return;
        }
        nav!.dataset.state = "closed";
        overlay!.dataset.state = "closed";
        nav!.removeAttribute("role");
        nav!.removeAttribute("aria-modal");
        openButton!.setAttribute("aria-expanded", "false");
        document.body.style.overflow = "";
        setOutsideInert(false);
        if (!desktop.matches) {
            openButton!.focus();
        }
    }

    openButton.addEventListener("click", open);
    overlay.addEventListener("click", close);
    closeButton?.addEventListener("click", close);
    document.addEventListener("keydown", e => {
        if (e.key === "Escape") {
            close();
        }
    });
    desktop.addEventListener("change", e => {
        if (e.matches) {
            close();
        }
    });
})();

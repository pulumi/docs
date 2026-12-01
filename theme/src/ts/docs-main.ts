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

(function () {
    function track(action: string, page: string | undefined): void {
        const analytics = (window as any).analytics;
        analytics?.track?.("llm-helper", { action, page });
    }

    // Safari drops clipboard access once the click's activation lapses, which an awaited fetch outlives.
    async function copyMarkdown(url: string): Promise<void> {
        const text = fetch(url).then(res => {
            if (!res.ok) {
                throw new Error(`Fetching ${url} failed: ${res.status}`);
            }
            return res.text();
        });
        try {
            await navigator.clipboard.write([
                new ClipboardItem({ "text/plain": text.then(t => new Blob([t], { type: "text/plain" })) }),
            ]);
        } catch {
            await navigator.clipboard.writeText(await text);
        }
    }

    document.querySelectorAll<HTMLElement>("[data-docs-ai-tools]").forEach(list => {
        const page = list.dataset.pageUrl;
        list.addEventListener("click", async event => {
            const row = (event.target as HTMLElement).closest<HTMLElement>("[data-llm-action]");
            if (!row) {
                return;
            }
            const action = row.dataset.llmAction!;
            track(action, page);
            row.closest("details")?.removeAttribute("open");
            if (action !== "copy-page" && action !== "copy-prompt") {
                return;
            }
            const label = row.querySelector<HTMLElement>("[data-llm-label]")!;
            const original = label.textContent;
            const what = action === "copy-page" ? "page" : "prompt";
            try {
                if (action === "copy-page") {
                    await copyMarkdown(row.dataset.mdUrl!);
                } else {
                    await navigator.clipboard.writeText(row.dataset.prompt!);
                }
                label.textContent = `${what === "page" ? "Page" : "Prompt"} copied`;
            } catch {
                label.textContent = `Couldn't copy the ${what}`;
            }
            window.setTimeout(() => (label.textContent = original), 1800);
        });
    });

    const menus = document.querySelectorAll<HTMLDetailsElement>("[data-docs-ai-menu]");
    menus.forEach(menu => {
        menu.addEventListener("toggle", () => {
            if (menu.open) {
                menus.forEach(other => other !== menu && other.removeAttribute("open"));
            }
        });
    });
    document.addEventListener("click", event => {
        menus.forEach(menu => {
            if (menu.open && !menu.contains(event.target as Node)) {
                menu.removeAttribute("open");
            }
        });
    });
    document.addEventListener("keydown", event => {
        if (event.key !== "Escape") {
            return;
        }
        menus.forEach(menu => {
            if (menu.open) {
                menu.removeAttribute("open");
                menu.querySelector("summary")?.focus();
            }
        });
    });

    document.querySelector("[data-docs-search-open]")?.addEventListener("click", () => {
        document.querySelector<HTMLElement>(".aa-DetachedSearchButton")?.click();
    });
})();

document.querySelectorAll<HTMLButtonElement>("[data-copy-text]").forEach(button => {
    const label = button.querySelector<HTMLElement>("[data-copy-label]");
    const original = label?.textContent ?? button.getAttribute("aria-label");
    const show = (text: string) => (label ? (label.textContent = text) : button.setAttribute("aria-label", text));
    button.addEventListener("click", async () => {
        try {
            await navigator.clipboard.writeText(button.dataset.copyText!);
            show("Copied");
            button.dataset.copied = "";
        } catch {
            show("Couldn't copy");
        }
        window.setTimeout(() => {
            show(original ?? "Copy");
            delete button.dataset.copied;
        }, 1800);
    });
});

document.querySelectorAll<HTMLElement>("[data-os-tabs]").forEach(group => {
    const tabs = Array.from(group.querySelectorAll<HTMLButtonElement>("[data-os]"));
    const select = (os: string) => {
        tabs.forEach(tab => tab.setAttribute("aria-selected", String(tab.dataset.os === os)));
        group.querySelectorAll<HTMLElement>("[data-os-panel]").forEach(panel => (panel.hidden = panel.dataset.osPanel !== os));
    };
    tabs.forEach(tab => tab.addEventListener("click", () => select(tab.dataset.os!)));
    const platform = navigator.platform.toLowerCase();
    const detected = platform.startsWith("win") ? "Windows" : platform.includes("linux") ? "Linux" : null;
    if (detected && tabs.some(tab => tab.dataset.os === detected)) {
        select(detected);
    }
});

const topButton = document.querySelector<HTMLElement>("[data-top-button]");
if (topButton) {
    let queued = false;
    const update = () => {
        queued = false;
        topButton.toggleAttribute("data-visible", window.scrollY > 2500);
    };
    window.addEventListener(
        "scroll",
        () => {
            if (!queued) {
                queued = true;
                window.requestAnimationFrame(update);
            }
        },
        { passive: true },
    );
    update();
}

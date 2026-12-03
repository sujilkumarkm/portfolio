for (const wrapper of document.querySelectorAll(".rejection-tooltip")) {
    const badge = wrapper.querySelector(".application-stage");
    const tooltip = wrapper.querySelector(".rejection-tooltip-text");
    const isOpen = () => tooltip.matches(":popover-open");
    let closeTimer;

    const position = () => {
        const anchor = badge.getBoundingClientRect();
        const viewport = document.documentElement;
        const gutter = 8;
        const gap = 4;
        const centered = anchor.left + (anchor.width - tooltip.offsetWidth) / 2;
        const left = Math.min(centered, viewport.clientWidth - tooltip.offsetWidth - gutter);
        const below = anchor.bottom + gap;
        const above = anchor.top - tooltip.offsetHeight - gap;
        const top = below + tooltip.offsetHeight <= viewport.clientHeight - gutter ? below : above;
        tooltip.style.inset = `${Math.max(gutter, top)}px auto auto ${Math.max(gutter, left)}px`;
    };

    const dismissOnEscape = event => {
        if (event.key === "Escape") close();
    };
    const dismissOnScroll = event => {
        if (event.target !== tooltip) close();
    };
    const close = () => {
        clearTimeout(closeTimer);
        if (!isOpen()) return;
        tooltip.hidePopover();
        window.removeEventListener("resize", position);
        window.removeEventListener("scroll", dismissOnScroll, true);
        document.removeEventListener("keydown", dismissOnEscape);
    };
    const show = () => {
        clearTimeout(closeTimer);
        if (isOpen()) return;
        tooltip.style.margin = "0";
        tooltip.showPopover();
        position();
        window.addEventListener("resize", position);
        window.addEventListener("scroll", dismissOnScroll, true);
        document.addEventListener("keydown", dismissOnEscape);
    };

    wrapper.addEventListener("pointerenter", show);
    wrapper.addEventListener("pointerleave", () => {
        if (document.activeElement !== badge) closeTimer = setTimeout(close, 120);
    });
    badge.addEventListener("focus", show);
    badge.addEventListener("blur", () => {
        if (!wrapper.matches(":hover")) close();
    });
}

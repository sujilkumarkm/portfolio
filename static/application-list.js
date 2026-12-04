(() => {
    const data = document.querySelector("#application-column-filters");
    const table = document.querySelector("#result_list");
    const form = document.querySelector("#changelist-form");
    if (!data || !form) return;

    const filters = JSON.parse(data.textContent);
    const url = new URL(window.location.href);
    const panel = document.createElement("form");
    panel.className = "application-column-menu";
    panel.setAttribute("popover", "auto");
    document.body.append(panel);

    function showFilter(button, config) {
        const heading = document.createElement("strong");
        heading.textContent = config.label;

        const input = document.createElement("input");
        input.type = config.date ? "date" : "search";
        input.setAttribute("aria-label", config.date ? config.label : `Search ${config.label} values`);
        input.autofocus = true;
        const current = url.searchParams.get(config.parameter);
        const options = document.createElement("div");
        options.className = "application-column-options";
        let selected = [];
        if (config.date) {
            input.value = current || "";
        } else {
            input.placeholder = "Search values";
            try {
                const values = JSON.parse(current);
                if (Array.isArray(values)) selected = values;
            } catch {
                // A malformed filter can be replaced or cleared from this menu.
            }
            for (const option of config.options) {
                const label = document.createElement("label");
                const checkbox = document.createElement("input");
                checkbox.type = "checkbox";
                checkbox.value = option.value;
                checkbox.checked = selected.includes(option.value);
                label.dataset.valueLabel = String(option.label);
                const displayLabel = option.count === undefined
                    ? option.label : `${option.label} (${option.count})`;
                label.append(checkbox, String(displayLabel));
                options.append(label);
            }
            const empty = document.createElement("div");
            empty.textContent = "No matching values";
            empty.hidden = options.children.length > 0;
            const labels = Array.from(options.children);
            options.append(empty);
            input.addEventListener("input", () => {
                const term = input.value.trim().toLocaleLowerCase();
                for (const label of labels) {
                    label.hidden = !label.dataset.valueLabel.toLocaleLowerCase().includes(term);
                }
                empty.hidden = labels.some(label => !label.hidden);
            });
        }

        function apply(value) {
            const destination = new URL(url);
            destination.searchParams.delete("p");
            if (value) destination.searchParams.set(config.parameter, value);
            else destination.searchParams.delete(config.parameter);
            window.location.assign(destination);
        }

        const actions = document.createElement("div");
        actions.className = "application-column-actions";
        const clear = document.createElement("button");
        clear.type = "button";
        clear.textContent = "Clear";
        clear.addEventListener("click", () => apply(""));
        const submit = document.createElement("button");
        submit.type = "submit";
        submit.textContent = "Apply";
        actions.append(clear, submit);
        panel.replaceChildren(heading, input, options, actions);
        panel.onsubmit = event => {
            event.preventDefault();
            const checked = Array.from(options.querySelectorAll("input:checked"), item => item.value);
            apply(config.date ? input.value : checked.length ? JSON.stringify(checked) : "");
        };
        panel.setAttribute("aria-label", `Filter ${config.label}`);
        panel.showPopover({source: button});
        const anchor = button.getBoundingClientRect();
        const left = Math.max(8, Math.min(anchor.left, window.innerWidth - panel.offsetWidth - 8));
        const top = anchor.bottom + panel.offsetHeight + 8 <= window.innerHeight
            ? anchor.bottom : Math.max(8, anchor.top - panel.offsetHeight);
        panel.style.left = `${left}px`;
        panel.style.top = `${top}px`;
        input.focus();
    }

    const emptyFilters = document.createElement("div");
    emptyFilters.className = "application-empty-filters";
    for (const [column, config] of Object.entries(filters)) {
        const header = table?.querySelector(`thead .column-${column}`);
        const button = document.createElement("button");
        button.type = "button";
        button.className = "application-column-filter";
        const active = url.searchParams.has(config.parameter);
        button.classList.toggle("active", active);
        button.title = `Filter ${config.label}${active ? " (active)" : ""}`;
        button.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true" focusable="false">' +
            '<path d="M2 3h12L9.5 8v4l-3 1V8z"/></svg>';
        if (!header) button.prepend(config.label);
        button.setAttribute("aria-label", button.title);
        button.setAttribute("aria-haspopup", "dialog");
        button.addEventListener("click", () => showFilter(button, config));
        if (header) {
            const heading = header.querySelector(".text");
            heading.classList.add("application-column-heading");
            const sortOptions = header.querySelector(".sortoptions");
            if (sortOptions) heading.append(sortOptions);
            heading.append(button);
        } else {
            emptyFilters.append(button);
        }
    }
    panel.setAttribute("role", "dialog");
    if (!table) form.querySelector(".application-list-toolbar").after(emptyFilters);
})();

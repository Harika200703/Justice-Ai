(() => {
    "use strict";

    const categories = [
        "Agreement",
        "Filing",
        "Notice",
        "Scheduled hearing",
        "Hearing held",
        "Court order",
        "Evidence submitted",
        "Meeting",
        "Other"
    ];

    // ELEMENT HELPERS

    function el(tag, cls = "", text = "") {

        const node = document.createElement(tag);

        node.className = cls;
        node.textContent = String(text ?? "");

        return node;
    }

    function button(text, cls = "secondary-button") {

        const node = el("button", cls, text);

        node.type = "button";

        return node;
    }

    function field(parent, label, control, wide = false) {

        const box = el(
            "div",
            wide ? "field field-wide" : "field"
        );

        const caption = el("label", "", label);

        caption.htmlFor = control.id;

        box.append(caption, control);

        parent.append(box);
    }

    // FORMAT EVENT DATE

    function dateText(item) {

        const legal = item.origin === "legal";

        const value = legal
            ? item.event_date + "T00:00:00Z"
            : item.event_date;

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {

            return "Date unavailable";
        }

        return legal

            ? date.toLocaleDateString("en-IN", {
                day: "numeric",
                month: "long",
                year: "numeric",
                timeZone: "UTC"
            })

            : date.toLocaleString("en-IN");
    }

    // TIMELINE WORKSPACE

    async function render(options) {

        const {
            content,
            caseId,
            apiRequest,
            isActive
        } = options;

        const base =
            "/api/case-timeline/" +
            encodeURIComponent(caseId);

        let events = [];

        let busy = false;

        const root = el("div");

        content.append(root);

        root.append(

            el("h2", "", "Case timeline"),

            el(
                "p",
                "section-description",
                "Record legal milestones and review existing workspace events."
            )
        );

        // STATUS MESSAGE

        const status = el("p", "notice");

        status.hidden = true;

        status.setAttribute("role", "status");

        status.setAttribute("aria-live", "polite");

        root.append(status);

        function showStatus(message, type = "") {

            if (!isActive()) return;

            status.hidden = !message;

            status.className = "notice " + type;

            status.textContent = message;
        }

        // TIMELINE TOOLBAR

        const toolbar = el(
            "div",
            "workspace-actions"
        );

        const add = button(
            "+ Add event",
            "primary-button"
        );

        const filter = el("select");

        filter.setAttribute(
            "aria-label",
            "Filter timeline events"
        );

        filter.add(
            new Option("Legal events", "legal")
        );

        filter.add(
            new Option("Workspace records", "workspace")
        );

        filter.add(
            new Option("All events", "all")
        );

        toolbar.append(add, filter);

        const formArea = el("div");

        const list = el("div");

        root.append(
            toolbar,
            formArea,
            list
        );

        // LOADING STATE

        function setBusy(value) {

            busy = value;

            root.querySelectorAll(
                "button, input, select, textarea"
            ).forEach(control => {

                control.disabled = value;
            });
        }

        // DISPLAY TIMELINE EVENTS

        function renderList() {

            if (!isActive()) return;

            list.replaceChildren();

            const visible = events.filter(item =>

                filter.value === "all" ||
                item.origin === filter.value
            );

            // NEWEST EVENTS FIRST

            visible.sort((a, b) =>

                b.event_date.localeCompare(a.event_date) ||
                b.id - a.id
            );

            if (!visible.length) {

                list.append(

                    el(
                        "div",
                        "empty-state",
                        "No events in this view. Add a legal event or change the filter."
                    )
                );

                return;
            }

            for (const item of visible) {

                const card = el(
                    "article",
                    "timeline-record"
                );

                card.append(

                    el(
                        "small",
                        "",
                        dateText(item)
                    ),

                    el(
                        "h3",
                        "",
                        item.title
                    ),

                    el(
                        "p",
                        "",
                        item.event_type +

                        (
                            item.origin === "legal"

                                ? " | User-recorded legal event"

                                : " | Existing workspace record"
                        )
                    )
                );

                if (item.description) {

                    card.append(

                        el(
                            "p",
                            "",
                            item.description
                        )
                    );
                }

                // EDIT AND DELETE MANUAL EVENTS ONLY

                if (item.editable === true) {

                    const actions = el(
                        "div",
                        "workspace-actions"
                    );

                    const edit = button("Edit event");

                    edit.addEventListener(
                        "click",
                        () => openForm(item)
                    );

                    const remove = button(
                        "Delete event"
                    );

                    remove.addEventListener(
                        "click",
                        async () => {

                            if (
                                busy ||
                                !isActive() ||
                                !confirm(
                                    "Delete this timeline event? The deletion will be recorded in Activity History."
                                )
                            ) {

                                return;
                            }

                            setBusy(true);

                            showStatus(
                                "Deleting event..."
                            );

                            try {

                                await apiRequest(

                                    base + "/" + item.id,

                                    {
                                        method: "DELETE"
                                    }
                                );

                                if (!isActive()) return;

                                events = events.filter(
                                    event => event.id !== item.id
                                );

                                formArea.replaceChildren();

                                renderList();

                                showStatus(
                                    "Timeline event deleted.",
                                    "success"
                                );

                            } catch (error) {

                                showStatus(
                                    error.message,
                                    "error"
                                );

                            } finally {

                                setBusy(false);
                            }
                        }
                    );

                    actions.append(
                        edit,
                        remove
                    );

                    card.append(actions);
                }

                list.append(card);
            }
        }

        // ADD OR EDIT EVENT FORM

        function openForm(item = null) {

            if (busy || !isActive()) return;

            formArea.replaceChildren();

            const box = el(
                "div",
                "upload-box"
            );

            box.append(

                el(
                    "h3",
                    "",
                    item
                        ? "Edit legal event"
                        : "Add legal event"
                )
            );

            const form = el(
                "form",
                "workspace-form"
            );

            const grid = el(
                "div",
                "form-grid"
            );

            // EVENT TITLE

            const title = el("input");

            title.id = "timelineTitle";

            title.required = true;

            title.maxLength = 200;

            title.placeholder =
                "e.g. Legal notice issued";

            title.value = item?.title || "";

            // EVENT CATEGORY

            const category = el("select");

            category.id = "timelineCategory";

            categories.forEach(value =>

                category.add(
                    new Option(value, value)
                )
            );

            category.value =
                item?.event_type || "Other";

            // EVENT DATE

            const date = el("input");

            date.id = "timelineDate";

            date.type = "date";

            date.required = true;

            date.value =
                item?.event_date || "";

            // EVENT DESCRIPTION

            const description = el("textarea");

            description.id = "timelineDescription";

            description.rows = 4;

            description.maxLength = 10000;

            description.value =
                item?.description || "";

            field(
                grid,
                "Event title",
                title,
                true
            );

            field(
                grid,
                "Event category",
                category
            );

            field(
                grid,
                "Event date",
                date
            );

            field(
                grid,
                "Description",
                description,
                true
            );

            // FORM BUTTONS

            const actions = el(
                "div",
                "workspace-actions"
            );

            const save = button(

                item ? "Save changes" : "Add event",

                "primary-button"
            );

            save.type = "submit";

            const cancel = button("Cancel");

            cancel.addEventListener(
                "click",
                () => formArea.replaceChildren()
            );

            actions.append(save, cancel);

            form.append(grid, actions);

            box.append(form);

            formArea.append(box);

            title.focus();

            // SAVE WITHOUT PAGE RELOAD

            form.addEventListener(
                "submit",
                async event => {

                    event.preventDefault();

                    if (busy || !isActive()) return;

                    if (!title.value.trim()) {

                        return showStatus(
                            "Event title is required.",
                            "error"
                        );
                    }

                    const payload = {

                        title: title.value.trim(),

                        description:
                            description.value.trim(),

                        event_type:
                            category.value,

                        event_date:
                            date.value
                    };

                    setBusy(true);

                    showStatus(
                        "Saving timeline event..."
                    );

                    try {

                        const result = await apiRequest(

                            item
                                ? base + "/" + item.id
                                : base,

                            {
                                method: item ? "PUT" : "POST",

                                body: JSON.stringify(payload)
                            }
                        );

                        if (!isActive()) return;

                        events = events.filter(
                            event => event.id !== result.id
                        );

                        events.push(result);

                        filter.value = "legal";

                        formArea.replaceChildren();

                        renderList();

                        showStatus(
                            "Timeline event saved.",
                            "success"
                        );

                    } catch (error) {

                        showStatus(
                            error.message,
                            "error"
                        );

                    } finally {

                        setBusy(false);
                    }
                }
            );
        }

        // TOOLBAR EVENTS

        add.addEventListener(
            "click",
            () => openForm()
        );

        filter.addEventListener(
            "change",
            renderList
        );

        // LOAD EXISTING TIMELINE

        setBusy(true);

        showStatus("Loading timeline...");

        try {

            const data = await apiRequest(base);

            if (!isActive()) return;

            if (!Array.isArray(data.timeline)) {

                throw new Error(
                    "Invalid timeline response."
                );
            }

            events = data.timeline;

            renderList();

            showStatus("");

        } catch (error) {

            showStatus(
                error.message,
                "error"
            );

        } finally {

            setBusy(false);
        }
    }

    // EXPORT TIMELINE MODULE

    window.JusticeCaseTimeline = {
        render
    };

})();
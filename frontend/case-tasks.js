(() => {
    "use strict";

    const priorities = [
        "Low", "Medium", "High", "Urgent"
    ];

    const statuses = [
        "Pending", "In Progress", "Completed"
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

    function select(values, selected) {
        const node = el("select");

        values.forEach(value =>
            node.add(new Option(value, value))
        );

        node.value = selected;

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

    function dateText(value, dateOnly = true) {

        if (!value) return "Not set";

        const date = new Date(
            dateOnly
                ? value + "T00:00:00Z"
                : value
        );

        if (Number.isNaN(date.getTime())) {
            return "Not available";
        }

        return dateOnly

            ? date.toLocaleDateString("en-IN", {
                day: "numeric",
                month: "short",
                year: "numeric",
                timeZone: "UTC"
            })

            : date.toLocaleString("en-IN", {
                timeZone: "Asia/Kolkata"
            });
    }

    // TASK WORKSPACE

    async function render(options) {

        const {
            content,
            caseId,
            apiRequest,
            isActive,
            refreshHeader
        } = options;

        const base =
            "/api/case-tasks/" +
            encodeURIComponent(caseId);

        let tasks = [];

        let busy = false;

        const root = el("div");

        content.append(root);

        root.append(

            el("h2", "", "Tasks & Deadlines"),

            el(
                "p",
                "section-description",
                "Manage legal actions, responsibilities and important dates for this case."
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

        // TASK STATISTICS

        const stats = el(
            "div",
            "information-grid"
        );

        stats.style.gridTemplateColumns =
            "repeat(auto-fit, minmax(120px, 1fr))";

        const counters = {};

        for (const label of [
            "Total",
            "Incomplete",
            "Overdue",
            "Completed"
        ]) {

            const box = el(
                "div",
                "information-item"
            );

            const number = el(
                "strong",
                "information-value",
                "0"
            );

            number.style.fontSize = "24px";

            box.append(
                el("span", "information-label", label),
                number
            );

            stats.append(box);

            counters[label] = number;
        }

        root.append(stats);

        // TOOLBAR

        const toolbar = el(
            "div",
            "workspace-actions"
        );

        const add = button(
            "+ Create task",
            "primary-button"
        );

        const filter = select(
            [
                "All tasks",
                "Pending",
                "In Progress",
                "Upcoming",
                "Overdue",
                "Completed"
            ],
            "All tasks"
        );

        filter.setAttribute(
            "aria-label",
            "Filter tasks"
        );

        toolbar.append(add, filter);

        const formArea = el("div");

        const list = el("div");

        root.append(
            toolbar,
            formArea,
            list
        );

        root.append(

            el(
                "p",
                "section-description",
                "Deadlines use Indian calendar dates. Upcoming means due today or within the next seven days. Confirm legal deadlines with your advocate."
            )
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

        // UPDATE STATISTICS

        function updateStats() {

            counters.Total.textContent =
                tasks.length;

            counters.Incomplete.textContent =
                tasks.filter(
                    t => t.status !== "Completed"
                ).length;

            counters.Overdue.textContent =
                tasks.filter(
                    t => t.is_overdue
                ).length;

            counters.Completed.textContent =
                tasks.filter(
                    t => t.status === "Completed"
                ).length;

            counters.Overdue.style.color =
                "#a94a43";
        }

        // LOAD TASKS

        async function loadTasks() {

            const data = await apiRequest(base);

            if (!isActive()) return;

            if (!Array.isArray(data.tasks)) {

                throw new Error(
                    "Invalid tasks response."
                );
            }

            tasks = data.tasks;

            renderList();
        }

        // SAVE CHANGES WITHOUT PAGE NAVIGATION

        async function mutate(
            path,
            request,
            message,
            afterSave = () => {}
        ) {

            if (busy || !isActive()) return;

            setBusy(true);

            showStatus("Saving task changes...");

            let saved = false;

            try {

                await apiRequest(
                    path,
                    request
                );

                saved = true;

                if (!isActive()) return;

                afterSave();

                await loadTasks();

                try {

                    await refreshHeader();

                    showStatus(
                        message,
                        "success"
                    );

                } catch {

                    showStatus(
                        message +
                        " Sidebar counts could not be refreshed.",
                        "success"
                    );
                }

            } catch (error) {

                showStatus(

                    saved
                        ? "Task change saved. Use Refresh to reload the list."
                        : error.message,

                    saved
                        ? "success"
                        : "error"
                );

            } finally {

                setBusy(false);
            }
        }

        // DISPLAY TASKS

        function renderList() {

            if (!isActive()) return;

            updateStats();

            list.replaceChildren();

            const visible = tasks.filter(task => {

                switch (filter.value) {

                    case "Pending":

                        return task.status === "Pending";

                    case "In Progress":

                        return task.status === "In Progress";

                    case "Upcoming":

                        return task.is_upcoming;

                    case "Overdue":

                        return task.is_overdue;

                    case "Completed":

                        return task.status === "Completed";

                    default:

                        return true;
                }
            });

            // INCOMPLETE AND OVERDUE TASKS FIRST

            visible.sort((a, b) =>

                Number(a.status === "Completed") -
                Number(b.status === "Completed") ||

                Number(b.is_overdue) -
                Number(a.is_overdue) ||

                (a.due_date || "9999-12-31")
                    .localeCompare(
                        b.due_date || "9999-12-31"
                    ) ||

                priorities.indexOf(b.priority) -
                priorities.indexOf(a.priority) ||

                b.id - a.id
            );

            if (!visible.length) {

                list.append(

                    el(
                        "div",
                        "empty-state",
                        "No tasks in this view. Create a task or change the filter."
                    )
                );

                return;
            }

            for (const task of visible) {

                const card = el(
                    "article",
                    "workspace-item"
                );

                const completed =
                    task.status === "Completed";

                const title = el(
                    "h3",
                    "",
                    task.title
                );

                if (completed) {

                    title.style.textDecoration =
                        "line-through";
                }

                const badge = el(
                    "span",
                    "status-badge",

                    task.is_overdue
                        ? "Overdue"
                        : task.status
                );

                badge.style.color =

                    task.is_overdue
                        ? "#a94a43"
                        : completed
                            ? "#327553"
                            : "#89652d";

                card.append(

                    title,

                    badge,

                    el(
                        "p",
                        "",
                        "Priority: " + task.priority +
                        " | Due: " + dateText(task.due_date)
                    ),

                    el(
                        "p",
                        "",
                        "Assigned to: " +
                        (task.assigned_to || "Not assigned")
                    )
                );

                if (task.is_overdue) {

                    card.append(
                        el(
                            "small",
                            "",
                            "Task status: " + task.status
                        )
                    );
                }

                // COLLAPSIBLE TASK DESCRIPTION

                if (task.description) {

                    const description = el(
                        "details",
                        "case-chat-sources"
                    );

                    const text = el(
                        "p",
                        "",
                        task.description
                    );

                    text.style.whiteSpace =
                        "pre-wrap";

                    description.append(

                        el(
                            "summary",
                            "",
                            "Task description"
                        ),

                        text
                    );

                    card.append(description);
                }

                if (completed && task.completed_at) {

                    card.append(

                        el(
                            "p",
                            "",
                            "Completed: " +
                            dateText(
                                task.completed_at,
                                false
                            )
                        )
                    );
                }

                // TASK ACTIONS

                const actions = el(
                    "div",
                    "workspace-actions"
                );

                const toggle = button(

                    completed
                        ? "Reopen task"
                        : "Mark completed",

                    "primary-button"
                );

                toggle.addEventListener(
                    "click",
                    () => mutate(

                        base + "/" + task.id + "/status",

                        {
                            method: "PATCH",

                            body: JSON.stringify({

                                status: completed
                                    ? "Pending"
                                    : "Completed"
                            })
                        },

                        completed
                            ? "Task reopened."
                            : "Task completed.",

                        () => formArea.replaceChildren()
                    )
                );

                // EDIT TASK

                const edit = button("Edit");

                edit.addEventListener(
                    "click",
                    () => openForm(task)
                );

                // DELETE TASK

                const remove = button("Delete");

                remove.addEventListener("click", () => {

                    if (
                        busy ||
                        !isActive() ||
                        !confirm(
                            "Delete this task? Its deletion will be recorded in Activity History."
                        )
                    ) {

                        return;
                    }

                    mutate(

                        base + "/" + task.id,

                        {
                            method: "DELETE"
                        },

                        "Task deleted.",

                        () => formArea.replaceChildren()
                    );
                });

                actions.append(
                    toggle,
                    edit,
                    remove
                );

                card.append(actions);

                list.append(card);
            }
        }

        // CREATE OR EDIT TASK FORM

        function openForm(task = null) {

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
                    task
                        ? "Edit task"
                        : "Create a new task"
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

            // TASK TITLE

            const title = el("input");

            title.id = "taskTitle";
            title.required = true;
            title.maxLength = 200;

            title.value =
                task?.title || "";

            title.placeholder =
                "e.g. Collect payment receipts";

            // PRIORITY

            const priority = select(
                priorities,
                task?.priority || "Medium"
            );

            priority.id = "taskPriority";

            // STATUS

            const state = select(
                statuses,
                task?.status || "Pending"
            );

            state.id = "taskStatus";

            // DEADLINE

            const due = el("input");

            due.id = "taskDueDate";

            due.type = "date";

            due.value =
                task?.due_date || "";

            // RESPONSIBLE PERSON

            const assigned = el("input");

            assigned.id = "taskAssignedTo";

            assigned.maxLength = 200;

            assigned.value =
                task?.assigned_to || "";

            // DESCRIPTION

            const description = el("textarea");

            description.id = "taskDescription";

            description.rows = 3;

            description.maxLength = 10000;

            description.value =
                task?.description || "";

            field(
                grid,
                "Task title",
                title,
                true
            );

            field(
                grid,
                "Priority",
                priority
            );

            field(
                grid,
                "Status",
                state
            );

            field(
                grid,
                "Due date (optional)",
                due
            );

            field(
                grid,
                "Assigned to (optional)",
                assigned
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

                task
                    ? "Save changes"
                    : "Create task",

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

            // SUBMIT TASK

            form.addEventListener("submit", event => {

                event.preventDefault();

                if (busy || !isActive()) return;

                if (!title.value.trim()) {

                    return showStatus(
                        "Task title is required.",
                        "error"
                    );
                }

                mutate(

                    task
                        ? base + "/" + task.id
                        : base,

                    {
                        method: task
                            ? "PUT"
                            : "POST",

                        body: JSON.stringify({

                            title:
                                title.value.trim(),

                            description:
                                description.value.trim(),

                            priority:
                                priority.value,

                            status:
                                state.value,

                            assigned_to:
                                assigned.value.trim() || null,

                            due_date:
                                due.value || null
                        })
                    },

                    task
                        ? "Task updated."
                        : "Task created.",

                    () => {

                        formArea.replaceChildren();

                        filter.value = "All tasks";
                    }
                );
            });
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

        // INITIALISE WORKSPACE

        setBusy(true);

        showStatus("Loading tasks...");

        try {

            await loadTasks();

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

    // EXPORT TASKS MODULE

    window.JusticeCaseTasks = {
        render
    };

})();
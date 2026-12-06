(() => {
    "use strict";

    const $ = id => document.getElementById(id);

    const content = $("workspaceContent");
    const notice = $("notice");
    const tabs = $("workspaceTabs");
    const refresh = $("refreshCase");

    const caseId = new URLSearchParams(
        location.search
    ).get("id");

    const base = window.JUSTICE_AI_CONFIG.API_BASE_URL;

    const apiBase = base.endsWith("/")
        ? base.slice(0, -1)
        : base;

    const casePath =
        "/api/cases/" + encodeURIComponent(caseId);

    const validTabs = [
        "overview",
        "documents",
        "analysis",
        "assistant",
        "evidence",
        "timeline",
        "tasks",
        "activities"
    ];

    const statuses = [
        "Open",
        "In Progress",
        "Pending",
        "Under Hearing",
        "Disposed",
        "Closed"
    ];

    const priorities = [
        "Low",
        "Medium",
        "High",
        "Urgent"
    ];

    const fields = [
        ["title", "Case title", "text", 200],
        ["case_type", "Case type", "text", 80],
        ["description", "Description", "textarea", 10000],
        ["jurisdiction", "Jurisdiction", "text", 100],
        ["court_name", "Court name", "text", 200],
        ["court_location", "Court location", "text", 200],
        ["official_case_number", "Official case number", "text", 100],
        ["cnr_number", "CNR number", "text", 50],
        ["judge_name", "Judge name", "text", 200],
        ["complainant_name", "Complainant / Petitioner", "text", 200],
        ["respondent_name", "Respondent / Defendant", "text", 200],
        ["other_parties", "Other parties", "textarea", 10000],
        ["advocate_name", "Advocate name", "text", 200],
        ["advocate_contact", "Advocate contact", "text", 200],
        ["assigned_officer", "Assigned officer", "text", 200],
        ["filing_date", "Filing date", "date"],
        ["next_hearing_date", "Next hearing date", "date"],
        ["deadline_date", "Deadline", "date"],
        ["status", "Case status", "select"],
        ["priority", "Priority", "select"]
    ];

    let currentCase = null;
    let overview = null;
    let activeTab = "overview";
    let generation = 0;

    // ==========================================
    // AUTHENTICATION
    // ==========================================

    function getToken() {
        return sessionStorage.getItem("justice_ai_token") ||
            localStorage.getItem("justice_ai_token") || "";
    }

    // ==========================================
    // API REQUEST
    // ==========================================

    async function apiRequest(path, options = {}) {

        const token = getToken();

        if (!token) {
            location.replace("login.html");
            throw new Error("Please log in again.");
        }

        const headers = {
            ...options.headers,
            Authorization: "Bearer " + token
        };

        if (
            options.body &&
            !(options.body instanceof FormData)
        ) {
            headers["Content-Type"] = "application/json";
        }

        const response = await fetch(
            apiBase + path,
            {
                ...options,
                headers
            }
        );

        if (response.status === 401) {
            sessionStorage.removeItem("justice_ai_token");
            localStorage.removeItem("justice_ai_token");

            location.replace("login.html");

            throw new Error("Your session has expired.");
        }

        if (response.status === 204) {
            return null;
        }

        const data = await response.json()
            .catch(() => null);

        if (!response.ok) {

            const detail = data?.detail;

            throw new Error(
                typeof detail === "string"
                    ? detail
                    : Array.isArray(detail)
                        ? detail.map(x => x.msg).join("; ")
                        : "Request failed (" + response.status + ")."
            );
        }

        if (data === null) {
            throw new Error("Invalid server response.");
        }

        return data;
    }

    // ==========================================
    // ELEMENT HELPERS
    // ==========================================

    function el(tag, cls = "", text = "") {

        const node = document.createElement(tag);

        node.className = cls;
        node.textContent = String(text ?? "");

        return node;
    }

    function showNotice(message, type = "") {

        notice.hidden = !message;
        notice.className = "notice " + type;
        notice.textContent = message;
    }

    function button(
        text,
        action,
        cls = "secondary-button"
    ) {

        const node = el("button", cls, text);

        node.type = "button";

        node.addEventListener("click", async event => {

            event.preventDefault();

            const started = generation;

            node.disabled = true;

            try {
                await action();
            } catch (error) {

                if (started === generation) {
                    showNotice(error.message, "error");
                }

            } finally {
                node.disabled = false;
            }
        });

        return node;
    }

    function heading(title, description) {

        const node = el("div", "workspace-heading");

        node.append(
            el("h2", "", title),
            el("p", "section-description", description)
        );

        content.append(node);
    }

    function empty(text) {

        const node = el("div", "empty-state");

        node.append(el("p", "", text));

        return node;
    }

    function field(parent, label, input) {

        const node = el("div", "field");

        const caption = el("label", "", label);

        caption.htmlFor = input.id;

        node.append(caption, input);

        parent.append(node);

        return node;
    }

    function dateText(value, time = false) {

        if (!value) {
            return "Not specified";
        }

        const d = new Date(value);

        if (Number.isNaN(d.getTime())) {
            return "Not specified";
        }

        return time
            ? d.toLocaleString("en-IN")
            : d.toLocaleDateString("en-IN", {
                day: "numeric",
                month: "short",
                year: "numeric",
                ...(value.length === 10
                    ? { timeZone: "UTC" }
                    : {})
            });
    }

    // ==========================================
    // REMEMBER CURRENT TAB AND REPORT
    // ==========================================

    function setParam(key, value) {

        const url = new URL(location.href);

        if (value === null) {
            url.searchParams.delete(key);
        } else {
            url.searchParams.set(key, String(value));
        }

        history.replaceState(
            history.state,
            "",
            url.href
        );
    }

    // ==========================================
    // CASE HEADER AND STATISTICS
    // ==========================================

    function updateHeader() {

        $("caseTitle").textContent =
            currentCase.title;

        $("caseCode").textContent =
            currentCase.case_id ||
            "CASE-" + caseId.padStart(6, "0");

        $("caseSubtitle").textContent = [
            currentCase.case_type,
            currentCase.jurisdiction,
            currentCase.court_name
        ].filter(Boolean).join(" · ");

        const status = currentCase.status || "Open";

        const priority = currentCase.priority || "Medium";

        $("caseStatus").textContent = status;

        $("caseStatus").className =
            "status-badge " +
            (
                ["Closed", "Disposed"].includes(status)
                    ? "closed"
                    : ["In Progress", "Pending", "Under Hearing"]
                        .includes(status)
                        ? "in-progress"
                        : ""
            );

        $("casePriority").textContent =
            priority + " priority";

        $("casePriority").className =
            "priority-badge " + priority.toLowerCase();

        const s = currentCase.statistics || {};

        $("documentCount").textContent =
            s.documents ?? 0;

        $("evidenceCount").textContent =
            s.evidence ?? 0;

        $("conversationCount").textContent =
            s.conversations ?? 0;

        $("taskCount").textContent =
            s.pending_tasks ?? 0;
    }

    async function refreshHeader(
        started = generation
    ) {

        const result = await apiRequest(
            casePath + "/overview"
        );

        if (started !== generation) {
            return false;
        }

        if (!result.case) {
            throw new Error("Invalid case overview response.");
        }

        overview = result;

        currentCase = result.case;

        updateHeader();

        return true;
    }

    async function refreshStats(started) {

        try {
            await refreshHeader(started);
        } catch (error) {

            if (started === generation) {
                console.warn(
                    "Statistics refresh failed:",
                    error.message
                );
            }
        }
    }

    // ==========================================
    // TIMELINE AND ACTIVITY CARDS
    // ==========================================

    function recordCard(item) {

        const node = el(
            "article",
            "timeline-record"
        );

        node.append(

            el(
                "h3",
                "",
                item.title || item.action || "Record"
            ),

            el(
                "small",
                "",
                dateText(
                    item.event_date || item.created_at,
                    true
                )
            ),

            el(
                "p",
                "",
                item.description || ""
            )
        );

        if (
            ["Case Created", "Status Update"]
                .includes(item.event_type)
        ) {

            node.append(
                el(
                    "small",
                    "",
                    "Justice AI workspace event"
                )
            );
        }

        return node;
    }

    // ==========================================
    // CASE OVERVIEW
    // ==========================================

    function renderOverview() {

        content.replaceChildren();

        heading(
            "Case overview",
            "View and manage your case information."
        );

        content.append(
            button(
                "Edit case details",
                renderEditForm,
                "primary-button"
            )
        );

        const grid = el(
            "div",
            "information-grid"
        );

        for (const [key, label, type] of fields) {

            const card = el(
                "div",
                "information-item" +
                (
                    type === "textarea"
                        ? " information-wide"
                        : ""
                )
            );

            card.append(

                el(
                    "span",
                    "information-label",
                    label
                ),

                el(
                    "strong",
                    "information-value",
                    type === "date"
                        ? dateText(currentCase[key])
                        : currentCase[key] || "Not specified"
                )
            );

            grid.append(card);
        }

        content.append(
            grid,
            el("h2", "", "Upcoming tasks")
        );

        const tasks = overview.upcoming_tasks || [];

        if (!tasks.length) {

            content.append(
                empty("No upcoming tasks recorded.")
            );
        }

        for (const task of tasks) {

            const card = el(
                "article",
                "workspace-item"
            );

            card.append(

                el("h3", "", task.title),

                el(
                    "p",
                    "",
                    "Due: " + dateText(task.due_date, true)
                ),

                el(
                    "p",
                    "",
                    task.priority + " priority · " + task.status
                )
            );

            content.append(card);
        }

        content.append(
            el("h2", "", "Recent activity")
        );

        const activities =
            overview.recent_activities || [];

        if (!activities.length) {

            content.append(
                empty("No recent activity recorded.")
            );
        }

        for (const item of activities.slice(0, 5)) {

            content.append(
                recordCard(item)
            );
        }
    }

    // ==========================================
    // EDIT CASE DETAILS
    // ==========================================

    function renderEditForm() {

        content.replaceChildren();

        heading(
            "Edit case information",
            "Update case details and important dates."
        );

        const form = el(
            "form",
            "workspace-form"
        );

        const grid = el(
            "div",
            "form-grid"
        );

        for (const [key, label, type, limit] of fields) {

            const input = el(
                type === "textarea" || type === "select"
                    ? type
                    : "input"
            );

            if (type === "select") {

                const choices =
                    key === "status"
                        ? statuses
                        : priorities;

                for (const value of choices) {

                    input.add(
                        new Option(value, value)
                    );
                }

            } else if (type === "textarea") {

                input.rows = 4;

            } else {

                input.type = type;
            }

            input.id = "edit-" + key;

            input.name = key;

            if (limit) {
                input.maxLength = limit;
            }

            input.required = key === "title";

            input.value = currentCase[key] ?? (
                key === "status"
                    ? "Open"
                    : key === "priority"
                        ? "Medium"
                        : ""
            );

            const node = field(
                grid,
                label,
                input
            );

            if (type === "textarea") {

                node.classList.add("field-wide");
            }
        }

        const save = el(
            "button",
            "primary-button",
            "Save changes"
        );

        save.type = "submit";

        const cancel = button(
            "Cancel",
            renderOverview
        );

        const actions = el(
            "div",
            "workspace-actions"
        );

        actions.append(save, cancel);

        form.append(grid, actions);

        form.addEventListener("submit", async event => {

            event.preventDefault();

            if (save.disabled) {
                return;
            }

            const started = generation;

            const payload = {};

            for (const [key, value] of new FormData(form)) {

                payload[key] = value.trim() || (
                    {
                        description: "",
                        case_type: "General",
                        jurisdiction: "India"
                    }[key] ?? null
                );
            }

            if (!payload.title) {

                return showNotice(
                    "Case title is required.",
                    "error"
                );
            }

            save.disabled = cancel.disabled = true;

            try {

                const updated = await apiRequest(
                    casePath,
                    {
                        method: "PATCH",
                        body: JSON.stringify(payload)
                    }
                );

                if (started !== generation) {
                    return;
                }

                currentCase = updated;

                updateHeader();

                await refreshStats(started);

                if (started === generation) {

                    renderOverview();

                    showNotice(
                        "Case details saved.",
                        "success"
                    );
                }

            } catch (error) {

                if (started === generation) {

                    showNotice(
                        error.message,
                        "error"
                    );
                }

            } finally {

                save.disabled = cancel.disabled = false;
            }
        });

        content.append(form);
    }

    // ==========================================
    // FORMATTED AI REPORT
    // ==========================================

    function readable(key) {

        return key.replaceAll("_", " ");
    }

    function reportValue(parent, value) {

        if (Array.isArray(value)) {

            if (!value.length) {

                return parent.append(
                    el("p", "", "None recorded.")
                );
            }

            const list = el("ul");

            for (const entry of value) {

                const item = el("li");

                reportValue(item, entry);

                list.append(item);
            }

            parent.append(list);

        } else if (
            value &&
            typeof value === "object"
        ) {

            for (const [key, entry] of Object.entries(value)) {

                parent.append(
                    el("strong", "", readable(key))
                );

                reportValue(parent, entry);
            }

        } else {

            const body = el(
                "div",
                "case-chat-body"
            );

            const text = String(
                value ?? "Not available"
            );

            if (window.JusticeCaseAssistant?.renderMarkdown) {

                window.JusticeCaseAssistant.renderMarkdown(
                    body,
                    text
                );

            } else {

                body.textContent = text;
            }

            parent.append(body);
        }
    }

    function renderReport(target, report) {

        target.replaceChildren(
            el("h3", "", "Document analysis report")
        );

        if (!report || typeof report !== "object") {

            target.append(
                el("p", "", "No saved analysis available.")
            );

            return;
        }

        const preferred = [
            "summary",
            "document_type",
            "jurisdiction",
            "risk_level",
            "key_points",
            "issues",
            "missing_information",
            "suggested_actions",
            "sources",
            "disclaimer",
            "analysis_mode"
        ];

        const keys = [
            ...new Set([
                ...preferred.filter(key => key in report),
                ...Object.keys(report)
            ])
        ];

        for (const key of keys) {

            const section = el(
                "section",
                "report-section"
            );

            section.append(
                el("h4", "", readable(key))
            );

            reportValue(
                section,
                report[key]
            );

            target.append(section);
        }
    }

    // ==========================================
    // DOCUMENT MANAGEMENT
    // ==========================================

    async function renderDocuments(
        started,
        analysisOnly
    ) {

        const data = await apiRequest(
            casePath + "/documents"
        );

        if (started !== generation) {
            return;
        }

        if (!Array.isArray(data.documents)) {

            throw new Error("Invalid document list.");
        }

        heading(
            analysisOnly
                ? "AI document analysis"
                : "Case documents",

            "View the saved documents and AI analysis for this case."
        );

        const list = el("div");

        const documentPath = id =>
            "/api/documents/" + encodeURIComponent(id);

        function checkEmpty() {

            list.querySelector(".empty-state")?.remove();

            if (!list.children.length) {

                list.append(
                    empty("No documents in this case yet.")
                );
            }
        }

        // ======================================
        // CREATE DOCUMENT CARD
        // ======================================

        function addCard(doc, first = false) {

            if (!doc || doc.id == null) {

                throw new Error(
                    "Invalid document response."
                );
            }

            if (String(doc.case_id) !== caseId) {

                throw new Error(
                    "Document does not belong to this case."
                );
            }

            list.querySelector(".empty-state")?.remove();

            for (const old of list.children) {

                if (
                    old.dataset.documentId === String(doc.id)
                ) {

                    old.remove();

                    break;
                }
            }

            const card = el(
                "article",
                "workspace-item"
            );

            card.dataset.documentId = String(doc.id);

            card.append(

                el("h3", "", doc.filename),

                el(
                    "p",
                    "",
                    "Status: " + doc.status
                ),

                el(
                    "p",
                    "",
                    "Jurisdiction: " +
                    (doc.state || "Not specified")
                ),

                el(
                    "small",
                    "",
                    "Uploaded: " +
                    dateText(doc.created_at, true)
                )
            );

            if (!analysisOnly) {

                card.append(

                    el(
                        "small",
                        "",
                        "SHA-256 fingerprint"
                    ),

                    el(
                        "p",
                        "hash-value",
                        doc.sha256_hash || "Not available"
                    )
                );
            }

            const actions = el(
                "div",
                "workspace-actions"
            );

            const output = el("div");

            let reportOpen = false;

            function displayReport(report) {

                renderReport(output, report);

                reportOpen = true;

                view.textContent = "Hide analysis";

                if (started === generation) {

                    setParam("report", doc.id);
                }
            }

            // VIEW OR HIDE SAVED ANALYSIS

            const view = button(
                "View saved analysis",
                async () => {

                    if (reportOpen) {

                        output.replaceChildren();

                        reportOpen = false;

                        view.textContent =
                            "View saved analysis";

                        const reportId =
                            new URLSearchParams(location.search)
                                .get("report");

                        if (reportId === String(doc.id)) {

                            setParam("report", null);
                        }

                        return;
                    }

                    const result = await apiRequest(
                        documentPath(doc.id)
                    );

                    if (started === generation) {

                        displayReport(result.report);
                    }
                },
                "primary-button"
            );

            actions.append(view);

            function displayResult(title, lines) {

                reportOpen = false;

                view.textContent =
                    "View saved analysis";

                const section = el(
                    "div",
                    "report-section"
                );

                section.append(
                    el("h4", "", title)
                );

                for (const line of lines) {

                    if (line) {

                        section.append(
                            el("p", "", line)
                        );
                    }
                }

                output.replaceChildren(section);
            }

            if (!analysisOnly) {

                // VERIFY DOCUMENT INTEGRITY

                actions.append(

                    button(
                        "Verify integrity",
                        async () => {

                            const result = await apiRequest(
                                documentPath(doc.id) +
                                "/verify-integrity",
                                {
                                    method: "POST"
                                }
                            );

                            if (started !== generation) {
                                return;
                            }

                            const chain =
                                result.blockchain || {};

                            displayResult(
                                "Integrity verification",
                                [
                                    result.local_sha256_matches === true
                                        ? "Local SHA-256 fingerprint matches."
                                        : "Local fingerprint does not match.",

                                    chain.checked === true
                                        ? (
                                            chain.matches === true
                                                ? "Hash found on the configured blockchain."
                                                : "Hash not found on the configured blockchain."
                                        )
                                        : chain.reason ||
                                        "Blockchain unavailable.",

                                    result.note ||
                                    "A matching hash supports integrity checking, not legal authenticity."
                                ]
                            );
                        }
                    ),

                    // REGISTER BLOCKCHAIN FINGERPRINT

                    button(
                        "Register fingerprint",
                        async () => {

                            if (!confirm(
                                "Register this fingerprint on the configured blockchain? Registration may be permanent and may incur fees."
                            )) {
                                return;
                            }

                            const result = await apiRequest(
                                documentPath(doc.id) +
                                "/register-evidence",
                                {
                                    method: "POST"
                                }
                            );

                            if (started !== generation) {
                                return;
                            }

                            displayResult(
                                "Blockchain registration",
                                [
                                    result.registered === true
                                        ? "Fingerprint registered."
                                        : result.already_registered === true
                                            ? "Fingerprint already registered."
                                            : result.reason ||
                                            "Registration not confirmed.",

                                    result.transaction_hash
                                        ? "Transaction: " +
                                        result.transaction_hash
                                        : ""
                                ]
                            );
                        }
                    ),

                    // REMOVE DOCUMENT FROM CASE

                    button(
                        "Remove from case",
                        async () => {

                            if (!confirm(
                                "Remove the case association? The file and analysis will be preserved."
                            )) {
                                return;
                            }

                            await apiRequest(
                                documentPath(doc.id) +
                                "/assign-case",
                                {
                                    method: "PATCH",
                                    body: JSON.stringify({
                                        case_id: null
                                    })
                                }
                            );

                            if (started !== generation) {
                                return;
                            }

                            card.remove();

                            const reportId =
                                new URLSearchParams(location.search)
                                    .get("report");

                            if (reportId === String(doc.id)) {

                                setParam("report", null);
                            }

                            checkEmpty();

                            showNotice(
                                "Document removed from case.",
                                "success"
                            );

                            await refreshStats(started);
                        }
                    )
                );
            }

            card.append(actions, output);

            if (first) {

                list.prepend(card);

            } else {

                list.append(card);
            }

            // DISPLAY NEWLY GENERATED REPORT IMMEDIATELY

            if (doc.report) {

                displayReport(doc.report);
            }

            return {
                card,
                view
            };
        }

        // ======================================
        // UPLOAD DOCUMENT WITHOUT PAGE RELOAD
        // ======================================

        if (!analysisOnly) {

            const box = el(
                "div",
                "upload-box"
            );

            box.append(

                el(
                    "h3",
                    "",
                    "Upload and analyse a document"
                ),

                el(
                    "p",
                    "",
                    "PDF, DOCX or TXT. Extracted text is sent to the AI provider; use non-confidential test files."
                )
            );

            const form = el(
                "form",
                "workspace-form"
            );

            const file = el("input");

            file.type = "file";
            file.name = "file";
            file.id = "caseDocumentFile";
            file.accept = ".pdf,.docx,.txt";
            file.required = true;

            field(
                form,
                "Select document",
                file
            );

            const state = el("input");

            state.id = "documentState";
            state.name = "state";
            state.maxLength = 100;

            state.value =
                currentCase.jurisdiction || "";

            field(
                form,
                "State / Jurisdiction",
                state
            );

            const send = el(
                "button",
                "primary-button",
                "Upload and analyse"
            );

            send.type = "submit";

            const progress = el(
                "p",
                "section-description"
            );

            progress.setAttribute(
                "role",
                "status"
            );

            form.append(send, progress);

            form.addEventListener("submit", async event => {

                // PREVENT BROWSER NAVIGATION

                event.preventDefault();

                if (
                    send.disabled ||
                    !file.files.length
                ) {
                    return;
                }

                const body = new FormData(form);

                body.set("case_id", caseId);

                if (!state.value.trim()) {

                    body.delete("state");
                }

                send.disabled =
                    file.disabled =
                    state.disabled = true;

                send.textContent =
                    "Analysing document...";

                progress.textContent =
                    "Uploading and generating AI analysis...";

                showNotice("");

                let saved = false;

                try {

                    const result = await apiRequest(
                        "/api/documents/analyze",
                        {
                            method: "POST",
                            body
                        }
                    );

                    saved = true;

                    if (started !== generation) {
                        return;
                    }

                    file.value = "";

                    // SHOW DOCUMENT AND REPORT IN SAME TAB

                    addCard(result, true);

                    const message =
                        result.status === "analysed"
                            ? "Document uploaded and analysed successfully."
                            : "Document saved. Check the analysis status.";

                    progress.textContent = message;

                    showNotice(
                        message,
                        "success"
                    );

                    // UPDATE COUNTS WITHOUT RELOADING PAGE

                    await refreshStats(started);

                } catch (error) {

                    if (started === generation) {

                        progress.textContent = saved
                            ? "Upload saved, but display failed: " +
                            error.message
                            : "Upload failed: " +
                            error.message;

                        showNotice(
                            progress.textContent,
                            "error"
                        );
                    }

                } finally {

                    send.disabled =
                        file.disabled =
                        state.disabled = false;

                    send.textContent =
                        "Upload and analyse";
                }
            });

            box.append(form);

            content.append(box);

            // ======================================
            // ASSIGN EXISTING DOCUMENT
            // ======================================

            const assignment = el(
                "div",
                "workspace-actions"
            );

            const load = button(
                "Assign existing document",
                async () => {

                    const docs = await apiRequest(
                        "/api/documents?standalone=true"
                    );

                    if (started !== generation) {
                        return;
                    }

                    if (!Array.isArray(docs)) {

                        throw new Error(
                            "Invalid standalone document list."
                        );
                    }

                    if (!docs.length) {

                        return showNotice(
                            "No standalone documents available."
                        );
                    }

                    const select = el("select");

                    select.setAttribute(
                        "aria-label",
                        "Select standalone document"
                    );

                    for (const doc of docs) {

                        select.add(
                            new Option(
                                doc.filename,
                                String(doc.id)
                            )
                        );
                    }

                    const assign = button(
                        "Assign to case",
                        async () => {

                            select.disabled = true;

                            try {

                                const result = await apiRequest(
                                    documentPath(select.value) +
                                    "/assign-case",
                                    {
                                        method: "PATCH",
                                        body: JSON.stringify({
                                            case_id: Number(caseId)
                                        })
                                    }
                                );

                                if (started !== generation) {
                                    return;
                                }

                                addCard(
                                    result.document,
                                    true
                                );

                                assignment.replaceChildren(load);

                                showNotice(
                                    "Document assigned successfully.",
                                    "success"
                                );

                                await refreshStats(started);

                            } finally {

                                select.disabled = false;
                            }
                        },
                        "primary-button"
                    );

                    assignment.replaceChildren(

                        select,

                        assign,

                        button(
                            "Cancel",
                            () => assignment.replaceChildren(load)
                        )
                    );
                }
            );

            assignment.append(load);

            content.append(
                assignment,
                el("h2", "", "Saved case documents")
            );
        }

        content.append(list);

        // RESTORE PREVIOUSLY OPENED REPORT

        const requestedReport =
            new URLSearchParams(location.search)
                .get("report");

        for (const doc of data.documents) {

            const entry = addCard(doc);

            if (
                String(doc.id) === requestedReport &&
                !doc.report
            ) {

                entry.view.click();
            }
        }

        checkEmpty();
    }

    // ==========================================
    // TIMELINE AND ACTIVITY HISTORY
    // ==========================================

    async function renderRecords(key, started) {

        const result = await apiRequest(
            casePath + "/" + key
        );

        if (started !== generation) {
            return;
        }

        const items = result[key];

        if (!Array.isArray(items)) {

            throw new Error(
                "Invalid " + key + " response."
            );
        }

        heading(

            key === "timeline"
                ? "Case timeline"
                : "Activity history",

            key === "timeline"
                ? "Chronological events, including labelled workspace events."
                : "Automatically recorded case activities."
        );

        if (!items.length) {

            content.append(
                empty("No records available yet.")
            );
        }

        for (const item of items) {

            content.append(
                recordCard(item)
            );
        }
    }

    // ==========================================
    // SWITCH WORKSPACE TAB
    // ==========================================

    async function showTab(name) {

        if (!validTabs.includes(name)) {

            name = "overview";
        }

        activeTab = name;

        const started = ++generation;

        // REMEMBER TAB WITHOUT RELOADING PAGE

        setParam("tab", name);

        for (const item of tabs.querySelectorAll("[data-tab]")) {

            const selected =
                item.dataset.tab === name;

            item.classList.toggle(
                "active",
                selected
            );

            item.setAttribute(
                "aria-pressed",
                String(selected)
            );
        }

        showNotice("");

        content.replaceChildren(
            el(
                "p",
                "section-description",
                "Loading workspace..."
            )
        );

        try {

            if (
                !await refreshHeader(started) ||
                started !== generation
            ) {
                return;
            }

            content.replaceChildren();

            switch (name) {

                case "overview":

                    renderOverview();

                    break;

                case "documents":

                    await renderDocuments(
                        started,
                        false
                    );

                    break;

                case "analysis":

                    await renderDocuments(
                        started,
                        true
                    );

                    break;

                case "assistant":

                    if (!window.JusticeCaseAssistant?.render) {

                        throw new Error(
                            "Check that case-assistant.js is loaded."
                        );
                    }

                    await window.JusticeCaseAssistant.render({

                        content,

                        caseId,

                        apiRequest,

                        isActive: () =>
                            started === generation &&
                            activeTab === "assistant",

                        refreshHeader: () =>
                            refreshHeader(started)
                    });

                    break;
                case "evidence":

    if (!window.JusticeCaseEvidence?.render) {

        throw new Error(
            "Check that case-evidence.js is loaded."
        );
    }

    await window.JusticeCaseEvidence.render({

        content,

        caseId,

        apiRequest,

        isActive: () =>
            started === generation &&
            activeTab === "evidence",

        refreshHeader: () =>
            refreshHeader(started)
    });

    break;
                case "timeline":

    if (!window.JusticeCaseTimeline?.render) {

        throw new Error(
            "Check that case-timeline.js is loaded."
        );
    }

    await window.JusticeCaseTimeline.render({

        content,

        caseId,

        apiRequest,

        isActive: () =>
            started === generation &&
            activeTab === "timeline",

        refreshHeader: () =>
            refreshHeader(started)
    });

    break;
case "tasks":

    if (!window.JusticeCaseTasks?.render) {

        throw new Error(
            "Check that case-tasks.js is loaded."
        );
    }

    await window.JusticeCaseTasks.render({

        content,

        caseId,

        apiRequest,

        isActive: () =>
            started === generation &&
            activeTab === "tasks",

        refreshHeader: () =>
            refreshHeader(started)
    });

    break;
case "activities":

    await renderRecords(
        name,
        started
    );

    break;

                default:

                    heading(
                        {
                            evidence: "Evidence management",
                            tasks: "Tasks and deadlines",
                            notes: "Case notes"
                        }[name],

                        "This module is not connected yet."
                    );
            }

        } catch (error) {

            if (started === generation) {

                content.replaceChildren(
                    el(
                        "p",
                        "error-text",
                        error.message
                    )
                );
            }
        }
    }

    // ==========================================
    // WORKSPACE TAB EVENTS
    // ==========================================

    tabs.addEventListener("click", event => {

        const item =
            event.target.closest("[data-tab]");

        if (!item) {
            return;
        }

        event.preventDefault();

        if (
            item.dataset.tab !== activeTab ||
            !currentCase
        ) {

            showTab(item.dataset.tab);
        }
    });

    // ==========================================
    // REFRESH CURRENT TAB ONLY
    // ==========================================

    refresh.addEventListener("click", async event => {

        event.preventDefault();

        refresh.disabled = true;

        try {

            await showTab(activeTab);

        } finally {

            refresh.disabled = false;
        }
    });

    // ==========================================
    // INITIALISE CASE WORKSPACE
    // ==========================================

    if (!getToken()) {

        location.replace("login.html");

    } else if (
        !caseId ||
        !Number.isSafeInteger(Number(caseId)) ||
        Number(caseId) < 1 ||
        String(Number(caseId)) !== caseId
    ) {

        showNotice(
            "Invalid case ID. Return to My Cases.",
            "error"
        );

        content.replaceChildren(
            empty("Unable to open case.")
        );

        refresh.disabled = true;

    } else {

        // RESTORE THE LAST OPENED TAB

        showTab(
            new URLSearchParams(location.search)
                .get("tab") || "overview"
        );
    }

})();
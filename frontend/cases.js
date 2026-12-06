
(() => {
    "use strict";

    const API_BASE_URL =
        window.JUSTICE_AI_CONFIG.API_BASE_URL.replace(/\/+$/, "");

    const $ = id => document.getElementById(id);

    const form = $("caseForm");
    const caseList = $("caseList");
    const formStatus = $("formStatus");
    const listStatus = $("listStatus");
    const createButton = $("createCaseButton");
    const refreshButton = $("refreshCases");

    let casesCache = [];
    let loading = false;

    // AUTHENTICATION

    function getToken() {
        return (
            sessionStorage.getItem("justice_ai_token") ||
            localStorage.getItem("justice_ai_token") ||
            ""
        );
    }

    async function apiRequest(path, options = {}) {

        const token = getToken();

        if (!token) {
            window.location.replace("login.html");
            throw new Error("Please log in again.");
        }

        const headers = {
            Authorization: `Bearer ${token}`,
            ...(options.headers || {})
        };

        if (options.body) {
            headers["Content-Type"] = "application/json";
        }

        const response = await fetch(
            `${API_BASE_URL}${path}`,
            {
                ...options,
                headers
            }
        );

        const data = await response.json().catch(() => ({}));

        if (response.status === 401) {

            sessionStorage.removeItem("justice_ai_token");
            localStorage.removeItem("justice_ai_token");

            window.location.replace("login.html");

            throw new Error("Your session has expired.");
        }

        if (!response.ok) {

            let message = `Request failed (${response.status}).`;

            if (typeof data.detail === "string") {
                message = data.detail;
            }

            else if (Array.isArray(data.detail)) {
                message = data.detail
                    .map(item => item.msg || "Invalid input")
                    .join(". ");
            }

            throw new Error(message);
        }

        return data;
    }

    // ELEMENT HELPERS

    function element(tag, className = "", text = "") {

        const item = document.createElement(tag);

        item.className = className;
        item.textContent = text;

        return item;
    }

    function formatDate(value) {

        if (!value) return "Not specified";

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return "Not specified";
        }

        return date.toLocaleDateString("en-IN", {
            day: "numeric",
            month: "short",
            year: "numeric",
            ...(value.length === 10 ? { timeZone: "UTC" } : {})
        });
    }

    function displayCaseId(item) {
        return item.case_id ||
            `CASE-${String(item.id).padStart(6, "0")}`;
    }

    function showStatus(target, message, type = "") {

        target.textContent = message;

        target.classList.remove(
            "error",
            "success",
            "error-text",
            "success-text"
        );

        if (type === "error") {
            target.classList.add("error-text");
        }

        if (type === "success") {
            target.classList.add("success-text");
        }
    }

    function statusClass(status) {

        if (["Closed", "Disposed"].includes(status)) {
            return "closed";
        }

        if (["In Progress", "Under Hearing", "Pending"].includes(status)) {
            return "in-progress";
        }

        return "";
    }

    // CASE STATISTICS

    function updateSummary() {

        $("totalCases").textContent = casesCache.length;

        $("openCases").textContent = casesCache.filter(
            item => item.status === "Open"
        ).length;

        $("inProgressCases").textContent = casesCache.filter(
            item => [
                "In Progress",
                "Under Hearing",
                "Pending"
            ].includes(item.status)
        ).length;

        $("closedCases").textContent = casesCache.filter(
            item => ["Closed", "Disposed"].includes(item.status)
        ).length;
    }

    // SEARCH AND FILTER

    function getFilteredCases() {

        const search = $("caseSearch").value.trim().toLowerCase();

        const status = $("statusFilter").value;

        const priority = $("priorityFilter").value;

        return casesCache.filter(item => {

            const searchableText = [
                displayCaseId(item),
                item.title,
                item.case_type,
                item.description,
                item.court_name,
                item.official_case_number,
                item.cnr_number,
                item.complainant_name,
                item.respondent_name
            ].join(" ").toLowerCase();

            return (
                (!search || searchableText.includes(search)) &&
                (status === "All" || item.status === status) &&
                (priority === "All" ||
                    (item.priority || "Medium") === priority)
            );
        });
    }

    // RENDER CASE CARDS

    function renderCases() {

        caseList.replaceChildren();

        const filteredCases = getFilteredCases();

        $("resultsCount").textContent =
            `Showing ${filteredCases.length} of ${casesCache.length} cases`;

        if (!filteredCases.length) {

            const empty = element("div", "empty-state");

            empty.append(
                element(
                    "h3",
                    "",
                    casesCache.length
                        ? "No matching cases"
                        : "Your case workspace starts here"
                ),

                element(
                    "p",
                    "",
                    casesCache.length
                        ? "Try a different search or filter."
                        : "Register your first legal case."
                )
            );

            caseList.appendChild(empty);

            return;
        }

        for (const item of filteredCases) {

            const card = element("article", "case-card");

            const top = element("div", "case-card-top");

            const heading = element("div");

            heading.append(
                element("div", "case-id", displayCaseId(item)),

                element(
                    "h3",
                    "case-title",
                    item.title || "Untitled case"
                )
            );

            const priority = item.priority || "Medium";

            top.append(
                heading,

                element(
                    "span",
                    `priority-badge ${priority.toLowerCase()}`,
                    `${priority} priority`
                )
            );

            card.appendChild(top);

            const meta = element("div", "case-meta");

            meta.append(
                element(
                    "span",
                    "case-type-badge",
                    item.case_type || "General"
                ),

                element(
                    "span",
                    `status-badge ${statusClass(item.status)}`,
                    item.status || "Open"
                ),

                element(
                    "span",
                    "case-type-badge",
                    item.jurisdiction || "India"
                )
            );

            card.appendChild(meta);

            if (item.description) {

                card.appendChild(
                    element(
                        "p",
                        "case-description",
                        item.description
                    )
                );
            }

            card.append(
                element(
                    "p",
                    "case-details-line",
                    `Court: ${item.court_name || "Not specified"}`
                ),

                element(
                    "p",
                    "case-details-line",
                    `Next hearing: ${formatDate(item.next_hearing_date)}`
                )
            );

            const statistics = item.statistics || {};

            const counts = element("div", "case-counts");

            counts.append(
                element(
                    "span",
                    "",
                    `Documents: ${statistics.documents ?? 0}`
                ),

                element(
                    "span",
                    "",
                    `Evidence: ${statistics.evidence ?? 0}`
                ),

                element(
                    "span",
                    "",
                    `AI chats: ${statistics.conversations ?? 0}`
                ),

                element(
                    "span",
                    "",
                    `Tasks: ${statistics.pending_tasks ?? 0}`
                )
            );

            card.appendChild(counts);

            const actions = element("div", "case-actions");

            const openLink = element(
                "a",
                "primary-button",
                "Open case →"
            );

            openLink.href =
                `case-details.html?id=${encodeURIComponent(item.id)}`;

            const closeButton = element(
                "button",
                "secondary-button",
                ["Closed", "Disposed"].includes(item.status)
                    ? "Reopen case"
                    : "Close case"
            );

            closeButton.type = "button";

            closeButton.addEventListener("click", () => {
                changeStatus(item, closeButton);
            });

            const deleteButton = element(
                "button",
                "delete-button",
                "Delete case"
            );

            deleteButton.type = "button";

            deleteButton.addEventListener("click", () => {
                deleteCase(item, deleteButton);
            });

            actions.append(
                openLink,
                closeButton,
                deleteButton
            );

            card.appendChild(actions);

            caseList.appendChild(card);
        }
    }

    // LOAD CASES

    async function loadCases() {

        if (loading) return;

        loading = true;
        refreshButton.disabled = true;

        showStatus(listStatus, "Loading your cases...");

        try {

            const data = await apiRequest("/api/cases");

            if (Array.isArray(data)) {
                casesCache = data;
            }

            else if (Array.isArray(data.cases)) {
                casesCache = data.cases;
            }

            else {
                throw new Error("Invalid case list response.");
            }

            updateSummary();
            renderCases();

            showStatus(
                listStatus,
                `${casesCache.length} cases loaded.`
            );

        }

        catch (error) {

            showStatus(
                listStatus,
                `Could not load cases: ${error.message}`,
                "error"
            );

        }

        finally {

            loading = false;
            refreshButton.disabled = false;

        }
    }

    // CREATE CASE

    form.addEventListener("submit", async event => {

        event.preventDefault();

        if (createButton.disabled) return;

        const payload = {};

        for (const [key, value] of new FormData(form)) {

            const cleaned = value.trim();

            if (cleaned) {
                payload[key] = cleaned;
            }

        }

        if (!payload.title) {

            showStatus(
                formStatus,
                "Please enter a case title.",
                "error"
            );

            return;
        }

        createButton.disabled = true;

        showStatus(formStatus, "Creating your case...");

        try {

            const created = await apiRequest(
                "/api/cases",
                {
                    method: "POST",
                    body: JSON.stringify(payload)
                }
            );

            form.reset();

            $("caseSearch").value = "";
            $("statusFilter").value = "All";
            $("priorityFilter").value = "All";

            showStatus(
                formStatus,
                `Case created successfully: ${displayCaseId(created)}`,
                "success"
            );

            await loadCases();

        }

        catch (error) {

            showStatus(
                formStatus,
                error.message,
                "error"
            );

        }

        finally {

            createButton.disabled = false;

        }
    });

    // UPDATE CASE STATUS

    async function changeStatus(item, button) {

        const nextStatus =
            ["Closed", "Disposed"].includes(item.status)
                ? "Open"
                : "Closed";

        const confirmed = window.confirm(
            `Change ${displayCaseId(item)} to "${nextStatus}"?`
        );

        if (!confirmed) return;

        button.disabled = true;

        try {

            await apiRequest(
                `/api/cases/${item.id}`,
                {
                    method: "PATCH",
                    body: JSON.stringify({
                        status: nextStatus
                    })
                }
            );

            await loadCases();

            showStatus(
                listStatus,
                "Case status updated successfully.",
                "success"
            );

        }

        catch (error) {

            showStatus(listStatus, error.message, "error");

        }

        finally {

            button.disabled = false;

        }
    }

    // DELETE CASE

    async function deleteCase(item, button) {

        const confirmed = window.confirm(
            `Permanently delete "${item.title}"?\n\n` +
            "Cases with associated records or history may be protected from deletion."
        );

        if (!confirmed) return;

        button.disabled = true;

        try {

            await apiRequest(
                `/api/cases/${item.id}`,
                {
                    method: "DELETE"
                }
            );

            await loadCases();

            showStatus(
                listStatus,
                "Case deleted successfully.",
                "success"
            );

        }

        catch (error) {

            showStatus(listStatus, error.message, "error");

        }

        finally {

            button.disabled = false;

        }
    }

    // EVENTS

    $("caseSearch").addEventListener("input", renderCases);

    $("statusFilter").addEventListener("change", renderCases);

    $("priorityFilter").addEventListener("change", renderCases);

    refreshButton.addEventListener("click", loadCases);

    // INITIALISATION

    if (getToken()) {

        loadCases();

    }

    else {

        window.location.replace("login.html");

    }

})();

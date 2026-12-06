(() => {
    "use strict";

    const categories = [
        "Document",
        "Agreement",
        "Court order",
        "Receipt",
        "Payment record",
        "Photograph",
        "Screenshot",
        "Audio recording",
        "Video recording",
        "Correspondence",
        "Other"
    ];

    // ==========================================
    // ELEMENT HELPERS
    // ==========================================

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

    function dateText(value) {

        if (!value) return "Not recorded";

        const date = new Date(value);

        return Number.isNaN(date.getTime())
            ? "Not recorded"
            : date.toLocaleString("en-IN");
    }

    function rows(data, key) {

        if (Array.isArray(data)) return data;

        if (Array.isArray(data?.[key])) {

            return data[key];
        }

        throw new Error("Invalid " + key + " response.");
    }

    function addField(parent, label, control, wide = false) {

        const wrapper = el("div", "field");

        const caption = el("label", "", label);

        caption.htmlFor = control.id;

        if (wide) {

            wrapper.classList.add("field-wide");
        }

        wrapper.append(caption, control);

        parent.append(wrapper);
    }

    function categorySelect(id) {

        const select = el("select");

        select.name = "evidence_type";
        select.id = id;

        for (const category of categories) {

            select.add(new Option(category, category));
        }

        return select;
    }

    function infoItem(label, value) {

        const item = el("div", "information-item");

        item.append(

            el("span", "information-label", label),

            el(
                "strong",
                "information-value",
                value || "Not recorded"
            )
        );

        return item;
    }

    // ==========================================
    // EVIDENCE WORKSPACE
    // ==========================================

    async function render(options) {

        const {
            content,
            caseId,
            apiRequest,
            isActive,
            refreshHeader
        } = options;

        const base =
            "/api/case-evidence/" +
            encodeURIComponent(caseId);

        let busy = false;

        const root = el("div");

        content.append(root);

        root.append(

            el("h2", "", "Evidence register"),

            el(
                "p",
                "section-description",
                "Preserve files, register fingerprints and verify the integrity of evidence belonging to this case."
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

        // ======================================
        // EVIDENCE STATISTICS
        // ======================================

        const stats = el("div", "workspace-actions");

        const total = button("0 evidence records");

        const registered = button("0 registrations");

        const verified = button("0 verified");

        for (const item of [total, registered, verified]) {

            item.setAttribute("aria-disabled", "true");
            item.tabIndex = -1;
            item.style.cursor = "default";
            item.style.pointerEvents = "none";
        }

        stats.append(total, registered, verified);

        root.append(stats);

        // ======================================
        // MAIN ACTIONS
        // ======================================

        const toolbar = el("div", "workspace-actions");

        const uploadButton = button(
            "+ Upload evidence",
            "primary-button"
        );

        const importButton = button(
            "Import case document"
        );

        uploadButton.setAttribute(
            "aria-expanded",
            "false"
        );

        importButton.setAttribute(
            "aria-expanded",
            "false"
        );

        toolbar.append(uploadButton, importButton);

        root.append(toolbar);

        const formArea = el("div");

        root.append(formArea);

        root.append(
            el("h2", "", "Saved evidence")
        );

        const list = el("div");

        root.append(list);

        const footer = el(
            "p",
            "section-description",
            "A matching fingerprint supports evidence integrity. It does not independently prove authenticity or legal admissibility."
        );

        root.append(footer);

        // ======================================
        // OPERATION HANDLING
        // ======================================

        function setBusy(value) {

            busy = value;

            for (
                const control of root.querySelectorAll(
                    "button, input, select, textarea"
                )
            ) {

                control.disabled = value;
            }
        }

        function closeForm() {

            formArea.replaceChildren();

            uploadButton.setAttribute(
                "aria-expanded",
                "false"
            );

            importButton.setAttribute(
                "aria-expanded",
                "false"
            );
        }

        async function refreshAfterSave(
            message,
            type = "success",
            openId = null
        ) {

            if (!isActive()) return;

            try {

                await loadEvidence(openId);

                await refreshHeader();

                showStatus(message, type);

            } catch {

                showStatus(
                    message +
                    " Some workspace information could not be refreshed.",
                    type
                );
            }
        }

        // ======================================
        // UPLOAD EVIDENCE FORM
        // ======================================

        uploadButton.addEventListener("click", () => {

            if (busy) return;

            if (
                uploadButton.getAttribute("aria-expanded")
                === "true"
            ) {

                closeForm();
                return;
            }

            closeForm();

            uploadButton.setAttribute(
                "aria-expanded",
                "true"
            );

            const box = el("div", "upload-box");

            box.append(

                el("h3", "", "Add new evidence"),

                el(
                    "p",
                    "",
                    "Files are preserved with a SHA-256 fingerprint. No AI analysis is performed during this upload."
                )
            );

            const form = el("form", "workspace-form");

            const grid = el("div", "form-grid");

            const title = el("input");

            title.id = "evidenceTitle";
            title.name = "title";
            title.required = true;
            title.maxLength = 200;

            title.placeholder =
                "e.g. Security deposit payment receipt";

            const category = categorySelect(
                "evidenceCategory"
            );

            const description = el("textarea");

            description.id = "evidenceDescription";
            description.name = "description";
            description.maxLength = 10000;
            description.rows = 3;

            description.placeholder =
                "Describe what this evidence relates to...";

            const file = el("input");

            file.id = "evidenceFile";
            file.name = "file";
            file.type = "file";
            file.required = true;

            file.accept = [
                ".pdf", ".docx", ".txt",
                ".jpg", ".jpeg", ".png", ".webp",
                ".mp3", ".wav", ".m4a",
                ".mp4", ".mov", ".csv", ".xlsx"
            ].join(",");

            addField(grid, "Evidence title", title);

            addField(grid, "Category", category);

            addField(
                grid,
                "Description",
                description,
                true
            );

            addField(
                grid,
                "Select evidence file",
                file,
                true
            );

            const actions = el(
                "div",
                "workspace-actions"
            );

            const save = el(
                "button",
                "primary-button",
                "Save evidence"
            );

            save.type = "submit";

            const cancel = button("Cancel");

            cancel.addEventListener(
                "click",
                closeForm
            );

            actions.append(save, cancel);

            form.append(grid, actions);

            form.addEventListener(
                "submit",
                async event => {

                    event.preventDefault();

                    if (busy || !isActive()) return;

                    const body = new FormData(form);

                    if (!title.value.trim()) {

                        showStatus(
                            "Evidence title is required.",
                            "error"
                        );

                        return;
                    }

                    setBusy(true);

                    showStatus(
                        "Uploading evidence and generating fingerprint..."
                    );

                    try {

                        const result = await apiRequest(
                            base + "/upload",
                            {
                                method: "POST",
                                body
                            }
                        );

                        if (!isActive()) return;

                        closeForm();

                        await refreshAfterSave(
                            "Evidence uploaded. SHA-256 fingerprint saved successfully.",
                            "success",
                            result.id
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

            box.append(form);

            formArea.append(box);
        });

        // ======================================
        // IMPORT CASE DOCUMENT FORM
        // ======================================

        importButton.addEventListener(
            "click",
            async () => {

                if (busy) return;

                if (
                    importButton.getAttribute("aria-expanded")
                    === "true"
                ) {

                    closeForm();
                    return;
                }

                closeForm();

                importButton.setAttribute(
                    "aria-expanded",
                    "true"
                );

                setBusy(true);

                showStatus("Loading case documents...");

                try {

                    const data = await apiRequest(
                        "/api/cases/" +
                        encodeURIComponent(caseId) +
                        "/documents"
                    );

                    if (!isActive()) return;

                    const documents = rows(
                        data,
                        "documents"
                    );

                    if (!documents.length) {

                        closeForm();

                        showStatus(
                            "No documents are available in this case."
                        );

                        return;
                    }

                    const box = el("div", "upload-box");

                    box.append(

                        el(
                            "h3",
                            "",
                            "Import existing document"
                        ),

                        el(
                            "p",
                            "",
                            "A separate evidence copy will be preserved. The original document and its analysis will remain unchanged."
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

                    const select = el("select");

                    select.id = "importEvidenceDocument";

                    for (const doc of documents) {

                        select.add(
                            new Option(
                                doc.filename,
                                String(doc.id)
                            )
                        );
                    }

                    const title = el("input");

                    title.id = "importEvidenceTitle";

                    title.maxLength = 200;

                    title.placeholder =
                        "Optional custom evidence title";

                    const category = categorySelect(
                        "importEvidenceCategory"
                    );

                    const description = el("textarea");

                    description.id =
                        "importEvidenceDescription";

                    description.rows = 3;

                    description.maxLength = 10000;

                    addField(
                        grid,
                        "Select case document",
                        select,
                        true
                    );

                    addField(
                        grid,
                        "Evidence title",
                        title
                    );

                    addField(
                        grid,
                        "Category",
                        category
                    );

                    addField(
                        grid,
                        "Description",
                        description,
                        true
                    );

                    const actions = el(
                        "div",
                        "workspace-actions"
                    );

                    const save = el(
                        "button",
                        "primary-button",
                        "Import evidence"
                    );

                    save.type = "submit";

                    const cancel = button("Cancel");

                    cancel.addEventListener(
                        "click",
                        closeForm
                    );

                    actions.append(save, cancel);

                    form.append(grid, actions);

                    form.addEventListener(
                        "submit",
                        async event => {

                            event.preventDefault();

                            if (busy || !isActive()) return;

                            setBusy(true);

                            showStatus(
                                "Preserving document as evidence..."
                            );

                            try {

                                const result =
                                    await apiRequest(

                                        base + "/import-document",

                                        {
                                            method: "POST",

                                            body: JSON.stringify({

                                                document_id:
                                                    Number(select.value),

                                                title:
                                                    title.value.trim(),

                                                description:
                                                    description.value.trim(),

                                                evidence_type:
                                                    category.value
                                            })
                                        }
                                    );

                                if (!isActive()) return;

                                closeForm();

                                await refreshAfterSave(
                                    "Document imported as evidence successfully.",
                                    "success",
                                    result.id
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

                    box.append(form);

                    formArea.append(box);

                    showStatus("");

                } catch (error) {

                    closeForm();

                    showStatus(
                        error.message,
                        "error"
                    );

                } finally {

                    setBusy(false);
                }
            }
        );

        // ======================================
        // CREATE EVIDENCE CARD
        // ======================================

        function createCard(item, openId) {

            const card = el(
                "article",
                "workspace-item"
            );

            card.append(

                el("h3", "", item.title),

                el(
                    "small",
                    "",
                    item.evidence_id +
                    " | " +
                    item.evidence_type
                ),

                el("p", "", item.filename),

                el(
                    "p",
                    "",
                    "Added: " +
                    dateText(item.created_at)
                )
            );

            const verification =
                item.verification_status ||
                "Not verified";

            const label = el(
                "span",
                "status-badge",
                verification
            );

            if (verification === "Verified") {

                label.style.color = "#327553";
                label.style.background = "#eaf5ee";

            } else if (
                verification === "Local mismatch"
            ) {

                label.style.color = "#a94a43";
                label.style.background = "#fff0ee";
            }

            card.append(label);

            // COLLAPSIBLE EVIDENCE DETAILS

            const details = el(
                "details",
                "case-chat-sources"
            );

            details.open =
                String(item.id) === String(openId);

            details.append(
                el("summary", "", "Evidence details")
            );

            if (item.description) {

                details.append(

                    el(
                        "p",
                        "",
                        item.description
                    )
                );
            }

            const information = el(
                "div",
                "information-grid"
            );

            information.append(

                infoItem(
                    "On-chain registration recorded",
                    item.blockchain_registered
                        ? "Yes"
                        : "Not yet recorded"
                ),

                infoItem(
                    "Blockchain network",
                    item.blockchain_network
                ),

                infoItem(
                    "Registered at",
                    dateText(item.registered_at)
                ),

                infoItem(
                    "Last verification check",
                    dateText(item.verified_at)
                )
            );

            details.append(information);

            details.append(

                el("h4", "", "SHA-256 fingerprint"),

                el(
                    "p",
                    "hash-value",
                    item.sha256_hash
                ),

                el("h4", "", "Transaction hash"),

                el(
                    "p",
                    "hash-value",
                    item.blockchain_tx_hash ||
                    "Not recorded"
                ),

                el("h4", "", "Contract address"),

                el(
                    "p",
                    "hash-value",
                    item.contract_address ||
                    "Not recorded"
                )
            );

            const copy = button("Copy fingerprint");

            copy.addEventListener(
                "click",
                async () => {

                    try {

                        await navigator.clipboard.writeText(
                            item.sha256_hash
                        );

                        copy.textContent = "Copied";

                    } catch {

                        showStatus(
                            "Select and copy the fingerprint manually.",
                            "error"
                        );
                    }
                }
            );

            details.append(copy);

            card.append(details);

            // EVIDENCE ACTIONS

            const actions = el(
                "div",
                "workspace-actions"
            );

            const register = button(

                item.blockchain_registered
                    ? "Check registration"
                    : "Register fingerprint",

                "primary-button"
            );

            const verify = button(
                "Verify integrity"
            );

            // BLOCKCHAIN REGISTRATION

            register.addEventListener(
                "click",
                async () => {

                    if (busy || !isActive()) return;

                    if (!window.confirm(

                        "Register or check this SHA-256 fingerprint on the configured blockchain? Registration may be permanent and may incur network fees."

                    )) {

                        return;
                    }

                    setBusy(true);

                    showStatus(
                        "Checking and registering fingerprint..."
                    );

                    try {

                        const result =
                            await apiRequest(

                                base + "/" + item.id +
                                "/register",

                                {
                                    method: "POST"
                                }
                            );

                        let message;

                        if (result.confirmed) {

                            message =
                                result.blockchain?.already_registered

                                    ? "Fingerprint is already registered on-chain."

                                    : "Fingerprint registered successfully.";

                        } else {

                            message =
                                result.blockchain?.reason ||
                                "Registration was not confirmed.";
                        }

                        await refreshAfterSave(

                            message,

                            result.confirmed
                                ? "success"
                                : "error",

                            item.id
                        );

                    } catch (error) {

                        await refreshAfterSave(
                            error.message,
                            "error",
                            item.id
                        );

                    } finally {

                        setBusy(false);
                    }
                }
            );

            // VERIFY EVIDENCE

            verify.addEventListener(
                "click",
                async () => {

                    if (busy || !isActive()) return;

                    setBusy(true);

                    showStatus(
                        "Verifying file and blockchain fingerprint..."
                    );

                    try {

                        const result =
                            await apiRequest(

                                base + "/" + item.id +
                                "/verify",

                                {
                                    method: "POST"
                                }
                            );

                        let message;

                        if (!result.local_sha256_matches) {

                            message =
                                "Warning: local file fingerprint does not match.";

                        } else if (
                            result.verification_status
                            === "Verified"
                        ) {

                            message =
                                "Local fingerprint matches and blockchain registration is confirmed.";

                        } else {

                            message =
                                "Local fingerprint matches. " +
                                (
                                    result.blockchain?.reason ||
                                    result.verification_status
                                );
                        }

                        await refreshAfterSave(

                            message,

                            result.verification_status
                            === "Verified"

                                ? "success"

                                : result.local_sha256_matches
                                    ? ""
                                    : "error",

                            item.id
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

            actions.append(register, verify);

            card.append(actions);

            return card;
        }

        // ======================================
        // LOAD EVIDENCE WITHOUT NAVIGATION
        // ======================================

        async function loadEvidence(openId = null) {

            const data = await apiRequest(base);

            if (!isActive()) return;

            const evidence = rows(
                data,
                "evidence"
            );

            total.textContent =
                evidence.length + " evidence records";

            registered.textContent =
                (data.registered ?? 0) +
                " registrations recorded";

            verified.textContent =
                (data.verified ?? 0) +
                " verified";

            list.replaceChildren();

            if (!evidence.length) {

                const empty = el(
                    "div",
                    "empty-state"
                );

                empty.append(

                    el("h3", "", "No evidence added yet"),

                    el(
                        "p",
                        "",
                        "Upload a file or import a document to begin preserving evidence for this case."
                    )
                );

                list.append(empty);

                return;
            }

            for (const item of evidence) {

                list.append(
                    createCard(item, openId)
                );
            }
        }

        // ======================================
        // INITIALISE EVIDENCE WORKSPACE
        // ======================================

        setBusy(true);

        try {

            await loadEvidence();

        } catch (error) {

            showStatus(
                error.message,
                "error"
            );

        } finally {

            setBusy(false);
        }
    }

    window.JusticeCaseEvidence = {
        render
    };

})();
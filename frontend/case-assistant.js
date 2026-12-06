(() => {
    "use strict";

    const API_BASE = (
        window.JUSTICE_AI_CONFIG?.API_BASE_URL ||
        window.API_BASE_URL ||
        "http://127.0.0.1:8000"
    ).replace(/\/+$/, "");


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


    function getToken() {

        return (
            sessionStorage.getItem("justice_ai_token") ||
            localStorage.getItem("justice_ai_token") ||
            ""
        );
    }


    function rows(data, key) {

        if (Array.isArray(data)) return data;

        if (Array.isArray(data?.[key])) {

            return data[key];
        }

        throw new Error(
            "Invalid " + key + " response."
        );
    }


    // ==========================================
    // SAFE MARKDOWN FORMATTING
    // ==========================================

    function renderMarkdown(target, value) {

        const text = String(value ?? "");

        try {

            if (
                window.marked?.parse &&
                window.DOMPurify?.sanitize
            ) {

                const html = window.marked.parse(text);

                if (typeof html === "string") {

                    target.innerHTML =
                        window.DOMPurify.sanitize(html, {

                            FORBID_TAGS: [
                                "img",
                                "iframe",
                                "form",
                                "style",
                                "video",
                                "audio"
                            ]
                        });

                    target.querySelectorAll("a")
                        .forEach(link => {

                            link.target = "_blank";

                            link.rel = "noopener noreferrer";
                        });

                    return;
                }
            }

        } catch {

            // Use safe plain text if rendering fails.
        }

        target.textContent = text;

        target.style.whiteSpace = "pre-wrap";
    }


    function dateText(value) {

        const date = new Date(value || "");

        return Number.isNaN(date.getTime())

            ? ""

            : date.toLocaleString("en-IN");
    }


    function field(parent, label, control) {

        const wrap = el("div", "field");

        const caption = el("label", "", label);

        caption.htmlFor = control.id;

        wrap.append(caption, control);

        parent.append(wrap);
    }


    function safeSources(value) {

        if (typeof value === "string") {

            try {

                value = JSON.parse(value);

            } catch {

                return [];
            }
        }

        return Array.isArray(value) ? value : [];
    }


    // ==========================================
    // CASE AI ASSISTANT WORKSPACE
    // ==========================================

    async function render({
        content,
        caseId,
        isActive
    }) {

        const base =
            "/api/case-chat/" +
            encodeURIComponent(caseId) +
            "/conversations";

        const casePath =
            "/api/cases/" +
            encodeURIComponent(caseId);

        const initialToken = getToken();

        let conversationId = null;

        let busy = false;

        let authLocked = false;

        let needsReload = false;


        // Always start with a fresh conversation.

        const url = new URL(window.location.href);

        url.searchParams.delete("chat");

        window.history.replaceState(
            null,
            "",
            url
        );


        const root = el("div", "case-chat");

        content.replaceChildren(root);


        // ======================================
        // CHAT HEADER
        // ======================================

        const top = el("div", "chat-top");

        const heading = el("div");

        const subtitle = el(
            "p",
            "",
            "New conversation · Current case only"
        );

        heading.append(

            el("h2", "", "Case AI Assistant"),

            subtitle
        );

        const tools = el("div", "chat-tools");

        const historyButton = button("History");

        const newButton = button(
            "+ New chat",
            "primary-button"
        );

        tools.append(
            historyButton,
            newButton
        );

        top.append(
            heading,
            tools
        );


        // ======================================
        // STATUS AND AUTHENTICATION MESSAGE
        // ======================================

        const status = el("div", "notice");

        status.hidden = true;

        status.setAttribute("role", "status");

        status.setAttribute("aria-live", "polite");

        const statusText = el("span");

        const signIn = el(
            "a",
            "secondary-button",
            "Sign in again"
        );

        signIn.href = "login.html";

        signIn.hidden = true;

        signIn.style.marginLeft = "10px";

        status.append(
            statusText,
            signIn
        );


        // ======================================
        // SAVED CONVERSATION HISTORY
        // ======================================

        const historyPanel = el(
            "section",
            "chat-history-panel"
        );

        historyPanel.hidden = true;

        const historyList = el(
            "div",
            "chat-history-list"
        );

        const importButton = button(
            "Import standalone conversation"
        );

        const importArea = el(
            "div",
            "workspace-actions"
        );

        importArea.hidden = true;

        historyPanel.append(

            el("h3", "", "Saved conversations"),

            historyList,

            importButton,

            importArea
        );


        // ======================================
        // CHAT MESSAGE AREA
        // ======================================

        const messages = el(
            "div",
            "case-chat-messages"
        );

        messages.setAttribute("role", "log");

        messages.setAttribute("aria-live", "polite");


        // ======================================
        // QUESTION INPUT
        // ======================================

        const form = el(
            "form",
            "case-chat-composer"
        );

        const prompt = el("textarea");

        prompt.placeholder =
            "Ask anything about this case...";

        prompt.setAttribute(
            "aria-label",
            "Your question"
        );

        prompt.maxLength = 6000;

        prompt.rows = 2;


        const composerTools = el(
            "div",
            "composer-tools"
        );

        const settingsButton = button(
            "Chat settings"
        );

        settingsButton.setAttribute(
            "aria-expanded",
            "false"
        );

        const sendButton = button(
            "Send ↑",
            "primary-button"
        );

        sendButton.type = "submit";

        composerTools.append(

            settingsButton,

            sendButton
        );


        // ======================================
        // CHAT SETTINGS
        // ======================================

        const settings = el(
            "div",
            "chat-settings"
        );

        settings.hidden = true;

        const grid = el(
            "div",
            "form-grid"
        );


        // RESPONSE LANGUAGE

        const language = el("select");

        language.id = "caseChatLanguage";

        [
            "English",
            "Telugu",
            "Hindi"

        ].forEach(value => {

            language.add(
                new Option(value, value)
            );
        });


        // DOCUMENT SELECTION

        const selectedDocument = el("select");

        selectedDocument.id = "caseChatDocument";

        selectedDocument.add(

            new Option(
                "All available case documents",
                ""
            )
        );

        field(
            grid,
            "Response language",
            language
        );

        field(
            grid,
            "Prioritise a document",
            selectedDocument
        );


        // LEGAL SOURCE SEARCH

        const searchLabel = el(
            "label",
            "chat-search-option"
        );

        const search = el("input");

        search.type = "checkbox";

        searchLabel.append(

            search,

            document.createTextNode(
                "Search official legal sources"
            )
        );

        settings.append(

            grid,

            searchLabel,

            el(
                "p",
                "",
                "If enabled, your question and jurisdiction are sent to the legal search provider. Avoid confidential information."
            )
        );


        form.append(

            prompt,

            composerTools,

            settings
        );


        root.append(

            top,

            status,

            historyPanel,

            messages,

            form,

            el(
                "p",
                "chat-footer-note",
                "Case context is sent to your configured AI provider. Use non-confidential test data. General legal information, not legal advice."
            )
        );


        // ======================================
        // STATUS MESSAGE HANDLING
        // ======================================

        function showStatus(
            message = "",
            type = ""
        ) {

            if (!isActive()) return;

            status.hidden =
                !message && !authLocked;

            status.className =
                "notice " + type;

            statusText.textContent = message;

            signIn.hidden = !authLocked;
        }


        // ======================================
        // CONTROL LOADING STATE
        // ======================================

        function updateControls() {

            root.querySelectorAll(
                "button, textarea, input, select"
            ).forEach(control => {

                control.disabled =
                    busy || authLocked;
            });

            sendButton.disabled =
                busy ||
                authLocked ||
                needsReload;

            sendButton.textContent = busy

                ? "Processing..."

                : "Send ↑";
        }


        function setBusy(value) {

            busy = value;

            updateControls();
        }


        // ======================================
        // SAFE SESSION EXPIRATION HANDLING
        // ======================================

        function lockSession(
            token,
            changed = false
        ) {

            authLocked = true;

            if (!changed && token) {

                for (
                    const storage of [
                        sessionStorage,
                        localStorage
                    ]
                ) {

                    if (
                        storage.getItem(
                            "justice_ai_token"
                        ) === token
                    ) {

                        storage.removeItem(
                            "justice_ai_token"
                        );
                    }
                }
            }

            // Do not display the previous user's
            // conversation if the login changed.

            if (changed) {

                messages.replaceChildren();

                historyList.replaceChildren();

                importArea.replaceChildren();

                prompt.value = "";

                selectedDocument.replaceChildren(

                    new Option(
                        "All available case documents",
                        ""
                    )
                );
            }

            showStatus(

                changed

                    ? "Your login has changed. Sign in again to reopen this case."

                    : "Your session has expired. Sign in again to continue. Saved conversations remain in History.",

                "error"
            );

            updateControls();
        }


        // ======================================
        // NEW: SAFE CHAT API REQUEST
        // ======================================

        // This module handles API authentication
        // errors without automatically redirecting
        // the user away from an existing response.

        async function request(
            path,
            options = {}
        ) {

            const token = getToken();

            if (authLocked) {

                throw new Error(
                    "Please sign in again."
                );
            }

            if (!token || token !== initialToken) {

                lockSession(

                    token,

                    Boolean(
                        token &&
                        token !== initialToken
                    )
                );

                throw new Error(
                    "Your session is no longer available."
                );
            }

            const headers = {

                Authorization:
                    "Bearer " + token
            };

            if (options.body) {

                headers["Content-Type"] =
                    "application/json";
            }

            const response = await fetch(

                API_BASE + path,

                {
                    ...options,

                    headers
                }
            );

            const data = response.status === 204

                ? null

                : await response.json()
                    .catch(() => null);


            // Reject responses belonging to a
            // different or replaced login session.

            if (getToken() !== token) {

                lockSession(token, true);

                throw new Error(
                    "Your login has changed."
                );
            }


            // A genuine authentication failure
            // still prevents further API access.

            if (response.status === 401) {

                lockSession(token);

                throw new Error(
                    "Your session has expired."
                );
            }


            if (!response.ok) {

                const detail = data?.detail;

                const error = new Error(

                    typeof detail === "string"

                        ? detail

                        : Array.isArray(detail)

                            ? detail.map(
                                item =>
                                    item.msg ||
                                    "Invalid input"
                            ).join("; ")

                            : "Request failed (" +
                              response.status +
                              ")."
                );

                error.status = response.status;

                throw error;
            }


            if (
                data === null &&
                response.status !== 204
            ) {

                throw new Error(
                    "Invalid backend response."
                );
            }

            return data;
        }


        // ======================================
        // SCROLL ONLY THE MESSAGE AREA
        // ======================================

        function scrollMessages() {

            messages.scrollTop =
                messages.scrollHeight;
        }


        // ======================================
        // FRESH CHAT WELCOME SCREEN
        // ======================================

        function welcome() {

            messages.replaceChildren();

            const box = el(
                "div",
                "case-chat-welcome"
            );

            box.append(

                el(
                    "div",
                    "chat-emblem",
                    "⚖"
                ),

                el(
                    "h3",
                    "",
                    "How can I help with your case?"
                ),

                el(
                    "p",
                    "",
                    "Ask about your documents, evidence, timeline and possible next steps."
                )
            );

            const suggestions = el(
                "div",
                "chat-suggestions"
            );

            const questions = [

                "Summarise my case",

                "Identify legal risks",

                "Review my documents",

                "Suggest next steps"
            ];

            for (const question of questions) {

                const item = button(question);

                item.addEventListener(
                    "click",
                    () => {

                        prompt.value = question;

                        prompt.focus();
                    }
                );

                suggestions.append(item);
            }

            box.append(suggestions);

            messages.append(box);
        }


        // ======================================
        // DISPLAY CHAT MESSAGE
        // ======================================

        function appendMessage(
            message,
            references = [],
            context = null
        ) {

            const role = message.role === "user"

                ? "user"

                : "assistant";

            const card = el(

                "article",

                "case-chat-message " + role
            );

            const body = el(
                "div",
                "case-chat-body"
            );

            const text = String(

                message.content ??

                message.answer ??

                ""
            );

            card.append(

                el(
                    "div",
                    "case-chat-label",

                    role === "user"

                        ? "YOU"

                        : "JUSTICE AI"
                ),

                body
            );


            // USER MESSAGE

            if (role === "user") {

                body.textContent = text;

            } else {

                // AI MESSAGE

                renderMarkdown(body, text);

                const sources = safeSources(

                    message.sources ??

                    message.sources_json
                );


                // ==================================
                // COLLAPSIBLE CASE REFERENCES
                // ==================================

                if (
                    sources.length ||
                    references.length ||
                    context
                ) {

                    const details = el(
                        "details",
                        "case-chat-sources"
                    );

                    details.append(

                        el(
                            "summary",
                            "",
                            "Sources and case references"
                        )
                    );


                    // OFFICIAL LEGAL SOURCES

                    for (const source of sources) {

                        try {

                            const url = new URL(
                                source.url
                            );

                            if (
                                ![
                                    "http:",
                                    "https:"

                                ].includes(url.protocol)
                            ) {

                                continue;
                            }

                            const link = el(

                                "a",

                                "",

                                source.title ||
                                url.href
                            );

                            link.href = url.href;

                            link.target = "_blank";

                            link.rel =
                                "noopener noreferrer";

                            details.append(link);

                        } catch {

                            // Ignore malformed links.
                        }
                    }


                    // DOCUMENT REFERENCES

                    for (const ref of references) {

                        details.append(

                            el(
                                "p",
                                "",

                                "Document #" +
                                ref.id +
                                ": " +
                                ref.filename
                            )
                        );
                    }


                    // ADVANCED CASE CONTEXT DETAILS

                    if (context) {

                        const categories = [

                            [
                                "Documents",
                                "documents"
                            ],

                            [
                                "Evidence records",
                                "evidence"
                            ],

                            [
                                "Timeline events",
                                "timeline_events"
                            ],

                            [
                                "Tasks",
                                "tasks"
                            ]
                        ];

                        for (
                            const [label, key]
                            of categories
                        ) {

                            if (
                                context[
                                    "included_" + key
                                ] != null
                            ) {

                                details.append(

                                    el(
                                        "p",
                                        "",

                                        label +
                                        ": " +

                                        context[
                                            "included_" +
                                            key
                                        ] +

                                        " of " +

                                        context[
                                            "total_" +
                                            key
                                        ] +

                                        " included"
                                    )
                                );
                            }
                        }
                    }

                    card.append(details);
                }


                // DISCLAIMER

                if (message.disclaimer) {

                    card.append(

                        el(
                            "small",

                            "case-chat-disclaimer",

                            message.disclaimer
                        )
                    );
                }


                // COPY AI RESPONSE

                const actions = el(
                    "div",
                    "case-chat-actions"
                );

                const copy = button(
                    "Copy response"
                );

                copy.addEventListener(
                    "click",
                    async () => {

                        try {

                            await navigator.clipboard
                                .writeText(text);

                            copy.textContent =
                                "Copied";

                        } catch {

                            showStatus(

                                "Select and copy the response manually.",

                                "error"
                            );
                        }
                    }
                );

                actions.append(copy);

                card.append(actions);
            }

            messages.append(card);

            return card;
        }


        // ======================================
        // SAFE SIDEBAR STATISTICS REFRESH
        // ======================================

        // Update only the sidebar counts.
        // Do not rebuild the workspace.
        // Do not invoke the old redirecting API helper.

        async function refreshCounts() {

            const data = await request(
                casePath + "/overview"
            );

            if (!isActive()) return;

            const stats =

                data?.case?.statistics ||

                data?.statistics;

            if (!stats) return;

            const counters = [

                [
                    "documentCount",
                    "documents"
                ],

                [
                    "evidenceCount",
                    "evidence"
                ],

                [
                    "conversationCount",
                    "conversations"
                ],

                [
                    "taskCount",
                    "pending_tasks"
                ]
            ];

            for (const [id, key] of counters) {

                const node =
                    document.getElementById(id);

                if (
                    node &&
                    stats[key] != null
                ) {

                    node.textContent =
                        String(stats[key]);
                }
            }
        }


        // ======================================
        // LOAD CONVERSATION HISTORY
        // ======================================

        async function loadHistory() {

            const data = await request(base);

            if (!isActive()) return;

            const items = rows(
                data,
                "conversations"
            );

            historyList.replaceChildren();

            if (!items.length) {

                historyList.append(

                    el(
                        "p",

                        "section-description",

                        "No saved conversations yet."
                    )
                );
            }


            for (const item of items) {

                const entry = button(

                    "",

                    "chat-history-entry"
                );

                entry.append(

                    el(
                        "span",
                        "",

                        item.title ||
                        "Untitled conversation"
                    ),

                    el(
                        "small",
                        "",

                        dateText(

                            item.updated_at ||

                            item.created_at
                        )
                    )
                );

                entry.setAttribute(

                    "aria-current",

                    String(

                        String(item.id) ===

                        String(conversationId)
                    )
                );

                entry.addEventListener(
                    "click",
                    () => openConversation(item.id)
                );

                historyList.append(entry);
            }
        }


        // ======================================
        // OPEN SELECTED SAVED CONVERSATION
        // ======================================

        async function openConversation(id) {

            if (
                busy ||
                authLocked ||
                !isActive()
            ) {

                return;
            }

            setBusy(true);

            showStatus(
                "Loading conversation..."
            );

            try {

                const data = await request(

                    base +

                    "/" +

                    encodeURIComponent(id)
                );

                if (!isActive()) return;

                const item =
                    data.conversation || data;

                const saved = rows(
                    item,
                    "messages"
                );

                conversationId =
                    item.id || id;

                needsReload = false;

                subtitle.textContent =

                    item.title ||

                    "Saved conversation";

                if (
                    [
                        "English",
                        "Telugu",
                        "Hindi"

                    ].includes(item.language)
                ) {

                    language.value =
                        item.language;
                }

                messages.replaceChildren();

                if (!saved.length) {

                    welcome();

                } else {

                    saved.forEach(message => {

                        appendMessage(message);
                    });
                }

                historyPanel.hidden = true;

                importArea.hidden = true;

                showStatus();

                scrollMessages();

            } catch (error) {

                if (!authLocked) {

                    showStatus(
                        error.message,
                        "error"
                    );
                }

            } finally {

                setBusy(false);
            }
        }


        // ======================================
        // HISTORY BUTTON
        // ======================================

        historyButton.addEventListener(
            "click",
            async () => {

                if (busy || authLocked) return;

                historyPanel.hidden =
                    !historyPanel.hidden;

                if (historyPanel.hidden) return;

                importArea.hidden = true;

                setBusy(true);

                try {

                    await loadHistory();

                } catch (error) {

                    if (!authLocked) {

                        showStatus(
                            error.message,
                            "error"
                        );
                    }

                } finally {

                    setBusy(false);
                }
            }
        );


        // ======================================
        // IMPORT STANDALONE CONVERSATION
        // ======================================

        importButton.addEventListener(
            "click",
            async () => {

                if (busy || authLocked) return;

                importArea.hidden =
                    !importArea.hidden;

                if (importArea.hidden) return;

                setBusy(true);

                try {

                    const data = await request(
                        "/api/conversations"
                    );

                    if (!isActive()) return;

                    const items = rows(

                        data,

                        "conversations"

                    ).filter(
                        item => item.case_id == null
                    );

                    importArea.replaceChildren();

                    if (!items.length) {

                        importArea.append(

                            el(
                                "p",

                                "",

                                "No standalone conversations available."
                            )
                        );

                        return;
                    }

                    const select = el("select");

                    select.setAttribute(

                        "aria-label",

                        "Standalone conversation"
                    );

                    for (const item of items) {

                        select.add(

                            new Option(

                                item.title ||

                                "Untitled conversation",

                                item.id
                            )
                        );
                    }

                    const move = button(

                        "Import selected",

                        "primary-button"
                    );


                    move.addEventListener(
                        "click",
                        async () => {

                            if (

                                busy ||

                                authLocked ||

                                !isActive() ||

                                !confirm(
                                    "Move this standalone conversation into this case?"
                                )

                            ) {

                                return;
                            }

                            setBusy(true);

                            try {

                                await request(

                                    "/api/conversations/" +

                                    encodeURIComponent(
                                        select.value
                                    ) +

                                    "/assign-case",

                                    {

                                        method: "PATCH",

                                        body: JSON.stringify({

                                            case_id:
                                                Number(caseId)
                                        })
                                    }
                                );

                                if (!isActive()) return;

                                importArea.hidden = true;

                                await loadHistory();

                                showStatus(

                                    "Conversation imported. Select it from History.",

                                    "success"
                                );

                                await refreshCounts();

                            } catch (error) {

                                if (!authLocked) {

                                    showStatus(
                                        error.message,
                                        "error"
                                    );
                                }

                            } finally {

                                setBusy(false);
                            }
                        }
                    );

                    importArea.append(
                        select,
                        move
                    );

                } catch (error) {

                    if (!authLocked) {

                        showStatus(
                            error.message,
                            "error"
                        );
                    }

                } finally {

                    setBusy(false);
                }
            }
        );


        // ======================================
        // START NEW CONVERSATION
        // ======================================

        newButton.addEventListener(
            "click",
            () => {

                if (busy || authLocked) return;

                conversationId = null;

                needsReload = false;

                subtitle.textContent =
                    "New conversation · Current case only";

                historyPanel.hidden = true;

                prompt.value = "";

                welcome();

                showStatus();

                updateControls();

                prompt.focus();
            }
        );


        // ======================================
        // EXPAND / COLLAPSE CHAT SETTINGS
        // ======================================

        settingsButton.addEventListener(
            "click",
            () => {

                settings.hidden =
                    !settings.hidden;

                settingsButton.setAttribute(

                    "aria-expanded",

                    String(!settings.hidden)
                );
            }
        );


        // ======================================
        // ENTER TO SEND
        // SHIFT + ENTER FOR NEW LINE
        // ======================================

        prompt.addEventListener(
            "keydown",
            event => {

                if (

                    event.key === "Enter" &&

                    !event.shiftKey &&

                    !event.isComposing

                ) {

                    event.preventDefault();

                    if (!sendButton.disabled) {

                        form.requestSubmit();
                    }
                }
            }
        );


        // ======================================
        // SEND QUESTION AND DISPLAY AI RESPONSE
        // ======================================

        form.addEventListener(
            "submit",
            async event => {

                // PREVENT PAGE RELOAD

                event.preventDefault();

                if (

                    busy ||

                    authLocked ||

                    needsReload ||

                    !isActive()

                ) {

                    return;
                }


                // CAPTURE QUESTION BEFORE CLEARING

                const question =
                    prompt.value.trim();

                if (!question) return;


                // PREPARE REQUEST DATA

                const payload = {

                    message: question,

                    language: language.value,

                    document_id:

                        selectedDocument.value

                            ? Number(
                                selectedDocument.value
                            )

                            : null,

                    search_official_sources:
                        search.checked
                };


                // ==================================
                // FIX 1: CLEAR INPUT IMMEDIATELY
                // ==================================

                prompt.value = "";

                prompt.style.height = "";


                // REMOVE WELCOME SCREEN

                messages.querySelector(
                    ".case-chat-welcome"
                )?.remove();

                historyPanel.hidden = true;

                showStatus();


                // DISPLAY USER QUESTION ONCE

                const pending = appendMessage({

                    role: "user",

                    content: question
                });


                // SHOW PROCESSING ANIMATION

                const loading = el(
                    "div",
                    "case-chat-loading"
                );

                loading.append(

                    el(
                        "span",
                        "case-spinner"
                    ),

                    el(
                        "span",
                        "",

                        "Justice AI is reviewing your case..."
                    )
                );

                messages.append(loading);

                setBusy(true);

                scrollMessages();

                let saved = false;


                try {

                    // CREATE CONVERSATION ONLY
                    // WHEN FIRST QUESTION IS SENT

                    if (conversationId === null) {

                        const data = await request(

                            base,

                            {

                                method: "POST",

                                body: JSON.stringify({

                                    title:
                                        "New conversation",

                                    language:
                                        payload.language
                                })
                            }
                        );

                        if (!isActive()) return;

                        conversationId =

                            (
                                data.conversation ||

                                data
                            ).id;

                        if (!conversationId) {

                            throw new Error(
                                "Invalid conversation ID."
                            );
                        }
                    }


                    // SEND QUESTION TO BACKEND

                    const result = await request(

                        base +

                        "/" +

                        encodeURIComponent(
                            conversationId
                        ) +

                        "/ask",

                        {

                            method: "POST",

                            body:
                                JSON.stringify(payload)
                        }
                    );

                    if (!isActive()) return;

                    saved = true;


                    // REMOVE PROCESSING ANIMATION

                    loading.remove();


                    // ==================================
                    // FIX 2: DISPLAY ANSWER FIRST
                    // ==================================

                    const answer =

                        result.assistant_message?.content ??

                        result.answer;

                    if (

                        typeof answer !== "string" ||

                        !answer.trim()

                    ) {

                        throw new Error(
                            "Saved answer could not be displayed."
                        );
                    }

                    appendMessage(

                        {

                            ...result.assistant_message,

                            role: "assistant",

                            content: answer,

                            sources:

                                result.sources ??

                                result.assistant_message
                                    ?.sources,

                            disclaimer:

                                result.disclaimer ??

                                result.assistant_message
                                    ?.disclaimer
                        },

                        result.document_references || [],

                        result.context_information
                    );


                    // UPDATE CHAT TITLE

                    if (

                        subtitle.textContent
                            .startsWith("New conversation")

                    ) {

                        subtitle.textContent =
                            question.slice(0, 100);
                    }


                    // SCROLL TO GENERATED ANSWER

                    scrollMessages();


                    // ==================================
                    // FIX 3: SAFE STATISTICS REFRESH
                    // ==================================

                    // The response is already displayed.
                    // A statistics error will not remove it
                    // or automatically redirect to login.

                    try {

                        await refreshCounts();

                    } catch (error) {

                        if (!authLocked) {

                            showStatus(
                                "Answer saved. Sidebar counts could not be refreshed."
                            );
                        }
                    }


                } catch (error) {

                    if (!isActive()) return;

                    if (!authLocked) {

                        // Restore the question if the
                        // request did not confirm a save.

                        if (!saved) {

                            pending.remove();

                            prompt.value = question;
                        }

                        // Prevent accidental duplicate
                        // submission when the server may
                        // already have saved the answer.

                        needsReload = true;

                        showStatus(

                            error.message +

                            " Open History or start a new chat before sending again.",

                            "error"
                        );
                    }


                } finally {

                    loading.remove();

                    setBusy(false);

                    if (

                        isActive() &&

                        !authLocked &&

                        !needsReload

                    ) {

                        prompt.focus();
                    }
                }
            }
        );


        // ======================================
        // INITIALISE FRESH CHAT WORKSPACE
        // ======================================

        welcome();

        setBusy(true);


        // Load case documents for the selector.
        // Do not automatically load old chats.

        try {

            const data = await request(
                casePath + "/documents"
            );

            if (!isActive()) return;

            for (

                const item of rows(
                    data,
                    "documents"
                )

            ) {

                if (

                    String(item.case_id) ===

                    String(caseId)

                ) {

                    selectedDocument.add(

                        new Option(

                            item.filename,

                            item.id
                        )
                    );
                }
            }

        } catch (error) {

            if (!authLocked) {

                showStatus(

                    "Document options could not be loaded: " +

                    error.message,

                    "error"
                );
            }

        } finally {

            setBusy(false);
        }
    }


    // ==========================================
    // EXPORT CASE AI ASSISTANT
    // ==========================================

    window.JusticeCaseAssistant = {

        render,

        renderMarkdown
    };

})();
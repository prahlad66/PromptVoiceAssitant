(() => {
    "use strict";

    const STORAGE_KEYS = {
        theme: "nova_theme",
        muted: "nova_voice_muted",
        voice: "nova_voice_name",
        sessionId: "nova_session_id",
    };

    const dom = {
        sidebar: document.getElementById("sidebar"),
        sidebarBackdrop: document.getElementById("sidebar-backdrop"),
        openSidebarBtn: document.getElementById("open-sidebar-btn"),
        closeSidebarBtn: document.getElementById("close-sidebar-btn"),

        micBtn: document.getElementById("mic-btn"),
        mobileMicBtn: document.getElementById("mobile-mic-btn"),
        micRings: document.getElementById("mic-rings"),
        micHint: document.getElementById("mic-hint"),
        waveformCanvas: document.getElementById("waveform-canvas"),

        sidebarStatusBadge: document.getElementById("sidebar-status-badge"),
        headerStatusBadge: document.getElementById("header-status-badge"),

        muteBtn: document.getElementById("mute-btn"),
        muteLabel: document.getElementById("mute-label"),
        muteIconOn: document.getElementById("mute-icon-on"),
        muteIconOff: document.getElementById("mute-icon-off"),
        stopSpeakBtn: document.getElementById("stop-speak-btn"),
        voiceSelect: document.getElementById("voice-select"),

        themeToggleBtn: document.getElementById("theme-toggle-btn"),
        themeIconSun: document.getElementById("theme-icon-sun"),
        themeIconMoon: document.getElementById("theme-icon-moon"),

        geminiPill: document.getElementById("gemini-pill"),
        historyCount: document.getElementById("history-count"),
        storageEngineLabel: document.getElementById("storage-engine-label"),
        clearHistoryBtn: document.getElementById("clear-history-btn"),

        chatStream: document.getElementById("chat-stream"),
        emptyState: document.getElementById("empty-state"),
        chatMessages: document.getElementById("chat-messages"),
        interimBanner: document.getElementById("interim-banner"),
        interimText: document.getElementById("interim-text"),

        chatForm: document.getElementById("chat-form"),
        messageInput: document.getElementById("message-input"),
        sendBtn: document.getElementById("send-btn"),

        confirmModal: document.getElementById("confirm-modal"),
        modalTitle: document.getElementById("modal-title"),
        modalDescription: document.getElementById("modal-description"),
        modalUrlBox: document.getElementById("modal-url-box"),
        modalCancelBtn: document.getElementById("modal-cancel-btn"),
        modalConfirmBtn: document.getElementById("modal-confirm-btn"),

        clearModal: document.getElementById("clear-modal"),
        clearCancelBtn: document.getElementById("clear-cancel-btn"),
        clearConfirmBtn: document.getElementById("clear-confirm-btn"),
    };

    const state = {
        status: "Idle",
        isListening: false,
        isThinking: false,
        isSpeaking: false,
        isMuted: localStorage.getItem(STORAGE_KEYS.muted) === "true",
        selectedVoiceName: localStorage.getItem(STORAGE_KEYS.voice) || "",
        voices: [],
        recognition: null,
        pendingExternalUrl: null,
        speechEnergy: 0,
        sessionId: getOrCreateSessionId(),
        messageCount: 0,
    };

    function getOrCreateSessionId() {
        let id = localStorage.getItem(STORAGE_KEYS.sessionId);
        if (!id || id === "default" || !/^[a-zA-Z0-9_-]{8,64}$/.test(id)) {
            if (window.crypto && typeof window.crypto.randomUUID === "function") {
                id = "nv_" + window.crypto.randomUUID().replace(/-/g, "");
            } else {
                id = "nv_" + Math.random().toString(36).substring(2, 12) + Date.now().toString(36);
            }
            localStorage.setItem(STORAGE_KEYS.sessionId, id);
        }
        return id;
    }

    /* ---------------- Theme Management ---------------- */
    function applyTheme(theme) {
        const resolved = theme === "light" ? "light" : "dark";
        document.documentElement.setAttribute("data-theme", resolved);
        localStorage.setItem(STORAGE_KEYS.theme, resolved);
        dom.themeIconSun.classList.toggle("hidden", resolved === "light");
        dom.themeIconMoon.classList.toggle("hidden", resolved === "dark");
    }

    function initTheme() {
        const saved = localStorage.getItem(STORAGE_KEYS.theme) || "dark";
        applyTheme(saved);
        dom.themeToggleBtn.addEventListener("click", () => {
            const current = document.documentElement.getAttribute("data-theme");
            applyTheme(current === "dark" ? "light" : "dark");
        });
    }

    /* ---------------- Status & Visual State ---------------- */
    function setAssistantStatus(nextStatus) {
        state.status = nextStatus;
        const lower = nextStatus.toLowerCase();

        [dom.sidebarStatusBadge, dom.headerStatusBadge].forEach((badge) => {
            badge.classList.remove(
                "status-idle",
                "status-listening",
                "status-thinking",
                "status-speaking"
            );
            badge.classList.add(`status-${lower}`);
            badge.querySelector(".status-text").textContent = nextStatus;
        });

        dom.micRings.classList.remove("active", "thinking", "speaking");
        dom.micBtn.classList.remove("listening");
        dom.mobileMicBtn.classList.remove("listening");

        if (nextStatus === "Listening") {
            dom.micRings.classList.add("active");
            dom.micBtn.classList.add("listening");
            dom.mobileMicBtn.classList.add("listening");
            dom.micBtn.setAttribute("aria-pressed", "true");
            dom.micHint.textContent = "Listening... speak clearly or tap to stop";
        } else if (nextStatus === "Thinking") {
            dom.micRings.classList.add("thinking");
            dom.micBtn.setAttribute("aria-pressed", "false");
            dom.micHint.textContent = "Processing your request...";
        } else if (nextStatus === "Speaking") {
            dom.micRings.classList.add("speaking");
            dom.micBtn.setAttribute("aria-pressed", "false");
            dom.micHint.textContent = "NOVA is speaking...";
        } else {
            dom.micBtn.setAttribute("aria-pressed", "false");
            dom.micHint.textContent = "Tap the microphone or type below";
        }

        dom.stopSpeakBtn.disabled = nextStatus !== "Speaking";
    }

    /* ---------------- Waveform Visualizer ---------------- */
    function startWaveformLoop() {
        const canvas = dom.waveformCanvas;
        const ctx = canvas.getContext("2d");
        let phase = 0;

        function render() {
            const width = canvas.width;
            const height = canvas.height;
            ctx.clearRect(0, 0, width, height);

            state.speechEnergy = Math.max(0, state.speechEnergy * 0.92);

            let baseAmp = 4;
            let speed = 0.04;
            if (state.status === "Listening") {
                baseAmp = 12 + state.speechEnergy * 10;
                speed = 0.14;
            } else if (state.status === "Speaking") {
                baseAmp = 14 + Math.abs(Math.sin(phase * 1.4)) * 7;
                speed = 0.16;
            } else if (state.status === "Thinking") {
                baseAmp = 9;
                speed = 0.1;
            }

            phase += speed;

            const grad = ctx.createLinearGradient(0, 0, width, 0);
            grad.addColorStop(0, "#22d3ee");
            grad.addColorStop(0.5, "#3b82f6");
            grad.addColorStop(1, "#a855f7");

            const barCount = 34;
            const gap = width / barCount;
            ctx.fillStyle = grad;

            for (let i = 0; i < barCount; i++) {
                const norm = i / barCount;
                const envelope = Math.sin(norm * Math.PI);
                const wave =
                    Math.sin(phase + i * 0.42) * 0.6 +
                    Math.cos(phase * 1.3 - i * 0.28) * 0.4;
                const barHeight = Math.max(
                    4,
                    Math.abs(wave) * baseAmp * envelope * 2 + 4
                );
                const x = i * gap + gap * 0.25;
                const y = (height - barHeight) / 2;
                const barWidth = Math.max(2.5, gap * 0.5);

                ctx.beginPath();
                ctx.roundRect(x, y, barWidth, barHeight, 3);
                ctx.fill();
            }

            requestAnimationFrame(render);
        }

        requestAnimationFrame(render);
    }

    /* ---------------- Voice Output (SpeechSynthesis) ---------------- */
    function loadVoices() {
        if (!("speechSynthesis" in window)) {
            dom.voiceSelect.innerHTML =
                '<option value="">SpeechSynthesis unsupported</option>';
            dom.voiceSelect.disabled = true;
            return;
        }

        const voices = window.speechSynthesis.getVoices();
        state.voices = voices;

        dom.voiceSelect.innerHTML = "";
        const defaultOpt = document.createElement("option");
        defaultOpt.value = "";
        defaultOpt.textContent = voices.length
            ? "Default System Voice"
            : "Loading voices...";
        dom.voiceSelect.appendChild(defaultOpt);

        voices.forEach((voice) => {
            const opt = document.createElement("option");
            opt.value = voice.name;
            opt.textContent = `${voice.name} (${voice.lang})`;
            if (voice.name === state.selectedVoiceName) {
                opt.selected = true;
            }
            dom.voiceSelect.appendChild(opt);
        });
    }

    function updateMuteUI() {
        dom.muteBtn.classList.toggle("muted", state.isMuted);
        dom.muteBtn.setAttribute("aria-pressed", String(state.isMuted));
        dom.muteLabel.textContent = state.isMuted ? "Muted" : "Voice On";
        dom.muteIconOn.classList.toggle("hidden", state.isMuted);
        dom.muteIconOff.classList.toggle("hidden", !state.isMuted);
    }

    function stopSpeaking() {
        if ("speechSynthesis" in window) {
            window.speechSynthesis.cancel();
        }
        state.isSpeaking = false;
        if (!state.isListening && !state.isThinking) {
            setAssistantStatus("Idle");
        }
    }

    function cleanTextForSpeech(text) {
        return text
            .replace(/```[\s\S]*?```/g, "code snippet omitted")
            .replace(/`([^`]+)`/g, "$1")
            .replace(/\*\*([^*]+)\*\*/g, "$1")
            .replace(/\*([^*]+)\*/g, "$1")
            .replace(/https?:\/\/\S+/g, "external link")
            .trim();
    }

    function speakText(text) {
        if (state.isMuted || !("speechSynthesis" in window)) {
            return;
        }
        const spoken = cleanTextForSpeech(text);
        if (!spoken) return;

        window.speechSynthesis.cancel();

        const utterance = new SpeechSynthesisUtterance(spoken);
        if (state.selectedVoiceName) {
            const chosen = state.voices.find(
                (v) => v.name === state.selectedVoiceName
            );
            if (chosen) utterance.voice = chosen;
        } else {
            const preferred = state.voices.find((v) =>
                v.lang.toLowerCase().startsWith("en")
            );
            if (preferred) utterance.voice = preferred;
        }

        utterance.rate = 1.0;
        utterance.pitch = 1.0;

        utterance.onstart = () => {
            state.isSpeaking = true;
            if (!state.isListening) {
                setAssistantStatus("Speaking");
            }
        };

        utterance.onend = () => {
            state.isSpeaking = false;
            if (!state.isListening && !state.isThinking) {
                setAssistantStatus("Idle");
            }
        };

        utterance.onerror = () => {
            state.isSpeaking = false;
            if (!state.isListening && !state.isThinking) {
                setAssistantStatus("Idle");
            }
        };

        window.speechSynthesis.speak(utterance);
    }

    function initSpeechOutput() {
        updateMuteUI();
        loadVoices();
        if ("speechSynthesis" in window) {
            window.speechSynthesis.onvoiceschanged = loadVoices;
        }

        dom.voiceSelect.addEventListener("change", (e) => {
            state.selectedVoiceName = e.target.value;
            localStorage.setItem(STORAGE_KEYS.voice, state.selectedVoiceName);
        });

        dom.muteBtn.addEventListener("click", () => {
            state.isMuted = !state.isMuted;
            localStorage.setItem(STORAGE_KEYS.muted, String(state.isMuted));
            updateMuteUI();
            if (state.isMuted) {
                stopSpeaking();
            }
        });

        dom.stopSpeakBtn.addEventListener("click", stopSpeaking);
    }

    /* ---------------- Voice Input (Web Speech API) ---------------- */
    function initSpeechRecognition() {
        const SpeechRecognition =
            window.SpeechRecognition || window.webkitSpeechRecognition;

        if (!SpeechRecognition) {
            dom.micHint.textContent =
                "Voice input requires Chrome, Edge, or Safari. Type below anytime.";
            [dom.micBtn, dom.mobileMicBtn].forEach((btn) => {
                btn.addEventListener("click", () => {
                    appendLocalNotice(
                        "Your current browser does not support the Web Speech API. Please type your message or open NOVA in Chrome, Edge, or Safari."
                    );
                });
            });
            return;
        }

        const recognition = new SpeechRecognition();
        recognition.lang = "en-US";
        recognition.interimResults = true;
        recognition.continuous = false;
        recognition.maxAlternatives = 1;
        state.recognition = recognition;

        let finalTranscript = "";

        recognition.onstart = () => {
            finalTranscript = "";
            state.isListening = true;
            setAssistantStatus("Listening");
            dom.interimBanner.classList.remove("hidden");
            dom.interimText.textContent = "Listening for your voice command...";
        };

        recognition.onspeechstart = () => {
            state.speechEnergy = 1.0;
        };

        recognition.onresult = (event) => {
            let interim = "";
            for (let i = event.resultIndex; i < event.results.length; i++) {
                const transcript = event.results[i][0].transcript;
                if (event.results[i].isFinal) {
                    finalTranscript += transcript + " ";
                } else {
                    interim += transcript;
                }
            }
            state.speechEnergy = 1.0;
            const display = (finalTranscript + interim).trim();
            dom.interimText.textContent = display
                ? `Recognized: "${display}"`
                : "Listening...";
        };

        recognition.onerror = (event) => {
            state.isListening = false;
            dom.interimBanner.classList.add("hidden");
            if (!state.isThinking && !state.isSpeaking) {
                setAssistantStatus("Idle");
            }

            if (event.error === "not-allowed" || event.error === "service-not-allowed") {
                appendLocalNotice(
                    "Microphone permission was denied. Please allow microphone access in your browser settings to use voice input."
                );
            } else if (event.error === "no-speech") {
                dom.micHint.textContent = "No speech detected. Tap microphone to try again.";
            } else if (event.error !== "aborted") {
                appendLocalNotice(`Voice recognition error: ${event.error}`);
            }
        };

        recognition.onend = () => {
            state.isListening = false;
            dom.interimBanner.classList.add("hidden");
            const spokenText = finalTranscript.trim();
            finalTranscript = "";

            if (spokenText) {
                sendMessage(spokenText);
            } else if (!state.isThinking && !state.isSpeaking) {
                setAssistantStatus("Idle");
            }
        };

        const toggleListening = () => {
            if (state.isThinking) return;
            if (state.isSpeaking) stopSpeaking();

            if (state.isListening) {
                recognition.stop();
            } else {
                try {
                    recognition.start();
                } catch {
                    // Ignore duplicate start attempts while recognition is winding down.
                }
            }
        };

        dom.micBtn.addEventListener("click", toggleListening);
        dom.mobileMicBtn.addEventListener("click", toggleListening);
    }

    /* ---------------- Safe Rendering & Chat UI ---------------- */
    function escapeHtml(raw) {
        const div = document.createElement("div");
        div.textContent = raw;
        return div.innerHTML;
    }

    function formatSafeContent(raw) {
        let escaped = escapeHtml(raw);
        escaped = escaped.replace(/`([^`\n]+)`/g, "<code>$1</code>");
        escaped = escaped.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
        escaped = escaped.replace(/\n/g, "<br>");
        return escaped;
    }

    function formatTimestamp(isoString) {
        const date = isoString ? new Date(isoString) : new Date();
        if (Number.isNaN(date.getTime())) return "";
        return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    }

    function intentLabel(intent) {
        const labels = {
            gemini: "Gemini AI",
            task: "Task",
            error: "Notice",
            chat: "Chat",
        };
        return labels[intent] || "NOVA";
    }

    function updateHistoryCounter(count) {
        state.messageCount = count;
        const noun = count === 1 ? "message" : "messages";
        dom.historyCount.textContent = `${count} ${noun}`;
        dom.emptyState.classList.toggle("hidden", count > 0);
    }

    function scrollToBottom() {
        dom.chatStream.scrollTop = dom.chatStream.scrollHeight;
    }

    function renderMessageBubble(msg) {
        const row = document.createElement("div");
        row.className = `msg-row ${msg.role}`;

        const avatar = document.createElement("div");
        avatar.className = "msg-avatar";
        avatar.textContent = msg.role === "user" ? "YOU" : "NV";

        const bubble = document.createElement("div");
        bubble.className = "msg-bubble";

        const contentEl = document.createElement("div");
        contentEl.className = "msg-text";
        contentEl.innerHTML = formatSafeContent(msg.content);
        bubble.appendChild(contentEl);

        const meta = document.createElement("div");
        meta.className = "msg-meta";

        if (msg.role === "assistant") {
            const tag = document.createElement("span");
            tag.className = "intent-tag";
            tag.textContent = intentLabel(msg.intent);
            meta.appendChild(tag);
        }

        const timeSpan = document.createElement("span");
        timeSpan.textContent = formatTimestamp(msg.created_at);
        meta.appendChild(timeSpan);

        if (msg.role === "assistant") {
            const replayBtn = document.createElement("button");
            replayBtn.type = "button";
            replayBtn.className = "replay-btn";
            replayBtn.textContent = "Speak";
            replayBtn.addEventListener("click", () => speakText(msg.content));
            meta.appendChild(replayBtn);
        }

        bubble.appendChild(meta);
        row.appendChild(avatar);
        row.appendChild(bubble);

        dom.chatMessages.appendChild(row);
        scrollToBottom();
    }

    function appendLocalNotice(text) {
        renderMessageBubble({
            role: "assistant",
            content: text,
            intent: "error",
            created_at: new Date().toISOString(),
        });
        dom.emptyState.classList.add("hidden");
    }

    function showThinkingBubble() {
        const row = document.createElement("div");
        row.className = "msg-row assistant";
        row.id = "thinking-bubble";

        const avatar = document.createElement("div");
        avatar.className = "msg-avatar";
        avatar.textContent = "NV";

        const bubble = document.createElement("div");
        bubble.className = "msg-bubble";
        bubble.innerHTML =
            '<div class="typing-dots" aria-label="NOVA is thinking"><span></span><span></span><span></span></div>';

        row.appendChild(avatar);
        row.appendChild(bubble);
        dom.chatMessages.appendChild(row);
        scrollToBottom();
    }

    function removeThinkingBubble() {
        const el = document.getElementById("thinking-bubble");
        if (el) el.remove();
    }

    /* ---------------- External Website Confirmation Modal ---------------- */
    function openUrlConfirmationModal(action) {
        if (!action || action.type !== "open_url" || !action.url) return;
        if (!/^https?:\/\//i.test(action.url)) return;

        state.pendingExternalUrl = action.url;
        dom.modalTitle.textContent = `Open ${action.label || "External Website"}?`;
        dom.modalUrlBox.textContent = action.url;
        dom.confirmModal.classList.remove("hidden");
    }

    function closeUrlModal() {
        state.pendingExternalUrl = null;
        dom.confirmModal.classList.add("hidden");
    }

    function initModals() {
        dom.modalCancelBtn.addEventListener("click", closeUrlModal);
        dom.modalConfirmBtn.addEventListener("click", () => {
            const targetUrl = state.pendingExternalUrl;
            closeUrlModal();
            if (targetUrl && /^https?:\/\//i.test(targetUrl)) {
                window.open(targetUrl, "_blank", "noopener,noreferrer");
            }
        });

        dom.confirmModal.addEventListener("click", (e) => {
            if (e.target === dom.confirmModal) closeUrlModal();
        });

        dom.clearHistoryBtn.addEventListener("click", () => {
            dom.clearModal.classList.remove("hidden");
        });
        dom.clearCancelBtn.addEventListener("click", () => {
            dom.clearModal.classList.add("hidden");
        });
        dom.clearModal.addEventListener("click", (e) => {
            if (e.target === dom.clearModal) dom.clearModal.classList.add("hidden");
        });
        dom.clearConfirmBtn.addEventListener("click", clearHistory);
    }

    /* ---------------- Backend API Calls ---------------- */
    async function loadHealth() {
        try {
            const res = await fetch("/api/health");
            if (!res.ok) return;
            const data = await res.json();

            dom.geminiPill.textContent = data.gemini_configured
                ? "Gemini: Connected"
                : "Gemini: Key Missing";
            dom.geminiPill.classList.toggle("ready", Boolean(data.gemini_configured));
            dom.geminiPill.classList.toggle("missing", !data.gemini_configured);

            if (data.storage_engine && dom.storageEngineLabel) {
                dom.storageEngineLabel.textContent = data.storage_engine;
            }
        } catch {
            dom.geminiPill.textContent = "Backend: Offline";
        }
    }

    async function loadHistory() {
        try {
            const res = await fetch(
                `/api/history?session_id=${encodeURIComponent(state.sessionId)}`
            );
            if (!res.ok) return;
            const data = await res.json();
            const messages = Array.isArray(data.messages) ? data.messages : [];

            if (data.storage_engine && dom.storageEngineLabel) {
                dom.storageEngineLabel.textContent = data.storage_engine;
            }

            dom.chatMessages.innerHTML = "";
            messages.forEach(renderMessageBubble);
            updateHistoryCounter(messages.length);
        } catch {
            appendLocalNotice("Could not load previous chat history from database.");
        }
    }

    async function clearHistory() {
        dom.clearModal.classList.add("hidden");
        stopSpeaking();
        try {
            const res = await fetch(
                `/api/history?session_id=${encodeURIComponent(state.sessionId)}`,
                { method: "DELETE" }
            );
            if (!res.ok) throw new Error("Failed to clear history");
            dom.chatMessages.innerHTML = "";
            updateHistoryCounter(0);
        } catch {
            appendLocalNotice("Unable to clear chat history right now.");
        }
    }

    async function sendMessage(rawText) {
        const message = rawText.trim();
        if (!message || state.isThinking) return;

        stopSpeaking();
        dom.emptyState.classList.add("hidden");
        renderMessageBubble({
            role: "user",
            content: message,
            intent: "chat",
            created_at: new Date().toISOString(),
        });
        updateHistoryCounter(state.messageCount + 1);

        state.isThinking = true;
        dom.sendBtn.disabled = true;
        setAssistantStatus("Thinking");
        showThinkingBubble();

        try {
            const response = await fetch("/api/chat", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    message,
                    session_id: state.sessionId,
                }),
            });

            const data = await response.json();
            removeThinkingBubble();

            if (!response.ok) {
                const errText = data.error || "Request failed. Please try again.";
                appendLocalNotice(errText);
                setAssistantStatus("Idle");
                return;
            }

            const assistantMsg = data.assistant_message || {
                role: "assistant",
                content: data.reply,
                intent: data.intent || "chat",
                created_at: new Date().toISOString(),
            };

            renderMessageBubble(assistantMsg);
            updateHistoryCounter(state.messageCount + 1);

            if (!state.isMuted && "speechSynthesis" in window) {
                speakText(data.reply);
            } else {
                setAssistantStatus("Idle");
            }

            if (data.action && data.action.type === "open_url") {
                openUrlConfirmationModal(data.action);
            }
        } catch {
            removeThinkingBubble();
            appendLocalNotice(
                "Unable to reach the NOVA Flask backend. Make sure app.py is running."
            );
            setAssistantStatus("Idle");
        } finally {
            state.isThinking = false;
            dom.sendBtn.disabled = false;
        }
    }

    /* ---------------- Composer & Sidebar Navigation ---------------- */
    function initComposerAndNav() {
        const autoResize = () => {
            dom.messageInput.style.height = "auto";
            dom.messageInput.style.height = `${Math.min(
                dom.messageInput.scrollHeight,
                140
            )}px`;
        };

        dom.messageInput.addEventListener("input", autoResize);
        dom.messageInput.addEventListener("keydown", (e) => {
            if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                dom.chatForm.requestSubmit();
            }
        });

        dom.chatForm.addEventListener("submit", (e) => {
            e.preventDefault();
            const text = dom.messageInput.value.trim();
            if (!text) return;
            dom.messageInput.value = "";
            autoResize();
            sendMessage(text);
        });

        document.querySelectorAll("[data-command]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const cmd = btn.getAttribute("data-command");
                closeSidebarMobile();
                if (cmd) sendMessage(cmd);
            });
        });

        const openSidebarMobile = () => {
            dom.sidebar.classList.add("open");
            dom.sidebarBackdrop.classList.add("open");
        };
        const closeSidebarMobile = () => {
            dom.sidebar.classList.remove("open");
            dom.sidebarBackdrop.classList.remove("open");
        };

        dom.openSidebarBtn.addEventListener("click", openSidebarMobile);
        dom.closeSidebarBtn.addEventListener("click", closeSidebarMobile);
        dom.sidebarBackdrop.addEventListener("click", closeSidebarMobile);
    }

    /* ---------------- Boot ---------------- */
    document.addEventListener("DOMContentLoaded", () => {
        initTheme();
        setAssistantStatus("Idle");
        startWaveformLoop();
        initSpeechOutput();
        initSpeechRecognition();
        initModals();
        initComposerAndNav();
        loadHealth();
        loadHistory();
    });
})();

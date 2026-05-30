let speechRecognition = null;
let isListening = false;
let statusInterval = null;
let logInterval = null;
let lastPrompt = "";
let blockDictionary = {};

// Initialize everything on DOM Content Loaded
document.addEventListener('DOMContentLoaded', async () => {
    initSpeechRecognition();
    initStatusPolling();
    initEventListeners();
    initConnectionModal();
    initAutoRunSetting();
    await syncSettingsWithLocalStorage();
    
    // Initial status call
    updateStatus();
});

// Setup Web Speech API
function initSpeechRecognition() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
        console.warn("Web Speech API is not supported in this browser.");
        document.getElementById('mic-btn').title = "Speech recognition not supported in this browser";
        return;
    }
    
    speechRecognition = new SpeechRecognition();
    speechRecognition.continuous = false;
    speechRecognition.interimResults = false;
    speechRecognition.lang = 'en-US';
    
    speechRecognition.onstart = () => {
        isListening = true;
        const micBtn = document.getElementById('mic-btn');
        micBtn.classList.add('recording');
        micBtn.querySelector('.mic-text').innerText = "Listening...";
        document.getElementById('voice-wave').style.display = 'flex';
    };
    
    speechRecognition.onend = () => {
        isListening = false;
        const micBtn = document.getElementById('mic-btn');
        micBtn.classList.remove('recording');
        micBtn.querySelector('.mic-text').innerText = "Click to Talk";
        document.getElementById('voice-wave').style.display = 'none';
    };
    
    speechRecognition.onresult = (event) => {
        const transcript = event.results[0][0].transcript;
        document.getElementById('chat-input').value = transcript;
        // Auto-send voice input
        sendChatMessage();
    };
    
    speechRecognition.onerror = (event) => {
        console.error("Speech recognition error:", event.error);
        addTerminalLine(`[Speech Error] ${event.error}`, 'error-line');
    };
}

// Toggle Mic Listening
function toggleMic() {
    if (!speechRecognition) {
        alert("Voice recognition is not supported by your browser. Please type your commands.");
        return;
    }
    
    if (isListening) {
        speechRecognition.stop();
    } else {
        speechRecognition.start();
    }
}

// Event Listeners setup
function initEventListeners() {
    // Chat Send
    document.getElementById('send-btn').addEventListener('click', sendChatMessage);
    document.getElementById('chat-input').addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            sendChatMessage();
        }
    });
    
    // Mic Button
    document.getElementById('mic-btn').addEventListener('click', toggleMic);
    
    // Run Code Button
    document.getElementById('run-code-btn').addEventListener('click', runGeneratedCode);

    // Player dropdown selection listener
    const selectEl = document.getElementById('select-player');
    if (selectEl) {
        selectEl.addEventListener('change', async (e) => {
            const newPlayer = e.target.value;
            if (newPlayer && newPlayer !== '--') {
                try {
                    addTerminalLine(`[System] Switching active player to: ${newPlayer}`, 'system-line');
                    const response = await fetch('/api/select_player', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ player: newPlayer })
                    });
                    const data = await response.json();
                    if (data.status === 'success') {
                        addTerminalLine(`[System] Switched to player: ${newPlayer}`, 'success-line');
                        updateStatus(); // Refresh status immediately
                    } else {
                        addTerminalLine(`[Error] Failed to switch player: ${data.error}`, 'error-line');
                    }
                } catch (err) {
                    console.error("Failed to switch player:", err);
                    addTerminalLine(`[Error] Network error switching player: ${err}`, 'error-line');
                }
            }
        });
    }
}

// Poll Minecraft status
function initStatusPolling() {
    statusInterval = setInterval(updateStatus, 3000);
}

let currentOnlinePlayers = [];

function updatePlayerDropdown(onlinePlayers, activePlayer) {
    const selectEl = document.getElementById('select-player');
    if (!selectEl) return;
    
    const sortedOnline = [...onlinePlayers].sort();
    const sortedCurrent = [...currentOnlinePlayers].sort();
    
    if (JSON.stringify(sortedOnline) !== JSON.stringify(sortedCurrent)) {
        currentOnlinePlayers = onlinePlayers;
        selectEl.innerHTML = '';
        onlinePlayers.forEach(player => {
            const opt = document.createElement('option');
            opt.value = player;
            opt.innerText = player;
            selectEl.appendChild(opt);
        });
    }
    
    if (selectEl.value !== activePlayer) {
        selectEl.value = activePlayer;
    }
}

// Update status function
async function updateStatus() {
    try {
        const response = await fetch('/api/status');
        const data = await response.json();
        
        const badge = document.getElementById('server-badge');
        const badgeText = document.getElementById('server-status-text');
        
        const hostInfo = data.host && data.port ? ` (${data.host}:${data.port})` : '';
        
        if (data.connected) {
            badge.className = "server-status-badge connected";
            badgeText.innerText = "CONNECTED" + hostInfo;
            
            // Rebuild/update the select element dynamically
            updatePlayerDropdown(data.players || [data.player], data.player);
            
            if (data.coords) {
                document.getElementById('val-facing').innerText = data.facing || "--";
                document.getElementById('val-x').innerText = data.coords.x.toFixed(2);
                document.getElementById('val-y').innerText = data.coords.y.toFixed(2);
                document.getElementById('val-z').innerText = data.coords.z.toFixed(2);
                
                // Compass Needle Rotation
                // Minecraft yaw: 0 = South, 90 = West, 180 = North, 270/-90 = East
                if (data.rotation && typeof data.rotation.yaw === 'number') {
                    // Rotate dial in reverse to make needle point North
                    const yaw = data.rotation.yaw;
                    document.getElementById('compass-dial').style.transform = `rotate(${-yaw}deg)`;
                }
            } else {
                setPlayerOfflineState(data.info || "Offline");
            }
            
            // Render perception blocks
            renderPerceptionBlocks(data.nearby_blocks);
        } else {
            badge.className = "server-status-badge disconnected";
            badgeText.innerText = "DISCONNECTED" + hostInfo;
            setPlayerOfflineState("Server Offline");
        }
    } catch (err) {
        console.error("Failed to fetch status:", err);
    }
}

function setPlayerOfflineState(msg) {
    const selectEl = document.getElementById('select-player');
    if (selectEl) {
        selectEl.innerHTML = `<option value="--">--</option>`;
        currentOnlinePlayers = [];
    }
    document.getElementById('val-facing').innerText = msg;
    document.getElementById('val-x').innerText = "0.00";
    document.getElementById('val-y').innerText = "0.00";
    document.getElementById('val-z').innerText = "0.00";
    document.getElementById('compass-dial').style.transform = `rotate(0deg)`;
}

// Render perception blocks
function renderPerceptionBlocks(blocks) {
    const listEl = document.getElementById('block-list');
    listEl.innerHTML = '';
    
    if (!blocks || Object.keys(blocks).length === 0 || blocks.error) {
        listEl.innerHTML = `<div class="no-blocks">${blocks?.error || 'No blocks detected.'}</div>`;
        return;
    }
    
    for (const [blockId, count] of Object.entries(blocks)) {
        // Find block name from ID if possible
        const blockName = getBlockNameFromId(blockId);
        const tag = document.createElement('div');
        tag.className = 'block-tag';
        tag.innerHTML = `<span>${blockName}</span> <span class="count">${count}</span>`;
        listEl.appendChild(tag);
    }
}

// Translate Block ID to Name
function getBlockNameFromId(id) {
    const numId = parseInt(id);
    for (const [name, info] of Object.entries(blockDictionary)) {
        if (info.id === numId) {
            return name.replace('BLOCK_', '').toLowerCase().replace(/_/g, ' ');
        }
    }
    return `block ${id}`;
}

// Send chat message
async function sendChatMessage() {
    const inputEl = document.getElementById('chat-input');
    const text = inputEl.value.trim();
    if (!text) return;
    
    lastPrompt = text;
    inputEl.value = '';
    
    // Add user bubble
    appendChatBubble(text, 'user-bubble');
    
    // Disable input while processing
    setInputDisabled(true);
    
    // Add thinking AI bubble
    const aiBubbleId = appendChatBubble('<i class="fa-solid fa-spinner fa-spin"></i> Analyzing intent...', 'ai-bubble');
    
    try {
        const response = await fetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: text })
        });
        
        const data = await response.json();
        const aiBubble = document.getElementById(aiBubbleId);
        
        if (data.error) {
            aiBubble.innerHTML = `<i class="fa-solid fa-triangle-exclamation"></i> Error: ${data.error}`;
            return;
        }
        
        if (data.is_mc_intent) {
            let bubbleHtml = `<div class="ai-explanation"><strong>Plan:</strong> ${data.explanation}</div>`;
            if (data.code) {
                // Populate Code editor
                document.getElementById('code-editor').value = data.code;
                bubbleHtml += `<span class="code-preview-trigger" onclick="focusCodeEditor()"><i class="fa-solid fa-code"></i> Code generated! Inspect in sandbox on the right.</span>`;
                addTerminalLine(`[AI] Script generated for command: "${text}"`, 'warn-line');
                
                // Auto-run if enabled
                const autoRunCb = document.getElementById('auto-run-cb');
                if (autoRunCb && autoRunCb.checked) {
                    addTerminalLine(`[System] Auto-run enabled. Triggering script execution...`, 'system-line');
                    runGeneratedCode();
                }
            }
            aiBubble.innerHTML = bubbleHtml;
        } else {
            aiBubble.innerText = data.reply || "I'm not sure how to assist with that.";
        }
    } catch (err) {
        console.error("Chat API failed:", err);
        const aiBubble = document.getElementById(aiBubbleId);
        aiBubble.innerHTML = `<i class="fa-solid fa-triangle-exclamation"></i> Connection to AI server failed.`;
    } finally {
        setInputDisabled(false);
    }
}

// Run code execution
async function runGeneratedCode() {
    const code = document.getElementById('code-editor').value;
    if (!code.trim()) {
        alert("No code inside the sandbox editor. Generate some first!");
        return;
    }
    
    const runBtn = document.getElementById('run-code-btn');
    const execBadge = document.getElementById('execution-badge');
    
    runBtn.disabled = true;
    execBadge.innerText = "RUNNING";
    execBadge.className = "exec-badge running";
    
    // Clear terminal
    const term = document.getElementById('terminal-body');
    term.innerHTML = `<div class="terminal-line system-line">[System] Initiating execution script...</div>`;
    
    try {
        const response = await fetch('/api/execute', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ code: code, prompt: lastPrompt })
        });
        const data = await response.json();
        
        if (data.error) {
            addTerminalLine(`[Error] ${data.error}`, 'error-line');
            execBadge.innerText = "ERROR";
            execBadge.className = "exec-badge error";
            runBtn.disabled = false;
            return;
        }
        
        // Start log polling
        startLogPolling();
        
    } catch (err) {
        addTerminalLine(`[Network Error] Failed to execute code: ${err}`, 'error-line');
        execBadge.innerText = "ERROR";
        execBadge.className = "exec-badge error";
        runBtn.disabled = false;
    }
}

// Log Polling
function startLogPolling() {
    if (logInterval) clearInterval(logInterval);
    
    logInterval = setInterval(async () => {
        try {
            const response = await fetch('/api/logs');
            const data = await response.json();
            
            const term = document.getElementById('terminal-body');
            term.innerHTML = '';
            
            data.logs.forEach(line => {
                let cssClass = 'system-line';
                if (line.includes('[SUCCESS]')) cssClass = 'success-line';
                else if (line.includes('[WARNING]') || line.includes('[AI]')) cssClass = 'warn-line';
                else if (line.includes('[ERROR]') || line.includes('[CRITICAL')) cssClass = 'error-line';
                
                addTerminalLine(line, cssClass);
            });
            
            if (!data.active) {
                clearInterval(logInterval);
                document.getElementById('run-code-btn').disabled = false;
                
                const execBadge = document.getElementById('execution-badge');
                if (data.success) {
                    execBadge.innerText = "SUCCESS";
                    execBadge.className = "exec-badge success";
                } else {
                    execBadge.innerText = "FAILED";
                    execBadge.className = "exec-badge error";
                }
            }
        } catch (err) {
            console.error("Error polling logs:", err);
        }
    }, 500);
}

// Helper: Append line to terminal
function addTerminalLine(text, cssClass = 'system-line') {
    const term = document.getElementById('terminal-body');
    const line = document.createElement('div');
    line.className = `terminal-line ${cssClass}`;
    line.innerText = text;
    term.appendChild(line);
    term.scrollTop = term.scrollHeight;
}

// Helper: Append chat bubble
function appendChatBubble(text, type) {
    const container = document.getElementById('chat-messages');
    const bubble = document.createElement('div');
    const id = 'bubble-' + Date.now() + '-' + Math.floor(Math.random()*1000);
    bubble.id = id;
    bubble.className = `chat-bubble ${type}`;
    bubble.innerHTML = text;
    container.appendChild(bubble);
    container.scrollTop = container.scrollHeight;
    return id;
}

function setInputDisabled(disabled) {
    document.getElementById('chat-input').disabled = disabled;
    document.getElementById('send-btn').disabled = disabled;
    document.getElementById('mic-btn').disabled = disabled;
}

function focusCodeEditor() {
    const editor = document.getElementById('code-editor');
    editor.focus();
    editor.scrollIntoView({ behavior: 'smooth' });
}

// Macro helper
function sendQuickCommand(cmd) {
    document.getElementById('chat-input').value = cmd;
    sendChatMessage();
}

// Initialize connection manager modal & operations
function initConnectionModal() {
    // Open modal click
    document.getElementById('server-badge').addEventListener('click', () => {
        document.getElementById('connection-modal').classList.remove('hidden');
        fetchConnectionHistory();
        fetchLLMSettings();
    });
    
    // Close modal click
    document.getElementById('close-modal-btn').addEventListener('click', () => {
        document.getElementById('connection-modal').classList.add('hidden');
        clearConnectionAlert();
    });
    
    // Close modal on background click
    document.getElementById('connection-modal').addEventListener('click', (e) => {
        if (e.target.id === 'connection-modal') {
            document.getElementById('connection-modal').classList.add('hidden');
            clearConnectionAlert();
        }
    });
    
    // Connect click
    document.getElementById('connect-submit-btn').addEventListener('click', submitServerConnection);
    document.getElementById('llm-submit-btn').addEventListener('click', submitLLMSettings);
    
}

// Fetch connection history and active server from backend
async function fetchConnectionHistory(fillInputs = false) {
    try {
        const response = await fetch('/api/connection_history');
        const data = await response.json();
        
        if (fillInputs && data.active) {
            document.getElementById('server-host').value = data.active.host || '10.71.253.223';
            document.getElementById('server-port').value = data.active.port || 4711;
        }
        
        const localHistoryStr = localStorage.getItem('connectionHistory');
        const history = localHistoryStr ? JSON.parse(localHistoryStr) : [];
        
        renderConnectionHistory(data.active, history);
    } catch (err) {
        console.error("Failed to fetch connection history:", err);
    }
}

// Render dynamic connection history
function renderConnectionHistory(active, history) {
    const listEl = document.getElementById('connection-history-list');
    listEl.innerHTML = '';
    
    if (!history || history.length === 0) {
        listEl.innerHTML = '<div class="no-history">No connection history yet.</div>';
        return;
    }
    
    history.forEach(item => {
        const isActive = active && active.host === item.host && parseInt(active.port) === parseInt(item.port);
        const itemEl = document.createElement('div');
        itemEl.className = `history-item ${isActive ? 'active' : ''}`;
        
        itemEl.innerHTML = `
            <div class="history-details">
                <i class="fa-solid fa-server"></i>
                <span class="history-address">${item.host}:${item.port}</span>
            </div>
            ${isActive ? '<span class="history-badge">ACTIVE</span>' : ''}
        `;
        
        // Setup click to connect
        itemEl.addEventListener('click', () => {
            document.getElementById('server-host').value = item.host;
            document.getElementById('server-port').value = item.port;
            submitServerConnection();
        });
        
        listEl.appendChild(itemEl);
    });
}

// Submit connection to new server
async function submitServerConnection() {
    const hostEl = document.getElementById('server-host');
    const portEl = document.getElementById('server-port');
    const btnEl = document.getElementById('connect-submit-btn');
    const btnTextEl = document.getElementById('connect-btn-text');
    
    const host = hostEl.value.trim();
    const portVal = portEl.value.trim();
    
    if (!host || !portVal) {
        showConnectionAlert("Please enter both host and port.", "error");
        return;
    }
    
    const port = parseInt(portVal);
    if (isNaN(port)) {
        showConnectionAlert("Port must be a valid number.", "error");
        return;
    }
    
    // UI Loading state
    clearConnectionAlert();
    hostEl.disabled = true;
    portEl.disabled = true;
    btnEl.disabled = true;
    btnTextEl.innerText = "Connecting...";
    
    addTerminalLine(`[System] Attempting connection check to ${host}:${port}...`, 'system-line');
    
    try {
        const response = await fetch('/api/connect', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ host: host, port: port })
        });
        
        const data = await response.json();
        
        if (response.ok && data.status === 'success') {
            showConnectionAlert(`Successfully connected to ${host}:${port}!`, "success");
            addTerminalLine(`[System] Successfully connected to Minecraft server at ${host}:${port}`, 'success-line');
            
            // Save to localStorage
            localStorage.setItem('serverHost', host);
            localStorage.setItem('serverPort', String(port));
            
            // Update connection history list in localStorage
            const localHistoryStr = localStorage.getItem('connectionHistory');
            let history = localHistoryStr ? JSON.parse(localHistoryStr) : [];
            
            const newConn = { host: host, port: port };
            history = history.filter(c => !(c.host === host && parseInt(c.port) === port));
            history.unshift(newConn);
            history = history.slice(0, 10);
            
            localStorage.setItem('connectionHistory', JSON.stringify(history));
            
            // Re-fetch connection details
            renderConnectionHistory(data.active, history);
            
            // Refresh main status immediately
            updateStatus();
            
            // Close modal after a brief delay
            setTimeout(() => {
                document.getElementById('connection-modal').classList.add('hidden');
                clearConnectionAlert();
            }, 1000);
            
        } else {
            const errorMsg = data.error || "Failed to establish connection.";
            showConnectionAlert(errorMsg, "error");
            addTerminalLine(`[Error] Connection check failed to ${host}:${port}: ${errorMsg}`, 'error-line');
        }
    } catch (err) {
        console.error("Connection API call failed:", err);
        showConnectionAlert(`Network error: ${err.message || err}`, "error");
        addTerminalLine(`[Error] Network error checking connection to ${host}:${port}: ${err}`, 'error-line');
    } finally {
        hostEl.disabled = false;
        portEl.disabled = false;
        btnEl.disabled = false;
        btnTextEl.innerText = "Connect Server";
    }
}

// Show alert message in connection modal
function showConnectionAlert(message, type) {
    const alertEl = document.getElementById('connection-error-banner');
    alertEl.className = `modal-alert-banner ${type}`;
    alertEl.innerText = message;
}

// Clear alert message in connection modal
function clearConnectionAlert() {
    const alertEl = document.getElementById('connection-error-banner');
    alertEl.className = 'modal-alert-banner hidden';
    alertEl.innerText = '';
}

// Initialize auto-run state
function initAutoRunSetting() {
    const cb = document.getElementById('auto-run-cb');
    if (!cb) return;
    
    // Read from localStorage, default to true (selected)
    const stored = localStorage.getItem('autoRun');
    if (stored === null) {
        cb.checked = true;
        localStorage.setItem('autoRun', 'true');
    } else {
        cb.checked = stored === 'true';
    }
    
    // Bind change event to save state
    cb.addEventListener('change', (e) => {
        localStorage.setItem('autoRun', String(e.target.checked));
        addTerminalLine(`[System] Auto-run ${e.target.checked ? 'enabled' : 'disabled'}.`, 'system-line');
    });
}

// Fetch LLM settings from backend
async function fetchLLMSettings(fillInputs = false) {
    try {
        const response = await fetch('/api/llm_settings');
        const data = await response.json();
        
        if (data && fillInputs) {
            document.getElementById('llm-api-base').value = data.api_base || '';
            document.getElementById('llm-api-key').value = data.api_key || '';
            document.getElementById('llm-model').value = data.model || '';
        }
    } catch (err) {
        console.error("Failed to fetch LLM settings:", err);
    }
}

// Submit new LLM configurations
async function submitLLMSettings() {
    const baseEl = document.getElementById('llm-api-base');
    const keyEl = document.getElementById('llm-api-key');
    const modelEl = document.getElementById('llm-model');
    const btnEl = document.getElementById('llm-submit-btn');
    const btnTextEl = document.getElementById('llm-btn-text');
    
    const apiBase = baseEl.value.trim();
    const apiKey = keyEl.value.trim();
    const model = modelEl.value.trim();
    
    if (!apiBase || !apiKey || !model) {
        showConnectionAlert("All LLM settings (Base URL, API Key, and Model) are required.", "error");
        return;
    }
    
    // UI Loading state
    clearConnectionAlert();
    baseEl.disabled = true;
    keyEl.disabled = true;
    modelEl.disabled = true;
    btnEl.disabled = true;
    btnTextEl.innerText = "Saving...";
    
    addTerminalLine(`[System] Checking and updating LLM settings: ${model} on ${apiBase}...`, 'system-line');
    
    try {
        const response = await fetch('/api/llm_settings', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ api_base: apiBase, api_key: apiKey, model: model })
        });
        
        const data = await response.json();
        
        if (response.ok && data.status === 'success') {
            showConnectionAlert(`LLM settings verified and saved successfully!`, "success");
            addTerminalLine(`[System] Successfully verified and updated active LLM: ${model} at ${apiBase}`, 'success-line');
            
            // Save to localStorage
            localStorage.setItem('llmApiBase', apiBase);
            localStorage.setItem('llmApiKey', apiKey);
            localStorage.setItem('llmModel', model);
            
            // Close modal after a brief delay
            setTimeout(() => {
                document.getElementById('connection-modal').classList.add('hidden');
                clearConnectionAlert();
            }, 1000);
            
        } else {
            const errorMsg = data.error || "Failed to verify LLM settings.";
            showConnectionAlert(errorMsg, "error");
            addTerminalLine(`[Error] LLM verification failed: ${errorMsg}`, 'error-line');
        }
    } catch (err) {
        console.error("LLM API call failed:", err);
        showConnectionAlert(`Network error: ${err.message || err}`, "error");
        addTerminalLine(`[Error] Network error saving LLM configurations: ${err}`, 'error-line');
    } finally {
        baseEl.disabled = false;
        keyEl.disabled = false;
        modelEl.disabled = false;
        btnEl.disabled = false;
        btnTextEl.innerText = "Save LLM Config";
    }
}

// Synchronize localStorage with backend on startup
async function syncSettingsWithLocalStorage() {
    // 1. Minecraft Connection Settings
    const storedHost = localStorage.getItem('serverHost');
    const storedPort = localStorage.getItem('serverPort');
    
    let activeHost = storedHost;
    let activePort = storedPort;
    
    // Fetch defaults from backend to check what is in config.py
    let backendActiveHost = '10.71.253.223';
    let backendActivePort = 4711;
    
    try {
        const connResponse = await fetch('/api/connection_history');
        const connData = await connResponse.json();
        if (connData.active) {
            backendActiveHost = connData.active.host || backendActiveHost;
            backendActivePort = connData.active.port || backendActivePort;
        }
    } catch (err) {
        console.error("Failed to fetch backend connection defaults:", err);
    }
    
    // Load history list from browser localStorage
    const localHistoryStr = localStorage.getItem('connectionHistory');
    let connectionHistory = localHistoryStr ? JSON.parse(localHistoryStr) : [];
    
    if (!storedHost || !storedPort) {
        // Initialize browser storage with default settings in config.py
        localStorage.setItem('serverHost', backendActiveHost);
        localStorage.setItem('serverPort', String(backendActivePort));
        activeHost = backendActiveHost;
        activePort = backendActivePort;
        
        // Add to connectionHistory if empty
        if (connectionHistory.length === 0) {
            connectionHistory = [{ host: activeHost, port: parseInt(activePort) }];
            localStorage.setItem('connectionHistory', JSON.stringify(connectionHistory));
        }
        addTerminalLine(`[System] Initialized Server localStorage with default settings: ${activeHost}:${activePort}`, 'system-line');
    } else {
        // Sync the stored values to the backend immediately by making a POST request
        addTerminalLine(`[System] Found Server settings in localStorage. Syncing connection to ${activeHost}:${activePort}...`, 'system-line');
        try {
            const syncResponse = await fetch('/api/connect', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ host: activeHost, port: parseInt(activePort) })
            });
            const syncData = await syncResponse.json();
            if (syncResponse.ok && syncData.status === 'success') {
                addTerminalLine(`[System] Synced active connection to ${activeHost}:${activePort} successfully.`, 'success-line');
            } else {
                addTerminalLine(`[Warning] LocalStorage server offline or connection failed. Details: ${syncData.error}`, 'warn-line');
            }
        } catch (err) {
            console.error("Failed to sync server connection:", err);
        }
    }
    
    // Pre-populate input elements
    document.getElementById('server-host').value = activeHost;
    document.getElementById('server-port').value = activePort;
    renderConnectionHistory({ host: activeHost, port: parseInt(activePort) }, connectionHistory);
    
    // 2. LLM Configuration Settings
    const storedApiBase = localStorage.getItem('llmApiBase');
    const storedApiKey = localStorage.getItem('llmApiKey');
    const storedModel = localStorage.getItem('llmModel');
    
    let activeApiBase = storedApiBase;
    let activeApiKey = storedApiKey;
    let activeModel = storedModel;
    
    let backendLlm = null;
    try {
        const llmResponse = await fetch('/api/llm_settings');
        backendLlm = await llmResponse.json();
    } catch (err) {
        console.error("Failed to fetch backend LLM defaults:", err);
    }
    
    if (!storedApiBase || !storedApiKey || !storedModel) {
        if (backendLlm) {
            // Initialize browser storage with default settings in config.py
            localStorage.setItem('llmApiBase', backendLlm.api_base || '');
            localStorage.setItem('llmApiKey', backendLlm.api_key || '');
            localStorage.setItem('llmModel', backendLlm.model || '');
            activeApiBase = backendLlm.api_base;
            activeApiKey = backendLlm.api_key;
            activeModel = backendLlm.model;
            addTerminalLine(`[System] Initialized LLM localStorage with default settings: ${activeModel}`, 'system-line');
        }
    } else {
        // Sync the stored values to the backend immediately by making a POST request
        addTerminalLine(`[System] Found LLM settings in localStorage. Syncing LLM credentials...`, 'system-line');
        try {
            const syncResponse = await fetch('/api/llm_settings', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ api_base: activeApiBase, api_key: activeApiKey, model: activeModel })
            });
            const syncData = await syncResponse.json();
            if (syncResponse.ok && syncData.status === 'success') {
                addTerminalLine(`[System] Synced active LLM engine successfully.`, 'success-line');
            } else {
                addTerminalLine(`[Warning] LocalStorage LLM verification failed. Details: ${syncData.error}`, 'warn-line');
            }
        } catch (err) {
            console.error("Failed to sync LLM settings:", err);
        }
    }
    
    // Pre-populate LLM input elements
    document.getElementById('llm-api-base').value = activeApiBase || '';
    document.getElementById('llm-api-key').value = activeApiKey || '';
    document.getElementById('llm-model').value = activeModel || '';
}

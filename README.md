# 🚀 Minecraft AI Scene Generator & Assistant

An advanced, modern, and beautiful AI-powered web assistant that generates and executes live Python scripts in Minecraft Java Edition. By combining natural language processing, modern glassmorphic web design, and direct FruitJuice/Pyncraft server hook integrations, you can build, explore, and manipulate your Minecraft world simply by talking or chatting with an AI.

---

## ✨ Features

- **🗣️ Integrated Voice Control**: Speak your commands directly in the browser using the Web Speech API (speech-to-text), with automatic query correction optimized for Minecraft block naming.
- **🏗️ Smart Coding Sandbox**: Generates fully-functional Python scripts dynamically using an LLM, parses player position and direction, clears obstacles safely, and runs them live inside a secure in-browser code editor.
- **🎛️ Glassmorphic Connection & LLM Dashboard**:
  - **Minecraft Connection**: Live status pinging to any Minecraft server running the `FruitJuice` / `Pyncraft` socket interface.
  - **Dynamic LLM Engine Settings**: Dynamically update API base URLs, API keys, and model selections with a built-in automated verification test-ping.
- **💾 100% Stateless Server (LocalStorage Sync)**: Absolute privacy and scalability. No session, configuration, or history files are ever written to the server's disk at runtime. All settings and connection histories are kept purely in the browser's `localStorage` and synchronized dynamically to memory on startup.
- **🧭 Live Navigation HUD**: Glassmorphic dashboard compass dial rotating dynamically based on the player's yaw, and live coordinates tracking.
- **🪵 High-Level Structural Helpers**: Pre-baked geometry functions (`build_floor`, `build_wall`, `create_tunnel`, `clear_area`, `drain_pool`, etc.) to streamline complex construction tasks.

---

## 📸 Demonstration of Use

See the AI assistant in action inside the Minecraft world:

| 1. Standing in the World | 2. Issuing a Build Command | 3. Platform Constructed Live |
| :---: | :---: | :---: |
| ![Before Command](img/01_before_cmd.jpg) | ![Main UI Command Window](img/02_main_ui_cmd.jpg) | ![After Command Success](img/03_after_cmd.jpg) |

---

## 📂 Repository Structure

```
├── static/                     # Frontend assets
│   ├── index.html              # Beautiful glassmorphic UI interface
│   ├── script.js               # Client-side routing, speech API, & localStorage sync
│   └── style.css               # Premium cyber-neon styling and animations
├── img/                        # Visual usage demonstrations & assets
├── app.py                      # Standard Flask REST API backend entrypoint
├── assistant.py                # LLM interface, syntax validation, & python sandboxed execution
├── config.py                   # Pure static configuration presets (startup fallbacks)
├── helpers.py                  # Advanced geometric construction macros & pyncraft monkeypatch
├── requirements.txt            # Python pip dependencies
├── LICENSE                     # BSD 3-Clause License
└── README.md                   # Repository documentation
```

---

## 🛠️ Prerequisites

1. **Minecraft Java Edition**
2. **Minecraft server running the FruitJuice / Pyncraft socket connection plugin** (usually listening on port `4711`).
3. **OpenAI-compatible LLM Server** (e.g. vLLM, Ollama, OpenAI API, or other compatible local gateways).

---

## 🚀 Quick Start Guide

### 1. Clone & Set Up Python Environment
Ensure Python 3.10+ is installed. Install the pip dependencies:
```powershell
pip install -r requirements.txt
```

### 2. Run the Web Server
Launch the standard Flask backend:
```powershell
python app.py
```

### 3. Access the Dashboard & Configure via Web UI
Open your browser and navigate to:
**[http://localhost:8001](http://localhost:8001)**

1. Click the glowing **Server Status Badge** (e.g., `DISCONNECTED`) in the page header to open the widescreen **Connection Manager**.
2. Configure your environment directly in the fields:
   * **Minecraft Server Socket**: Specify host and port to connect to the FruitJuice plugin (e.g., `localhost:4711`).
   * **AI Model Endpoint**: Specify your OpenAI-compatible base URL (e.g., `http://localhost:8000/v1`), API key, and the model name.
3. Click **Connect Server** and **Save LLM Config**. The assistant will verify the links, establish connections, and save all preferences.

> [!TIP]
> All parameters are managed completely client-side in the browser's `localStorage` and synchronized automatically to the in-memory backend session. No configuration or history files are ever written to the server's disk!

---

## 📜 License

This repository is licensed under the **BSD 3-Clause License**. See the [LICENSE](LICENSE) file for the full text.

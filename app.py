import os
import sys
import json
import threading
import traceback
from flask import Flask, jsonify, request, send_from_directory
import pyncraft.minecraft as minecraft
import config
import assistant
import helpers

__version__ = "0.2"

app = Flask(__name__, static_folder='static', static_url_path='')


# Global state for execution logs and history
execution_logs = []
execution_active = False
execution_thread = None
execution_success = False

prompt_history = []
generated_scripts = []

# Dynamic player tracking
active_player = config.PLAYER_NAME

# Server connection variables initialized from config.py in-memory
active_host = config.FRUITJUICE_HOST
active_port = int(config.FRUITJUICE_PORT)

# Initialize LLM config from config.py in-memory
assistant.update_llm_config(
    config.OPENAI_API_BASE,
    config.OPENAI_API_KEY,
    config.LLM_MODEL
)

# Global lock for thread safety
log_lock = threading.Lock()

def add_log(message):
    with log_lock:
        execution_logs.append(str(message))
        print(f"[WebLog] {message}")

def run_script_async(code, mc, prompt):
    global execution_active, execution_success
    execution_active = True
    execution_success = False
    add_log(f"Starting execution of generated script...")
    
    try:
        # Run execution
        success = assistant.execute_generated_code(code, mc, log_func=add_log, user_request=prompt)
        execution_success = success
        if success:
            add_log("[SUCCESS] Code execution completed successfully.")
        else:
            add_log("[WARNING] Code execution failed. See logs above.")
    except Exception as e:
        execution_success = False
        add_log(f"[CRITICAL ERROR] Execution crashed: {e}\n{traceback.format_exc()}")
    finally:
        execution_active = False

@app.route('/')
def serve_index():
    return send_from_directory(app.static_folder, 'index.html')

@app.route('/api/status', methods=['GET'])
def get_status():
    try:
        mc = minecraft.Minecraft.create(active_host, active_port, active_player)
        
        # Fetch list of online players
        players = []
        try:
            pids = mc.getPlayerEntityIds()
            for pid in pids:
                try:
                    pname = mc.entity.getName(pid)
                    if pname:
                        players.append(pname)
                except Exception:
                    pass
        except Exception:
            pass
        if not players:
            players = [active_player]
        if active_player not in players:
            players.append(active_player)
            
        px, py, pz, yaw, pitch, facing = assistant.get_player_status(mc, active_player)
        
        if px is not None:
            # Live scan around player (radius=5)
            try:
                nearby_blocks = helpers.scan_area(mc, (px, py, pz), radius=5)
            except Exception as se:
                nearby_blocks = {"error": f"Scan failed: {se}"}
                
            return jsonify({
                "connected": True,
                "host": active_host,
                "port": active_port,
                "player": active_player,
                "players": players,
                "coords": {"x": round(px, 2), "y": round(py, 2), "z": round(pz, 2)},
                "rotation": {"yaw": round(yaw, 2), "pitch": round(pitch, 2)},
                "facing": facing,
                "nearby_blocks": nearby_blocks
            })
        else:
            return jsonify({
                "connected": True,
                "host": active_host,
                "port": active_port,
                "player": active_player,
                "players": players,
                "coords": None,
                "rotation": None,
                "facing": "unknown",
                "nearby_blocks": {},
                "info": "Could not fetch player details. Is a player logged in?"
            })
    except Exception as e:
        return jsonify({
            "connected": False,
            "host": active_host,
            "port": active_port,
            "error": f"Could not connect to Minecraft server at {active_host}:{active_port}: {e}"
        })

@app.route('/api/select_player', methods=['POST'])
def select_player():
    global active_player
    data = request.json or {}
    player = data.get('player', '').strip()
    if not player:
        return jsonify({"error": "No player specified"}), 400
    active_player = player
    print(f"[Web] Switched active player to: {active_player}")
    return jsonify({"status": "success", "player": active_player})

@app.route('/api/blocks', methods=['GET'])
def get_blocks():
    try:
        with open('block_dictionary.json', 'r', encoding='utf-8') as f:
            blocks = json.load(f)
        return jsonify(blocks)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/chat', methods=['POST'])
def chat():
    data = request.json or {}
    user_message = data.get('message', '').strip()
    
    if not user_message:
        return jsonify({"error": "Message is empty"}), 400
        
    prompt_history.append(user_message)
    
    # Establish connection
    try:
        mc = minecraft.Minecraft.create(active_host, active_port, active_player)
    except Exception as e:
        return jsonify({
            "is_mc_intent": False,
            "reply": f"Error: Cannot connect to Minecraft server. Make sure it is running. Detail: {e}"
        })
        
    # Check intent
    try:
        is_mc = assistant.check_minecraft_intent(user_message, log_func=print)
    except Exception as e:
        return jsonify({
            "is_mc_intent": False,
            "reply": f"Error evaluating request intent: {e}"
        })
        
    if not is_mc:
        # Standard conversational fallback via LLM
        sys_prompt = "You are a friendly Minecraft assistant. Answer the user's general question concisely in a friendly tone."
        reply = assistant.llm_chat_with_retry(sys_prompt, user_message)
        return jsonify({
            "is_mc_intent": False,
            "reply": reply or "I'm not sure how to respond to that."
        })
        
    # Fetch player details for context
    px, py, pz, yaw, pitch, facing = assistant.get_player_status(mc, active_player)
    status_str = ""
    if px is not None:
        try:
            nearby_blocks = helpers.scan_area(mc, (px, py, pz), radius=5)
        except Exception:
            nearby_blocks = {}
        status_str = f"Current player status: Location (X:{px:.2f}, Y:{py:.2f}, Z:{pz:.2f}), Facing direction: {facing} (yaw:{yaw:.1f}, pitch:{pitch:.1f}).\nNearby perception: {nearby_blocks}"
    else:
        status_str = "Current player status: Unknown."
        
    # Explain intent
    explanation = assistant.explain_intent(user_message, log_func=print, player_status_str=status_str)
    if not explanation:
        return jsonify({
            "is_mc_intent": True,
            "error": "Failed to explain the intent."
        })
        
    # Generate code
    code = assistant.generate_code_with_retry(user_message, explanation, log_func=print, player_status_str=status_str)
    if not code:
        return jsonify({
            "is_mc_intent": True,
            "explanation": explanation,
            "error": "Failed to generate valid Python code."
        })
        
    generated_scripts.append({
        "prompt": user_message,
        "explanation": explanation,
        "code": code
    })
    
    return jsonify({
        "is_mc_intent": True,
        "explanation": explanation,
        "code": code
    })

@app.route('/api/execute', methods=['POST'])
def execute():
    global execution_logs, execution_thread, execution_active
    
    if execution_active:
        return jsonify({"error": "An execution is already running."}), 400
        
    data = request.json or {}
    code = data.get('code', '').strip()
    prompt = data.get('prompt', 'Web request')
    
    if not code:
        return jsonify({"error": "No code provided"}), 400
        
    try:
        mc = minecraft.Minecraft.create(active_host, active_port, active_player)
    except Exception as e:
        return jsonify({"error": f"Cannot connect to Minecraft server: {e}"}), 500
        
    # Clear logs
    with log_lock:
        execution_logs.clear()
        
    # Start thread
    execution_thread = threading.Thread(target=run_script_async, args=(code, mc, prompt))
    execution_thread.daemon = True
    execution_thread.start()
    
    return jsonify({"status": "started"})

@app.route('/api/logs', methods=['GET'])
def get_logs():
    with log_lock:
        logs_snapshot = list(execution_logs)
    return jsonify({
        "active": execution_active,
        "success": execution_success if not execution_active else None,
        "logs": logs_snapshot
    })

@app.route('/api/connection_history', methods=['GET'])
def get_connection_history():
    return jsonify({
        "active": {"host": active_host, "port": active_port}
    })

@app.route('/api/llm_settings', methods=['GET'])
def get_llm_settings():
    return jsonify({
        "api_base": assistant.LLM_BASE,
        "api_key": assistant.LLM_KEY,
        "model": assistant.LLM_MODEL
    })

@app.route('/api/llm_settings', methods=['POST'])
def update_llm_settings():
    data = request.json or {}
    api_base = data.get('api_base', '').strip()
    api_key = data.get('api_key', '').strip()
    model = data.get('model', '').strip()
    
    if not api_base or not api_key or not model:
        return jsonify({"error": "API Base, API Key, and Model are required"}), 400
        
    # Attempt test ping by generating a short chat completions test
    try:
        import openai
        test_client = openai.OpenAI(base_url=api_base, api_key=api_key)
        test_client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "ping"}],
            max_tokens=5,
            timeout=10,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}}
        )
    except Exception as e:
        return jsonify({
            "status": "failed",
            "error": f"Failed to connect/verify LLM with the provided settings. Details: {e}"
        }), 500
        
    assistant.update_llm_config(api_base, api_key, model)
    
    print(f"[Web] LLM settings updated successfully: Base={api_base}, Model={model}")
    return jsonify({
        "status": "success",
        "settings": {
            "api_base": api_base,
            "api_key": api_key,
            "model": model
        }
    })

@app.route('/api/connect', methods=['POST'])
def connect_server():
    global active_host, active_port
    data = request.json or {}
    host = data.get('host', '').strip()
    port_val = data.get('port')
    
    if not host or port_val is None:
        return jsonify({"error": "Host and port are required"}), 400
        
    try:
        port = int(port_val)
    except ValueError:
        return jsonify({"error": "Port must be an integer"}), 400
        
    # Attempt test connection
    try:
        mc = minecraft.Minecraft.create(host, port, active_player)
        mc.postToChat(f"Web Assistant connected to {host}:{port}!")
    except Exception as e:
        return jsonify({
            "status": "failed",
            "error": f"Failed to connect to Minecraft server at {host}:{port}. Ensure Minecraft is running with the FruitJuice plugin on that port. Details: {e}"
        }), 500

    # If connection succeeds, update state
    active_host = host
    active_port = port
    
    print(f"[Web] Connected successfully to new server: {active_host}:{active_port}")
    return jsonify({
        "status": "success",
        "active": {"host": active_host, "port": active_port}
    })


@app.route('/api/history', methods=['GET'])
def get_history():
    return jsonify({
        "prompts": prompt_history,
        "scripts": generated_scripts
    })

if __name__ == '__main__':
    port = 8001
    print(f"Starting Minecraft AI Assistant Web App v{__version__} on http://localhost:{port}")
    app.run(host='0.0.0.0', port=port, debug=False)

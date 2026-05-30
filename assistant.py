import openai
import pyncraft.minecraft as minecraft
import pyncraft.block as block
import re
import config
import threading
import os
import json
import ast

import helpers

# Configuration for OpenAI API compatible endpoint
# Loaded from config.py
LLM_BASE = config.OPENAI_API_BASE
LLM_KEY = config.OPENAI_API_KEY
LLM_MODEL = config.LLM_MODEL
CODING_MODEL = getattr(config, 'CODING_MODEL', config.LLM_MODEL)

# Initialize OpenAI client
openai_client = openai.OpenAI(
    base_url=LLM_BASE,
    api_key=LLM_KEY
)

def update_llm_config(api_base, api_key, model):
    """Dynamically update LLM connection configuration at runtime."""
    global LLM_BASE, LLM_KEY, LLM_MODEL, CODING_MODEL, openai_client
    LLM_BASE = api_base
    LLM_KEY = api_key
    LLM_MODEL = model
    CODING_MODEL = model
    
    # Reinitialize client with new parameters
    openai_client = openai.OpenAI(
        base_url=LLM_BASE,
        api_key=LLM_KEY
    )
    print(f"[LLM Config] Dynamically updated: Base={LLM_BASE}, Model={LLM_MODEL}")

# Max retries for error recovery
MAX_RETRIES = 3

try:
    with open('block_dictionary.json', 'r', encoding='utf-8') as f:
        BLOCK_DICT = json.load(f)
        BLOCK_DICT_STR = json.dumps(BLOCK_DICT, indent=2)
except Exception:
    BLOCK_DICT = {}
    BLOCK_DICT_STR = "{}"


def llm_chat(system_prompt, user_prompt=None, model=None, temperature=0.3, max_tokens=2048):
    """Wrapper for OpenAI chat completions API with fallback for reasoning field."""
    model = model or LLM_MODEL
    messages = [{"role": "system", "content": system_prompt}]
    
    # Ensure there is always a user query, as required by some model gateways
    actual_user_prompt = user_prompt if user_prompt else "Please execute the instructions."
    messages.append({"role": "user", "content": actual_user_prompt})
    
    try:
        response = openai_client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=60,
            extra_body={
                "chat_template_kwargs": {
                    "enable_thinking": False
                }
            }
        )
        msg = response.choices[0].message
        content = getattr(msg, 'content', None)
        
        # Fallback for models like qwen-3.x-moe that put the response in 'reasoning' or 'reasoning_content'
        if not content:
            if hasattr(msg, 'reasoning') and msg.reasoning:
                content = msg.reasoning
            elif hasattr(msg, 'reasoning_content') and msg.reasoning_content:
                content = msg.reasoning_content
            elif hasattr(msg, 'model_extra') and msg.model_extra:
                content = msg.model_extra.get('reasoning') or msg.model_extra.get('reasoning_content')
            elif hasattr(msg, 'message') and hasattr(msg.message, 'content'):
                content = msg.message.content
            
            # If still not found, try to dump msg model to dict and look for reasoning
            if not content:
                try:
                    msg_dict = msg.model_dump()
                    content = msg_dict.get('content') or msg_dict.get('reasoning') or msg_dict.get('reasoning_content')
                except Exception:
                    pass
                
        return content.strip() if content else ""
    except Exception as e:
        print(f"[ERROR] LLM API call failed: {e}")
        return None


def llm_chat_with_retry(system_prompt, user_prompt=None, model=None, temperature=0.3, max_tokens=2048, log_func=print):
    """Retry LLM calls up to MAX_RETRIES times."""
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        result = llm_chat(system_prompt, user_prompt, model, temperature, max_tokens)
        if result:
            if attempt > 1:
                log_func(f"[LLM] Succeeded on attempt {attempt}")
            return result
        last_error = f"LLM call failed (attempt {attempt}/{MAX_RETRIES})"
        log_func(f"[LLM] Retry {attempt}/{MAX_RETRIES}: {last_error}")
    log_func(f"[LLM] All {MAX_RETRIES} attempts failed. Last: {last_error}")
    return None


def get_player_status(mc, player):
    try:
        pos = mc.player.getPos()
        px, py, pz = pos.x, pos.y, pos.z
        
        try:
            rot = mc.player.getRotation()
        except Exception:
            rot = 0.0
            
        facing = "unknown"
        yaw = rot
        
        norm_yaw = yaw % 360
        if 315 <= norm_yaw or norm_yaw < 45:
            facing = "South (+Z)"
        elif 45 <= norm_yaw < 135:
            facing = "West (-X)"
        elif 135 <= norm_yaw < 225:
            facing = "North (-Z)"
        elif 225 <= norm_yaw < 315:
            facing = "East (+X)"
            
        return px, py, pz, yaw, 0.0, facing
        
    except Exception as e:
        print(f"[ERROR] failed to get player status via Pyncraft: {e}")
    return None, None, None, None, None, "unknown"


def check_minecraft_intent(user_request, log_func=print):
    if not user_request.strip():
        return False
    system_prompt = f"""
You are an intent classifier. The user has spoken the following text: "{user_request}"
Determine if this request is a command meant to be executed in a Minecraft game/server, or something that the Python assistant should do in Minecraft (like place blocks, give items, change weather, kill entities, teleport, etc.).
If it is related to acting in Minecraft, return exactly the word "YES".
If it is NOT related to Minecraft (e.g., general questions, "what's the weather today?", "hello"), return exactly the word "NO".
Do not output anything other than "YES" or "NO".
"""
    log_func(f"[LLM] Checking intent with {LLM_MODEL}...")
    result = llm_chat_with_retry(system_prompt, model=LLM_MODEL, log_func=log_func)
    if result and "YES" in result.upper():
        return True
    return False


def explain_intent(user_request, log_func=print, player_status_str=""):
    system_prompt = f"""
You are an expert Minecraft AI assistant. The user has spoken the following request via voice recognition: "{user_request}"
{player_status_str}
First, please correct any likely voice recognition errors in the request (e.g., if the user said "power reel", they probably meant "powered rail" in Minecraft context).
Then, explain in detail what the user wants to achieve in the Minecraft world. Break down the task into logical steps to accomplish this.
Note: 
- "In front of me" usually means at the SAME Y position as the player's feet (not floating above ground).
- Check if there is space to put the required block. Some items like beds or doors require 2 blocks of space.
- COORDINATE SYSTEM NOTE: The Z coordinate returned on this server is exactly standard Minecraft Java Z (no sign negation!). South is positive Z, North is negative Z. If Z is positive, it must remain positive. Do NOT negate the Z sign in your description or calculations.
- Use the following local block dictionary for reference if needed:
{BLOCK_DICT_STR}

Do NOT write any Python code, Minecraft commands, or exact syntax in your response. Your role is solely to explain the intent and the steps required in plain text.
"""
    log_func(f"[LLM] Explaining intent with {LLM_MODEL}...")
    return llm_chat_with_retry(system_prompt, model=LLM_MODEL, log_func=log_func)


def validate_python_syntax(code):
    """Check if code has valid Python syntax."""
    try:
        ast.parse(code)
        return True, None
    except SyntaxError as e:
        return False, str(e)


def generate_code_with_retry(user_request, explanation, log_func=print, player_status_str="", max_retries=MAX_RETRIES):
    """Generate code with error recovery loop."""
    system_prompt = f"""You are a Python programming assistant controlling a Minecraft server via FruitJuice / Pyncraft API.
The user's original voice request was: "{user_request}"
{player_status_str}
Here is the corrected explanation and plan for the intent:
{explanation}

Player name is: {config.PLAYER_NAME}

RULES:
- Write ONLY Python code. No markdown, no conversational text.
- Do NOT import pyncraft - mc and block are already available.
- "In front of me" means same Y as player's feet.
- Use mc.getBlock(x, y, z) to read blocks - returns UPPERCASE strings like 'AIR', 'STONE'.
- Use block.VARIABLE_NAME for placing blocks (e.g., mc.setBlock(x, y, z, block.STONE)).
- NEVER use 'block' as a variable name — it is the block constants module. Use 'current_block', 'b', or 'block_name' instead when storing getBlock() results (e.g., current_block = mc.getBlock(x, y, z)).
- NEVER use string IDs like "minecraft:stone" - only block constants.
- ALWAYS clear space BEFORE placing final blocks.
- For rails: Rails must ALWAYS be placed on top of a solid block (e.g. block.STONE). Place the base block at (Y-1) before placing the rail at (Y). To power a segment of POWERED_RAIL, place block.REDSTONE_BLOCK underneath (Y-1) once every 8 to 10 blocks; for the other powered rails in between, use block.STONE underneath as support. POWERED_RAIL can ONLY connect in a straight line (East-West or North-South). For any turn/corner, you MUST use block.RAIL instead — it will auto-orient into a curve. When building a track between two points that are not on the same axis, MINIMIZE TURNS: go fully along one axis first, place a single RAIL turn block, then go fully along the other axis (L-shaped path). NEVER zigzag diagonally (e.g. 0,0 → 1,1 → 2,2 is WRONG; instead do 0,0 → 100,0 → 100,100).
- Use px, py, pz variables for the player's current coordinates - they are already defined for you. Do NOT call mc.player.getPos() or any other position method. NEVER use mc.getPlayerPosition() or mc.player.getPosition() - these do NOT exist.
- COORDINATE SPACE: The FruitJuice/Pyncraft API on this server matches the standard Minecraft Java Edition coordinate space EXACTLY. There is NO sign inversion or Z-axis negation (which is sometimes the case in standard MCPI). South is (+Z) and North is (-Z). Do NOT negate or change the sign of the Z coordinate. Keep Z exactly as provided in the player status (e.g., if Z is positive, keep it positive).
- Use space_preparation(coords_list) for clearing 3D paths.
- Make sure to use Integer with coordinate values everywhere.
- Always output RAW code only, no markdown formatting.

AVAILABLE API (use ONLY these methods):
- mc.setBlock(x, y, z, block_type) — place a single block
- mc.setBlocks(x1, y1, z1, x2, y2, z2, block_type) — fill a cuboid region
- mc.getBlock(x, y, z) — returns block name as UPPERCASE string (e.g. 'AIR', 'STONE', 'WATER')
- mc.getBlocks(x1, y1, z1, x2, y2, z2) — returns blocks in a cuboid region
- mc.player.getPos() — get player position (BUT use px, py, pz instead, they are pre-set)
- mc.player.setPos(x, y, z) — teleport player
- mc.postToChat(message) — send chat message

HIGH-LEVEL HELPERS (Preferred over manual loops):
- helpers.build_wall(mc, start_pos, direction, height, length, material)
- helpers.create_tunnel(mc, start_pos, length, height, width, direction)
- helpers.build_floor(mc, start_pos, width, depth, material)
- helpers.fill_3d_area(mc, x1, y1, z1, x2, y2, z2, material)
- helpers.clear_area(mc, x1, y1, z1, x2, y2, z2)
- helpers.draw_line(mc, start, end, material)
- helpers.scan_area(mc, x, y, z, radius=5)
- helpers.drain_pool(mc, x, y, z, block, max_blocks=5000) — BFS flood-fill to find and remove ALL connected water blocks near (x,y,z). Drains from top down to prevent re-flow. ALWAYS use this for draining water instead of manual loops.

Current block dictionary:
{BLOCK_DICT_STR}"""

    user_prompt = None  # System prompt has all context
    
    last_code = None
    last_error = None
    
    for attempt in range(1, max_retries + 1):
        log_func(f"[LLM] Generating code (attempt {attempt}/{max_retries})...")
        
        # Add error context if retrying
        prompt = system_prompt
        if attempt > 1 and last_error:
            prompt += f"\n\nPREVIOUS ATTEMPT FAILED WITH ERROR:\n{last_error}\nFIX THE CODE AND TRY AGAIN."
        
        code = llm_chat_with_retry(prompt, user_prompt, model=CODING_MODEL, temperature=0.2, max_tokens=4096, log_func=log_func)
        
        if not code:
            log_func(f"[LLM] No response received (attempt {attempt})")
            break
        
        # Clean up response - remove markdown, <think> tags
        code = re.sub(r'<think>.*?</think>', '', code, flags=re.DOTALL).strip()
        
        # Extract from markdown if present
        if "```" in code:
            code_parts = []
            comment_parts = []
            in_code_block = False
            for line in code.split("\n"):
                if line.strip().startswith("```"):
                    in_code_block = not in_code_block
                    continue
                if in_code_block:
                    code_parts.append(line)
                else:
                    if line.strip():
                        comment_parts.append(f"# {line}")
            reconstructed = comment_parts + [""] + code_parts
            code = "\n".join(reconstructed)
        
        # Remove dangerous imports
        filtered = [line for line in code.split("\n") if "import pyncraft" not in line and "from pyncraft" not in line]
        code = "\n".join(filtered).strip()
        
        # Validate syntax
        is_valid, syntax_error = validate_python_syntax(code)
        if not is_valid:
            log_func(f"[Syntax Error] {syntax_error}")
            last_error = syntax_error
            last_code = code
            continue
        
        # Basic safety check - no dangerous operations
        dangerous = ['import os', 'import subprocess', 'import sys', 'exec(', 'eval(', '__import__']
        if any(d in code for d in dangerous):
            log_func(f"[Security] Blocked dangerous code containing: {[d for d in dangerous if d in code]}")
            last_error = "Code contains dangerous operations"
            last_code = code
            continue
        
        log_func(f"[LLM] Code generated successfully (attempt {attempt})")
        return code
    
    log_func(f"[LLM] Failed to generate valid code after {max_retries} attempts")
    return last_code if last_code else None


def execute_generated_code(code, mc, log_func=print, user_request=None):
    log_func("\n--- GENERATED CODE ---")
    log_func(code[:500] + ("..." if len(code) > 500 else ""))
    log_func("----------------------\n")
    
    # Save to temp file
    try:
        with open("assistant_temp_script.py", "w", encoding="utf-8") as f:
            if user_request:
                f.write(f"# Prompt: {user_request}\n\n")
            f.write(code)
        log_func("Saved code to assistant_temp_script.py.")
    except Exception as e:
        log_func(f"[ERROR] failed to save script: {e}")
    
    class DynamicBlockWrapper:
        def __init__(self, orig):
            self._orig = orig
            self._name_map = {
                'REDSTONE_TORCH_ON': 'REDSTONE_TORCH',
                'REDSTONE_TORCH_OFF': 'REDSTONE_TORCH',
                'POWERED_RAIL_ON': 'POWERED_RAIL',
                'POWERED_RAIL_OFF': 'POWERED_RAIL',
                'POWDERED_RAIL': 'POWERED_RAIL',
                'RAIL_POWERED': 'POWERED_RAIL'
            }
        def __getattr__(self, name):
            if hasattr(self._orig, name):
                return getattr(self._orig, name)
            upper_name = name.upper()
            return self._name_map.get(upper_name, upper_name)

    px, py, pz, yaw, pitch, facing = get_player_status(mc, config.PLAYER_NAME)
    if px is None:
        log_func("[ERROR] Could not retrieve player status/coordinates from the Minecraft server.")
        log_func("Please check if your player is online in the Minecraft game and try again.")
        return False

    def space_preparation(coords_list):
        if not coords_list:
            return
            
        coords_set = set((int(x), int(y), int(z)) for x, y, z in coords_list)
        block_cache = {}
        fetched_ranges = []
        
        def is_fetched(x, y, z):
            for (mx, my, mz, Mx, My, Mz) in fetched_ranges:
                if mx <= x <= Mx and my <= y <= My and mz <= z <= Mz:
                    return True
            return False
            
        def fetch_range_around(cx, cy, cz):
            r = 4
            mx, my, mz = cx - r, cy - r, cz - r
            Mx, My, Mz = cx + r, cy + r, cz + r
            size = 2 * r + 1
            try:
                bulk = mc.getBlocks(mx, my, mz, Mx, My, Mz)
                for dz in range(size):
                    for dy in range(size):
                        for dx in range(size):
                            try:
                                block_cache[(mx + dx, my + dy, mz + dz)] = bulk[dz][dy][dx]
                            except IndexError:
                                pass
            except Exception:
                pass
            fetched_ranges.append((mx, my, mz, Mx, My, Mz))
            
        def get_local_block(lx, ly, lz):
            lx, ly, lz = int(lx), int(ly), int(lz)
            if (lx, ly, lz) in block_cache:
                return block_cache[(lx, ly, lz)]
            if not is_fetched(lx, ly, lz):
                fetch_range_around(lx, ly, lz)
                if (lx, ly, lz) in block_cache:
                    return block_cache[(lx, ly, lz)]
            return mc.getBlock(lx, ly, lz)

        def set_local_block(lx, ly, lz, block_name_or_obj):
            if isinstance(block_name_or_obj, block.Block):
                block_name = block_name_or_obj.id
            elif isinstance(block_name_or_obj, str):
                block_name = str(block_name_or_obj).upper()
            else:
                raise ValueError("block_name_or_obj must be a Block or string")
            lx, ly, lz = int(lx), int(ly), int(lz)
            block_cache[(lx, ly, lz)] = block_name
            mc.setBlock(lx, ly, lz, block_name_or_obj)

        for x, y, z in coords_set:
            for dx, dy, dz in [(-1,0,0), (1,0,0), (0,-1,0), (0,1,0), (0,0,-1), (0,0,1)]:
                nx, ny, nz = x + dx, y + dy, z + dz
                if (nx, ny, nz) in coords_set: 
                    continue
                adj_blk = get_local_block(nx, ny, nz)
                needs_glass = False
                if 'WATER' in adj_blk or 'LAVA' in adj_blk:
                    needs_glass = True
                elif 'AIR' in adj_blk:
                    for hx, hy, hz in [(-1,0,0), (1,0,0), (0,1,0), (0,0,-1), (0,0,1)]:
                        chk_blk = get_local_block(nx+hx, ny+hy, nz+hz)
                        if 'WATER' in chk_blk or 'LAVA' in chk_blk:
                            needs_glass = True
                            break
                if needs_glass:
                    cy = ny
                    while cy < 320:
                        c_blk = get_local_block(nx, cy, nz)
                        if 'WATER' not in c_blk and 'LAVA' not in c_blk and 'AIR' not in c_blk:
                            break
                        set_local_block(nx, cy, nz, block.GLASS)
                        if 'AIR' in c_blk:
                            above_c = get_local_block(nx, cy+1, nz)
                            if 'WATER' not in above_c and 'LAVA' not in above_c:
                                break
                        cy += 1
            set_local_block(x, y, z, block.AIR)
        
    local_env = {
        'mc': mc,
        'block': DynamicBlockWrapper(block),
        'config': config,
        'px': px,
        'py': py,
        'pz': pz,
        'get_player_status': get_player_status,
        'space_preparation': space_preparation,
        'helpers': helpers,
        'print': log_func
    }
    
    # Validate before exec
    is_valid, syntax_error = validate_python_syntax(code)
    if not is_valid:
        log_func(f"[Syntax Error before exec] {syntax_error}")
        return False
    
    try:
        exec(code, local_env)
        log_func("[SUCCESS] Code execution completed.")
        return True
    except Exception as e:
        import traceback
        error_msg = f"[ERROR] during code execution: {e}\n{traceback.format_exc()}"
        log_func(error_msg)
        return False




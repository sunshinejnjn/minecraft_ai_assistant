import pyncraft.minecraft as minecraft
from collections import deque

# Patch pyncraft to support multi-player entity selection automatically
try:
    _orig_create = minecraft.Minecraft.create

    @staticmethod
    def _patched_create(address="localhost", port=4711, playerName=""):
        try:
            mc = _orig_create(address, port, playerName)
        except Exception:
            # Fallback to connecting without a specific player name if that player is offline
            mc = _orig_create(address, port, "")
            mc.playerId = []
            
        if mc.playerId:
            mc.player = minecraft.CmdPlayerEntity(mc.conn, mc.playerId)
        return mc

    minecraft.Minecraft.create = _patched_create
except Exception as e:
    print(f"[Warning] Failed to patch pyncraft: {e}")


def build_wall(mc, pos=None, direction='N', height=1, length=1, block_type=None, start_pos=None, material=None, block=None):
    """
    Builds a wall starting at pos (x, y, z) or start_pos, extending `length` blocks
    in the given `direction` ('N', 'S', 'E', 'W') and `height` blocks up.
    Uses block_type, material or block as the block.
    """
    actual_pos = pos if pos is not None else start_pos
    actual_block = block_type if block_type is not None else (material if material is not None else block)
    
    if actual_pos is None:
        raise ValueError("Position (pos or start_pos) must be provided")
        
    x, y, z = int(actual_pos[0]), int(actual_pos[1]), int(actual_pos[2])
    dx, dz = 0, 0
    d = direction.upper()
    if d in ('N', 'NORTH'):
        dz = -1
    elif d in ('S', 'SOUTH'):
        dz = 1
    elif d in ('E', 'EAST'):
        dx = 1
    elif d in ('W', 'WEST'):
        dx = -1

    for h in range(height):
        for l in range(length):
            cx = x + dx * l
            cy = y + h
            cz = z + dz * l
            mc.setBlock(cx, cy, cz, actual_block)

def create_tunnel(mc, pos=None, length=1, height=2, width=1, direction='N', start_pos=None):
    """
    Creates a tunnel by clearing blocks starting at pos (x,y,z) or start_pos, 
    extending `length` blocks in `direction`.
    """
    actual_pos = pos if pos is not None else start_pos
    if actual_pos is None:
        raise ValueError("Position (pos or start_pos) must be provided")
        
    x, y, z = int(actual_pos[0]), int(actual_pos[1]), int(actual_pos[2])
    dx, dz = 0, 0
    d = direction.upper()
    if d in ('N', 'NORTH'):
        dz = -1
    elif d in ('S', 'SOUTH'):
        dz = 1
    elif d in ('E', 'EAST'):
        dx = 1
    elif d in ('W', 'WEST'):
        dx = -1

    for l in range(length):
        for w in range(width):
            for h in range(height):
                if dx != 0: # E/W
                    cx = x + dx * l
                    cz = z + w - (width // 2)
                else: # N/S
                    cx = x + w - (width // 2)
                    cz = z + dz * l
                cy = y + h
                mc.setBlock(cx, cy, cz, 0) # AIR

def build_floor(mc, pos=None, width=1, depth=1, block_type=None, start_pos=None, material=None, block=None):
    """
    Builds a floor starting at pos or start_pos, extending +X by width and +Z by depth.
    """
    actual_pos = pos if pos is not None else start_pos
    actual_block = block_type if block_type is not None else (material if material is not None else block)
    
    if actual_pos is None:
        raise ValueError("Position (pos or start_pos) must be provided")
        
    x, y, z = int(actual_pos[0]), int(actual_pos[1]), int(actual_pos[2])
    for dx in range(width):
        for dz in range(depth):
            mc.setBlock(x + dx, y, z + dz, actual_block)

def fill_3d_area(mc, x1, y1, z1, x2, y2, z2, block_type=None, material=None, block=None):
    """
    Fills a 3D bounding box with the specified block.
    """
    actual_block = block_type if block_type is not None else (material if material is not None else block)
    mc.setBlocks(int(x1), int(y1), int(z1), int(x2), int(y2), int(z2), actual_block)

def clear_area(mc, x1, y1, z1, x2, y2, z2):
    """
    Clears a 3D bounding box to AIR (0).
    """
    mc.setBlocks(int(x1), int(y1), int(z1), int(x2), int(y2), int(z2), 0)

def draw_line(mc, start=None, end=None, block_type=None, start_pos=None, end_pos=None, material=None, block=None):
    """
    Draws a line of blocks from start/start_pos to end/end_pos.
    """
    actual_start = start if start is not None else start_pos
    actual_end = end if end is not None else end_pos
    actual_block = block_type if block_type is not None else (material if material is not None else block)
    
    if actual_start is None or actual_end is None:
        raise ValueError("Both start and end positions must be provided")
        
    x1, y1, z1 = int(actual_start[0]), int(actual_start[1]), int(actual_start[2])
    x2, y2, z2 = int(actual_end[0]), int(actual_end[1]), int(actual_end[2])
    
    dx = abs(x2 - x1)
    dy = abs(y2 - y1)
    dz = abs(z2 - z1)
    
    sx = 1 if x2 > x1 else -1
    sy = 1 if y2 > y1 else -1
    sz = 1 if z2 > z1 else -1
    
    if dx >= dy and dx >= dz:
        err_1 = 2 * dy - dx
        err_2 = 2 * dz - dx
        while x1 != x2:
            mc.setBlock(x1, y1, z1, actual_block)
            if err_1 > 0:
                y1 += sy
                err_1 -= 2 * dx
            if err_2 > 0:
                z1 += sz
                err_2 -= 2 * dx
            err_1 += 2 * dy
            err_2 += 2 * dz
            x1 += sx
        mc.setBlock(x1, y1, z1, actual_block)
    elif dy >= dx and dy >= dz:
        err_1 = 2 * dx - dy
        err_2 = 2 * dz - dy
        while y1 != y2:
            mc.setBlock(x1, y1, z1, actual_block)
            if err_1 > 0:
                x1 += sx
                err_1 -= 2 * dy
            if err_2 > 0:
                z1 += sz
                err_2 -= 2 * dy
            err_1 += 2 * dx
            err_2 += 2 * dz
            y1 += sy
        mc.setBlock(x1, y1, z1, actual_block)
    else:
        err_1 = 2 * dy - dz
        err_2 = 2 * dx - dz
        while z1 != z2:
            mc.setBlock(x1, y1, z1, actual_block)
            if err_1 > 0:
                y1 += sy
                err_1 -= 2 * dz
            if err_2 > 0:
                x1 += sx
                err_2 -= 2 * dz
            err_1 += 2 * dy
            err_2 += 2 * dx
            z1 += sz
        mc.setBlock(x1, y1, z1, actual_block)

def scan_area(mc, *args, radius=5, start_pos=None, x=None, y=None, z=None, **kwargs):
    """
    Scans the area around pos, start_pos, or (x,y,z) and returns a dictionary of blocks found.
    Handles multiple dynamic signatures like (mc, pos, radius) or (mc, x, y, z, radius).
    """
    actual_pos = None
    
    # Parse positional arguments
    if len(args) == 1:
        # scan_area(mc, pos)
        actual_pos = args[0]
    elif len(args) == 2:
        # scan_area(mc, pos, radius)
        actual_pos = args[0]
        radius = args[1]
    elif len(args) == 3:
        # scan_area(mc, x, y, z)
        actual_pos = (args[0], args[1], args[2])
    elif len(args) >= 4:
        # scan_area(mc, x, y, z, radius)
        actual_pos = (args[0], args[1], args[2])
        radius = args[3]
        
    # Fallback to keyword arguments
    if actual_pos is None:
        if start_pos is not None:
            actual_pos = start_pos
        elif x is not None and y is not None and z is not None:
            actual_pos = (x, y, z)
        elif 'pos' in kwargs:
            actual_pos = kwargs['pos']
            
    if actual_pos is None:
        raise ValueError("A center position must be provided for scanning")
        
    cx, cy, cz = int(actual_pos[0]), int(actual_pos[1]), int(actual_pos[2])
    found_blocks = {}
    
    # Bound the search to prevent excessive API hits
    radius = min(max(1, radius), 10)
    
    try:
        # Use fast getBlocks API for a single network request
        block_ids = mc.getBlocks(cx - radius, cy - radius, cz - radius, cx + radius, cy + radius, cz + radius)
        
        # Flatten the 3D nested list returned by getBlocks
        def flatten_blocks(lst):
            for item in lst:
                if isinstance(item, list):
                    yield from flatten_blocks(item)
                else:
                    yield item

        for bid in flatten_blocks(block_ids):
            if bid and bid != 'AIR' and bid != 'air' and bid != 0:
                found_blocks[bid] = found_blocks.get(bid, 0) + 1
    except Exception as e:
        # Fallback to slower getBlock with smaller radius (e.g. 2) to avoid hanging
        small_radius = min(radius, 2)
        for dx in range(-small_radius, small_radius + 1):
            for dy in range(-small_radius, small_radius + 1):
                for dz in range(-small_radius, small_radius + 1):
                    try:
                        block_id = mc.getBlock(cx + dx, cy + dy, cz + dz)
                        bid = block_id.id if hasattr(block_id, 'id') else block_id
                        if bid and bid != 'AIR' and bid != 'air' and bid != 0:
                            found_blocks[bid] = found_blocks.get(bid, 0) + 1
                    except Exception:
                        pass
    
    return found_blocks


def drain_pool(mc, x, y, z, block_module, max_blocks=5000, log_func=print):
    """
    Drain a pool of water using BFS flood-fill.
    Starts at (x, y, z) and finds all connected WATER blocks,
    then replaces them with AIR.
    
    Args:
        mc: Minecraft connection object
        x, y, z: Starting coordinates (usually near the player)
        block_module: The block constants module (pass 'block' from exec context)
        max_blocks: Safety limit to prevent draining oceans (default 5000)
        log_func: Logging function (default print)
    
    Returns:
        Number of water blocks drained
    """
    x, y, z = int(x), int(y), int(z)
    
    # Find a water block near the start position by searching a small area
    start = None
    for dy in range(-2, 3):
        for dx in range(-3, 4):
            for dz in range(-3, 4):
                try:
                    current_block = mc.getBlock(x + dx, y + dy, z + dz)
                    if isinstance(current_block, str) and 'WATER' in current_block.upper():
                        start = (x + dx, y + dy, z + dz)
                        break
                except Exception:
                    pass
            if start:
                break
        if start:
            break
    
    if not start:
        log_func("[drain_pool] No water found near the starting position.")
        return 0
    
    log_func(f"[drain_pool] Found water at {start}, starting BFS flood-fill...")
    
    # BFS flood-fill to find all connected water blocks
    visited = set()
    water_blocks = []
    queue = deque([start])
    visited.add(start)
    
    # 6-directional neighbors (±X, ±Y, ±Z)
    directions = [
        (1, 0, 0), (-1, 0, 0),
        (0, 1, 0), (0, -1, 0),
        (0, 0, 1), (0, 0, -1)
    ]
    
    while queue and len(water_blocks) < max_blocks:
        cx, cy, cz = queue.popleft()
        water_blocks.append((cx, cy, cz))
        
        for ddx, ddy, ddz in directions:
            nx, ny, nz = cx + ddx, cy + ddy, cz + ddz
            if (nx, ny, nz) in visited:
                continue
            visited.add((nx, ny, nz))
            try:
                neighbor_block = mc.getBlock(nx, ny, nz)
                if isinstance(neighbor_block, str) and 'WATER' in neighbor_block.upper():
                    queue.append((nx, ny, nz))
            except Exception:
                pass
    
    log_func(f"[drain_pool] Found {len(water_blocks)} connected water blocks. Draining...")
    
    # Remove water blocks - process from top to bottom to avoid re-flow
    water_blocks.sort(key=lambda pos: -pos[1])  # Sort by Y descending
    
    drained = 0
    for bx, by, bz in water_blocks:
        try:
            mc.setBlock(bx, by, bz, block_module.AIR)
            drained += 1
        except Exception as e:
            log_func(f"[drain_pool] Error clearing ({bx},{by},{bz}): {e}")
    
    log_func(f"[drain_pool] Successfully drained {drained} water blocks.")
    return drained

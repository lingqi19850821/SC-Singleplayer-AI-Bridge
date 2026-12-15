"""Player slot and minimap palette projection for the supported game build."""

from __future__ import annotations


_BASE = 0x400000
_SLOT_COUNT = 12

_SLOT_COLOR_INDICES = 0x501B3E
_MAP_PALETTE = 0x63C688
_DISPLAY_PALETTE = 0x6B35F0
_DISPLAY_GAMMA = 0x4FE6C8
_LOCAL_PLAYER = 0x4F30C0
_ALLY_SETTINGS = 0x50D39C
_RELATION_COLORS = 0x65087C
_UI_COLOR_INDICES = 0x6B3DF0

# Short descriptions for the legend. The RGB triples remain the precise values.
# The names describe a color in this game, independently of its slot or owner.
_COLOR_SAMPLES = (
    ("black", (0, 0, 0)), ("dark_gray", (64, 64, 64)), ("gray", (128, 128, 128)),
    ("light_gray", (196, 196, 196)), ("white", (255, 255, 255)),
    ("red", (245, 20, 20)), ("red", (180, 30, 30)), ("dark_red", (110, 0, 0)),
    ("orange", (240, 124, 0)), ("brown", (138, 76, 35)), ("tan", (200, 163, 116)),
    ("yellow", (245, 228, 22)), ("olive", (128, 128, 0)), ("green", (0, 134, 32)),
    ("green", (16, 235, 24)), ("light_green", (144, 238, 144)), ("teal", (0, 134, 134)),
    ("cyan", (0, 240, 240)), ("light_blue", (150, 211, 236)), ("blue", (24, 70, 188)),
    ("blue", (0, 0, 255)), ("dark_blue", (0, 0, 108)), ("purple", (126, 48, 165)),
    ("purple", (177, 71, 232)), ("magenta", (230, 24, 220)), ("pink", (249, 163, 196)),
)

_DISPLAY_RULES = {
    "own_units": "Own units normally appear green on the minimap, regardless of their player slot.",
    "neutral_units": "Neutral units normally appear light blue, including units left neutral after a faction is defeated and abandoned Terran add-ons.",
    "other_players": "In player-color mode compare marks with the current slot colors. Relation colors, resources or alerts can share a color; a mark alone does not identify its owner.",
}


def _color_name(rgb):
    """Approximate human-readable sRGB color name; never used to interpret a mark."""
    r, g, b = rgb
    return min(_COLOR_SAMPLES, key=lambda sample:
               2 * (r - sample[1][0]) ** 2 + 4 * (g - sample[1][1]) ** 2
               + 3 * (b - sample[1][2]) ** 2)[0]


def public_player_slot(owner):
    """Project a verified, zero-based engine owner as a one-based map slot."""
    if type(owner) is int and 0 <= owner < _SLOT_COUNT:
        return owner + 1
    return None


def read_player_colors(reader, game_base):
    """Read color metadata, independent of which units have been observed."""
    unavailable = {"status": "unavailable", "reason": "current_player_colors_unavailable"}
    if type(game_base) is not int or game_base <= 0:
        return unavailable

    def read(address, size):
        value = reader.read(game_base + (address - _BASE), size)
        if len(value) != size:
            raise ValueError("incomplete minimap color read")
        return value

    try:
        local = int.from_bytes(read(_LOCAL_PLAYER, 4), "little")
        if public_player_slot(local) is None:
            return unavailable
        colors = read(_SLOT_COLOR_INDICES, _SLOT_COUNT)
        minimap_mode = read(_RELATION_COLORS, 9)
        ui_colors = read(_UI_COLOR_INDICES, 26)
        allies = read(_ALLY_SETTINGS + local * _SLOT_COUNT, _SLOT_COUNT) if minimap_mode[0] else None
        map_palette = read(_MAP_PALETTE, 256 * 4)
        display_palette = read(_DISPLAY_PALETTE, 256 * 4)
        gamma = int.from_bytes(read(_DISPLAY_GAMMA, 4), "little")
    except (OSError, RuntimeError, ValueError):
        return unavailable
    if not any(map_palette) or not any(display_palette) or not 60 <= gamma <= 140:
        return unavailable
    if gamma != 100:
        # The 1.05 palette submission path applies the current UI brightness
        # setting to RGB (0x4D5680). The fourth byte is never emitted as RGB.
        exponent = (200 - gamma) * 0.01
        channels = bytes(int(256 * (channel / 256) ** exponent) for channel in range(256))
        display_palette = display_palette.translate(channels)

    def rgb(palette, index):
        return list(palette[index * 4:index * 4 + 3])

    # 1.05 loads the slot indices from tminimap.pcx and can remap them
    # (0x4185EB, 0x418686). The renderer projects those indices or relation
    # colors (0x46B114..0x46B286), with a separate override for local units.
    own_color, allied_color, enemy_color, resource_color = (ui_colors[i] for i in (18, 17, 20, 25))
    overrides = {
        "own_units": rgb(display_palette, own_color),
        "resources": rgb(display_palette, resource_color),
        "camera_outline": rgb(display_palette, ui_colors[0]),
    }
    if minimap_mode[4] and minimap_mode[8]:
        # The own-under-attack pulse uses the same index as the enemy relation
        # color. While it is drawn, RGB alone cannot distinguish those marks.
        overrides["own_attack_alert"] = rgb(display_palette, enemy_color)
    slots = []
    for owner, index in enumerate(colors):
        base_index = (allied_color if allies[owner] else enemy_color) if allies is not None else index
        display_index = own_color if owner == local else base_index
        source = "own_display_override" if owner == local else (
            "relation_color" if allies is not None else "player_color"
        )
        row = {"player_slot": public_player_slot(owner), "map_rgb": rgb(map_palette, index),
               "minimap_rgb": rgb(display_palette, display_index), "minimap_color_source": source}
        row["map_color_name"] = _color_name(row["map_rgb"])
        row["minimap_color_name"] = _color_name(row["minimap_rgb"])
        if display_index != base_index:
            # The renderer's remembered-sprite branch uses the common color
            # path, including for a sprite whose previous owner was local.
            row["remembered_minimap_rgb"] = rgb(display_palette, base_index)
        slots.append(row)
    return {"status": "observed", "source": "current_game_minimap_palette",
            "mode": "relation_colors" if allies is not None else "player_colors",
            "own_player_slot": public_player_slot(local), "slots": slots,
            "display_rules": dict(_DISPLAY_RULES), "display_overrides": overrides}


def read_current_player_colors(client, observation):
    """Bind a palette read to the same active map as the geometry probe."""
    fields = ("epoch", "active", "game_base", "tile_pointer")
    expected = tuple(observation.get(field) for field in fields)
    unavailable = {"status": "unavailable", "reason": "player_color_observation_changed"}

    def stamp():
        state = client.peek()
        return tuple(state.get(field) for field in fields)

    tile_pointer = observation.get("tile_pointer")
    if type(tile_pointer) is not int or tile_pointer <= 0:
        return unavailable
    try:
        if stamp() != expected:
            return unavailable
        result = read_player_colors(client.reader, observation["game_base"])
        return result if stamp() == expected else unavailable
    except (OSError, RuntimeError, ValueError):
        return unavailable


def project_player_color_legend(geometry):
    """Keep slot color assignments on the automatic path without frame overlays."""
    if not isinstance(geometry, dict) or not isinstance(geometry.get("player_colors"), dict):
        return geometry
    legend = {key: value for key, value in geometry["player_colors"].items() if key != "display_overrides"}
    return {**geometry, "player_colors": legend}

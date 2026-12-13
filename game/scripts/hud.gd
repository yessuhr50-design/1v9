class_name Hud
extends CanvasLayer
## On-screen info: controls, votes, ready count, your look, context prompts, the big countdown.

var lobby: Lobby
var _info: Label
var _prompt: Label
var _big: Label
var _controls: Label

func _ready() -> void:
	_controls = _label(16, Color(1, 1, 1, 0.85))
	_controls.text = "WASD move · Shift run · Space jump · Mouse look (click to capture, Esc to free)\n" + \
			"E / click interact · R flop · F face · T talk · B add bot"
	_controls.position = Vector2(20, 16)
	_info = _label(20, Color.WHITE)
	_info.position = Vector2(20, 90)
	_prompt = _label(26, Color("#FFD23F"))
	_prompt.anchor_left = 0.5
	_prompt.anchor_right = 0.5
	_prompt.anchor_top = 1.0
	_prompt.anchor_bottom = 1.0
	_prompt.offset_left = -400
	_prompt.offset_right = 400
	_prompt.offset_top = -110
	_prompt.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_big = _label(84, Color("#FFF6D5"))
	_big.set_anchors_preset(Control.PRESET_CENTER_TOP)
	_big.offset_left = -500
	_big.offset_right = 500
	_big.offset_top = 120
	_big.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER

func _label(size: int, color: Color) -> Label:
	var l := Label.new()
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	l.add_theme_color_override("font_outline_color", Color("#1B1530"))
	l.add_theme_constant_override("outline_size", max(4, size / 4))
	add_child(l)
	return l

func _process(_delta: float) -> void:
	var me: Contestant = lobby.players.get(lobby.local_id)
	var v := lobby.vote_counts()
	var lines := PackedStringArray()
	lines.append("Players %d / %d   ·   Ready %d" % [lobby.players.size(), Lobby.MAX_PLAYERS, lobby.ready_count()])
	lines.append("Votes   1v1: %d   2v2: %d   FFA: %d" % [v["1v1"], v["2v2"], v["ffa"]])
	if me:
		lines.append("You: %s suit · %s face · %s" % [me.suit_name, me.face, me.cosmetic.replace("_", " ") if me.cosmetic else "no hat"])
		lines.append("Your vote: %s   ·   %s" % [me.vote if me.vote else "none yet (stand on a pad)", "READY" if me.is_ready else "not ready"])
	_info.text = "\n".join(lines)
	_prompt.text = _prompt_for(me)
	match lobby.phase:
		"countdown":
			_big.text = str(ceili(lobby.countdown))
		"loading":
			_big.text = "LOADING %s…" % Lobby.MODE_NAMES[lobby.chosen_mode]
		_:
			_big.text = ""

func _prompt_for(me: Contestant) -> String:
	if me == null or lobby.phase == "loading":
		return ""
	var hub := lobby.hub
	var btn: Node3D = hub.get_markers("ready_button")[0]
	if Lobby._flat_dist(me.global_position, btn.global_position) <= 1.5:
		return "[E] " + ("Un-ready" if me.is_ready else "SMASH THE READY BUTTON")
	for m in hub.get_markers("wardrobe"):
		if Lobby._flat_dist(me.global_position, m.global_position) <= hub.marker_extra(m, "radius", 2.0):
			return "[E] Try on a hat"
	for m in hub.get_markers("mirror"):
		if Lobby._flat_dist(me.global_position, m.global_position) <= hub.marker_extra(m, "radius", 1.2) + 0.4:
			return "[E] Pull a face"
	if lobby.phase == "lobby" and lobby.players.size() < 2:
		return "Press B to add a bot (you need at least 2 contestants)"
	return ""
